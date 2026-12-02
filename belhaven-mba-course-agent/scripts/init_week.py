#!/usr/bin/env python3
"""Create a portable term/unit workspace, or return its matching ledger."""
from __future__ import annotations

import argparse
import json
import re
import tempfile
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--term", required=True, help="New term directory name (letters, numbers, - or _)")
    parser.add_argument("--unit", type=int, required=True)
    parser.add_argument("--courses", nargs="+", required=True)
    parser.add_argument("--timezone", default="Asia/Shanghai", help="Requested reporting timezone")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", args.term) or args.unit < 1:
        parser.error("Supply a simple term directory name and a positive unit number.")
    if len(set(args.courses)) != len(args.courses) or any(
        not code.strip() or code != code.strip() for code in args.courses
    ):
        parser.error("Course codes must be unique nonblank values without surrounding spaces.")

    parent = args.project_root.expanduser().resolve() / "outputs" / args.term
    unit = parent / f"unit{args.unit}"
    ledger = unit / "agent_state.json"
    identity = {"schema": "belhaven-task-list-v1", "term": args.term, "unit": args.unit}
    state = {**identity, "courses": sorted(args.courses), "timezone": args.timezone, "tasks": []}
    try:
        parent.mkdir(parents=True, exist_ok=True)
        if not unit.exists():
            # Publish the complete folder in one rename. A concurrent successful
            # initializer leaves a nonempty target, which rename cannot replace.
            with tempfile.TemporaryDirectory(prefix=".unit-", dir=parent) as staging:
                snapshot = Path(staging) / unit.name
                snapshot.mkdir()
                for name in ("sources", "drafts", "final", "qa", "submission_proofs"):
                    (snapshot / name).mkdir()
                (snapshot / ledger.name).write_text(
                    json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                )
                try:
                    snapshot.rename(unit)
                except OSError:
                    if not ledger.is_file():
                        raise
        existing = json.loads(ledger.read_text(encoding="utf-8-sig"))
        if not isinstance(existing, dict) or any(existing.get(k) != v for k, v in state.items() if k != "tasks"):
            parser.exit(1, f"Existing workspace has a different identity or timezone: {unit}\n")
        if not isinstance(existing.get("tasks"), list):
            parser.exit(1, f"Existing ledger has no task list: {ledger}\n")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Cannot initialize or verify workspace: {exc}\n")
    print(ledger)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
