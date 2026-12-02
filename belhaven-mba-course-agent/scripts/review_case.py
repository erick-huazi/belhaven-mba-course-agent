"""Review a case memo against its sources, optional judgments and stratified counts."""
import argparse
import csv
import json
from pathlib import Path

from check_claim_sources import report as locate_claims
from check_case_rates import COLUMNS, compare as compare_rates
from fingerprint_artifact import sha256
from review_case_reasoning import assess
from review_final import fields, reference
from verify_citations import read_json


def rate_check(root, entry, claims):
    fields(entry, ("claim_id", "table", "before", "after", "expect", "groups", "columns", "expected_sha256"),
           ("claim_id", "table", "before", "after", "expect"))
    cid = entry["claim_id"]
    if not isinstance(cid, str) or cid not in claims:
        raise ValueError("rate claim_id must identify a claim in the inventory")
    if entry["expect"] is None:
        raise ValueError("supply the interpretation of the claim that the counts should test")
    table = reference(root, entry, "table")
    data = compare_rates(table, entry["before"], entry["after"], columns=entry.get("columns", COLUMNS),
                         groups=entry.get("groups", []), expect=entry["expect"],
                         expected_sha256=entry.get("expected_sha256"))
    draft_located = claims[cid]["draft"]["status"] == "located"
    return {"claim_id": cid, "draft_located": draft_located,
            "status": data["status"] if draft_located else "claim_passage_unverified", "calculation": data}


def review(final, plan_path):
    start = sha256(final), sha256(plan_path)
    plan = read_json(plan_path)
    fields(plan, ("inventory", "judgments", "rates"), ("inventory",))
    root = plan_path.parent
    anchors = locate_claims(final, reference(root, plan, "inventory"))
    claims = {r["id"]: r for r in anchors["claims"]}
    checks = []
    rates = plan.get("rates", [])
    if not isinstance(rates, list):
        raise ValueError("rates must be a list")
    for entry in rates:
        try:
            checks.append(rate_check(root, entry, claims))
        except (OSError, ValueError, csv.Error) as exc:
            checks.append({"status": "incomplete", "error": str(exc),
                           "claim_id": entry.get("claim_id") if isinstance(entry, dict) else None})
    result = {"file": final.name, "sha256": start[0], "plan_sha256": start[1], "anchors": anchors,
              "rates": checks, "reasoning": None, "reviewer_findings": [],
              "scope": "Mapped claims in this draft; each rate expectation is a supplied interpretation. "
                       "Assessments are attributed to the named reviewer."}
    if "judgments" in plan:
        try:
            record = read_json(reference(root, plan, "judgments"))
            judged = assess(anchors, record)
            result["reasoning"] = judged
            result["reviewer_findings"] = [r["id"] for r in judged["claims"]
                                            if r.get("status") == "assessed"
                                            and r.get("verdict") in {"partial", "insufficient", "contradicted"}]
        except (OSError, ValueError, RecursionError) as exc:
            result["reasoning"] = {"status": "incomplete", "error": str(exc)}
    reasoning = result["reasoning"]
    if start != (sha256(final), sha256(plan_path)):
        status = "input_changed"
    elif any(r["status"] == "incomplete" for r in checks) or (reasoning and reasoning["status"] == "incomplete"):
        status = "incomplete"
    elif (anchors["status"] != "located" or any(r["status"] != "claim_matches_counts" for r in checks)
          or (reasoning and reasoning["status"] != "assessed") or result["reviewer_findings"]):
        status = "needs_review"
    else:
        status = "assessed" if reasoning else "mapped_only"
    return {**result, "status": status}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("final", type=Path)
    parser.add_argument("plan", type=Path)
    args = parser.parse_args()
    try:
        result = review(args.final, args.plan)
    except (OSError, TypeError, ValueError, RecursionError) as exc:
        parser.exit(2, f"Cannot review case: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {"mapped_only": 0, "assessed": 0, "needs_review": 1}.get(result["status"], 2)


if __name__ == "__main__":
    raise SystemExit(main())
