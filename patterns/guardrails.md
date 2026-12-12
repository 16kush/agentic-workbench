# Guardrails & Safety Patterns

Agent guardrails are enforced in code outside the model prompt so a confused or
prompt-injected model cannot bypass them.

## 1. Three-Level Redaction (`src/redact.py`)

- `tokens`: unmistakable secrets (API keys, private keys, JWTs, bearer/URL
  credentials). Safe on source files the agent may edit.
- `secrets`: adds `key=value` / `key: value` secret patterns while preserving
  well-known test placeholders (`admin`, `demo`, `<...>`, `${...}`).
- `external`: adds email addresses and phone numbers. Applied before any text
  leaves the machine for cross-vendor second opinions (`src/cross_check.py`) or
  background session naming.

## 2. Unified Permission Policy

- Maintain a single declarative `permissions.json` with allow / ask / deny rules
  and compile it to every agent CLI's native settings format (`permissions-sync.py`).
- Enforce shell-command discipline via a pre-tool hook (`policy.py`): one simple
  command per call, blocking `git push`, `sudo`, compound `;`/`&&` chains, and
  unapproved remote writes.

## 3. OS-Level Sandbox Boundaries

- Run secondary/experimental CLIs inside an AppArmor profile that grants
  read-only access to code checkouts and blocks writes outside designated scratch
  and work directories.
