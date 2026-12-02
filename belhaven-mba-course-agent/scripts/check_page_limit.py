#!/usr/bin/env python3
"""Count physical PDF pages under an explicit assignment rule. All processing is local."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
import unicodedata

from fingerprint_artifact import sha256


@dataclass
class PageText:
    text: str
    images: bool


def read_pdf(path: Path, engine: str, count_only: bool):
    if engine == "pypdf":
        from pypdf import PdfReader

        with path.open("rb") as stream:
            reader = PdfReader(stream)
            count = len(reader.pages)
            pages = [] if count_only else [
                PageText(page.extract_text() or "", bool(len(page.images))) for page in reader.pages
            ]
    else:
        import pdfplumber

        with pdfplumber.open(path) as reader:
            count = len(reader.pages)
            pages = [] if count_only else [
                PageText(page.extract_text() or "", bool(page.images)) for page in reader.pages
            ]
    return count, pages


def normalized(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def likely_prose_ending(line: str) -> bool:
    """Avoid treating title-cased names and abbreviations as complete sentences."""
    if line.endswith(("。", "！", "？")):
        return True
    if not line.endswith((".", "!", "?")):
        return False
    words = re.findall(r"[^\W\d_]+", line, flags=re.UNICODE)
    # "It failed." has a lowercase predicate; "WorldCom, Inc." and
    # "Board of Directors." can both appear as standalone document headers.
    connectors = {"of", "the", "in", "on", "for", "to", "and", "at", "by", "with"}
    return len(words) >= 2 and any(w[0].islower() and w.casefold() not in connectors for w in words)


def summarize(roles: list[str], limit: int, minimum: int | None = None) -> dict:
    counted = [i for i, role in enumerate(roles, 1) if role in ("body", "mixed")]
    uncertain = [i for i, role in enumerate(roles, 1) if role == "unknown"]
    decision = "within_limit"
    if len(counted) > limit:
        decision = "over_limit"
    elif uncertain or not counted:
        decision = "needs_review"
    elif minimum is not None and len(counted) < minimum:
        decision = "under_limit"
    return {
        "decision": decision, "body_pages": counted, "unknown_pages": uncertain,
        "roles_by_physical_page": roles, "first_over_limit_page": counted[limit] if len(counted) > limit else None
    }


def text_roles(pages: list[PageText], first: int, heading: str | None, ignore: list[str]) -> list[str]:
    if first > len(pages):
        raise ValueError("First body page falls outside the PDF.")
    ignore_lines = {normalized(line) for line in ignore}
    # Keep original case for spotting proper names and abbreviations. Pure
    # page numbers and explicitly confirmed running lines carry no body text.
    lines = []
    for page in pages:
        visible = []
        for line in page.text.splitlines():
            key = normalized(line)
            if key and key not in ignore_lines and not re.fullmatch(r"(?:page\s+)?\d+", key):
                visible.append(line.strip())
        lines.append(visible)
    end_index, end_line = len(pages), 0
    if heading is not None:
        target = normalized(heading)
        if not target or target in ignore_lines:
            raise ValueError("End heading is empty or also set as an ignored line.")
        matches = [(pi, li) for pi in range(first - 1, len(lines))
                   for li, value in enumerate(lines[pi]) if normalized(value) == target]
        if len(matches) != 1:
            raise ValueError(f"Expected one exact end heading on or after the first body page; found {len(matches)}.")
        end_index, end_line = matches[0]

    roles = ["excluded"] * len(pages)
    for pi in range(first - 1, min(end_index + 1, len(pages))):
        boundary = pi == end_index
        content = lines[pi][:end_line] if boundary else lines[pi]
        if pages[pi].images:
            # Scans and mixed image/text pages can hide body text in the raster.
            roles[pi] = "unknown"
        elif boundary and not content:
            roles[pi] = "excluded"
        elif (not content or any("�" in line for line in content)
              or not any(c.isalpha() for line in content for c in line)):
            roles[pi] = "unknown"
        elif boundary:
            # Repeated page-edge text might be a running header. Keep its
            # page unknown unless the user confirms it with --ignore-line.
            other_edges = {normalized(edge) for j, prior in enumerate(lines) if j != pi and prior
                           for edge in (prior[0], prior[-1])}
            has_prose = any(normalized(line) not in other_edges and likely_prose_ending(line) for line in content)
            roles[pi] = "mixed" if has_prose else "unknown"
        else:
            roles[pi] = "body"
    return roles


def manual_roles(record: dict, digest: str, observed_count: int | None) -> list[str]:
    if not isinstance(record, dict) or record.get("pdf_sha256") != digest:
        raise ValueError("Visual page map must match the current PDF SHA-256.")
    reviewer = record.get("reviewed_by")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("Record who visually checked the PDF.")
    roles = record.get("pages")
    total = record.get("total_pdf_pages")
    if type(total) is not int or total < 1 or not isinstance(roles, list) or len(roles) != total:
        raise ValueError("Provide a role for each physical PDF page, including covers and references.")
    if observed_count is not None and observed_count != total:
        raise ValueError("Visual page count differs from the PDF page count.")
    if any(role not in ("body", "mixed", "excluded", "unknown") for role in roles):
        raise ValueError("Page roles are body, mixed, excluded or unknown.")
    return roles


def assess(args) -> dict:
    result = {"decision": "needs_review", "max_body_pages": args.max_pages, "min_body_pages": args.min_pages}
    try:
        with args.pdf.open("rb") as stream:
            if b"%PDF-" not in stream.read(1024):
                raise ValueError("Input lacks a PDF header.")
        digest = sha256(args.pdf)
        result["pdf_sha256"] = digest
        engines = ("pypdf", "pdfplumber") if args.engine == "auto" else (args.engine,)
        errors = {}
        count = None
        pages = []
        for engine in engines:
            try:
                count, pages = read_pdf(args.pdf, engine, count_only=args.page_map is not None)
                result["engine"] = engine
                result["observed_pdf_pages"] = count
                break
            except Exception as exc:
                # Optional parsers raise different library-specific exceptions.
                errors[engine] = type(exc).__name__
        if errors:
            result["reader_errors"] = errors
        if args.page_map is not None:
            result["basis"] = "visual_page_map"
            record = json.loads(args.page_map.read_text(encoding="utf-8-sig"))
            roles = manual_roles(record, digest, count)
            result["reviewed_by"] = record["reviewed_by"]
            result["reported_pdf_pages"] = len(roles)
        else:
            result["basis"] = "text_preflight"
            result["first_body_page"] = args.first_body_page
            result["end_heading"] = args.end_heading
            result["ignored_lines"] = args.ignore_line
            if not count:
                raise ValueError("No usable PDF reader or page count. Supply a visually reviewed --page-map.")
            roles = text_roles(pages, args.first_body_page, args.end_heading, args.ignore_line)
        result.update(summarize(roles, args.max_pages, args.min_pages))
    except (ValueError, OSError) as exc:
        result["reason"] = str(exc)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--max-pages", type=int, required=True)
    parser.add_argument("--min-pages", type=int, help="Optional minimum for assignments prescribing a page range.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--end-heading", help="Exact heading on its own line after the body, such as References.")
    mode.add_argument("--to-end", action="store_true", help="All pages from the first body page to EOF are in scope.")
    mode.add_argument("--page-map", type=Path, help="UTF-8 JSON of visually reviewed physical page roles.")
    parser.add_argument("--first-body-page", type=int, help="First in-scope physical page, numbered from 1.")
    parser.add_argument("--ignore-line", action="append", default=[], help="Known running header or footer, matched as a whole line.")
    parser.add_argument("--engine", choices=["auto", "pypdf", "pdfplumber"], default="auto")
    args = parser.parse_args()
    if args.max_pages < 1:
        parser.error("--max-pages must be positive.")
    if args.min_pages is not None and not 1 <= args.min_pages <= args.max_pages:
        parser.error("--min-pages must be positive and at most --max-pages.")
    if args.page_map and (args.first_body_page is not None or args.ignore_line):
        parser.error("--page-map supplies its own boundaries.")
    if args.page_map is None and (args.first_body_page is None or args.first_body_page < 1):
        parser.error("Supply a positive --first-body-page for text mode.")
    result = assess(args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {"within_limit": 0, "over_limit": 1, "under_limit": 1, "needs_review": 2}[result["decision"]]


if __name__ == "__main__":
    raise SystemExit(main())
