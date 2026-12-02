"""Evidence judgments over a real two-claim local case packet."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from check_claim_sources import report
from fingerprint_artifact import sha256
from review_case_reasoning import assess, make_template


class ReasoningTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.final = self.root / "memo.md"
        self.final.write_text("The hotline reduced incident frequency.\nAn audit committee received the alert.", encoding="utf-8")
        self.plan = self.root / "plan.json"
        notes = [("A", "Hotline calls fell from ten to five."),
                 ("B", "A separate audit found incidents unchanged."),
                 ("C", "The committee minutes record receipt of an alert.")]
        sources = []
        for sid, quote in notes:
            path = self.root / (sid+".txt")
            path.write_text(quote, encoding="utf-8")
            sources.append({"id": sid, "path": path.name, "sha256": sha256(path)})
        claims = [{"id":"C1","draft":{"quote":"The hotline reduced incident frequency."},
                   "evidence":[{"source_id":sid,"quote":quote,"role":"support"} for sid,quote in notes[:2]]},
                  {"id":"C2","draft":{"quote":"An audit committee received the alert."},
                   "evidence":[{"source_id":"C","quote":notes[2][1],"role":"support"}]}]
        self.plan.write_text(json.dumps({"sources":sources,"claims":claims,"final_sha256":sha256(self.final)}),
                             encoding="utf-8")
        self.audit = report(self.final, self.plan)
        self.assertEqual(self.audit["status"], "located")
        self.review = make_template(self.audit)
        self.review["reviewer"] = "local peer reviewer"
        first, second = self.review["claims"]
        first.update(verdict="contradicted", reason="Incident frequency was unchanged in the audit.",
                     revision="The call count fell, while separate incident checks were unchanged.")
        first["readings"][0]["stance"] = "background"
        first["readings"][1]["stance"] = "contradict"
        second.update(verdict="supported", reason="The minutes identify the recipient.")
        second["readings"][0]["stance"] = "support"

    def test_location_alone_cannot_yield_a_semantic_verdict(self):
        result = assess(self.audit, make_template(self.audit))
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["verdict_counts"], {"unassessed":2})

    def test_contrary_finding_valid_even_if_intake_expected_support(self):
        result = assess(self.audit, self.review)
        self.assertEqual(result["status"], "assessed")
        self.assertEqual([r["verdict"] for r in result["claims"]], ["contradicted","supported"])
        self.assertEqual(result["claims"][0]["readings"][1]["source_id"], "B")
        self.assertIn("revision", result["claims"][0])

    def test_mixed_evidence_requires_explanation_even_for_insufficient_verdict(self):
        row = self.review["claims"][0]
        row["verdict"] = "insufficient"
        row["readings"][0]["stance"] = "support"
        self.assertIn("explain_conflict_or_limitation", assess(self.audit, self.review)["claims"][0]["issues"])
        row["reconciliation"] = "The call count concerns reports; the independent audit measured incidents directly."
        self.assertEqual(assess(self.audit, self.review)["claims"][0]["verdict"], "insufficient")

    def test_no_votes_for_an_unsupported_direction(self):
        row = self.review["claims"][0]
        for verdict, issue in (("supported","missing_support"), ("partial","missing_partial_basis"),
                               ("contradicted","missing_counterevidence")):
            for reading in row["readings"]:
                reading["stance"] = "background"
            row["verdict"] = verdict
            self.assertIn(issue, assess(self.audit, self.review)["claims"][0]["issues"])
        row["verdict"] = "insufficient"
        self.assertEqual(assess(self.audit, self.review)["claims"][0]["verdict"], "insufficient")

    def test_limited_support_and_alternative(self):
        row = self.review["claims"][0]
        row.update(verdict="partial", reason="The log establishes a decline in calls only.",
                   competing_explanation="Employees may have reported elsewhere.")
        row["readings"][0]["stance"] = "limit"
        row["readings"][1]["stance"] = "context"  # Deliberate label outside the available stances.
        self.assertIn("reading_unresolved:E2", assess(self.audit, self.review)["claims"][0]["issues"])
        row["readings"][1]["stance"] = "background"
        self.assertEqual(assess(self.audit, self.review)["claims"][0]["verdict"], "partial")

    def test_readings_must_cover_each_declared_excerpt_once(self):
        original = self.review["claims"][0]["readings"]
        for bad in (original[:1], [original[0], original[0]], original + [{"evidence_id":"E9","stance":"limit"}]):
            self.review["claims"][0]["readings"] = bad
            result = assess(self.audit, self.review)
            self.assertEqual(result["claims"][0]["verdict"], "unassessed")
            self.assertEqual(result["claims"][1]["verdict"], "supported")

    def test_source_mutation_keeps_unrelated_claim_review(self):
        (self.root/"B.txt").write_text("The audit did not measure incidents.", encoding="utf-8")
        result = assess(report(self.final, self.plan), self.review)
        self.assertIn("review_binding_changed", result["claims"][0]["issues"])
        self.assertEqual(result["claims"][0]["recorded_verdict"], "contradicted")
        self.assertEqual(result["claims"][1]["verdict"], "supported")

    def test_draft_update_invalidates_both_claims(self):
        self.final.write_text(self.final.read_text(encoding="utf8")+"\nUpdated.", encoding="utf8")
        result = assess(report(self.final, self.plan), self.review)
        self.assertEqual(result["verdict_counts"], {"unassessed":2})
        self.assertTrue(all("review_binding_changed" in c["issues"] for c in result["claims"]))

    def test_editing_reasoning_after_unlocated_source_cannot_approve_a_finding(self):
        (self.root/"A.txt").unlink()
        current = report(self.final, self.plan)
        self.review["claims"][0]["binding_sha256"] = make_template(current)["claims"][0]["binding_sha256"]
        row = assess(current, self.review)["claims"][0]
        self.assertEqual(row["verdict"], "unassessed")
        self.assertIn("source_unverified:E1", row["issues"])

    def test_unknown_and_duplicate_reviews_leave_other_claim_available(self):
        self.review["claims"].extend([deepcopy(self.review["claims"][0]), {"id":"C3"}])
        result = assess(self.audit, self.review)
        self.assertEqual(result["unexpected_ids"], ["C3"])
        self.assertIn("duplicate_review", result["claims"][0]["issues"])
        self.assertEqual(result["claims"][1]["verdict"], "supported")

    def test_framework_is_optional_with_no_rubric_points(self):
        row = self.review["claims"][1]
        row["framework"] = {"criterion":"The duty to disclose material discrepancies"}
        self.assertIn("framework_decision_or_criterion_missing", assess(self.audit, self.review)["claims"][1]["issues"])
        row["framework"].update(decision="Escalate the alert to the audit committee.", stakeholder="Employees.")
        result = assess(self.audit, self.review)
        self.assertEqual(result["status"], "assessed")
        self.assertEqual(result["claims"][1]["framework"], row["framework"])

    def test_same_excerpt_order_is_required_for_attached_readings(self):
        self.audit["claims"][0]["evidence"].reverse()
        result = assess(self.audit, self.review)
        self.assertIn("review_binding_changed", result["claims"][0]["issues"])

    def test_cli_round_trip_and_status_codes(self):
        anchors = self.root/"anchors.json"
        review_file = self.root/"review.json"
        anchors.write_text(json.dumps(self.audit), encoding="utf8")
        command = [sys.executable,"-B","-X","utf8",str(SCRIPTS/"review_case_reasoning.py"),str(anchors)]
        def run(arg):
            return subprocess.run([*command,str(arg)], capture_output=True, encoding="utf8")
        self.assertEqual(json.loads(run("--template").stdout), make_template(self.audit))
        review_file.write_text(json.dumps(self.review), encoding="utf8")
        self.assertEqual(run(review_file).returncode, 0)
        review_file.write_text(json.dumps(make_template(self.audit)), encoding="utf8")
        self.assertEqual(run(review_file).returncode, 1)
        review_file.write_text("{bad", encoding="utf8")
        self.assertEqual(run(review_file).returncode, 2)

    def test_cli_utf8_output_and_preserves_both_input_files(self):
        anchors = self.root/"anchors.json"
        review_file = self.root/"评价.json"
        findings = self.root/"核查.json"
        anchors.write_text(json.dumps(self.audit), encoding="utf8")
        cmd = [sys.executable, "-B", "-X", "utf8", str(SCRIPTS/"review_case_reasoning.py"), str(anchors)]
        def run(*args):
            return subprocess.run([*cmd, *map(str,args)], capture_output=True, encoding="utf8")
        self.assertEqual(run("--template", "--output", review_file).returncode, 0)
        self.assertEqual(json.loads(review_file.read_bytes().decode("utf-8")), make_template(self.audit))
        self.review["reviewer"] = "课程审阅"
        review_file.write_text(json.dumps(self.review, ensure_ascii=False), encoding="utf8")
        proc = run(review_file, "--output", findings)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(findings.read_bytes().decode("utf-8"))["reviewer"], "课程审阅")
        self.assertFalse(proc.stdout)
        for item in (anchors, review_file):
            old = item.read_bytes()
            self.assertEqual(run(review_file, "--output", item).returncode, 2)
            self.assertEqual(item.read_bytes(), old)


if __name__ == "__main__":
    unittest.main()
