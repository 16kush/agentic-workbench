export const meta = {
  name: 'bug-hunt-pipeline',
  description: 'Three-phase QA pipeline: static bug hunt -> headless-browser verification -> deduplicated bug archive',
  whenToUse: 'Hunt, verify, and archive bugs across target modules against a local or staging server. args: {targets, target_url, run_id, ...}',
  phases: [
    { title: 'Hunt', detail: 'bug-hunter per target: static scan + semantic review -> hypothesis packets' },
    { title: 'Verify', detail: 'browser-verifier per hypothesis, sequential: evidence capture + steps-only video', model: 'balanced' },
    { title: 'Archive', detail: 'error-archivist: deduplicate, assign BUG ids, update bug log', model: 'fast' },
  ],
}

// ---------------------------------------------------------------- args
const A = args || {}
const missing = ['targets', 'target_url', 'run_id'].filter(
  k => !A[k] || (Array.isArray(A[k]) && !A[k].length),
)
if (missing.length) throw new Error(`bug-hunt-pipeline: missing args ${missing.join(', ')}`)

const ROOT = A.root || '.'
const RUN_DIR = A.run_dir || `${ROOT}/runs/${A.run_id}`
const ARCHIVE_FILE = A.archive_file || `${ROOT}/bugs/README.md`
const MAX_HYP = A.max_hypotheses || 6
// Cost-aware tier routing: hunting needs deep reasoning; step-by-step browser verification
// uses a balanced tier; archiving and deduplication run on the fast tier.
const MODELS = { verify: 'balanced', archive: 'fast' }

const ENV_BLOCK = [
  `root: ${ROOT}`,
  `target_url: ${A.target_url}`,
  `run_dir: ${RUN_DIR}`,
  A.server_log ? `server_log: ${A.server_log}` : null,
].filter(Boolean).join('\n')

// ---------------------------------------------------------------- schemas
const PREREQ = {
  type: 'object',
  properties: {
    config: { type: 'string' },
    permissions: { type: 'string' },
    initial_data: { type: 'string' },
  },
  required: ['config', 'permissions', 'initial_data'],
}

const HYPOTHESES = {
  type: 'object',
  properties: {
    target: { type: 'string' },
    hypotheses: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          title: { type: 'string' },
          target: { type: 'string' },
          file: { type: 'string' },
          line: { type: 'integer' },
          category: {
            type: 'string',
            enum: ['authz', 'injection', 'state_race', 'validation', 'idempotency', 'regression', 'other'],
          },
          persona: { type: 'string' },
          prerequisites: PREREQ,
          steps: { type: 'array', items: { type: 'string' } },
          expected: { type: 'string' },
          suspected_actual: { type: 'string' },
          reasoning: { type: 'string' },
          static_confidence: { type: 'string', enum: ['high', 'medium', 'low'] },
        },
        required: [
          'title', 'target', 'file', 'line', 'category', 'persona',
          'prerequisites', 'steps', 'expected', 'suspected_actual', 'reasoning', 'static_confidence',
        ],
      },
    },
    dropped: { type: 'array', items: { type: 'string' } },
  },
  required: ['target', 'hypotheses'],
}

const EVIDENCE = {
  type: 'object',
  properties: {
    hyp_id: { type: 'string' },
    verdict: { type: 'string', enum: ['CONFIRMED', 'REJECTED_INTENDED', 'NOT_REPRODUCED', 'INCONCLUSIVE'] },
    severity: { type: 'string', enum: ['P0', 'P1', 'P2', 'P3', 'n/a'] },
    confidence: { type: 'string', enum: ['High', 'Medium', 'Low'] },
    repro_steps: { type: 'array', items: { type: 'string' } },
    expected: { type: 'string' },
    observed_actual: { type: 'string' },
    reasoning: { type: 'string' },
    media: {
      type: 'object',
      properties: {
        dir: { type: 'string' },
        snapshot_before: { type: 'string' },
        snapshot_after: { type: 'string' },
        video: { type: 'string' },
        evidence_json: { type: 'string' },
      },
      required: ['dir'],
    },
  },
  required: ['hyp_id', 'verdict', 'severity', 'confidence', 'observed_actual', 'media'],
}

