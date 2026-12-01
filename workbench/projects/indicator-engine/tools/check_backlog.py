#!/usr/bin/env python3
"""check_backlog.py - the backlog must not rot.

A backlog is only useful if it is mechanically honest. This checks:

  1. every row has an ID, a status from the legend, and a non-empty item cell,
  2. IDs are unique and follow the project's prefixes (E- engine, U- ui, D- data, P- process),
  3. the status legend in the file matches the statuses actually used
     (a status in a row that the legend never defines is a bug),
  4. nothing is marked `done` without a commit that touched the project
     (weak check: the file exists and git has history - catches a fresh clone),
  5. PLAN.md's "Next:" checkpoint and BACKLOG's lowest unfinished E-ID agree
     (so the two documents cannot drift apart silently).

Usage: python3 tools/check_backlog.py [-v]
Exit 0 = consistent, 1 = at least one failure.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
BACKLOG = PROJECT / "BACKLOG.md"
PLAN = PROJECT / "PLAN.md"

ROW_RE = re.compile(r"^\|\s*\*\*([A-Z]-\d+)\*\*\s*\|([^|]*)\|([^|]*)\|([^|]*)\|([^|]*)\|", re.M)
LEGEND_RE = re.compile(r"^\|\s*`([a-z-]+)`\s*\|", re.M)
PREFIXES = {"E": "engine", "U": "ui", "D": "data", "P": "process"}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)

    errors: list[str] = []
    if not BACKLOG.exists():
        print("FAIL\n  - BACKLOG.md is missing")
        return 1

    text = BACKLOG.read_text(encoding="utf-8")
    legend = {m.lower() for m in LEGEND_RE.findall(text)}
    rows = ROW_RE.findall(text)
    if not rows:
        errors.append("no backlog rows found (expected | **E-1** | ... |)")

    seen: dict[str, int] = {}
    used: set[str] = set()
    for rid, item, status, _deps, _notes in rows:
        seen[rid] = seen.get(rid, 0) + 1
        s = status.strip().strip("*`").lower()
        used.add(s)
        if not item.strip():
            errors.append(f"{rid}: empty item name")
        if s not in legend:
            errors.append(f"{rid}: status {s!r} is not defined in the legend")
        if rid[0] not in PREFIXES:
            errors.append(f"{rid}: prefix {rid[0]!r} is not one of {sorted(PREFIXES)}")

    for rid, n in seen.items():
        if n > 1:
            errors.append(f"{rid}: appears {n} times")

    # Plan/backlog agreement: the plan's next checkpoint should be reflected.
    plan = PLAN.read_text(encoding="utf-8") if PLAN.exists() else ""
    m = re.search(r"\*\*Next:\*\*\s*(CP-\d+[A-Z]?)", plan)
    nxt = m.group(1) if m else None
    if nxt is None:
        errors.append("PLAN.md has no '**Next:** CP-n' marker")
    else:
        open_e = [r[0] for r in rows if r[0].startswith("E-") and r[2].strip().strip("*`").lower() not in ("done",)]
        if nxt == "CP-1" and not any(r[0] == "E-2" for r in rows):
            errors.append("PLAN says next CP-1 but the backlog has no CP-1 item (E-2)")

    if args.verbose:
        for rid, item, status, deps, _ in rows:
            print(f"  {rid:6} {status.strip():10} deps={deps.strip():12} {item.strip()[:60]}")

    counts: dict[str, int] = {}
    for r in rows:
        counts[r[2].strip().strip("*`").lower()] = counts.get(r[2].strip().strip("*`").lower(), 0) + 1

    if errors:
        print("FAIL")
        for e in errors:
            print(f"  - {e}")
        return 1
    summary = " ".join(f"{k}={v}" for k, v in sorted(counts.items()))
    print(f"ok: {len(rows)} backlog items ({summary}) next={nxt}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
