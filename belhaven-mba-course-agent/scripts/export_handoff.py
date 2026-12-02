#!/usr/bin/env python3
"""Export a compact, read-only handoff for one file assignment in a task-list ledger."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path, PureWindowsPath

from assess_local_task import MAX_BYTES, assess


def export_task(path: Path, course: str, assignment: str) -> dict:
    assessment = assess(path, course, assignment, target_only=True)
    checks = {item["id"]: item["status"] for item in assessment["case"]["checks"]}
    if checks["course_target"] != "pass":
        raise ValueError("Course and assignment must match exactly one record and its Canvas URL.")
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("Ledger exceeds size limit.")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != assessment["ledger"]["sha256"]:
        raise ValueError("Ledger changed while preparing handoff. Recheck it.")
    data = json.loads(raw.decode("utf-8-sig"))
    task = next(t for t in data["tasks"] if isinstance(t, dict)
                and str(t.get("course_id")) == course and str(t.get("assignment_id")) == assignment)
    if assessment["local_audit"]["errors"]:
        status = "local_evidence_conflict"
        next_step = "Inspect the ledger and original evidence, then read the submission history before taking action."
    elif checks["result_evidence"] == "pass":
        status = "historical_text_receipt_checked"
        next_step = "Use the saved receipt for historical reporting. For a current status request, read Canvas history."
    elif task.get("submitted") is True:
        status = "recorded_as_submitted"
        next_step = "Find the recorded receipt or read the existing Canvas attempt."
    elif task.get("user_reported_submitted") is True or task.get("submission_outcome_unknown") is True:
        status = "submission_needs_reconciliation"
        next_step = "Check existing attempts for this assignment or request the original receipt."
    elif task.get("uploaded") is True:
        status = "attachment_staged"
        next_step = "Inspect the current attempt and verify its filename and outstanding steps."
    else:
        status = "no_submission_recorded"
        next_step = "Read the current assignment and submission history to determine what remains."
    artifact = task.get("final_file") or task.get("review_file") or task.get("file")
    def filename(value):
        return PureWindowsPath(value).name if isinstance(value, str) and value else None

    return {
        "format": "belhaven-handoff-v1",
        "task": {"term": data.get("term"), "unit": data.get("unit"), "course_id": course,
                 "assignment_id": assignment, "name": task.get("name"), "url": task["url"]},
        "local_status": status,
        "ledger_sha256": assessment["ledger"]["sha256"],
        "artifact_name": filename(artifact),
        "artifact_sha256_checked": (task.get("sha256") or task.get("review_sha256"))
                                   if not assessment["local_audit"]["errors"] else None,
        "receipt_name": filename(task.get("submission_receipt")),
        "canvas_time_as_recorded": task.get("canvas_submitted_at_raw"),
        "last_check_as_recorded": assessment["ledger"]["task_last_verified_date"],
        "scope": "Historical local record. Session, identity and permission must come from the current host and interaction.",
        "next_read_only_step": next_step,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--course-id", required=True)
    parser.add_argument("--assignment-id", required=True)
    args = parser.parse_args()
    try:
        result = export_task(args.ledger, args.course_id, args.assignment_id)
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        print(f"Cannot export handoff: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
