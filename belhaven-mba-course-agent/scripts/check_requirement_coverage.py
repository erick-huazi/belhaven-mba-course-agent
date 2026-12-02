"""Locate a separate assignment inventory's mapped passages in one version of a final paper."""
from __future__ import annotations

import argparse
import hashlib
from itertools import combinations
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from check_page_limit import PageText, read_pdf
from fingerprint_artifact import sha256
from verify_citations import compact, locations, read_json


def required_text(record, key):
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} requires nonblank text")
    return value.strip()


def index(document, field, *, allow_empty=False):
    records = document.get(field) if isinstance(document, dict) else None
    if not isinstance(records, list) or (not records and not allow_empty):
        raise ValueError(f"{field} requires a list of records")
    result = {}
    for record in records:
        if not isinstance(record, dict):
            raise ValueError(f"invalid {field} entry")
        key = required_text(record, "id")
        if key in result:
            raise ValueError(f"duplicate {field} ID: {key}")
        result[key] = record
    return result


def read_inventory(path):
    fingerprint = sha256(path)
    document = read_json(path)
    items = index(document, "requirements")
    source = required_text(document, "source")
    questions = {key: required_text(row, "question") for key, row in items.items()}
    if sha256(path) != fingerprint:
        raise ValueError("inventory changed while reading")
    return source, questions, fingerprint


def docx_body(path):
    with ZipFile(path) as archive:
        try:
            document = ET.fromstring(archive.read("word/document.xml"))
        except (KeyError, ET.ParseError) as exc:
            raise ValueError("DOCX body could not be read") from exc
    namespaces = ("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}",
                  "{http://purl.oclc.org/ooxml/wordprocessingml/main}")
    ns = next((prefix for prefix in namespaces if document.tag == prefix + "document"), None)
    if ns is None:
        raise ValueError("unrecognized Word document namespace")
    body = document.find(ns + "body")
    if body is None:
        raise ValueError("missing DOCX body")
    parts = []
    visual = False

    def walk(node):
        nonlocal visual
        tag = node.tag.rsplit("}", 1)[-1]
        if tag in {"drawing", "object", "pict", "sym", "oMath", "oMathPara", "altChunk", "AlternateContent"}:
            visual = True
            return
        if tag in {"del", "moveFrom"}:
            return
        if node.tag == ns + "r":
            properties = node.find(ns + "rPr")
            if properties is not None and any(
                    attr.tag in {ns + "vanish", ns + "webHidden", ns + "specVanish"}
                    and attr.get(ns + "val", "1").lower() not in ("0", "false", "off") for attr in properties):
                visual = True
                return
        if node.tag == ns + "t":
            parts.append(node.text or "")
        elif tag == "noBreakHyphen":
            parts.append("\u2011")
        elif tag == "softHyphen":
            parts.append("\u00ad")
        elif tag in {"tab", "br", "cr"}:
            parts.append(" ")
        else:
            for child in node:
                walk(child)
            if node.tag == ns + "p":
                parts.append("\n")

    walk(body)
    return [PageText("".join(parts), visual)], "docx_body"


def read_body(path):
    ext = path.suffix.lower()
    if ext in {".txt", ".md"}:
        return [PageText(path.read_text(encoding="utf-8-sig"), False)], "utf8"
    if ext == ".docx":
        return docx_body(path)
    if ext == ".pdf":
        for engine in ("pypdf", "pdfplumber"):
            try:
                _, pages = read_pdf(path, engine, count_only=False)
                return pages, engine
            except Exception:
                continue
        return [], "pdf_unreadable"
    raise ValueError("use a UTF-8 TXT/MD, DOCX body or rendered PDF")


def body_range(spec, pages, is_pdf):
    if spec is None:
        return None
    kind = "pages" if is_pdf else "lines"
    if not isinstance(spec, dict) or set(spec) != {kind}:
        raise ValueError(f"body_range requires {kind} for this format")
    limits = spec[kind]
    if (not isinstance(limits, list) or len(limits) != 2 or any(type(v) is not int for v in limits)
            or not 1 <= limits[0] <= limits[1]):
        raise ValueError(f"invalid {kind} range")
    if pages:
        maximum = len(pages) if is_pdf else len(pages[0].text.splitlines())
        if limits[1] > maximum:
            raise ValueError(f"body_range exceeds available {kind}")
    return limits


