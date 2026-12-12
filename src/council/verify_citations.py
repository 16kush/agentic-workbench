#!/usr/bin/env python3
"""Deterministic citation verifier for council and review outputs.

Checks `[Verified: path:line]` / `[Verified: path:line/symbol]` tags against
local files under the workspace root and stamps misses as `[UNVERIFIED - DOWNWEIGHT: ...]`.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

VERIFIED_RE = re.compile(r"\[Verified:\s*([^\]]+?)\]")
ASSUMED_RE = re.compile(r"\[Assumed\b[^\]]*\]")
# Extra folders under --root where a relative citation may live (e.g. sibling checkouts).
SEARCH_DIRS: list[str] = []


def _resolve_target(raw_path: str, root: Path) -> Path | None:
    rel = Path(raw_path.strip())
    if rel.is_absolute():
        resolved = rel.resolve()
        try:
            resolved.relative_to(root)
        except ValueError:
            return None
        return resolved if resolved.is_file() else None

    for base in (root, *(root / d for d in SEARCH_DIRS)):
        cand = (base / rel).resolve()
        try:
            cand.relative_to(root)
        except ValueError:
            continue
        if cand.is_file():
            return cand
    return None


def _parse_ref(ref: str) -> tuple[str, int | None, str | None]:
    ref = ref.strip().strip("`")
    symbol = None
    if "/" in ref and ":" in ref:
        # Handle path:line/symbol without splitting path directory slashes.
        path_part, rest = ref.split(":", 1)
        if "/" in rest:
            line_part, symbol = rest.split("/", 1)
        else:
            line_part = rest
    elif ":" in ref:
        path_part, line_part = ref.split(":", 1)
        if "#" in line_part:
            line_part, symbol = line_part.split("#", 1)
    else:
        path_part, line_part = ref, None

    line_no = None
    if line_part:
        first_num = line_part.split("-", 1)[0].strip()
        if first_num.isdigit():
            line_no = int(first_num)
    return path_part.strip(), line_no, symbol.strip() if symbol else None


def verify_text(text: str, root: Path) -> tuple[str, dict[str, int | list[str]]]:
    root = root.resolve()
    verified_count = 0
    unverified_items: list[str] = []

    def _replace(match: re.Match[str]) -> str:
        nonlocal verified_count
        raw_ref = match.group(1).strip()
        path_str, line_no, symbol = _parse_ref(raw_ref)
        target = _resolve_target(path_str, root)
        if target is None:
            unverified_items.append(f"{raw_ref} (missing file)")
            return f"[UNVERIFIED - DOWNWEIGHT: {raw_ref} (missing file)]"

        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        if line_no is not None and (line_no < 1 or line_no > len(lines)):
            unverified_items.append(f"{raw_ref} (line {line_no} out of range 1..{len(lines)})")
            return f"[UNVERIFIED - DOWNWEIGHT: {raw_ref} (line out of range)]"

        if symbol:
            window = lines if line_no is None else lines[max(0, line_no - 6) : min(len(lines), line_no + 5)]
            if not any(symbol in ln for ln in window):
                unverified_items.append(f"{raw_ref} (symbol '{symbol}' not near line)")
                return f"[UNVERIFIED - DOWNWEIGHT: {raw_ref} (symbol not found)]"

        verified_count += 1
        return match.group(0)

    updated = VERIFIED_RE.sub(_replace, text)
    assumed_count = len(ASSUMED_RE.findall(updated))
    summary: dict[str, int | list[str]] = {
        "verified": verified_count,
        "unverified": len(unverified_items),
        "assumed": assumed_count,
        "failures": unverified_items,
    }
    return updated, summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify [Verified: path:line] citations against local files.")
    parser.add_argument("input", help="Markdown file path or '-' for stdin.")
    parser.add_argument("--root", default=".", help="Workspace root directory.")
    parser.add_argument("--search-dir", action="append", default=[], help="Extra folder under --root to resolve relative paths in (repeatable).")
    parser.add_argument("--in-place", action="store_true", help="Rewrite the input file with stamped citations.")
    parser.add_argument("--strict", action="store_true", help="Exit 1 if any unverified citation is found.")
    parser.add_argument("--json-summary", action="store_true", help="Print only JSON summary to stdout.")
    args = parser.parse_args(argv)

    if args.input == "-":
        raw = sys.stdin.read()
    else:
        raw = Path(args.input).read_text(encoding="utf-8")

    SEARCH_DIRS[:] = args.search_dir
    updated, summary = verify_text(raw, Path(args.root))
    if args.in_place and args.input != "-":
        Path(args.input).write_text(updated, encoding="utf-8")

    if args.json_summary:
        print(json.dumps(summary, indent=2))
    else:
        print(updated)
        print(f"\n<!-- citation-check: {json.dumps(summary)} -->")

    if args.strict and summary["unverified"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
