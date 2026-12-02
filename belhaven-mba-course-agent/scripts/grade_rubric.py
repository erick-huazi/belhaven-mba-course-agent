#!/usr/bin/env python3
"""Calculate a local, explicitly supplied rubric review; never infer judgments."""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import re
from pathlib import PureWindowsPath
import json
import math
import sys
from pathlib import Path

MAX_BYTES = 1_000_000
MAX_CRITERIA = 100
MAX_TEXT = 4000
LIMIT_NUMBER = 1_000_000


class InputError(ValueError):
    pass


class CriterionError(InputError):
    def __init__(self, criterion_id, detail):
        self.criterion_id = criterion_id
        super().__init__(f"criterion {criterion_id!r}: {detail}")


def require_object(value, name):
    if not isinstance(value, dict):
        raise InputError(f"{name} must be an object")
    return value


def require_text(value, name):
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_TEXT:
        raise InputError(f"{name} must be nonempty text of at most {MAX_TEXT} characters")
    try:
        value.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise InputError(f"{name} contains an unpaired Unicode surrogate") from exc
    return value.strip()


def require_number(value, name, *, min_value, max_value, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InputError(f"{name} must be a finite number")
    try:
        valid = math.isfinite(value) and min_value <= value <= max_value
    except OverflowError:
        valid = False
    if not valid or (positive and value <= 0):
        raise InputError(f"{name} is outside its permitted range")
    return float(value)


def rating_scale(entry, weight, name):
    """Index this criterion's levels; Canvas range anchors are ordered high to low."""
    ranged = entry.get("criterion_use_range", False)
    if type(ranged) is not bool:
        raise InputError(f"{name}.criterion_use_range requires a boolean")
    if "ratings" not in entry:
        if ranged:
            raise InputError(f"{name}.ratings is required for a range criterion")
        return {}
    levels = entry["ratings"]
    if not isinstance(levels, list) or not levels:
        raise InputError(f"{name}.ratings must be a nonempty list of levels")
    ratings = {}
    for index, level in enumerate(levels):
        label = f"{name}.ratings[{index}]"
        level = require_object(level, label)
        ident = require_text(level.get("id"), label + ".id")
        if ident in ratings:
            raise InputError(f"{name}.ratings has duplicate id {ident!r}")
        rating = {"id": ident, "description": require_text(level.get("description"), label + ".description"),
                  "points": require_number(level.get("points"), label + ".points", min_value=0, max_value=weight)}
        if "long_description" in level:
            rating["long_description"] = require_text(level["long_description"], label + ".long_description")
        ratings[ident] = rating
    if max(level["points"] for level in ratings.values()) != weight:
        raise InputError(f"{name}.ratings must include a level worth the full criterion weight")
    if ranged:
        anchors = [level["points"] for level in ratings.values()]
        if any(upper <= lower for upper, lower in zip(anchors, anchors[1:])):
            raise InputError(f"{name}.ratings range anchors must be strictly descending")
    return ratings


def range_level(judgment, ratings, rating_id, weight, name):
    levels = list(ratings.values())
    index = list(ratings).index(rating_id)
    upper = levels[index]["points"]
    last = index == len(levels) - 1
    lower = 0.0 if last else levels[index + 1]["points"]
    interval = {"lower": lower, "upper": upper, "lower_inclusive": last, "upper_inclusive": True}
    result = {"rating_id": rating_id, "rating": levels[index], "score_interval": interval,
              "next_level": levels[index - 1] if index else None}
    if judgment["status"] == "level_only":
        if "awarded_points" in judgment or "fraction" in judgment:
            raise InputError(name + ".level_only cannot include points or a fraction")
        return result
    points = require_number(judgment.get("awarded_points"), name + ".judgment.awarded_points",
                            min_value=0, max_value=weight)
    if points > upper or points < lower or (points == lower and not last):
        matching_level = next(level for level in reversed(levels) if level["points"] >= points)
        left = "[" if last else "("
        raise InputError(
            f"{name}.awarded_points {points} is outside selected range {rating_id!r} "
            f"({levels[index]['description']}), {left}{lower}, {upper}]. "
            f"The Canvas range for this score is {matching_level['id']!r} "
            f"({matching_level['description']})")
    result.update(earned_points=points, fraction=points / weight)
    return result


def assess_points(judgment, ratings, weight, name, ranged):
    if not ranged:
        if judgment["status"] == "level_only":
            raise InputError(name + ".level_only requires a range criterion")
        if "awarded_points" in judgment:
            raise InputError(name + ".awarded_points is for range criteria")
    if not ratings:
        if "rating_id" in judgment:
            raise InputError(f"{name} has no fixed levels for this rating_id")
        fraction = require_number(judgment.get("fraction"), name + ".judgment.fraction", min_value=0, max_value=1)
        return {"fraction": fraction, "earned_points": weight * fraction}
    rating_id = require_text(judgment.get("rating_id"), name + ".judgment.rating_id")
    if rating_id not in ratings:
        raise InputError(f"{name}.judgment.rating_id {rating_id!r} is not a level for this criterion")
    level = ratings[rating_id]
    if ranged:
        result = range_level(judgment, ratings, rating_id, weight, name)
    else:
        result = {"rating_id": rating_id, "rating": level,
                  "fraction": level["points"] / weight, "earned_points": level["points"]}
    if "fraction" in judgment:
        supplied = require_number(judgment["fraction"], name + ".judgment.fraction", min_value=0, max_value=1)
        if not math.isclose(supplied, result["fraction"], rel_tol=1e-12):
            raise InputError(f"{name}.judgment.fraction conflicts with level {rating_id!r}")
    return result


def check_binding(item, root, label):
    binding = item.get("binding")
    if root is None:
        if binding is not None:
            raise InputError(label + ": binding requires --evidence-root")
        return None
    binding = require_object(binding, label + ".binding")
    path = require_text(binding.get("path"), label + ".binding.path")
    expected = require_text(binding.get("sha256"), label + ".binding.sha256")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
        raise InputError(label + ": sha256 must contain 64 hex digits")
    win = PureWindowsPath(path)
    target_path = Path(path)
    if (target_path.is_absolute() or win.is_absolute() or win.drive or
            path.startswith(("/", "\\")) or ".." in target_path.parts or
            ".." in win.parts or ":" in path):
        raise InputError(label + ": binding path must be relative and stay within evidence root")
    try:
        target = (root / target_path).resolve(strict=True)
        target.relative_to(root)
        if not target.is_file():
            raise InputError(label + ": binding must identify a regular file")
        if target.stat().st_size > 100 * 1024 * 1024:
            raise InputError(label + ": binding file exceeds 100 MiB")
        digest = hashlib.sha256()
        with target.open("rb") as file:
            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(chunk)
    except (OSError, RuntimeError, ValueError) as exc:
        raise InputError(label + ": binding file missing, unreadable, or outside root") from exc
    if digest.hexdigest().lower() != expected.lower():
        raise InputError(label + ": file SHA-256 mismatch")
    return {"path": path, "sha256": expected.lower(), "status": "hash_matched"}


def grade_criterion(entry, ident, name, root, template_source):
    description = require_text(entry.get("description"), name + ".description")
    weight = require_number(entry.get("weight"), name + ".weight", min_value=0,
                            max_value=LIMIT_NUMBER, positive=True)
    ratings = rating_scale(entry, weight, name)
    judgment = require_object(entry.get("judgment"), name + ".judgment")
    status = judgment.get("status")
    if status not in ("assessed", "level_only", "unknown", "not_assessed"):
        raise InputError(name + ".judgment.status must be assessed, level_only, unknown, or not_assessed")
    result = {"id": ident, "description": description, "weight": weight, "status": status}
    if "long_description" in entry:
        result["long_description"] = require_text(entry["long_description"], name + ".long_description")
    if status in ("assessed", "level_only"):
        if template_source or description == TEMPLATE["criteria"][0]["description"]:
            raise InputError(name + " cannot be assessed while template placeholders remain")
        result.update(assess_points(judgment, ratings, weight, name, entry.get("criterion_use_range", False)))
        reviewer = require_text(judgment.get("reviewer"), name + ".judgment.reviewer")
        reason = require_text(judgment.get("reason"), name + ".judgment.reason")
        evidence = judgment.get("evidence")
        if not isinstance(evidence, list) or not 1 <= len(evidence) <= 30:
            raise InputError(name + ".judgment.evidence must be a nonempty list")
        checked = []
        for ei, item in enumerate(evidence):
            item = require_object(item, f"{name}.judgment.evidence[{ei}]")
            checked_item = {"location": require_text(item.get("location"), "evidence.location"),
                            "detail": require_text(item.get("detail"), "evidence.detail")}
            file_binding = check_binding(item, root, f"{name}.judgment.evidence[{ei}]")
            if file_binding is not None:
                checked_item["binding"] = file_binding
            checked.append(checked_item)
        if "revision_action" in judgment:
            result["revision_action"] = require_text(judgment["revision_action"], name + ".judgment.revision_action")
        result.update({"reviewer": reviewer, "reason": reason,
                       "evidence": checked})
    else:
        if "awarded_points" in judgment:
            raise InputError(name + " cannot award points while not assessed")
        if judgment.get("fraction") is not None:
            raise InputError(name + " cannot have a fraction while not assessed")
        if judgment.get("rating_id") is not None:
            raise InputError(name + " cannot select a rating while not assessed")
        result["reason"] = require_text(judgment.get("reason"), name + ".judgment.reason")
    return result


def grade(data, evidence_root=None, *, row_issues=None):
    root = None
    if evidence_root is not None:
        try:
            candidate = Path(evidence_root)
            if str(candidate).startswith(("//", "\\")):
                raise InputError("evidence root must be local")
            root = candidate.resolve(strict=True)
            if not root.is_dir() or str(root).startswith(("//", "\\")):
                raise InputError("evidence root must be a local directory")
        except (OSError, RuntimeError) as exc:
            raise InputError("evidence root must be an existing local directory") from exc

    data = require_object(data, "input")
    rubric = require_object(data.get("rubric"), "rubric")
    title = require_text(rubric.get("title"), "rubric.title")
    source = require_object(rubric.get("source"), "rubric.source")
    location = require_text(source.get("location"), "rubric.source.location")
    source_detail = require_text(source.get("detail"), "rubric.source.detail")
    source_binding = check_binding(source, root, "rubric.source")
    criteria = data.get("criteria")
    if not isinstance(criteria, list) or not 1 <= len(criteria) <= MAX_CRITERIA:
        raise InputError(f"criteria must contain 1 to {MAX_CRITERIA} entries")
    template_source = (title == TEMPLATE["rubric"]["title"] or
                       location == TEMPLATE["rubric"]["source"]["location"] or
                       source_detail == TEMPLATE["rubric"]["source"]["detail"])
    results, ids = [], set()
    for index, entry in enumerate(criteria):
        name = f"criteria[{index}]"
        entry = require_object(entry, name)
        ident = require_text(entry.get("id"), name + ".id")
        if ident in ids:
            raise InputError("criterion IDs must be unique")
        ids.add(ident)
        try:
            result = grade_criterion(entry, ident, name, root, template_source)
        except InputError as exc:
            if row_issues is None:
                raise CriterionError(ident, str(exc)) from exc
            row_issues.append({"code": "invalid_review_evidence_or_judgment", "id": ident, "detail": str(exc)})
            continue
        results.append(result)
    total_weight = sum(x["weight"] for x in results)
    incomplete = bool(row_issues) or any(row["status"] != "assessed" for row in results)
    score = None
    if not incomplete:
        score = {"weighted_fraction": math.fsum(x["earned_points"] for x in results) / total_weight,
                 "maximum_weight": total_weight}
    source_result = {"location": location, "detail": source_detail}
    if source_binding is not None:
        source_result["binding"] = source_binding
    return {"kind": "local_rubric_review", "official_grade": False,
            "binding_mode": "local_hash_checked" if root is not None else "not_checked",
            "binding_notice": "Matching file hashes do not validate the rubric, evidence meaning, completeness, reviewer judgment, or course policy.",
            "notice": "Simulated advisory calculation from supplied judgments only; source and evidence are not verified. Instructor grades are authoritative.",
            "rubric": {"title": title, "source": source_result},
            "criteria": results, "complete": not incomplete, "aggregate": score}


def no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError("JSON object has duplicate keys")
        result[key] = value
    return result


def reject_constant(value):
    raise InputError("JSON nonfinite constants are not allowed")


TEMPLATE = {
    "rubric": {"title": "Example only: replace with the actual assignment rubric",
               "source": {"location": "Replace with actual rubric URL or local file",
                          "detail": "Replace with the section or capture date"}},
    "criteria": [{"id": "example-1", "description": "Replace with actual criterion",
                  "weight": 1, "judgment": {"status": "not_assessed",
                                            "reason": "Human review and evidence are pending"}}],
}


def read_json(path):
    if path.stat().st_size > MAX_BYTES:
        raise InputError(f"{path.name} exceeds size limit")
    with path.open("r", encoding="utf-8-sig") as handle:
        return json.load(handle, object_pairs_hook=no_duplicate_keys, parse_constant=reject_constant)


def review_from_reference(document, evidence_root=None):
    """Create an unassessed review from an independent transcription of the teacher's rubric."""
    document = require_object(document, "reference")
    rows = document.get("criteria")
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_CRITERIA:
        raise InputError(f"reference.criteria must have 1 to {MAX_CRITERIA} entries")
    entries = []
    for i, row in enumerate(rows):
        row = require_object(row, f"reference.criteria[{i}]")
        entries.append({"id": row.get("id"), "description": row.get("description"),
                        "weight": row.get("points"),
                        **{key: deepcopy(row[key]) for key in ("ratings", "long_description", "criterion_use_range") if key in row},
                        "judgment": {"status": "not_assessed", "reason": "Awaiting evidence review"}})
    review = {"rubric": deepcopy(document.get("rubric")), "criteria": entries}
    normalized = grade(review, evidence_root)
    if "total_points" in document:
        declared = require_number(document["total_points"], "reference.total_points",
                                  min_value=0, max_value=MAX_CRITERIA * LIMIT_NUMBER, positive=True)
        if not math.isclose(declared, math.fsum(item["weight"] for item in normalized["criteria"]),
                            rel_tol=1e-12, abs_tol=1e-12):
            raise InputError("reference.total_points differs from the sum of the criterion points")
    if review["rubric"]["source"].get("format") == "canvas-rubric-v1":
        from import_canvas_rubric import verify_canvas_reference
        verify_canvas_reference(document, evidence_root)
    return review


def compare_with_reference(review, reference_review, evidence_root=None):
    review = require_object(review, "review")
    criteria = review.get("criteria")
    if not isinstance(criteria, list) or len(criteria) > MAX_CRITERIA:
        raise InputError(f"review.criteria must be a list with at most {MAX_CRITERIA} entries")
    expected = {item["id"].strip(): item for item in reference_review["criteria"]}
    issues = []
    seen = set()

    def issue(code, **fields):
        issues.append({"code": code, **fields})

    meta = require_object(review.get("rubric"), "review.rubric")
    expected_meta = reference_review["rubric"]
    if meta.get("title") != expected_meta["title"]:
        issue("rubric_title_changed")
    source = require_object(meta.get("source"), "review.rubric.source")
    for key in ("location", "detail", "binding", "format"):
        if source.get(key) != expected_meta["source"].get(key):
            issue("rubric_source_changed", field=key)
    for i, row in enumerate(criteria):
        row = require_object(row, f"review.criteria[{i}]")
        ident = require_text(row.get("id"), f"review.criteria[{i}].id")
        if ident in seen:
            issue("duplicate_criterion", id=ident)
        seen.add(ident)
        if ident not in expected:
            issue("extra_criterion", id=ident)
            continue
        baseline = expected[ident]
        actual_label = require_text(row.get("description"), f"review.criteria[{i}].description")
        if actual_label.split() != baseline["description"].split():
            issue("description_changed", id=ident, expected=baseline["description"], actual=actual_label)
        points = require_number(row.get("weight"), f"review.criteria[{i}].weight",
                                min_value=0, max_value=LIMIT_NUMBER, positive=True)
        if points != baseline["weight"]:
            issue("points_changed", id=ident, expected=baseline["weight"], actual=points)
        if row.get("long_description") != baseline.get("long_description"):
            issue("long_description_changed", id=ident)
        try:
            previous = rating_scale(baseline, baseline["weight"], "reference criterion " + ident)
            actual = rating_scale(row, points, "review criterion " + ident)
        except InputError as exc:
            issue("invalid_rating_scale", id=ident, detail=str(exc))
            continue
        if row.get("criterion_use_range", False) != baseline.get("criterion_use_range", False):
            issue("range_mode_changed", id=ident)
        if previous != actual:
            changed = sorted(key for key in previous.keys() | actual.keys() if previous.get(key) != actual.get(key))
            issue("rating_scale_changed", id=ident, ratings=changed)
    for ident in expected:
        if ident not in seen:
            issue("missing_criterion", id=ident)

    report = {"kind": "aligned_rubric_review", "official_grade": False, "status": "needs_review",
              "issues": issues, "complete": False, "aggregate": None,
              "notice": "Compared against the supplied rubric transcription. Evidence meaning and instructor judgments require review."}
    if issues:
        return report
    try:
        score = grade(review, evidence_root, row_issues=issues)
    except InputError as exc:
        issue("invalid_review_evidence_or_judgment", detail=str(exc))
        return report
    report["criteria"] = score["criteria"]
    report["binding_mode"] = score["binding_mode"]
    for item in score["criteria"]:
        if item["status"] == "level_only":
            issue("range_points_pending", id=item["id"])
        elif item["status"] != "assessed":
            issue("unassessed_criterion", id=item["id"], reason=item["reason"])
    if not issues:
        total = score["aggregate"]
        report.update(status="ready", complete=True,
                      aggregate={**total, "earned_points": math.fsum(
                          item["earned_points"] for item in score["criteria"])})
    elif all(item["code"] == "range_points_pending" for item in issues):
        from rubric_bounds import possible_total
        report["possible_points"] = possible_total(report["criteria"])
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Offline advisory calculation from explicitly supplied rubric criteria, human judgments and evidence. Optionally checks bound files under an explicit local root; never infers quality, uploads data, or assigns official grades.",
        epilog=("For each criterion use judgment.status=assessed with rating_id for a fixed level, "
                "rating_id and awarded_points for a range (or level_only with just rating_id), "
                "or fraction (0..1) for a criterion without levels, plus reviewer, "
                "reason and evidence, a nonempty list of {location, detail} objects; or use "
                "unknown/not_assessed with a reason and no fraction. The rubric requires a "
                "title and source object with location and detail. Unassessed criteria suppress "
                "the aggregate. --template prints an unassessed example; replace its placeholders."))
    parser.add_argument("input", nargs="?", type=Path, help="UTF-8 JSON input; use --template for a sample")
    parser.add_argument("--template", action="store_true", help="Print an unassessed example JSON template")
    parser.add_argument("--against", type=Path, metavar="REFERENCE.json",
                        help="Use an independently transcribed instructor rubric. With --template, emit its rows for review.")
    parser.add_argument("--evidence-root", type=Path, help="Strictly check source and each assessed evidence binding: {path: relative local path, sha256: hex}; refuses paths outside this root")
    parser.add_argument("--draft", type=Path, help="Check quoted evidence against this local final draft; requires input and --against")
    parser.add_argument("--feedback-md", type=Path, help="Write the checked feedback to a new Markdown file; requires --draft")
    args = parser.parse_args(argv)
    if args.draft and (not args.input or not args.against or args.template):
        parser.error("--draft requires a review input and --against")
    if args.feedback_md and not args.draft:
        parser.error("--feedback-md requires --draft")
    if args.template and not args.against:
        if args.input or args.evidence_root:
            parser.error("--template cannot be combined with input or evidence root")
        print(json.dumps(TEMPLATE, ensure_ascii=False, indent=2))
        return 0
    if args.template and args.input:
        parser.error("--template cannot be combined with a review input")
    if args.input is None and not args.template:
        parser.error("an input JSON file is required unless --template is used")
    try:
        if args.against:
            baseline = review_from_reference(read_json(args.against), args.evidence_root)
            if args.template:
                result = baseline
            else:
                review = read_json(args.input)
                result = compare_with_reference(review, baseline, args.evidence_root)
                if args.draft:
                    from rubric_passages import check_draft
                    result = check_draft(result, review, args.draft)
                    if args.feedback_md:
                        from rubric_feedback import write_feedback
                        write_feedback(result, args.feedback_md)
        else:
            result = grade(read_json(args.input), evidence_root=args.evidence_root)
    except (ValueError, OSError, UnicodeError, RecursionError) as exc:
        print(f"Invalid or unreadable input: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    if args.against and result.get("status") == "needs_review":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