def locate(row, pages, is_pdf, bounds):
    text = row.get("quote", "")
    if not isinstance(text, str):
        raise ValueError("quote must be text")
    query = compact(text)
    if not query:
        return {"status": "unmapped"}
    prefix, suffix = row.get("prefix", ""), row.get("suffix", "")
    if not isinstance(prefix, str) or not isinstance(suffix, str):
        raise ValueError("prefix and suffix must be text")
    selected = row.get("page")
    if selected is not None and (not is_pdf or type(selected) is not int or selected < 1):
        raise ValueError("page must be a positive physical PDF page")
    if selected and pages and selected > len(pages):
        return {"status": "page_out_of_range", "physical_page": selected}
    if selected and bounds and not bounds[0] <= selected <= bounds[1]:
        return {"status": "outside_body_range", "physical_page": selected}
    found = []
    incomplete = not pages
    for number, part in enumerate(pages, 1):
        if (selected and number != selected) or (is_pdf and bounds and not bounds[0] <= number <= bounds[1]):
            continue
        incomplete |= part.images or (is_pdf and not part.text.strip()) or "\ufffd" in part.text
        content = part.text
        if bounds and not is_pdf:
            # Preserve original line coordinates in the report.
            content = "\n" * (bounds[0] - 1) + "\n".join(content.splitlines()[bounds[0] - 1:bounds[1]])
        for spot in locations(content, query, compact(prefix), compact(suffix)):
            if is_pdf:
                spot["physical_page"] = number
            found.append(spot)
            if len(found) == 2:
                return {"status": "ambiguous", "sample_locations": found}
    if incomplete:
        return {"status": "visual_review", "observed_locations": found}
    return {"status": "located", "location": found[0]} if found else {"status": "not_found"}


def overlaps(first, second):
    if first.get("physical_page") != second.get("physical_page"):
        return False
    def interval(position):
        return ((position["line"], position["column"]), (position["end_line"], position["end_column"]))
    a, b = interval(first), interval(second)
    return a[0] <= b[1] and b[0] <= a[1]


def report(inventory, mapping, final):
    source, questions, inventory_hash = read_inventory(inventory)
    observations = read_json(mapping)
    evidence = index(observations, "responses", allow_empty=True)
    draft_hash = sha256(final)
    result = {"source": source, "requirements_sha256": inventory_hash, "final_sha256": draft_hash,
              "final_name": final.name, "unexpected_ids": sorted(set(evidence) - set(questions)),
              "answer_quality": "not_assessed", "items": []}
    stale = []
    for name, actual in (("requirements_sha256", inventory_hash), ("final_sha256", draft_hash)):
        claimed = required_text(observations, name)
        if not re.fullmatch("[a-fA-F0-9]{64}", claimed):
            raise ValueError(f"{name} must be a full SHA-256")
        if claimed.lower() != actual:
            stale.append(name)
    if stale:
        return {**result, "status": "needs_review", "stale_bindings": stale}
    pages, result["reader"] = read_body(final)
    is_pdf = final.suffix.lower() == ".pdf"
    bounds = body_range(observations.get("body_range"), pages, is_pdf)
    result["search_scope"] = observations["body_range"] if bounds else "whole_extracted_text"
    for key, question in questions.items():
        anchor = evidence.get(key, {})
        found = locate(anchor, pages, is_pdf, bounds)
        if found["status"] == "located":
            words = compact(anchor["quote"]).strip(".,:;!?，：；。！？ ").casefold()
            if words and words in compact(question).casefold():
                found["status"] = "prompt_text_only"
        result["items"].append({"id": key, "question": question, **found})
    located = [item for item in result["items"] if item["status"] == "located"]
    for a, b in combinations(located, 2):
        if overlaps(a["location"], b["location"]):
            for item, other in ((a, b), (b, a)):
                item.setdefault("overlaps_with", []).append(other["id"])
                item["status"] = "shared_passage"
    if sha256(final) != draft_hash or sha256(inventory) != inventory_hash:
        raise ValueError("final paper or inventory changed during inspection")
    all_located = not result["unexpected_ids"] and all(i["status"] == "located" for i in result["items"])
    return {**result, "status": "all_located" if all_located else "needs_review"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("mapping", type=Path, nargs="?")
    parser.add_argument("final", type=Path, nargs="?")
    parser.add_argument("--template-for", metavar="FINAL", type=Path, help="print a version-bound blank mapping")
    args = parser.parse_args()
    try:
        if args.template_for:
            if args.mapping or args.final:
                parser.error("--template-for takes only the inventory and final file")
            _, questions, fingerprint = read_inventory(args.inventory)
            result = {"requirements_sha256": fingerprint, "final_sha256": sha256(args.template_for),
                      "responses": [{"id": key, "quote": ""} for key in questions]}
        else:
            if not args.mapping or not args.final:
                parser.error("provide inventory, mapping and final file")
            result = report(args.inventory, args.mapping, args.final)
    except (OSError, ValueError, BadZipFile) as exc:
        parser.exit(2, f"Cannot check coverage: {exc}\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return int(result.get("status") == "needs_review")


if __name__ == "__main__":
    sys.exit(main())
