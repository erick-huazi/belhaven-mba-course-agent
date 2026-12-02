"""Compare selected columns of a reference CSV against a CSV or native Word table."""
import argparse
import csv
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from verify_citations import read_json


class EvidenceGap(ValueError):
    """The supplied evidence cannot resolve a comparison."""


def tidy(text):
    return " ".join(text.split())


def read_csv(data):
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True))


def read_word(data, number):
    with ZipFile(io.BytesIO(data)) as package:
        if "word/document.xml" not in package.namelist():
            raise ValueError("expected word/document.xml in the DOCX package")
        raw = package.read("word/document.xml")
    document = ET.fromstring(raw)
    for uri in ("http://schemas.openxmlformats.org/wordprocessingml/2006/main",
                "http://purl.oclc.org/ooxml/wordprocessingml/main"):
        w = "{" + uri + "}"
        if document.tag == w + "document":
            break
    else:
        raise EvidenceGap("unsupported Word document namespace")
    tables = document.findall(f"{w}body/{w}tbl")
    if number > len(tables):
        raise EvidenceGap(f"requested table {number}; found {len(tables)} direct body tables")
    table = tables[number - 1]
    # Wrapped rows, tracked edits, merged cells and rendered field values need Word review.
    uncertain = {"hMerge", "vMerge", "gridBefore", "gridAfter", "ins", "del", "moveFrom", "moveTo",
                 "cellIns", "cellDel", "cellMerge", "sdt", "customXml", "subDoc", "fldSimple", "fldChar",
                 "drawing", "object", "pict", "sym", "vanish", "specVanish",
                 "footnoteReference", "endnoteReference", "contentPart", "altChunk"}
    for node in table.iter():
        tag = node.tag.removeprefix(w)
        if tag in uncertain or (tag == "tbl" and node is not table) or tag.endswith("}AlternateContent"):
            raise EvidenceGap(f"table {number} contains unsupported layout or content: {tag}")
        if tag == "gridSpan" and node.get(w + "val") != "1":
            raise EvidenceGap(f"table {number} has a merged cell")
    rows = []
    for row in table.findall(w + "tr"):
        cells = []
        for cell in row.findall(w + "tc"):
            paragraphs = []
            for paragraph in cell.iter(w + "p"):
                words = []
                for token in paragraph.iter():
                    if token.tag == w + "t":
                        words.append(token.text or "")
                    elif token.tag in (w + "br", w + "tab", w + "cr"):
                        words.append(" ")
                    elif token.tag == w + "noBreakHyphen":
                        words.append("\u2011")
                    elif token.tag == w + "softHyphen":
                        words.append("\u00ad")
                paragraphs.append("".join(words))
            cells.append(" ".join(paragraphs))
        rows.append(cells)
    return rows


def validate_rules(rules):
    if not isinstance(rules, dict) or set(rules) - {"key", "columns", "source_sha256", "row_order"}:
        raise ValueError("expected key, columns and optional source_sha256 or row_order")
    key, columns = rules.get("key"), rules.get("columns")
    if not isinstance(key, str) or not key or tidy(key) != key or not isinstance(columns, list) or not columns:
        raise ValueError("provide one key column and at least one data column")
    if rules.get("row_order", "ignore") not in ("ignore", "require"):
        raise ValueError("row_order must be ignore or require")
    if "source_sha256" in rules and (not isinstance(rules["source_sha256"], str)
                                      or not re.fullmatch("[a-fA-F0-9]{64}", rules["source_sha256"])):
        raise ValueError("expected a full SHA-256 digest")
    seen = {key}
    for col in columns:
        if not isinstance(col, dict) or set(col) - {"type", "name", "unit"}:
            raise ValueError("invalid data column")
        name = col.get("name")
        if not isinstance(name, str) or not name or tidy(name) != name or name in seen:
            raise ValueError("column names must be distinct, normalized, nonblank strings")
        seen.add(name)
        if col.get("type") not in ("number", "text"):
            raise ValueError("column type must be number or text")
        if "unit" in col and (col["type"] != "number" or not isinstance(col["unit"], str)
                              or not col["unit"] or tidy(col["unit"]) != col["unit"]):
            raise ValueError("unit must be nonblank text on a numeric column")
    return key, columns