const ARCHIVE = {
  type: 'object',
  properties: {
    appended: {
      type: 'array',
      items: {
        type: 'object',
        properties: { bug_id: { type: 'string' }, hyp_id: { type: 'string' }, title: { type: 'string' } },
        required: ['bug_id', 'hyp_id', 'title'],
      },
    },
    duplicates: {
      type: 'array',
      items: {
        type: 'object',
        properties: { hyp_id: { type: 'string' }, existing_bug_id: { type: 'string' }, reason: { type: 'string' } },
        required: ['hyp_id', 'existing_bug_id'],
      },
    },
    rejected: {
      type: 'array',
      items: {
        type: 'object',
        properties: { hyp_id: { type: 'string' }, reason: { type: 'string' } },
        required: ['hyp_id', 'reason'],
      },
    },
  },
  required: ['appended', 'duplicates', 'rejected'],
}

// ---------------------------------------------------------------- 1. Hunt (parallel)
phase('Hunt')
log(`run ${A.run_id}: ${A.targets.length} target(s), url ${A.target_url}`)

const hunts = await parallel(A.targets.map(t => () => agent(
  `Hunt bugs in target \`${t}\`.\n\n` +
  `${ENV_BLOCK}\nmax_hypotheses: ${MAX_HYP}\n` +
  `existing_bugs: read the "## [BUG-" titles in ${ARCHIVE_FILE} and do not re-propose them.\n` +
  `Handoff file: ${RUN_DIR}/hypotheses/${t}.json`,
  { agentType: 'bug-hunter', schema: HYPOTHESES, label: `hunt:${t}`, phase: 'Hunt' },
)))

for (const h of hunts.filter(Boolean)) {
  if (h.dropped && h.dropped.length) {
    log(`${h.target}: ${h.dropped.length} lower-ranked hypotheses dropped (max_hypotheses=${MAX_HYP})`)
  }
}

// Cross-target deduplication on (file, line, category) and stable HYP-NNN ids.
const seen = new Set()
const hyps = []
for (const h of hunts.filter(Boolean)) {
  for (const p of h.hypotheses) {
    const key = `${p.file}:${p.line}:${p.category}`
    if (seen.has(key)) continue
    seen.add(key)
    hyps.push({ ...p, hyp_id: `HYP-${String(hyps.length + 1).padStart(3, '0')}` })
  }
}

log(`${hyps.length} hypothesis packet(s) to verify`)
if (!hyps.length) return { run_id: A.run_id, hypotheses: [], evidence: [], archive: null }

// ---------------------------------------------------------------- 2. Verify (sequential: shared state)
phase('Verify')
const evidence = []
for (const h of hyps) {
  const ev = await agent(
    `Verify this hypothesis packet in a headless browser, then (only if CONFIRMED) record a steps-only video.\n\n` +
    `${ENV_BLOCK}\nhyp_id: ${h.hyp_id}\nmedia dir: ${RUN_DIR}/media/${h.hyp_id}/\n` +
    `scripts dir: ${RUN_DIR}/scripts/\n\nPacket:\n${JSON.stringify(h, null, 2)}`,
    { agentType: 'browser-verifier', model: MODELS.verify, schema: EVIDENCE, label: `verify:${h.hyp_id}`, phase: 'Verify' },
  )
  if (!ev) {
    log(`${h.hyp_id}: verifier failed`)
    continue
  }
  evidence.push({ ...ev, hyp_id: h.hyp_id, title: h.title, target: h.target, file: h.file, line: h.line })
  log(`${h.hyp_id} ${ev.verdict} ${ev.severity}: ${h.title}`)
}

// ---------------------------------------------------------------- 3. Archive
phase('Archive')
const confirmed = evidence.filter(e => e.verdict === 'CONFIRMED')
const intended = evidence.filter(e => e.verdict === 'REJECTED_INTENDED')
let archive = null
if (confirmed.length || intended.length) {
  archive = await agent(
    `Archive this run into ${ARCHIVE_FILE}.\nrun_dir: ${RUN_DIR}\n` +
    `CONFIRMED packets (append these):\n${JSON.stringify(confirmed, null, 2)}\n\n` +
    `REJECTED_INTENDED packets (record in exclusion memory, never append):\n${JSON.stringify(intended, null, 2)}`,
    { agentType: 'error-archivist', model: MODELS.archive, schema: ARCHIVE, label: 'archive', phase: 'Archive' },
  )
} else {
  log('nothing confirmed; bug archive untouched')
}

return { run_id: A.run_id, hypotheses: hyps, evidence, archive }
