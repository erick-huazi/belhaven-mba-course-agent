"""Compare an explicit ruled PDF table with independent UTF-8 CSV data."""
import argparse
from bisect import bisect_right
import csv
import io
import json
from pathlib import Path
import re

from check_case_table import EvidenceGap, compare_table_bytes
from verify_citations import read_json


def bounds(obj):
    return tuple(obj[k] for k in ("x0", "top", "x1", "bottom"))


def overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def require_grid(table):
    rows = [row.cells for row in table.rows]
    if len(rows) < 2 or len(rows[0]) < 2 or any(None in row for row in rows):
        raise EvidenceGap("expected separate rectangular cells for every heading and data row")
    lefts = [cell[0] for cell in rows[0]]
    x = lefts + [rows[0][-1][2]]
    y = [row[0][1] for row in rows] + [rows[-1][0][3]]
    for i, row in enumerate(rows):
        if len(row) != len(lefts) or any(cell != (x[j], y[i], x[j+1], y[i+1])
                                         for j, cell in enumerate(row)):
            raise EvidenceGap("merged, shifted or incomplete grid cells require page inspection")
    return x, y


def check_rendering(page):
    # pdfplumber includes invisible glyphs in its text layer. Its bundled PDF
    # interpreter exposes page operators that identify unsuitable text layers.
    from pdfminer.pdfinterp import PDFContentParser
    from pdfminer.pdftypes import resolve1
    from pdfminer.psparser import PSEOF, PSKeyword, PSLiteral

    parser = PDFContentParser(page.page_obj.contents)
    resources = page.page_obj.resources
    previous = None
    while True:
        try:
            _, obj = parser.nextobject()
        except PSEOF:
            break
        if isinstance(obj, PSKeyword):
            if obj.name == b"Tr" and previous != 0:
                raise EvidenceGap("nonstandard text rendering mode on this page; check visible glyphs")
            if obj.name == b"Do" and isinstance(previous, PSLiteral):
                targets = resolve1(resources.get("XObject", {}))
                target = resolve1(targets.get(previous.name))
                subtype = getattr(target.get("Subtype"), "name", None) if target is not None else None
                if subtype != "Image":
                    raise EvidenceGap("page uses a nested drawing; confirm optically which data are visible")
            if obj.name == b"gs" and isinstance(previous, PSLiteral):
                states = resolve1(resources.get("ExtGState", {}))
                state = resolve1(states.get(previous.name))
                if (not isinstance(state, dict) or state.get("ca", 1) != 1 or state.get("CA", 1) != 1
                        or ("SMask" in state and getattr(state["SMask"], "name", None) != "None")):
                    raise EvidenceGap("page uses a transparency setting; verify the visible table")
        previous = obj


def check_geometry(page, table, x, y):
    if page.rotation:
        raise EvidenceGap("rotated page requires visual review")
    if any(overlaps(bounds(image), table.bbox) for image in page.images):
        raise EvidenceGap("image overlaps the selected table; inspect the printed data")
    crop = page.cropbox
    if (table.bbox[0] < crop[0] or table.bbox[1] < crop[1] or
            table.bbox[2] > crop[2] or table.bbox[3] > crop[3]):
        raise EvidenceGap("selected table extends outside the page crop box")
    if any(overlaps(bounds(note), table.bbox) for note in page.annots):
        raise EvidenceGap("PDF annotation overlaps the table; inspect its displayed appearance")
    paint = list(page.rects) + list(page.curves)
    if any(obj.get("fill") and overlaps(bounds(obj), table.bbox) for obj in paint):
        raise EvidenceGap("filled graphic overlaps the selected table; check the visible data")

    for char in page.chars:
        box = bounds(char)
        if not overlaps(box, table.bbox) or char["text"].isspace():
            continue
        a, b, c, d = box
        col = bisect_right(x, (a+c)/2) - 1
        row = bisect_right(y, (b+d)/2) - 1
        if (col < 0 or row < 0 or col >= len(x)-1 or row >= len(y)-1 or
                a < x[col] or c > x[col+1] or b < y[row] or d > y[row+1]):
            raise EvidenceGap("a glyph crosses a grid boundary; cell ownership is uncertain")
        if not char.get("upright") or "\ufffd" in char["text"] or re.search(r"\(cid:\d+\)", char["text"]):
            raise EvidenceGap("unreadable or rotated glyph in the selected table")


def extract(data, page_number, table_number, location):
    try:
        import pdfplumber
    except ImportError as exc:
        raise EvidenceGap("pdfplumber is unavailable; open and compare the selected page visually") from exc
    try:
        with pdfplumber.open(io.BytesIO(data)) as document:
            location["pages"] = len(document.pages)
            if page_number > len(document.pages):
                raise EvidenceGap(f"physical page {page_number} is outside this PDF")
            page = document.pages[page_number-1]
            if not page.chars:
                raise EvidenceGap("page has no extractable characters; inspect a scan or visual original")
            # Use vector edges only, rather than inferring columns from a run of words.
            tables = sorted(page.find_tables({"vertical_strategy": "lines", "horizontal_strategy": "lines",
                                              "snap_tolerance": 1, "join_tolerance": 1,
                                              "intersection_tolerance": 1}),
                            key=lambda t: (t.bbox[1], t.bbox[0]))
            location["tables_detected"] = len(tables)
            if table_number > len(tables):
                raise EvidenceGap("selected ruled table could not be located on this physical page")
            table = tables[table_number-1]
            location["bbox"] = list(table.bbox)
            x, y = require_grid(table)
            check_geometry(page, table, x, y)
            check_rendering(page)
            location["row_bounds"] = [[top, bottom] for top, bottom in zip(y, y[1:])]
            rows = table.extract(x_tolerance=1.5, y_tolerance=2)
            if any(not isinstance(cell, str) or "\n" in cell for row in rows for cell in row):
                raise EvidenceGap("a wrapped or unassigned cell requires visual comparison")
            return rows
    except EvidenceGap:
        raise
    except Exception as exc:
        # PDF readers use several exception classes for malformed or encrypted input.
        raise EvidenceGap(f"PDF page unavailable for extraction ({type(exc).__name__})") from exc


def compare_pdf(source, final, rules, page, table=1):
    if source.suffix.lower() != ".csv" or final.suffix.lower() != ".pdf":
        raise ValueError("supply an independent reference CSV and the final PDF")
    if any(type(v) is not int or v < 1 for v in (page, table)):
        raise ValueError("page and table must be positive integers")
    if source.samefile(final):
        raise ValueError("supply distinct source and final files")
    location = {"physical_page": page, "table_on_page": table}
    def read(data):
        return extract(data, page, table, location)
    result = compare_table_bytes(source.read_bytes(), final.read_bytes(), rules, table, read)
    return {**result, "pdf_location": location, "basis": "selected ruled cells and extracted text"}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("final", type=Path)
    cli.add_argument("rules", type=Path)
    cli.add_argument("--page", type=int, required=True, help="1-based physical PDF page")
    cli.add_argument("--table", type=int, default=1, help="1-based detected table on that page, top to bottom")
    args = cli.parse_args()
    try:
        result = compare_pdf(args.source, args.final, read_json(args.rules), args.page, args.table)
    except (OSError, ValueError, csv.Error) as exc:
        cli.exit(2, f"Cannot compare a PDF table: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(result["status"] != "match")


if __name__ == "__main__":
    raise SystemExit(main())
