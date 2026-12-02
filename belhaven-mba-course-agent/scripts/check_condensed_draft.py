"""Locate the selected facts, qualifications and decisions before and after a cut."""
import argparse
from pathlib import Path

from check_claim_sources import Document, SELECTOR, digest, emit_json, excerpt_context, fields, text, unique_rows
from check_page_limit import PageText, normalized
from check_requirement_coverage import body_range, locate
from fingerprint_artifact import sha256
from verify_citations import compact, locations, read_json


def find_passage(doc, selection, bounds):
    if isinstance(selection, str):
        selection = {"quote": selection}
    fields(selection, {"quote"}, SELECTOR - {"quote"})
    text(selection, "quote")
    if doc.status != "available":
        return {**selection, "status": doc.status}
    hit = locate(selection, doc.pages, doc.path.suffix.lower() == ".pdf", bounds)
    if hit["status"] == "located":
        hit["context"] = excerpt_context(doc.pages, hit["location"])
    return {**selection, **hit}


def changed(doc):
    if doc.fingerprint is None:
        return False
    try:
        return sha256(doc.path) != doc.fingerprint
    except OSError:
        return True


def limit_to_heading(doc, heading, bounds):
    """Find one heading in the complete artifact, then intersect its prefix with the user's range."""
    if not isinstance(heading, str) or not normalized(heading) or len(heading.strip().splitlines()) != 1:
        raise ValueError("end heading must be nonblank text on one line")
    boundary = {"heading": heading, "status": doc.status}
    if doc.status != "available":
        return bounds, boundary
    target = normalized(heading)
    pdf = doc.path.suffix.lower() == ".pdf"
    matches = []
    uncertain = False
    for page_index, page in enumerate(doc.pages):
        uncertain |= page.images or "\ufffd" in page.text or not page.text.strip()
        # Align with locate() and excerpt_context() on physical newline positions.
        lines = page.text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        for line_index, line in enumerate(lines):
            if normalized(line) == target:
                matches.append((page_index, line_index))

    if uncertain or len(matches) != 1:
        if len(matches) > 1:
            doc.status = "end_heading_ambiguous"
        else:
            doc.status = "end_heading_visual_review" if uncertain else "end_heading_not_found"
        boundary.update(status=doc.status, observed_matches=len(matches))
        return bounds, boundary

    index, line_index = matches[0]
    page_text = doc.pages[index].text.replace("\r\n", "\n").replace("\r", "\n")
    prefix = "\n".join(page_text.split("\n")[:line_index])
    where = {"line": line_index + 1}
    if pdf:
        where["physical_page"] = index + 1
    boundary.update(status="located", location=where)
    # Keep the page indices, but prevent a same-page bibliography or a later appendix
    # from participating in quote matches, prefix/suffix checks or reported context.
    doc.pages[index:] = [PageText(prefix, False)] + [PageText("", False)] * (len(doc.pages) - index - 1)
    last = index + int(bool(prefix.strip())) if pdf else line_index
    low, high = bounds or (1, last)
    high = min(high, last)
    if low > high:
        doc.status = "empty_body_range"
    return [low, high], boundary


def required_detail(row, rule):
    if isinstance(rule, str):
        rule = {"before": rule, "after": rule}
    fields(rule, {"before", "after"})
    detail = {}
    for side in ("before", "after"):
        query = text(rule, side)
        passage = row[side]
        status = "passage_unverified"
        if passage["status"] == "located":
            inside = next(locations(passage["quote"], compact(query), "", ""), None)
            status = "present_in_passage" if inside else "missing_from_passage"
        detail[side] = {"quote": query, "status": status}
    return detail


def review(before: Path, after: Path, mapping: Path):
    plan_hash = sha256(mapping)
    plan = read_json(mapping)
    fields(plan, {"before_sha256", "after_sha256", "items"},
           {"before_range", "after_range", "before_end_heading", "after_end_heading"})
    inventory = unique_rows(plan["items"], "items")
    if not inventory:
        raise ValueError("identify at least one passage to carry forward")

    documents = {"before": Document(before, digest(plan["before_sha256"])),
                 "after": Document(after, digest(plan["after_sha256"]))}
    for doc in documents.values():
        doc.read("version_mismatch")

    result = {"mapping_sha256": plan_hash, "meaning": "not_assessed", "items": [],
              "scope": "Selected visible wording. Read both contexts before accepting a rewrite.",
              "before": documents["before"].info(before.name), "after": documents["after"].info(after.name)}
    if documents["before"].fingerprint and documents["before"].fingerprint == documents["after"].fingerprint:
        return {**result, "status": "same_artifact"}
    bounds = {}
    for side, doc in documents.items():
        bounds[side] = body_range(plan.get(side + "_range"), doc.pages, doc.path.suffix.lower() == ".pdf")
        if side + "_range" in plan:
            result[side]["range"] = plan[side + "_range"]
        if side + "_end_heading" in plan:
            bounds[side], result[side]["end_heading"] = limit_to_heading(doc, plan[side + "_end_heading"], bounds[side])
            result[side]["status"] = doc.status

    for key, item in inventory.items():
        fields(item, {"id", "label", "before", "after"}, {"keep_with_claim"})
        row = {"id": key, "label": text(item, "label")}
        for side, doc in documents.items():
            row[side] = find_passage(doc, item[side], bounds[side])
        row["expected_wording"] = ("same" if compact(row["before"]["quote"]) == compact(row["after"]["quote"])
                                   else "rewritten")
        requirements = item.get("keep_with_claim", [])
        if not isinstance(requirements, list):
            raise ValueError("keep_with_claim must be a list of details required within each selected passage")
        row["keep_with_claim"] = [required_detail(row, rule) for rule in requirements]
        located = all(row[side]["status"] == "located" for side in documents)
        details_found = all(detail[side]["status"] == "present_in_passage"
                            for detail in row["keep_with_claim"] for side in documents)
        row["status"] = "wording_located" if located and details_found else "needs_review"
        result["items"].append(row)

    # Only the affected draft's offsets are invalidated when a shared file changes.
    for side, doc in documents.items():
        if changed(doc):
            result[side]["status"] = "input_changed"
            if "end_heading" in result[side]:
                result[side]["end_heading"] = {"heading": plan[side + "_end_heading"], "status": "input_changed"}
            for row in result["items"]:
                row[side] = {"quote": row[side]["quote"], "status": "input_changed"}
                for detail in row["keep_with_claim"]:
                    detail[side]["status"] = "passage_unverified"
                row["status"] = "needs_review"
    if sha256(mapping) != plan_hash:
        return {**result, "status": "input_changed", "items": [], "changed_input": "mapping"}
    statuses = {result[s]["status"] for s in documents}
    if "input_changed" in statuses:
        status = "input_changed"
    elif "unreadable" in statuses:
        status = "unavailable"
    else:
        status = ("wording_located" if all(row["status"] == "wording_located" for row in result["items"])
                  else "needs_review")
    return {**result, "status": status}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("mapping", type=Path)
    parser.add_argument("--output", type=Path, help="write a UTF-8 JSON report")
    args = parser.parse_args()
    try:
        result = review(args.before, args.after, args.mapping)
        emit_json(result, args.output, [args.before, args.after, args.mapping])
    except (OSError, ValueError, RecursionError) as exc:
        parser.exit(2, f"Cannot compare selected passages: {exc}\n")
    return {"wording_located": 0, "needs_review": 1, "same_artifact": 1}.get(result["status"], 2)


if __name__ == "__main__":
    raise SystemExit(main())
