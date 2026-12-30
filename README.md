# agentic-workbench

Generic, sanitized building blocks from my agentic AI & context-engineering workbench:
multi-agent QA pipelines, council bias controls, cross-model verification, and
code-enforced guardrails.

## Architecture

```mermaid
flowchart LR
    U[Task / Brief] --> R[redact.py<br/>tokens / secrets / external]
    R --> C[cross_check.py<br/>Parallel Read-Only CLIs]
    U --> W[bug-hunt-pipeline.js]
    subgraph W [Three-Phase Pipeline]
        direction LR
        H[1. Hunt<br/>reasoning tier] -->|Hypotheses JSON| V[2. Verify<br/>balanced tier]
        V -->|Confirmed Evidence| A[3. Archive<br/>fast tier]
    end
    U --> M[Council Lenses]
    M --> AN[anonymize_rank.py<br/>Shuffle + E->A + Borda]
    AN --> VC[verify_citations.py<br/>Check path:line/symbol]
```

## What's Inside

| Path | Purpose |
| --- | --- |
| [`src/redact.py`](src/redact.py) | Three-level redaction filter (`tokens`, `secrets`, `external`) with `--check` and `--report` CLI modes |
| [`src/cross_check.py`](src/cross_check.py) | Parallel read-only second opinions across two CLI models with automatic external redaction |
| [`src/council/anonymize_rank.py`](src/council/anonymize_rank.py) | Role redaction, deterministic shuffling, reversed `E -> A` order checks, and Borda scoring |
| [`src/council/verify_citations.py`](src/council/verify_citations.py) | Verifies `[Verified: path:line/symbol]` tags against local files before adjudication |
| [`workflows/bug-hunt-pipeline.js`](workflows/bug-hunt-pipeline.js) | Three-phase QA workflow (`Hunt -> Verify -> Archive`) with JSON schemas and tier routing |
| [`agents/`](agents/) | Role definitions for `bug-hunter`, `browser-verifier`, and `error-archivist` |
| [`patterns/`](patterns/) | Notes on [context management](patterns/context-management.md), [guardrails](patterns/guardrails.md), and [model routing](patterns/model-routing.md) |

## Full Workbench Architecture (Patterns & Guardrails)

Beyond the runnable scripts above, this workbench documents the production patterns from my daily multi-CLI setup (Claude Code, Gemini CLI, and Antigravity CLI):

- **Unified Permission Policy Compiler & Pre-Tool Hook:** One declarative `permissions.json` compiled into each CLI's native settings format, paired with a pre-tool hook that enforces one simple command per call and blocks destructive operations (`git push`, `sudo`, compound chains, unapproved remote writes).
- **OS-Level Sandbox & Redaction Hooks:** AppArmor profile confining secondary CLIs to read-only repository access, plus `redact.py` hooks stripping tokens, passwords, emails, and phone numbers before tool outputs or external prompts leave the machine.
- **7 Tiered Subagents & Depth-1 Delegation:** Specialized read-only, verification, and audit agents bound to relative capability tiers (`fast`, `balanced`, `reasoning`, `cross-vendor`) with depth-1 delegation so the coordinator verifies every claim.
- **Context Lifecycle & Session Observability:** Live statusline token-budget thresholds (100k warning / 150k handoff prompt), structured `context.md` handoffs, per-turn auto-commit with scope consolidation, and redacted background session naming.
- **Progressive-Disclosure Skills, Evals & Static Analysis:** 17+ modular skills loaded on demand with trigger evals and contract tests, paired with custom `ast-grep` structural rules and a changed-lines-only formatter.

## Agent Session Manager

Companion repo: [16kush/agent-session-manager](https://github.com/16kush/agent-session-manager) — a local FastAPI + Pydantic developer console for AI sessions, Git/worktrees, ports, live I/O, usage, and snippets.

Screenshots below are captured from a local sandbox running on synthetic demo data:

| Sessions | Transcript |
| --- | --- |
| ![Sessions](media/session-manager-sessions.png) | ![Transcript](media/session-manager-transcript.png) |

| Usage | Skills |
| --- | --- |
| ![Usage](media/session-manager-usage.png) | ![Skills](media/session-manager-skills.png) |

## Quick Verification

From the repo root:

```bash
python3 -m unittest discover -s tests -v
```

Trimmed output from a real run:

```text
test_anonymize_is_deterministic_with_seed_and_reversible (test_anonymize_rank.TestAnonymizeRank.test_anonymize_is_deterministic_with_seed_and_reversible) ... ok
test_prepare_brief_redacts_external_pii_and_secrets (test_cross_check.TestCrossCheck.test_prepare_brief_redacts_external_pii_and_secrets) ... ok
test_external_masks_email_and_phone (test_redact.TestRedact.test_external_masks_email_and_phone) ... ok
test_valid_and_missing_citations (test_verify_citations.TestVerifyCitations.test_valid_and_missing_citations) ... ok
...
----------------------------------------------------------------------
Ran 9 tests in 0.002s

OK
```

The tests import these scripts: [`anonymize_rank.py`](src/council/anonymize_rank.py), [`cross_check.py`](src/cross_check.py), [`redact.py`](src/redact.py), and [`verify_citations.py`](src/council/verify_citations.py).