def indexed(rows, key, source):
    if len(rows) < 2:
        raise EvidenceGap(f"{source} lacks headers or data rows")
    headers = [tidy(h) for h in rows[0]]
    if not all(headers) or len(set(headers)) != len(headers) or key not in headers:
        raise EvidenceGap(f"{source} has ambiguous headers or lacks key {key!r}")
    by_key = {}
    for number, row in enumerate(rows[1:], 2):
        if len(row) != len(headers):
            raise EvidenceGap(f"{source} row {number}: expected {len(headers)} cells, found {len(row)}")
        fields = dict(zip(headers, map(tidy, row)))
        identifier = fields[key]
        if not identifier or identifier in by_key:
            raise EvidenceGap(f"{source} row {number}: blank or duplicate key {identifier!r}")
        by_key[identifier] = (number, fields)
    return by_key, headers


def cell_value(text, col):
    if not text:
        raise EvidenceGap("empty cell")
    if col["type"] == "text":
        return text
    if col["unit"] == "%" and text.endswith("%"):
        text = text[:-1].strip()
    if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)", text):
        raise EvidenceGap("expected a plain decimal in the declared header unit")
    return Decimal(text)


def compare_table_bytes(original, final, rules, table, extract):
    """Apply one set of row, column and unit rules after format-specific extraction."""
    key, columns = validate_rules(rules)
    report = {"status": "needs_review", "key": key, "selected_columns": [c["name"] for c in columns],
              "source_sha256": hashlib.sha256(original).hexdigest(), "final_sha256": hashlib.sha256(final).hexdigest(),
              "table": table, "missing_rows": [], "extra_rows": [], "changed_cells": [], "unresolved": [],
              "row_order_changed": None, "compared_cells": 0}
    issues = report["unresolved"]
    if "source_sha256" in rules and rules["source_sha256"].lower() != report["source_sha256"]:
        issues.append({"reason": "reference CSV changed since review"})
        return report
    try:
        left, left_headers = indexed(read_csv(original), key, "reference")
        data = extract(final)
        right, right_headers = indexed(data, key, "final")
    except EvidenceGap as exc:
        issues.append({"reason": str(exc)})
        return report
    report["missing_rows"] = [k for k in left if k not in right]
    report["extra_rows"] = [k for k in right if k not in left]
    common = [k for k in left if k in right]
    report["row_order_changed"] = common != [k for k in right if k in left]
    report["reference_headers"], report["final_headers"] = left_headers, right_headers
    for col in columns:
        name, unit = col["name"], col.get("unit")
        if name not in left_headers or name not in right_headers:
            issues.append({"column": name, "reason": "required header missing or renamed; verify metric and unit"})
            continue
        if col["type"] == "number" and (not unit or not name.endswith(f" ({unit})")):
            issues.append({"column": name, "reason": "numeric unit must be explicit in both column headers"})
            continue
        for ident in common:
            lnum, lrow = left[ident]
            rnum, rrow = right[ident]
            cell = {"key": ident, "column": name, "source_row": lnum, "final_row": rnum,
                    "source_value": lrow[name], "final_value": rrow[name]}
            try:
                expected, actual = cell_value(lrow[name], col), cell_value(rrow[name], col)
            except EvidenceGap as exc:
                issues.append({**cell, "reason": str(exc)})
                continue
            report["compared_cells"] += 1
            if expected != actual:
                report["changed_cells"].append(cell)
    order_difference = report["row_order_changed"] and rules.get("row_order") == "require"
    if report["missing_rows"] or report["extra_rows"] or report["changed_cells"] or order_difference:
        report["status"] = "different"
    elif not issues:
        report["status"] = "match"
    return report


def compare(source_path, final_path, rules, table=1):
    if type(table) is not int or table < 1:
        raise ValueError("table must be a positive integer")
    source_kind, final_kind = source_path.suffix.lower(), final_path.suffix.lower()
    if source_kind != ".csv" or final_kind not in (".csv", ".docx") or (final_kind == ".csv" and table != 1):
        raise ValueError("expected reference CSV and a DOCX or CSV final; CSV supports only table 1")
    if source_path.samefile(final_path):
        raise ValueError("provide a separate source and final file")
    extract = (lambda data: read_word(data, table)) if final_kind == ".docx" else read_csv
    return compare_table_bytes(source_path.read_bytes(), final_path.read_bytes(), rules, table, extract)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("final", type=Path)
    cli.add_argument("rules", type=Path)
    cli.add_argument("--table", type=int, default=1, help="1-based direct body table in a DOCX")
    args = cli.parse_args()
    try:
        result = compare(args.source, args.final, read_json(args.rules), args.table)
    except (OSError, ValueError, BadZipFile, ET.ParseError, csv.Error) as exc:
        cli.exit(2, f"Cannot compare table: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(result["status"] != "match")


if __name__ == "__main__":
    raise SystemExit(main())
