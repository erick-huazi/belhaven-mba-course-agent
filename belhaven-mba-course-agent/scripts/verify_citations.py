#!/usr/bin/env python3
"""Locate a direct quotation and reconcile citation keys using only local inputs."""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

from check_page_limit import PageText, read_pdf
from fingerprint_artifact import sha256

MAX_LOCATIONS = 20


def compact(text):
    return " ".join(text.split())


def locations(text, query, prefix, suffix):
    """Map exact whitespace-folded matches back to line/column locations."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    words, starts, offsets = [], [], []
    cursor = 0
    for word in re.finditer(r"\S+", text):
        words.append(word.group())
        starts.append(cursor)
        offsets.append(word.start())
        cursor += len(word.group()) + 1
    normalized = " ".join(words)
    newlines = [0] + [match.end() for match in re.finditer("\n", text)]

    def position(index):
        i = bisect_right(starts, index) - 1
        raw_offset = offsets[i] + index - starts[i]
        line = bisect_right(newlines, raw_offset)
        return line, raw_offset - newlines[line - 1] + 1

    def ascii_word(char):
        return char.isascii() and (char.isalnum() or char == "_")

    start = normalized.find(query)
    while start >= 0:
        end = start + len(query)
        left_word = start > 0 and ascii_word(query[0]) and ascii_word(normalized[start - 1])
        right_word = end < len(normalized) and ascii_word(query[-1]) and ascii_word(normalized[end])
        left = start - int(start > 0 and normalized[start - 1] == " ")
        right = end + int(end < len(normalized) and normalized[end] == " ")
        if (not left_word and not right_word and normalized.endswith(prefix, 0, left)
                and normalized.startswith(suffix, right)):
            line, column = position(start)
            end_line, end_column = position(end - 1)
            yield dict(line=line, column=column, end_line=end_line, end_column=end_column)
        start = normalized.find(query, start + 1)


def verify_quote(path, text, prefix="", suffix="", expected_hash=None, page=None):
    text = compact(text)
    prefix, suffix = compact(prefix), compact(suffix)
    if not text:
        raise ValueError("Provide a nonblank direct quotation.")
    if page is not None and (page < 1 or path.suffix.lower() != ".pdf"):
        raise ValueError("--page requires a positive physical PDF page.")
    if expected_hash is not None and not re.fullmatch("[0-9a-fA-F]{64}", expected_hash):
        raise ValueError("--sha256 requires 64 hexadecimal characters.")
    if path.suffix.lower() not in {".txt", ".md", ".pdf"}:
        raise ValueError("Supply a UTF-8 .txt/.md source or a PDF.")
    pdf = path.suffix.lower() == ".pdf"
    if pdf:
        digest = sha256(path)
    else:
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
    anchor = json.dumps([text, prefix, suffix, page], ensure_ascii=False, separators=(",", ":"))
    result = {"source_name": path.name, "source_sha256": digest, "required_page": page,
              "anchor_sha256": hashlib.sha256(anchor.encode("utf-8")).hexdigest(),
              "source_binding": "matched" if expected_hash else "observed_only"}
    if expected_hash and digest != expected_hash.casefold():
        return {**result, "source_binding": "changed", "status": "source_changed"}
    if pdf:
        errors = {}
        for engine in ("pypdf", "pdfplumber"):
            try:
                count, pages = read_pdf(path, engine, count_only=False)
                result.update(reader=engine, total_physical_pages=count)
                break
            except Exception as exc:
                errors[engine] = type(exc).__name__
        else:
            return {**result, "status": "unreadable", "reader_errors": errors}
        if sha256(path) != digest:
            return {**result, "source_binding": "changed_during_read", "status": "source_changed"}
        if not count:
            return {**result, "status": "unreadable"}
        if page is not None and page > count:
            raise ValueError("--page exceeds physical PDF page count.")
    else:
        pages = [PageText(data.decode("utf-8-sig"), False)]
        result["reader"] = "utf8"

    count = 0
    displayed = []
    uncertain = []
    for i, part in enumerate(pages, 1):
        if page is not None and page != i:
            continue
        if pdf and (not part.text.strip() or part.images or "\ufffd" in part.text):
            uncertain.append(i)
        for location in locations(part.text, text, prefix, suffix):
            count += 1
            if len(displayed) < MAX_LOCATIONS:
                if pdf:
                    location["physical_page"] = i
                displayed.append(location)
    if count > 1:
        status = "ambiguous"
    elif uncertain:
        status = "partial_text"
    elif count == 1:
        status = "unique"
    else:
        status = "not_found"
    return {**result, "status": status, "match_count_in_text": count,
            "locations": displayed, "locations_truncated": count > len(displayed),
            "pages_for_visual_review": uncertain}


def read_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON field: " + key)
            result[key] = value
        return result
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def citation_key(value):
    if not isinstance(value, str) or not value.strip() or value.strip() != value:
        raise ValueError("Each citation key must be a nonempty string without surrounding spaces.")
    return value


def cited_keys(document):
    """Accept a manually collected inventory or the typed Cite nodes in Pandoc JSON."""
    if isinstance(document, list):
        return [citation_key(k) for k in document], "supplied_inventory"
    if not isinstance(document, dict) or not isinstance(document.get("blocks"), list):
        raise ValueError("Expected a citation-key list or Pandoc JSON with blocks.")
    found = []

    def visit(node):
        if isinstance(node, list):
            for item in node:
                visit(item)
        elif isinstance(node, dict):
            kind, content = node.get("t"), node.get("c")
            if kind == "Cite":
                if (not isinstance(content, list) or len(content) != 2
                        or not isinstance(content[0], list) or not content[0]):
                    raise ValueError("Malformed Pandoc Cite node.")
                for entry in content[0]:
                    if not isinstance(entry, dict):
                        raise ValueError("Malformed Pandoc citation entry.")
                    found.append(citation_key(entry.get("citationId")))
                return
            if kind == "Div" and isinstance(content, list) and content and isinstance(content[0], list):
                attr = content[0]
                if len(attr) >= 2 and (attr[0] == "refs" or (isinstance(attr[1], list) and "references" in attr[1])):
                    return
            for v in node.values():
                visit(v)

    visit(document["blocks"])
    return found, "pandoc_body"


def reconcile_keys(in_text, bibliography):
    cited, basis = cited_keys(in_text)
    if not isinstance(bibliography, list):
        raise ValueError("Supply CSL JSON reference items, or a JSON list of reference keys.")
    listed = [citation_key(row.get("id") if isinstance(row, dict) else row) for row in bibliography]
    counts = Counter(listed)
    duplicates = sorted(k for k, n in counts.items() if n > 1)
    missing = sorted(set(cited).difference(listed))
    unused = sorted(set(listed).difference(cited))
    return {"status": "needs_review" if missing or unused or duplicates or not cited else "aligned",
            "citation_basis": basis, "citation_occurrences": len(cited),
            "distinct_cited_keys": len(set(cited)), "reference_entries": len(listed),
            "missing_reference_keys": missing, "uncited_reference_keys": unused,
            "duplicate_reference_keys": duplicates}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    quote = commands.add_parser("quote", help="Find a direct quotation and its location.")
    quote.add_argument("source", type=Path)
    quote.add_argument("--text", required=True)
    quote.add_argument("--prefix", default="")
    quote.add_argument("--suffix", default="")
    quote.add_argument("--sha256")
    quote.add_argument("--page", type=int)
    keys = commands.add_parser("keys", help="Compare body keys with a separate reference inventory.")
    keys.add_argument("body", type=Path)
    keys.add_argument("bibliography", type=Path)
    args = parser.parse_args()
    try:
        if args.mode == "quote":
            result = verify_quote(args.source, args.text, args.prefix, args.suffix, args.sha256, args.page)
        else:
            result = reconcile_keys(read_json(args.body), read_json(args.bibliography))
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] in {"unique", "aligned"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
