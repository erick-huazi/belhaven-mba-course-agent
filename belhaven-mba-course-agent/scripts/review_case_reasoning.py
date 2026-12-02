"""Check a reviewer's claim-level reasoning against a previously located evidence packet."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from check_claim_sources import emit_json
from verify_citations import read_json

VERDICTS = {"supported", "partial", "contradicted", "insufficient", "unassessed"}
STANCES = {"support", "limit", "contradict", "background", "unresolved", "unassessed"}
DETAILS = ("reason", "revision", "competing_explanation", "reconciliation")
FRAMEWORK = {"criterion", "decision", "stakeholder", "tradeoff"}
PIN = re.compile(r"[0-9a-fA-F]{64}")


def indexed(rows, key):
    if not isinstance(rows, list):
        raise ValueError("expected a list of records")
    result = {}
    for row in rows:
        value = row.get(key) if isinstance(row, dict) else None
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"expected nonempty {key}")
        if value in result:
            raise ValueError(f"duplicate {key}: {value}")
        result[value] = row
    return result


def packet_rows(audit):
    if not isinstance(audit, dict) or "final_sha256" not in audit:
        raise ValueError("use the JSON report from check_claim_sources.py")
    claims = indexed(audit.get("claims"), "id")
    sources = indexed(audit.get("sources"), "id")
    if not claims:
        raise ValueError("expected at least one inventoried claim")
    for identifier, claim in claims.items():
        draft = claim.get("draft")
        if not isinstance(draft, dict) or not isinstance(draft.get("quote"), str):
            raise ValueError(f"{identifier}: expected a draft excerpt")
        excerpts = indexed(claim.get("evidence"), "evidence_id")
        relevant = {}
        gaps = []
        if claim.get("status") != "located" or draft.get("status") != "located":
            gaps.append("claim_or_source_not_located")
        for eid, excerpt in excerpts.items():
            sid = excerpt.get("source_id")
            if not isinstance(sid, str) or not sid.strip():
                raise ValueError(f"{identifier}/{eid}: missing source_id")
            source = sources.get(sid)
            relevant[sid] = source
            if (not source or source.get("status") != "available" or excerpt.get("status") != "located"
                    or not valid_pin(source.get("sha256"))
                    or source["sha256"].lower() != str(source.get("expected_sha256", "")).lower()):
                gaps.append(f"source_unverified:{eid}")
        final = audit.get("final")
        if (not valid_pin(audit["final_sha256"]) or not isinstance(final, dict)
                or final.get("status") != "available" or final.get("sha256") != audit["final_sha256"]
                or str(final.get("expected_sha256", "")).lower() != audit["final_sha256"].lower()):
            gaps.append("draft_hash_unavailable")
        # The raw plan hash would invalidate unrelated claims. Bind this claim and just its sources.
        payload = {"version": 1, "final_sha256": audit["final_sha256"], "claim": claim, "sources": relevant}
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
        yield identifier, excerpts, sha256(encoded.encode("ascii")).hexdigest(), gaps


def valid_pin(value):
    return isinstance(value, str) and PIN.fullmatch(value) is not None


def make_template(audit):
    rows = []
    for identifier, excerpts, binding, _ in packet_rows(audit):
        rows.append({"id": identifier, "binding_sha256": binding, "verdict": "unassessed", "reason": "",
                     "readings": [{"evidence_id": eid, "stance": "unassessed"} for eid in excerpts]})
    return {"reviewer": "", "claims": rows}


def optional_text(row, name):
    value = row.get(name, "")
    if not isinstance(value, str):
        raise ValueError(f"{name} must be text")
    return value


def validate_decision(verdict, stances, reconciliation):
    issues = []
    if verdict not in VERDICTS:
        return ["invalid_verdict"]
    if verdict == "unassessed":
        return ["no_verdict"]
    if verdict == "supported" and "support" not in stances:
        issues.append("missing_support")
    if verdict == "partial" and not stances.intersection({"support", "limit"}):
        issues.append("missing_partial_basis")
    if verdict == "contradicted" and "contradict" not in stances:
        issues.append("missing_counterevidence")
    mixed = {"support", "contradict"} <= stances
    if (mixed or (verdict == "supported" and "limit" in stances)) and not reconciliation.strip():
        issues.append("explain_conflict_or_limitation")
    return issues


def assess_row(row, identifier, binding, excerpts, gaps, reviewer):
    issues = list(gaps)
    verdict = optional_text(row, "verdict")
    details = {k: optional_text(row, k) for k in DETAILS if k in row}
    if row.keys() - (set(DETAILS) | {"id", "binding_sha256", "readings", "verdict", "framework"}):
        raise ValueError("unexpected field on a claim review")
    if row.get("binding_sha256") != binding:
        issues.append("review_binding_changed")
    if not reviewer.strip():
        issues.append("reviewer_missing")
    if not details.get("reason", "").strip():
        issues.append("reason_missing")
    readings = indexed(row.get("readings"), "evidence_id")
    if set(readings) != set(excerpts):
        issues.append("evidence_set_changed")
    evidence_notes = []
    stances = set()
    for eid, item in readings.items():
        if item.keys() - {"evidence_id", "stance", "note"}:
            raise ValueError(f"{eid}: unexpected evidence reading field")
        stance = optional_text(item, "stance")
        if stance not in STANCES or stance in {"unresolved", "unassessed"}:
            issues.append(f"reading_unresolved:{eid}")
        stances.add(stance)
        evidence_notes.append({"evidence_id": eid, "source_id": excerpts.get(eid, {}).get("source_id"),
                               "stance": stance, "note": optional_text(item, "note")})
    issues.extend(validate_decision(verdict, stances, details.get("reconciliation", "")))
    if "framework" in row:
        frame = row["framework"]
        if not isinstance(frame, dict) or frame.keys() - FRAMEWORK:
            raise ValueError("invalid framework assessment")
        details["framework"] = {k: optional_text(frame, k) for k in frame}
        if any(not optional_text(frame, k).strip() for k in ("criterion", "decision")):
            issues.append("framework_decision_or_criterion_missing")
    return {"id": identifier, "status": "needs_review" if issues else "assessed",
            "verdict": "unassessed" if issues else verdict, "recorded_verdict": verdict,
            "issues": issues, "readings": evidence_notes, **details}


def assess(audit, review):
    if not isinstance(review, dict) or review.keys() != {"claims", "reviewer"}:
        raise ValueError("review expects reviewer and claims")
    reviewer = optional_text(review, "reviewer")
    rows = review["claims"]
    if not isinstance(rows, list):
        raise ValueError("review claims must be a list")
    by_id = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"].strip():
            raise ValueError("each review entry needs a claim ID")
        by_id.setdefault(row["id"], []).append(row)

    decisions = []
    for identifier, excerpts, binding, gaps in packet_rows(audit):
        matches = by_id.pop(identifier, [])
        if len(matches) == 1:
            try:
                decisions.append(assess_row(matches[0], identifier, binding, excerpts, gaps, reviewer))
                continue
            except ValueError as err:
                issue = str(err)
        else:
            issue = "duplicate_review" if matches else "review_missing"
        decisions.append({"id": identifier, "status": "needs_review", "verdict": "unassessed",
                          "issues": [*gaps, issue]})

    finished = not by_id and all(d["status"] == "assessed" for d in decisions)
    return {"status": "assessed" if finished else "needs_review", "reviewer": reviewer,
            "claims": decisions, "unexpected_ids": sorted(by_id),
            "verdict_counts": dict(Counter(d["verdict"] for d in decisions)),
            "basis": "Recorded reviewer judgments on inventoried claims in the supplied anchor report."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--template", action="store_true")
    action.add_argument("review", type=Path, nargs="?")
    parser.add_argument("--output", type=Path, help="write UTF-8 JSON to this file instead of stdout")
    args = parser.parse_args()
    try:
        audit = read_json(args.audit)
        result = make_template(audit) if args.template else assess(audit, read_json(args.review))
        inputs = [args.audit] if args.template else [args.audit, args.review]
        emit_json(result, args.output, inputs)
    except (ValueError, OSError, RecursionError) as err:
        parser.exit(2, f"Cannot check reasoning review: {err}\n")
    return 0 if args.template or result["status"] == "assessed" else 1


if __name__ == "__main__":
    sys.exit(main())
