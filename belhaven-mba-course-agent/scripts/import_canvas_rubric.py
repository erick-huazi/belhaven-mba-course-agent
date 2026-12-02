"""Import one saved Canvas Rubric API object for a local fixed-level rubric review."""
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from grade_rubric import (
    InputError, LIMIT_NUMBER, MAX_BYTES, MAX_CRITERIA, no_duplicate_keys,
    reject_constant, require_number, require_object, require_text, review_from_reference,
)
from render_course_pdf import publish_new


FORMAT = "canvas-rubric-v1"


def identifier(value, field):
    if type(value) is int and value >= 0:
        return str(value)
    return require_text(value, field)


def flag(record, field):
    value = record.get(field, False)
    if type(value) is not bool:
        raise InputError(f"{field} must be a JSON boolean")
    return value


def import_description(record, field):
    result = {"id": identifier(record.get("id"), f"{field}.id"),
              "description": require_text(record.get("description"), f"{field}.description")}
    detail = record.get("long_description")
    if detail is not None and (not isinstance(detail, str) or detail.strip()):
        result["long_description"] = require_text(detail, f"{field}.long_description")
    return result


def convert(raw, source):
    raw = require_object(raw, "Canvas Rubric")
    if flag(raw, "free_form_criterion_comments"):
        raise InputError("free-form comment rubrics require manual review")
    if flag(raw, "hide_points") or flag(raw, "hide_score_total"):
        raise InputError("this rubric hides points or the total; review its criteria without producing a point total")
    title = require_text(raw.get("title"), "title")
    total = require_number(raw.get("points_possible"), "points_possible", min_value=0,
                           max_value=MAX_CRITERIA * LIMIT_NUMBER, positive=True)
    data = raw.get("data")
    if not isinstance(data, list) or not 1 <= len(data) <= MAX_CRITERIA:
        raise InputError(f"expected one Canvas Rubric with a data array of 1 to {MAX_CRITERIA} criteria")
    reference = {"rubric": {"title": title, "source": source},
                 "total_points": total, "criteria": [], "unscored_criteria": []}
    seen = set()
    for index, item in enumerate(data):
        field = f"data[{index}]"
        item = require_object(item, field)
        row = import_description(item, field)
        ident = row["id"]
        if ident in seen:
            raise InputError(f"{field}.id duplicates another criterion")
        seen.add(ident)
        ignored = flag(item, "ignore_for_scoring")
        uses_range = flag(item, "criterion_use_range")
        row["points"] = require_number(item.get("points"), f"{field}.points", min_value=0,
                                       max_value=LIMIT_NUMBER, positive=not ignored)
        if ignored:
            row.update(ignore_for_scoring=True, criterion_use_range=uses_range)
            reference["unscored_criteria"].append(row)
            continue
        if uses_range:
            raise InputError(f"{field} uses a range; review the range boundaries separately")
        ratings = item.get("ratings")
        if not isinstance(ratings, list) or not ratings:
            raise InputError(f"{field}.ratings must list the fixed rating levels")
        row["ratings"] = []
        for pos, rating in enumerate(ratings):
            name = f"{field}.ratings[{pos}]"
            rating = require_object(rating, name)
            if "criterion_id" in rating and identifier(rating["criterion_id"], name + ".criterion_id") != ident:
                raise InputError(f"{name}.criterion_id refers to a different criterion")
            level = import_description(rating, name)
            level["points"] = require_number(rating.get("points"), name + ".points", min_value=0,
                                             max_value=row["points"])
            row["ratings"].append(level)
        reference["criteria"].append(row)
    return reference


def reference_from_file(input_path, root, expected_hash=None):
    input_path = input_path.resolve(strict=True)
    if not root.is_dir() or not input_path.is_relative_to(root) or not input_path.is_file():
        raise InputError("Canvas input must be a file inside the evidence directory")
    with input_path.open("rb") as handle:
        snapshot = handle.read(MAX_BYTES + 1)
    if len(snapshot) > MAX_BYTES:
        raise InputError("Canvas rubric exceeds input size limit")
    digest = hashlib.sha256(snapshot).hexdigest()
    if expected_hash is not None and digest != expected_hash.lower():
        raise InputError("Canvas source SHA-256 mismatch")
    raw = json.loads(snapshot.decode("utf-8-sig"), object_pairs_hook=no_duplicate_keys,
                     parse_constant=reject_constant)
    relative = input_path.relative_to(root).as_posix()
    source = {"format": FORMAT, "location": relative, "detail": "Canvas Rubric API, data criteria and points_possible",
              "binding": {"path": relative, "sha256": digest}}
    return convert(raw, source)


def verify_canvas_reference(document, evidence_root):
    """Compare a marked teacher reference with a fresh import after its binding has been checked."""
    if evidence_root is None:
        raise InputError("verifying an imported Canvas reference requires --evidence-root")
    root = Path(evidence_root).resolve(strict=True)
    binding = document["rubric"]["source"]["binding"]
    expected = reference_from_file(root / binding["path"], root, expected_hash=binding["sha256"])
    if expected != document:
        raise InputError("teacher reference differs from the bound Canvas rubric; import the original again")


def import_file(input_path, output_path, evidence_root=None):
    input_path, output_path = Path(input_path), Path(output_path)
    if output_path.exists() or output_path.is_symlink():
        raise FileExistsError("choose a new output path")
    root = Path(evidence_root) if evidence_root is not None else input_path.parent
    if any(str(x).startswith(("//", "\\\\")) for x in (input_path, root)):
        raise InputError("use a local input file and evidence directory")
    root = root.resolve(strict=True)
    reference = reference_from_file(input_path, root)
    # Validate with the same implementation that consumes the imported teacher reference.
    review_from_reference(reference, root)
    with TemporaryDirectory() as directory:
        staged = Path(directory) / "teacher.json"
        staged.write_text(json.dumps(reference, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                          encoding="utf-8")
        publish_new(staged, output_path)
    return {"scored_criteria": len(reference["criteria"]), "unscored_criteria": len(reference["unscored_criteria"]),
            "source_sha256": reference["rubric"]["source"]["binding"]["sha256"], "file": output_path.name}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("canvas", type=Path, help="local single-rubric JSON from Canvas")
    cli.add_argument("output", type=Path, help="new teacher reference JSON file")
    cli.add_argument("--evidence-root", type=Path, help="local binding root (default: Canvas JSON parent)")
    args = cli.parse_args()
    try:
        result = import_file(args.canvas, args.output, args.evidence_root)
    except (OSError, ValueError, RecursionError) as exc:
        cli.exit(2, f"Cannot import Canvas rubric: {exc}\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
