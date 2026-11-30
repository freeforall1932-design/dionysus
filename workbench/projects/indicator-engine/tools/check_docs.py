#!/usr/bin/env python3
"""check_docs.py - PLAN.md / STATUS.md consistency for indicator-engine.

The plan is the contract and STATUS is the truth; they drift silently in most
projects. This checks the few things that can be checked mechanically:

  1. every checkpoint id CP-0..CP-10 appears exactly once in PLAN.md's table,
  2. every checkpoint row has a state of todo | doing | done | blocked | human,
  3. PLAN.md says which checkpoint is next, and STATUS.md names the same one,
  4. a row marked done has its gate text non-empty,
  5. every path PLAN.md or STATUS.md links to exists.

Usage: python3 tools/check_docs.py [-v]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
PLAN = PROJECT / "PLAN.md"
STATUS = PROJECT / "STATUS.md"

CP_RE = re.compile(r"^\|\s*(CP-(?:\d+[A-Z]?|R))\s*\|([^|]*)\|([^|]*)\|([^|]*)\|([^|]*)\|([^|]*)\|", re.M)
LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)\s#]+)(?:#[^)]*)?\)")
VALID_STATE = {"todo", "doing", "done", "blocked", "human"}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)

    errors: list[str] = []
    for path in (PLAN, STATUS):
        if not path.exists():
            errors.append(f"{path.name} is missing")
    if errors:
        print("\n".join(errors))
        return 1

    plan = PLAN.read_text(encoding="utf-8")
    status = STATUS.read_text(encoding="utf-8")

    rows = CP_RE.findall(plan)
    ids = [r[0] for r in rows]
    expected = [f"CP-{i}" for i in range(11)] + ["CP-R"]
    for cp in expected:
        if cp not in ids:
            errors.append(f"PLAN.md: checkpoint {cp} has no row")
    for cp in set(ids):
        if ids.count(cp) > 1:
            errors.append(f"PLAN.md: checkpoint {cp} appears {ids.count(cp)} times")

    for cp, _checkpoint, _owner, _dep, state, gate in rows:
        state_s = state.strip().strip("*`")
        if state_s not in VALID_STATE:
            errors.append(f"PLAN.md: {cp} state {state_s!r} is not one of {sorted(VALID_STATE)}")
        if state_s == "done" and not gate.strip():
            errors.append(f"PLAN.md: {cp} is done but its gate cell is empty")

    m = re.search(r"\*\*Next:\*\*\s*(CP-(?:\d+[A-Z]?|R))", plan)
    if not m:
        errors.append("PLAN.md: no '**Next:** CP-n' marker")
        nxt = None
    else:
        nxt = m.group(1)
        if nxt not in ids:
            errors.append(f"PLAN.md: next checkpoint {nxt} is not in the table")

    if nxt and f"Next: {nxt}" not in status and nxt not in status:
        errors.append(f"STATUS.md does not mention the next checkpoint {nxt}")

    for doc, label in ((plan, "PLAN.md"), (status, "STATUS.md")):
        for target in LINK_RE.findall(doc):
            path = target[1]
            if path.startswith(("http://", "https://", "mailto:")):
                continue
            if not (PROJECT / path.split("#")[0]).exists():
                errors.append(f"{label}: broken link {path}")

    done = sum(1 for r in rows if r[4].strip().strip("*`") == "done")
    if args.verbose:
        for cp, name, owner, dep, state, _gate in rows:
            print(f"  {cp:5} {state.strip():6} owner={owner.strip():6} deps={dep.strip():12} {name.strip()}")

    if errors:
        print("FAIL")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"ok: {len(rows)} checkpoints, {done} done, next {nxt}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
