"""Generate and exercise a synthetic before/after case memo with traceable evidence."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from check_claim_sources import report
from demo_final_review import paragraph, write_json, write_word_body
from fingerprint_artifact import sha256
from review_case import review
from review_case_reasoning import make_template

COUNTS = """period,group,events,total
before,Routine,60,80
before,Complex,5,20
after,Routine,16,20
after,Complex,24,80
"""
RESULT = "Routine rose from 60/80 to 16/20, and Complex rose from 5/20 to 24/80."
LIMIT = "The platform and the routing rule both changed during the same week."


def examples(root):
    table = root / "queues.csv"
    table.write_text(COUNTS, encoding="utf-8")
    log = root / "operations.txt"
    log.write_text("The on-time rate for all work fell. " + RESULT + "\n" + LIMIT +
                   " No comparison site or order-level exposure data were available.", encoding="utf-8")
    for label in ("initial", "revised"):
        weak = label == "initial"
        performance = "Both queues declined." if weak else "Both queues improved their on-time rates."
        cause = ("The platform caused the decline." if weak else
                 "These records cannot isolate the platform's effect.")
        action = ("Withdraw the platform." if weak else
                  "Overall punctuality fell from 65% to 40%. Report both queue rates to the board. Before reversing the rollout, "
                  "compare jobs of similar complexity under each routing rule with and without the platform.")
        doc = root / f"{label}.docx"
        write_word_body(doc, paragraph(performance) + paragraph(cause) + paragraph(action))
        claims = [
            {"id": "queues", "draft": {"quote": performance}, "evidence": [
             {"source_id": "log", "role": "contradict" if weak else "support", "quote": RESULT}]},
            {"id": "attribution", "draft": {"quote": cause}, "evidence": [
             {"source_id": "log", "role": "qualify" if weak else "support", "quote": LIMIT}]},
        ]
        inventory = write_json(root, label + "-claims.json", {"final_sha256": sha256(doc),
                               "sources": [{"id": "log", "path": log.name, "sha256": sha256(log)}], "claims": claims})
        audit = report(doc, inventory)
        form = make_template(audit)
        form["reviewer"] = "Synthetic example reviewer"
        rate_row, cause_row = form["claims"]
        rate_row.update(verdict="contradicted" if weak else "supported",
                        reason="Both observed denominators changed, and each queue's on-time fraction rose.")
        rate_row["readings"][0]["stance"] = "contradict" if weak else "support"
        cause_row.update(verdict="insufficient" if weak else "supported",
                         reason="The log records simultaneous changes and no comparison site.")
        cause_row["readings"][0]["stance"] = "limit" if weak else "support"
        cause_row["competing_explanation"] = "The change in routing could alter the mix of complex jobs."
        if not weak:
            cause_row["framework"] = {"criterion": "Duty to give stakeholders an accurate account",
                                      "decision": "Report queue and overall outcomes together."}
        notes = write_json(root, label + "-judgments.json", form)
        spec = {"inventory": inventory.name, "judgments": notes.name, "rates": [
            {"claim_id": "queues", "table": table.name, "before": "before", "after": "after",
             "groups": ["Routine", "Complex"], "expect": "all_down" if weak else "all_up",
             "expected_sha256": sha256(table)}]}
        plan = write_json(root, label + "-plan.json", spec)
        write_json(root, label + "-final.json", {"expected_sha256": sha256(doc), "case": {"plan": plan.name}})


def exercise(root):
    examples(root)
    for label, expected in (("initial", "needs_review"), ("revised", "assessed")):
        result = review(root / (label + ".docx"), root / (label + "-plan.json"))
        if result["status"] != expected:
            raise ValueError(result)
        data = result["rates"][0]["calculation"]
        print(f"{label}: {result['status']}, {data['status']}, "
              f"overall {data['pooled_change_pp']} pp, within {data['within_at_before_weights_pp']} pp, "
              f"mix {data['mix_remainder_pp']} pp, reviewer findings {result['reviewer_findings']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--examples", type=Path, help="create a new directory and keep the generated files")
    args = parser.parse_args()
    if args.examples:
        args.examples.mkdir(parents=True, exist_ok=False)
        exercise(args.examples)
    else:
        with TemporaryDirectory() as folder:
            exercise(Path(folder))


if __name__ == "__main__":
    main()
