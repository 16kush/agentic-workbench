# Model Routing & Delegation Tiers

Hardcoding model IDs inside prompts and workflows causes churn every time a
provider ships a new version. Instead, bind agents and workflow phases to relative
capability tiers.

## Capability Tiers

| Tier | Role | Example Work |
| --- | --- | --- |
| `fast` | High-volume, low-latency | Read-only recon, bug archiving, session naming |
| `balanced` | Step-by-step execution | Headless-browser verification, mechanical edits, lite council lenses |
| `reasoning` | Deep judgment | Static bug hunting, blind council adjudication, security/architecture review |
| `cross-vendor` | Independent second opinion | Parallel read-only checks via `src/cross_check.py` (redacted) |

## Depth-1 Delegation

- Only the main coordinator spawns subagents; subagents never spawn sub-subagents.
- This keeps cost predictable, prevents runaway fan-out, and ensures every
  subagent's claim is verified by the coordinator before reaching the user.

## Council Bias Controls (`src/council/`)

- **Anonymization (`anonymize_rank.py`)**: strips role names, shuffles
  submissions deterministically, supports reversed `E -> A` ordering to detect
  position bias, and computes Borda scores outside the LLM context.
- **Citation Verification (`verify_citations.py`)**: validates every
  `[Verified: path:line]` tag against real files on disk and stamps misses as
  `[UNVERIFIED - DOWNWEIGHT: ...]` before adjudication.
