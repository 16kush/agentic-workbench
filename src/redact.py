#!/usr/bin/env python3
"""Redaction filter shared by every coding agent and every hook that sends text to a model.

Three levels:
  tokens    only unmistakable secrets (API keys, private keys, URL and bearer
            credentials). Safe on source files the agent may edit: a
            `password = "..."` in test fixtures stays byte-identical.
  secrets   passwords, tokens, API keys, private keys, credentials in URLs.
            Used on tool output that goes back to a model, and on commits.
  external  secrets + email addresses and phone numbers. Used on text sent to
            another vendor (cross-vendor second opinions, background naming calls).

Usage:
  redact.py [--level tokens|secrets|external] < in > out    filter stdin
  redact.py --check [--level ...] < in               exit 1 if anything would be masked
  redact.py --report [--level ...] < in              print the lines that would change, masked
  python: from redact import redact; text, n = redact(text, "secrets")

Well-known test credentials (admin, demo) and placeholders (False, <...>, ${...})
are left alone, so scripted login steps keep working.
"""
import re
import sys

MASK = "[REDACTED]"

# Whole-token secrets: replaced entirely.
TOKEN_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
    re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}"),          # Anthropic
    re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{32,}"),    # OpenAI style
    re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),            # Google API key
    re.compile(r"\bya29\.[0-9A-Za-z_\-]{20,}"),           # Google OAuth access token
    re.compile(r"\b(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}\b"),  # GitHub tokens
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}\b"),
    re.compile(r"\bglpat-[A-Za-z0-9_\-]{20,}\b"),         # GitLab
    re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}\b"),     # Slack
    re.compile(r"\b(?:sk|rk)_live_[A-Za-z0-9]{20,}\b"),   # Stripe
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),                  # AWS access key id
    re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),  # JWT
]

# key = value / key: value / "key": "value" -> keep the key, mask the value.
KEY_VALUE = re.compile(
    r"""(?ix)
    (?P<key>["']?[\w.\-]*?(?:passwd|password|pwd|secret|token|api[_\-]?key|access[_\-]?key
        |private[_\-]?key|client[_\-]?secret|auth[_\-]?key)["']?)
    (?P<sep>\s*(?<![=!<>])[:=](?![=:])\s*)
    (?P<val>"[^"\n]*"|'[^'\n]*'|[^\s,;}\]\n]+)
    """
)
BEARER = re.compile(r"(?i)\b(authorization\s*[:=]\s*(?:bearer|basic|token)\s+)[A-Za-z0-9._~+/=\-]{8,}")
URL_CREDS = re.compile(r"(?i)\b([a-z][a-z0-9+.\-]*://[^\s:/@]+:)([^\s@/]+)(@)")

EMAIL = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
PHONE = re.compile(r"(?<![\w.])\+?\d[\d \-().]{8,}\d(?![\w.])")

SAFE_VALUES = {
    "", "admin", "demo", "portal", "false", "true", "none", "null", "0", "1",
    "redacted", MASK.lower(), "***", "xxx", "changeme",
}


def _safe_value(raw):
    if "(" in raw or raw.startswith(("re.", "self.", "os.", "env")):
        return True  # code: a call or attribute access, not a literal
    v = raw.strip().strip("\"'")
    low = v.lower()
    if low in SAFE_VALUES or low.startswith("[redacted") or set(v) <= set(".…"):
        return True
    if v.startswith(("<", "[", "${", "$", "%(", "{{", "*")) or v.endswith(">"):
        return True
    # code, not a literal: a call, attribute access or variable name
    if re.fullmatch(r"[A-Za-z_][\w.\[\]()'\"]*", v) and raw == v and any(c in v for c in "(.[_"):
        return True
    if raw == v and v in {"password", "passwd", "token", "secret", "key", "pwd", "self", "kw", "vals", "value"}:
        return True
    return False


def redact(text, level="secrets"):
    """Return (redacted_text, count_of_masked_items)."""
    if not text:
        return text, 0
    count = 0

    def sub(pattern, repl, s):
        nonlocal count
        s, n = pattern.subn(repl, s)
        count += n
        return s

    for p in TOKEN_PATTERNS:
        text = sub(p, MASK, text)
    text = sub(BEARER, r"\1" + MASK, text)
    text = sub(URL_CREDS, r"\1" + MASK + r"\3", text)
    if level == "tokens":
        return text, count

    def kv(m):
        nonlocal count
        val, key = m.group("val"), m.group("key").strip("\"'")
        if _safe_value(val):
            return m.group(0)
        # "key: word" in prose or YAML: only a quoted value, one with a digit or symbol,
        # or a compound key (smtp_password) counts as a secret.
        if ":" in m.group("sep") and val[:1] not in "\"'" and re.fullmatch(r"[A-Za-z]+", val) \
                and not re.search(r"[_.\-]", key):
            return m.group(0)
        count += 1
        q = val[0] if val[:1] in "\"'" else ""
        return f"{m.group('key')}{m.group('sep')}{q}{MASK}{q}"

    text = KEY_VALUE.sub(kv, text)

    if level == "external":
        text = sub(EMAIL, "[EMAIL]", text)
        text = sub(PHONE, "[PHONE]", text)
    return text, count


def main(argv):
    level = "secrets"
    check = False
    args = list(argv)
    while args:
        a = args.pop(0)
        if a == "--level":
            level = args.pop(0)
        elif a == "--check":
            check = True
        elif a == "--report":
            check = "report"
        elif a in ("-h", "--help"):
            print(__doc__)
            return 0
    data = sys.stdin.read()
    out, n = redact(data, level)
    if check == "report":
        for i, line in enumerate(data.splitlines(), 1):
            masked, k = redact(line, level)
            if k:
                print(f"{i}: {masked}")
        return 1 if n else 0
    if check:
        if n:
            print(f"redact: {n} item(s) would be masked", file=sys.stderr)
        return 1 if n else 0
    sys.stdout.write(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
