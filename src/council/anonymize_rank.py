#!/usr/bin/env python3
"""Deterministic anonymizer, permutation generator, and rank aggregator for Phase 2 councils.

Keeps role redaction, submission shuffling, reversed-order E->A checks, and Borda
scoring outside the LLM context to prevent authorship leakage and math drift.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from pathlib import Path

ROLE_PATTERNS = [
    r"\bLens\s*\d+\b",
    r"\bEnd User Flow\b",
    r"\bRepo\s*&\s*Fit-?Gap\s*Architect\b",
    r"\bAdversarial\s*Skeptic\b",
    r"\bQA\s*&\s*Security(?:\s+Boundary)?\b",
    r"\bScope\s*&\s*Minimal\s*Value\b",
    r"\bSimplification\s*Engineer\b",
    r"\bConstructive\s*Peacemaker\b",
]
REDACT_RE = re.compile("|".join(ROLE_PATTERNS), re.IGNORECASE)


def redact_role_names(text: str) -> str:
    return REDACT_RE.sub("[REDACTED-ROLE]", text)


def _deterministic_seed(items: list[dict[str, str]], seed: str | None) -> int:
    if seed is not None:
        return int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:8], 16)
    payload = json.dumps(items, sort_keys=True)
    return int(hashlib.sha256(payload.encode("utf-8")).hexdigest()[:8], 16)


def anonymize_submissions(items: list[dict[str, str]], seed: str | None = None) -> dict[str, object]:
    """Shuffle submissions deterministically, assign labels A..Z, and strip role leakage."""
    indices = list(range(len(items)))
    rng = random.Random(_deterministic_seed(items, seed))
    rng.shuffle(indices)

    blind_bundle = []
    lens_map = {}
    for pos, orig_idx in enumerate(indices):
        label = f"Submission {chr(65 + pos)}"
        entry = items[orig_idx]
        role = entry.get("role", f"Lens {orig_idx + 1}")
        lens_map[label] = role
        blind_bundle.append(
            {
                "label": label,
                "stance": entry.get("stance", ""),
                "text": redact_role_names(entry.get("text", "")),
            }
        )
    return {"blind_bundle": blind_bundle, "lens_map": lens_map}


def reverse_bundle(blind_bundle: list[dict[str, str]]) -> list[dict[str, str]]:
    """Reverse presentation order (e.g. E -> A) for position-bias verification."""
    return list(reversed(blind_bundle))


def score_rankings(ballots: list[dict[str, object]]) -> dict[str, object]:
    """Compute Borda score and mean rank across anonymous ballots."""
    if not ballots:
        return {"standings": [], "tie": False}

    totals: dict[str, int] = {}
    rank_sums: dict[str, int] = {}
    counts: dict[str, int] = {}

    for ballot in ballots:
        order = ballot.get("order") or []
        n = len(order)
        for idx, raw_label in enumerate(order):
            label = str(raw_label)
            totals[label] = totals.get(label, 0) + (n - idx)
            rank_sums[label] = rank_sums.get(label, 0) + (idx + 1)
            counts[label] = counts.get(label, 0) + 1

    standings = [
        {
            "label": label,
            "borda_points": totals[label],
            "mean_rank": round(rank_sums[label] / counts[label], 2),
        }
        for label in totals
    ]
    standings.sort(key=lambda r: (-r["borda_points"], r["mean_rank"], r["label"]))
    tie = len(standings) >= 2 and standings[0]["borda_points"] == standings[1]["borda_points"]
    return {"standings": standings, "tie": tie}


def _load_json(path_arg: str) -> object:
    raw = sys.stdin.read() if path_arg == "-" else Path(path_arg).read_text(encoding="utf-8")
    return json.loads(raw)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Anonymize, reverse, and score council outputs.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_anon = sub.add_parser("anonymize", help="Shuffle and redact role labels.")
    p_anon.add_argument("input", help="JSON file of submissions or '-' for stdin.")
    p_anon.add_argument("--seed", default=None, help="Optional deterministic seed.")

    p_rev = sub.add_parser("reverse", help="Reverse a blind_bundle list (E -> A).")
    p_rev.add_argument("input", help="JSON file containing blind_bundle list or object.")

    p_score = sub.add_parser("score", help="Score Round-1 anonymous rank ballots.")
    p_score.add_argument("input", help="JSON file containing list of {reviewer, order} ballots.")

    args = parser.parse_args(argv)
    data = _load_json(args.input)

    if args.cmd == "anonymize":
        result = anonymize_submissions(list(data), seed=args.seed)
    elif args.cmd == "reverse":
        bundle = data["blind_bundle"] if isinstance(data, dict) else data
        result = {"blind_bundle_reversed": reverse_bundle(list(bundle))}
    else:
        result = score_rankings(list(data))

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
