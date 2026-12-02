"""Audit visible APA author/date citations in a final paper and optionally check a CSL-JSON catalog."""
import argparse
from pathlib import Path
import re
from collections import Counter

from apa_catalog import reconcile
from apa_document import extract
from apa_pairs import audit
from check_claim_sources import emit_json
from fingerprint_artifact import sha256


def review(path, catalog=None, expected_sha256=None):
    digest = sha256(path)
    summary = {"file": path.name, "sha256": digest}
    if expected_sha256 is not None:
        if not re.fullmatch(r"[0-9a-fA-F]{64}", expected_sha256):
            raise ValueError("expected-sha256 needs all 64 hex digits")
        if digest != expected_sha256.lower():
            return {**summary, "status": "wrong_version", "expected_sha256": expected_sha256}
    extracted = extract(path)
    references = extracted["references"]
    pairings = audit(extracted["body"], references)
    issues = extracted["issues"]
    only_private = (not references and bool(pairings["citations"])
                    and all(row["status"] == "personal_communication" for row in pairings["citations"])
                    and {issue["code"] for issue in issues} == {"reference_heading_missing"})
    if only_private:
        issues = []
    complete = (only_private or bool(references and pairings["citations"])) and not issues and pairings["status"] == "matched"
    result = {**summary, "status": "matched_in_scope" if complete else "needs_review",
              "extraction_issues": issues, "references": references, "pairing": pairings,
              "reference_list_basis": "only personal communications detected" if only_private else "visible reference list",
              "catalog": None, "scope": "Visible author/date citations and recognizable references. "
              "Read ambiguous text, quotations and page images before resolving findings."}
    if catalog and only_private:
        result["catalog"] = {"status": "no_reference_entries_expected", "rows": []}
    elif catalog:
        try:
            if catalog.resolve() == path.resolve() or (catalog.exists() and catalog.samefile(path)):
                raise ValueError("provide the independent CSL-JSON export separately from the final paper")
            prior = sha256(catalog)
            checked = reconcile(references, catalog)
            result["catalog"] = {**checked, "file": catalog.name, "sha256": prior}
            if sha256(catalog) != prior:
                result["catalog"]["status"] = "input_changed"
            if result["catalog"]["status"] != "checked_fields_agree":
                result["status"] = "needs_review"
        except (OSError, ValueError, RecursionError) as exc:
            result["catalog"] = {"status": "unavailable", "error": str(exc)}
            result["status"] = "incomplete"
    if sha256(path) != digest:
        result["status"] = "input_changed"
    return result


def summary_text(result):
    """Give the student a short, actionable list in original document order."""
    lines = [f"{result['file']}  [{result['status']}]"]
    if "pairing" not in result:
        return "\n".join(lines + ["文件指纹与所选版本不同。请先核对文件。"])
    pairing = result["pairing"]
    counts = Counter(c["status"] for c in pairing["citations"])
    lines.append(f"识别到 {len(pairing['citations'])} 处作者年份记录，"
                 f"其中 {counts['matched']} 处与文末配对，{counts['personal_communication']} 处标明私人通信。")
    actions = {
        "year_mismatch": "与候选条目的年份或后缀不一致，请核对实际阅读版本。",
        "ambiguous": "可对应多个条目，请对照作者名单、题名和同年后缀。",
        "possible_group_author": "可能是机构简称。请查首次定义和候选全称。",
        "missing_reference": "在可识别书目中未找到对应条目。请核对名称和文末原文。",
        "unresolved": "请阅读这段原文，确认作者、日期和引文边界。",
    }
    for row in pairing["citations"]:
        if row["status"] in ("matched", "personal_communication"):
            continue
        message = f"{row['location']}  {row['text']} — " + actions.get(row["status"], "请核对该处引文。")
        candidates = []
        for item in row.get("suggestions", []):
            if isinstance(item, dict):
                labels = [str(item[k]) for k in ("location", "year") if item.get(k)]
                authors = item.get("authors")
                if authors:
                    labels.append("、".join(authors) if isinstance(authors, list) else str(authors))
                candidates.append(" ".join(labels))
        candidates.extend(str(v) for v in row.get("matches", []) if v not in candidates)
        lines.append(message + (" 候选：" + "、".join(candidates) if candidates else ""))
    for row in pairing["uncited"]:
        lines.append(f"{row['location']}  未找到对应正文引文，请核对：{row['text']}")
    for issue in [*result["extraction_issues"], *pairing["issues"]]:
        lines.append(f"{issue.get('location', 'document')}  {issue['code']}  {issue.get('detail', '')}")
    catalog = result["catalog"]
    if catalog:
        lines.append(f"独立书目核对  {catalog['status']}")
        for row in catalog.get("rows", []):
            if not row["issues"]:
                continue
            if "title_and_doi_identify_different_records" in row["issues"]:
                detail = "题名与 DOI 指向不同作品。请逐项核对出版记录。"
            else:
                detail = "需核字段 " + ", ".join(row["issues"])
            candidates = "、".join(row.get("candidates", []))
            lines.append(f"{row['location']}  {detail}" + (f"  候选：{candidates}" if candidates else ""))
        if "error" in catalog:
            lines.append(catalog["error"])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--catalog", type=Path)
    parser.add_argument("--expected-sha256")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--output", type=Path, help="write the complete UTF-8 JSON report")
    mode.add_argument("--summary", action="store_true", help="print a short Chinese revision list")
    args = parser.parse_args()
    try:
        result = review(args.file, args.catalog, args.expected_sha256)
        inputs = [args.file, args.catalog] if args.catalog else [args.file]
        if args.summary:
            print(summary_text(result))
        else:
            emit_json(result, args.output, inputs)
    except (OSError, ValueError, RecursionError) as exc:
        parser.exit(2, f"Unable to review citations: {exc}\n")
    return {"matched_in_scope": 0, "needs_review": 1, "wrong_version": 1}.get(result["status"], 2)


if __name__ == "__main__":
    raise SystemExit(main())
