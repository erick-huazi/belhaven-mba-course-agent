"""Locate text on physical PDF pages beyond an assignment's explicit body-page limit."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re

from check_page_limit import manual_roles, normalized, read_pdf, summarize, text_roles
from fingerprint_artifact import sha256
from verify_citations import read_json

DECISIONS = {"within_limit": 0, "over_limit": 1, "under_limit": 1, "needs_review": 2}
# Descriptive English token count. A number with separators and a hyphenated word each count once.
TOKEN = re.compile(r"\w+(?:(?:['’‐‑-]|(?<=\d)[.,](?=\d))\w+)*", re.UNICODE)
NO_SPACE_SCRIPT = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\u0e00-\u0e7f]")


def validate(spec):
    permitted = {"max_pages", "min_pages", "first_body_page", "page_map", "end_heading",
                 "to_end", "engine", "ignore_line"}
    if not isinstance(spec, dict) or set(spec) - permitted:
        raise ValueError("Supply a page rule with supported fields.")
    limit = spec.get("max_pages")
    if type(limit) is not int or limit < 1:
        raise ValueError("max_pages must be a positive integer.")
    if "min_pages" in spec and (type(spec["min_pages"]) is not int or not 1 <= spec["min_pages"] <= limit):
        raise ValueError("min_pages must be a positive integer no larger than max_pages.")
    if sum(k in spec for k in ("page_map", "end_heading", "to_end")) != 1:
        raise ValueError("Choose one boundary: end_heading, to_end, or page_map.")
    if "page_map" in spec:
        if not isinstance(spec["page_map"], (str, Path)) or not str(spec["page_map"]).strip():
            raise ValueError("page_map needs a path.")
        if "first_body_page" in spec or spec.get("ignore_line"):
            raise ValueError("A visual page map supplies its own body boundaries.")
    else:
        first = spec.get("first_body_page")
        if type(first) is not int or first < 1:
            raise ValueError("Provide the positive physical first_body_page.")
        if "end_heading" in spec and (not isinstance(spec["end_heading"], str) or not spec["end_heading"].strip()):
            raise ValueError("end_heading must be a nonempty line.")
        if "to_end" in spec and spec["to_end"] is not True:
            raise ValueError("to_end must be true when supplied.")
    if spec.get("engine", "auto") not in ("auto", "pypdf", "pdfplumber"):
        raise ValueError("Choose auto, pypdf or pdfplumber.")
    ignore = spec.get("ignore_line", [])
    if not isinstance(ignore, list) or any(not isinstance(t, str) or not t.strip() for t in ignore):
        raise ValueError("ignore_line must contain confirmed, nonempty running lines.")


def extract(pdf, choice, count_only=False):
    errors = {}
    for engine in (("pypdf", "pdfplumber") if choice == "auto" else (choice,)):
        try:
            count, pages = read_pdf(pdf, engine, count_only=count_only)
            return count, pages, engine, errors
        except Exception as exc:
            # PDF engines have their own read/parse error classes; the visual map can still apply.
            errors[engine] = type(exc).__name__
    return None, [], None, errors


def field_lines(page, ignored):
    lines = []
    for pos, text in enumerate(page.text.splitlines(), 1):
        key = normalized(text)
        if key and key not in ignored and not re.fullmatch(r"(?:page\s+)?\d+", key):
            lines.append({"line": pos, "text": text.strip()})
    return lines


def overflow_excerpt(number, role, pages, lines, heading, recurring):
    row = {"physical_page": number, "role": role, "lines": [], "word_count": None}
    if not pages:
        return {**row, "status": "text_unavailable"}
    if pages[number - 1].images:
        return {**row, "status": "visual_review"}
    visible = lines[number - 1]
    if role == "mixed":
        if not heading:  # A manual "mixed" page does not identify which lines belong to the body.
            return {**row, "status": "body_boundary_unmarked"}
        visible = visible[:next(i for i, line in enumerate(visible)
                                if normalized(line["text"]) == normalized(heading))]
    text = " ".join(line["text"] for line in visible)
    if not text or "\ufffd" in text or not any(c.isalpha() for c in text):
        return {**row, "status": "visual_review"}
    row["lines"] = visible
    # Repeated edge lines can be heading/footer material. Keep them visible for inspection.
    edge_candidates = [line["line"] for line in visible if (number, line["line"]) in recurring]
    if edge_candidates:
        return {**row, "status": "check_running_text", "possible_running_lines": edge_candidates}
    if NO_SPACE_SCRIPT.search(text):
        return {**row, "status": "word_segmentation_needed"}
    return {**row, "status": "located", "word_count": len(TOKEN.findall(text))}


def repeated_edges(lines):
    result = set()
    for edge in (0, -1):
        edges = [(pi, page[edge]) for pi, page in enumerate(lines, 1) if page]
        counts = Counter(normalized(row["text"]) for _, row in edges)
        result.update((pi, row["line"]) for pi, row in edges if counts[normalized(row["text"])] > 1)
    return result


def diagnose(pdf: Path, spec: dict):
    """Determine the page-limit decision and return in-scope overflow lines with physical locations.

    In the programmatic API, relative page maps resolve beside the PDF. A partial
    extraction cannot certify how many words to remove or predict the next rendering.
    """
    pdf = Path(pdf)
    base = {"file": pdf.name, "status": "needs_review", "overflow_pages": [], "overflow_word_count": None,
            "scope": "Physical pages and readable body text in this render; pagination after editing requires a new render."}
    try:
        validate(spec)
        maximum = spec["max_pages"]
        engine = spec.get("engine", "auto")
        ignored = spec.get("ignore_line", [])
        base.update(max_body_pages=maximum, min_body_pages=spec.get("min_pages"))
        with pdf.open("rb") as stream:
            if b"%PDF-" not in stream.read(1024):
                raise ValueError("Input lacks a PDF header.")
        digest = sha256(pdf)
        base["pdf_sha256"] = digest
        map_path = (pdf.parent / spec["page_map"]) if "page_map" in spec else None
        count, pages, used, errors = extract(pdf, engine, count_only=map_path is not None)
        if map_path is not None:
            map_hash = sha256(map_path)
            record = read_json(map_path)
            roles = manual_roles(record, digest, count)
            base.update(basis="visual_page_map", reviewed_by=record["reviewed_by"], page_map_sha256=map_hash)
        else:
            base["basis"] = "text_preflight"
            if not count:
                raise ValueError(f"No usable text reader; check this PDF or supply a visual map. {errors}")
            roles = text_roles(pages, spec["first_body_page"], spec.get("end_heading"), ignored)
        limit = summarize(roles, maximum, spec.get("min_pages"))
        numbers = limit["body_pages"][maximum:]
        if map_path and numbers:
            text_count, pages, used, read_errors = extract(pdf, engine)
            if pages and text_count != len(roles):
                raise ValueError("The text reader and the mapped physical pages disagree.")
            errors.update(read_errors)
        lines = [field_lines(page, {normalized(line) for line in ignored}) for page in pages]
        recurring = repeated_edges(lines)
        rows = [overflow_excerpt(n, roles[n - 1], pages, lines, spec.get("end_heading"), recurring)
                for n in numbers]
        if sha256(pdf) != digest or (map_path and sha256(map_path) != map_hash):
            raise ValueError("The PDF or page map changed during inspection; rerun against one version.")
        complete = not limit["unknown_pages"] and all(row["status"] == "located" for row in rows)
        return {**base, **limit, "status": limit["decision"], "engine": used, "reader_errors": errors,
                "total_physical_pages": len(roles), "overflow_pages": rows,
                "overflow_word_count": sum(row["word_count"] for row in rows) if complete else None}
    except (ValueError, OSError) as error:
        return {**base, "reason": str(error)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--max-pages", type=int, required=True)
    parser.add_argument("--min-pages", type=int)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--end-heading")
    group.add_argument("--to-end", action="store_true", default=None)
    group.add_argument("--page-map", type=Path)
    parser.add_argument("--first-body-page", type=int)
    parser.add_argument("--ignore-line", action="append")
    parser.add_argument("--engine", choices=["auto", "pypdf", "pdfplumber"])
    args = vars(parser.parse_args())
    pdf = args.pop("pdf")
    spec = {name: value for name, value in args.items() if value is not None}
    if "page_map" in spec:
        spec["page_map"] = spec["page_map"].resolve()
    result = diagnose(pdf, spec)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return DECISIONS[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
