"""Pair instructor feedback and drafts; optionally reconcile selected drafts with local history."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from check_feedback_batch import KEY, compare
from fingerprint_artifact import sha256
from reconcile_feedback_thread import PRESENT, reconcile
from verify_citations import read_json


def key(row):
    return tuple(row[k] for k in KEY)


def thread_plan(path, targets):
    if path is None:
        return {}
    data = read_json(path)
    if not isinstance(data, dict) or set(data) != {"threads"} or not isinstance(data["threads"], list):
        raise ValueError("plan needs a threads list")
    result = {}
    required = {*KEY, "submission_id", "student_id", "instructor_id", "history", "action"}
    for row in data["threads"]:
        if not isinstance(row, dict) or required - row.keys() or row.keys() - (required | {"before", "attempt"}):
            raise ValueError("invalid thread entry: supply one target, account, action and history")
        if any(not isinstance(v, str) or not v.strip() for k, v in row.items() if k != "attempt"):
            raise ValueError("thread entry fields must be nonblank strings")
        target = key(row)
        if target not in targets or target in result:
            raise ValueError(f"unknown or repeated thread target {target}")
        result[target] = row
    return result


def history_check(plan_path, request, source_text, reply_text):
    history = read_json(plan_path.parent / request["history"])
    before = read_json(plan_path.parent / request["before"]) if "before" in request else None
    intent = {k: request[k] for k in ("submission_id", "student_id", "instructor_id", "action")}
    intent.update(course_id=request["course"], assignment_id=request["assignment"],
                  feedback_id=request["comment_id"], feedback_text=source_text, reply_text=reply_text)
    if "attempt" in request:
        intent["attempt"] = request["attempt"]
    return reconcile(intent, history, before)


def review(comments_path, drafts_path, plan_path=None):
    if comments_path.samefile(drafts_path):
        raise ValueError("use independent source and draft files")
    paths = [comments_path, drafts_path] + ([plan_path] if plan_path else [])
    fingerprints = [sha256(path) for path in paths]
    comments, drafts = read_json(comments_path), read_json(drafts_path)
    matched = compare(comments, drafts)
    tasks = thread_plan(plan_path, {key(row) for row in comments["comments"]})
    sources = {key(row): row for row in comments["comments"]}
    replies = {key(row): row["reply"] for row in drafts["drafts"]}
    rows = []
    for item in matched["items"]:
        target = key(item)
        row = {**item}
        if not row["issues"]:
            row["reply"] = replies[target]
        if target in tasks:
            if row["issues"]:
                row["history_result"] = {"status": "unpaired_draft"}
            else:
                try:
                    row["history_result"] = history_check(plan_path, tasks[target], sources[target]["text"],
                                                          replies[target])
                except (ValueError, OSError, RecursionError) as err:
                    row["history_result"] = {"status": "incomplete", "error": str(err)}
        rows.append(row)
    observed = [row["history_result"]["status"] for row in rows if "history_result" in row]
    if any(status == "incomplete" for status in observed):
        status = "incomplete"
    elif matched["status"] != "matched" or any(status not in PRESENT for status in observed):
        status = "needs_review"
    else:
        status = "checked"
    if fingerprints != [sha256(path) for path in paths]:
        raise ValueError("source, drafts or plan changed during the review")
    return {"status": status, "pairing": matched["status"], "histories_selected": len(tasks), "items": rows,
            "sha256": dict(zip(("comments", "drafts", "plan"), fingerprints)),
            "scope": "Draft pairing and supplied local observations only. Read each reply for meaning and tone."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("comments", type=Path)
    parser.add_argument("drafts", type=Path)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--threads", type=Path, help="optional plan pointing to local observations")
    options.add_argument("--copy-text", action="store_true", help="print only paired drafts, by assignment")
    args = parser.parse_args()
    try:
        result = review(args.comments, args.drafts, args.threads)
    except (ValueError, OSError, RecursionError) as exc:
        parser.exit(2, f"Cannot review feedback: {exc}\n")
    if args.copy_text:
        assignments = Counter((r["course"], r["assignment"]) for r in result["items"])
        seen = Counter()
        for row in result["items"]:
            group = (row["course"], row["assignment"])
            seen[group] += 1
            if row["issues"]:
                print(f"Check {key(row)}: {', '.join(row['issues'])}", file=sys.stderr)
            else:
                if len(result["items"]) > 1:
                    label = " · ".join(group)
                    if assignments[group] > 1:
                        label += f" · {seen[group]}"
                    print(label + "\n")
                print(row["reply"] + "\n")
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return {"checked": 0, "needs_review": 1, "incomplete": 2}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
