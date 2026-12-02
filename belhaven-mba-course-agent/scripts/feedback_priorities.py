"""Find evidence-backed instructor feedback that applies to a new assignment."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

from verify_citations import read_json, verify_quote


def required(row, field):
    if not isinstance(row, dict) or not isinstance(row.get(field), str) or not row[field].strip():
        raise ValueError(f"missing or invalid {field}")
    return row[field].strip()


def rows(doc, key):
    if not isinstance(doc, dict) or not isinstance(doc.get(key), list):
        raise ValueError(f"{key} must be a list")
    return doc[key]


def evidence(root, record):
    raw_path = Path(required(record, "file"))
    path = (root / raw_path).resolve()
    if raw_path.is_absolute() or not path.is_relative_to(root):
        raise ValueError("evidence path must be relative to its input folder")
    quote = required(record, "quote")
    digest = required(record, "sha256")
    try:
        result = verify_quote(path, quote, required(record, "prefix") if record.get("prefix") else "",
                              required(record, "suffix") if record.get("suffix") else "",
                              digest, record.get("page"))
    except FileNotFoundError:
        return {"status": "missing_source", "file": raw_path.as_posix()}
    return {"status": result["status"], "file": raw_path.as_posix(), "quote": quote,
            "sha256": result["source_sha256"], "locations": result.get("locations", [])}


def summarize(history_path, current_path):
    history, current = read_json(history_path), read_json(current_path)
    course, target = required(current, "course"), required(current, "assignment")
    checks, problems = {}, []
    for row in rows(current, "checks"):
        theme = required(row, "theme")
        if theme in checks:
            raise ValueError("provide a single current check per theme")
        match = evidence(current_path.parent.resolve(), row)
        checks[theme] = {"current_evidence": match}
        if match["status"] == "unique":
            checks[theme]["check"] = match["quote"]
        else:
            problems.append({"scope": "current", "theme": theme, "reason": match["status"]})

    items = []
    owners = defaultdict(set)
    for row in rows(history, "notes"):
        if required(row, "course") != course:
            continue
        assignment = required(row, "assignment")
        if assignment == target:
            continue
        theme, kind = required(row, "theme"), required(row, "kind")
        if kind not in ("improve", "strength"):
            raise ValueError("kind must be improve or strength")
        match = evidence(history_path.parent.resolve(), row)
        if match["status"] != "unique":
            problems.append({"scope": "history", "assignment": assignment, "theme": theme,
                             "reason": match["status"]})
            continue
        owners[match["sha256"]].add(assignment)
        items.append((theme, kind, assignment, match))

    by_theme = defaultdict(list)
    for theme, kind, assignment, match in items:
        if len(owners[match["sha256"]]) > 1:
            problems.append({"scope": "history", "assignment": assignment, "theme": theme,
                             "reason": "one_feedback_file_attributed_to_multiple_assignments"})
            continue
        note = {"assignment": assignment, "kind": kind, "evidence": match}
        if note not in by_theme[theme]:
            by_theme[theme].append(note)

    active, historical = [], []
    for theme in sorted(by_theme):
        notes = by_theme[theme]
        group = {"theme": theme, "notes": notes}
        for kind in ("improve", "strength"):
            group[kind + "_assignments"] = sorted({n["assignment"] for n in notes if n["kind"] == kind})
        if "check" in checks.get(theme, {}):
            active.append({**group, **checks[theme]})
        else:
            historical.append(group)
    active.sort(key=lambda row: (-len(row["improve_assignments"]), row["theme"]))
    return {"course": course, "assignment": target, "review_first": active,
            "history_only": historical, "unverified": problems}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("history", type=Path)
    parser.add_argument("current", type=Path)
    args = parser.parse_args()
    try:
        report = summarize(args.history, args.current)
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        parser.exit(2, f"Invalid feedback input: {exc}\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(bool(report["unverified"]))


if __name__ == "__main__":
    sys.exit(main())
