"""Locate a reviewer's selected evidence in the actual assignment draft."""
import re
from xml.etree import ElementTree
from zipfile import BadZipFile

from check_requirement_coverage import body_range, locate, read_body
from fingerprint_artifact import sha256


def check_draft(report, review, draft_path):
    """Add text locations to an aligned rubric report; retain other review issues."""
    digest = sha256(draft_path)
    expected = review.get("final_sha256")
    if expected is not None and (not isinstance(expected, str) or
                                 not re.fullmatch(r"[a-fA-F0-9]{64}", expected)):
        raise ValueError("final_sha256 requires a 64-character SHA-256")
    draft = {"file": draft_path.name, "sha256": digest, "binding": "observed_only",
             "passages": [], "meaning": "reviewer_judgment"}
    report["draft"] = draft
    if expected is not None:
        draft["binding"] = "matched" if expected.lower() == digest else "changed"
    if draft["binding"] == "changed":
        for row in report.get("criteria", []):
            row.pop("draft_evidence_status", None)
        report["issues"].append({"code": "reviewed_draft_changed"})
    elif report.get("criteria"):
        try:
            pages, draft["reader"] = read_body(draft_path)
        except (BadZipFile, ElementTree.ParseError) as exc:
            raise ValueError("could not read the assignment document") from exc
        is_pdf = draft_path.suffix.lower() == ".pdf"
        bounds = body_range(review.get("body_range"), pages, is_pdf)
        if bounds is not None:
            draft["body_range"] = {"pages" if is_pdf else "lines": bounds}
        source = {row["id"].strip(): row for row in review["criteria"]}
        for criterion in report["criteria"]:
            if criterion["status"] not in ("assessed", "level_only"):
                continue
            ident = criterion["id"]
            criterion["draft_evidence_status"] = "located"
            for index, item in enumerate(source[ident]["judgment"]["evidence"], 1):
                bound = item.get("binding", {})
                if bound and bound["sha256"].lower() != digest:
                    result = {"status": "different_file"}
                else:
                    result = locate(item, pages, is_pdf, bounds)
                draft["passages"].append({"id": ident, "evidence": index,
                                          "quote": item.get("quote"), **result})
                if result["status"] != "located":
                    criterion["draft_evidence_status"] = "needs_review"
                    report["issues"].append({"code": "draft_passage_" + result["status"],
                                             "id": ident, "evidence": index})
        if sha256(draft_path) != digest:
            draft.update(binding="changed_during_read", passages=[])
            for criterion in report["criteria"]:
                if "draft_evidence_status" in criterion:
                    criterion["draft_evidence_status"] = "needs_review"
            report["issues"].append({"code": "reviewed_draft_changed"})
    if report["issues"]:
        report.update(status="needs_review", complete=False, aggregate=None)
        if any(issue["code"] != "range_points_pending" for issue in report["issues"]):
            report.pop("possible_points", None)
    return report
