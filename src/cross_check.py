#!/usr/bin/env python3
"""Ask two independent CLI models (e.g. Gemini CLI and a second agent CLI) the same question,
read-only, in parallel, with secret/PII redaction applied before any text leaves the workspace.

    cross_check.py BRIEF.md [--root DIR] [--only gemini|secondary] [--timeout 240] [--out DIR]

BRIEF.md holds the question and context (paths, diff, bug report). Both tools run from --root
in read-only plan mode so they can inspect files without editing. Answers land in DIR
(default <root>/runs/cross-check/<timestamp>/) as gemini.md, secondary.md, and meta.json.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from redact import redact  # noqa: E402

GEMINI_MODELS = os.environ.get("CROSS_CHECK_GEMINI_MODELS", "gemini-2.5-flash,gemini-2.5-flash-lite").split(",")
SECONDARY_CMD = os.environ.get("CROSS_CHECK_SECONDARY_CMD", "agy")
SECONDARY_MODEL = os.environ.get("CROSS_CHECK_SECONDARY_MODEL", "default")

INSTRUCTIONS = """You are an independent reviewer. Another engineer will compare your answer
with other reviewers' answers and check every claim against the code, so evidence matters
more than confidence. Read the code yourself; do not modify any file. Prefer your file read
and search tools. If you use the shell, run one plain read-only command at a time.

Answer in exactly this format:

VERDICT: <one or two sentences>
CLAIMS:
1. <claim> -- evidence: <path:line> (or the command you ran and its output)
2. ...
UNSURE: <what you could not verify, or "nothing">

Rules: every claim needs a path:line or command evidence; say "I did not check" rather than guess;
keep it under 400 words.

--- QUESTION AND CONTEXT ---
"""


def run(cmd: list[str], cwd: Path, timeout: int) -> tuple[int, str, str, float]:
    start = time.time()
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr, round(time.time() - start, 1)
    except FileNotFoundError:
        return 127, "", f"command not found: {cmd[0]}", round(time.time() - start, 1)
    except subprocess.TimeoutExpired:
        return 124, "", f"timeout after {timeout}s", round(time.time() - start, 1)


def ask_gemini(prompt: str, root: Path, timeout: int) -> dict:
    tried = []
    out, err = "", ""
    for model in GEMINI_MODELS:
        code, out, err, secs = run(
            ["gemini", "-m", model, "--approval-mode", "plan", "-o", "json", "-p", prompt],
            root,
            timeout,
        )
        try:
            answer = json.loads(out).get("response") or ""
        except ValueError:
            answer = ""
        tried.append({"model": model, "exit": code, "seconds": secs})
        if answer.strip():
            return {"tool": "gemini", "model": model, "ok": True, "answer": answer.strip(), "tried": tried}
    last = (err or out).strip().splitlines()[-3:] if (err or out) else []
    return {"tool": "gemini", "ok": False, "answer": "", "error": " | ".join(last)[:500], "tried": tried}


def ask_secondary(prompt: str, root: Path, timeout: int) -> dict:
    cmd = [SECONDARY_CMD, "--mode", "plan"]
    if SECONDARY_MODEL and SECONDARY_MODEL != "default":
        cmd.extend(["--model", SECONDARY_MODEL])
    cmd.extend(["-p", prompt])
    code, out, err, secs = run(cmd, root, timeout)
    ok = code == 0 and bool(out.strip()) and "no output produced" not in out
    return {
        "tool": "secondary",
        "model": SECONDARY_MODEL,
        "ok": ok,
        "answer": out.strip() if ok else "",
        "error": "" if ok else (err or out).strip()[-500:],
        "tried": [{"model": SECONDARY_MODEL, "exit": code, "seconds": secs}],
    }


def prepare_brief(brief_path: Path) -> tuple[str, int]:
    """Read and redact secrets, emails, and phone numbers before external dispatch."""
    raw = brief_path.read_text(encoding="utf-8")
    return redact(raw, "external")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("brief", help="Path to markdown brief file.")
    ap.add_argument("--root", default=".", help="Workspace root for read-only inspection.")
    ap.add_argument("--only", choices=["gemini", "secondary"])
    ap.add_argument("--timeout", type=int, default=240, help="Seconds per model attempt.")
    ap.add_argument("--out", help="Output directory for results.")
    a = ap.parse_args(argv)

    root = Path(a.root).resolve()
    brief, masked = prepare_brief(Path(a.brief))
    if masked:
        print(f"redaction: masked {masked} item(s) in the brief before sending")

    prompt = INSTRUCTIONS + brief
    out = Path(a.out) if a.out else root / "runs" / "cross-check" / datetime.now().strftime("%Y-%m-%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    (out / "brief.md").write_text(brief, encoding="utf-8")

    jobs = {"gemini": ask_gemini, "secondary": ask_secondary}
    if a.only:
        jobs = {a.only: jobs[a.only]}
    with cf.ThreadPoolExecutor(len(jobs)) as ex:
        results = list(ex.map(lambda f: f(prompt, root, a.timeout), jobs.values()))

    for r in results:
        (out / f"{r['tool']}.md").write_text(r["answer"] or f"(no answer: {r.get('error', '')})\n", encoding="utf-8")
    (out / "meta.json").write_text(
        json.dumps([{k: v for k, v in r.items() if k != "answer"} for r in results], indent=2),
        encoding="utf-8",
    )

    print(f"Run folder: {out}\n")
    for r in results:
        print(f"===== {r['tool']} ({r.get('model', '?')}) =====")
        print(r["answer"] if r["ok"] else f"UNAVAILABLE: {r.get('error', '')}")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
