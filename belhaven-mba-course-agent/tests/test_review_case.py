import json
from importlib.util import find_spec
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import review_case
import review_final
from demo_case_analysis import examples
from demo_final_review import write_json
from fingerprint_artifact import sha256


class IntegratedCaseTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        examples(self.root)

    def read(self, name):
        return json.loads((self.root / name).read_text(encoding="utf-8"))

    def run_case(self, **overrides):
        plan = self.read("revised-plan.json")
        path = write_json(self.root, "custom.json", {**plan, **overrides})
        return review_case.review(self.root / "revised.docx", path)

    def test_same_quotes_can_be_found_in_a_poorly_reasoned_argument(self):
        path = self.root / "initial.docx"
        plan = self.root / "initial-plan.json"
        result = review_case.review(path, plan)
        self.assertEqual(result["anchors"]["semantic_support"], "not_assessed")
        self.assertEqual(result["anchors"]["status"], "located")
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["reviewer_findings"], ["queues", "attribution"])
        self.assertEqual(result["rates"][0]["status"], "claim_conflicts_with_counts")

    def test_no_review_returns_only_a_map(self):
        path = write_json(self.root, "only.json", {"inventory": "initial-claims.json"})
        result = review_case.review(self.root / "initial.docx", path)
        self.assertEqual(result["status"], "mapped_only")
        self.assertIsNone(result["reasoning"])

    def test_wrong_claim_and_missing_csv_do_not_hide_good_evidence(self):
        row = self.read("revised-plan.json")["rates"][0]
        result = self.run_case(rates=[dict(row, claim_id="not-in-draft"), dict(row, table="absent.csv"), row])
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual([r["status"] for r in result["rates"]],
                         ["incomplete", "incomplete", "claim_matches_counts"])
        self.assertEqual(result["reasoning"]["status"], "assessed")

    def test_stale_table_keeps_readings_but_not_positive_overall_status(self):
        table = self.root / "queues.csv"
        table.write_bytes(table.read_bytes().replace(b"24,80", b"48,80"))
        result = self.run_case()
        self.assertEqual(result["rates"][0]["status"], "wrong_version")
        self.assertEqual(result["status"], "needs_review")

    def test_review_from_previous_draft_does_not_certify_new_version(self):
        result = self.run_case(judgments="initial-judgments.json")
        self.assertEqual(result["status"], "needs_review")
        self.assertTrue(all("review_binding_changed" in r["issues"] for r in result["reasoning"]["claims"]))

    def test_numerical_conflict_stands_even_if_reviewer_marks_supported(self):
        row = self.read("revised-plan.json")["rates"][0]
        result = self.run_case(rates=[dict(row, expect="all_down")])
        self.assertEqual(result["reasoning"]["status"], "assessed")
        self.assertEqual(result["status"], "needs_review")

    def test_real_word_review_entrypoint(self):
        for label, overall, case in (("initial", "needs_review", "needs_review"),
                                     ("revised", "selected_checks_passed", "assessed")):
            with self.subTest(label=label):
                result = review_final.review(self.root / (label + ".docx"), self.root / (label + "-final.json"))
                self.assertEqual(result["status"], overall, result)
                checks = {r["name"]: r for r in result["checks"]}
                self.assertEqual(checks["case"]["status"], case)
                self.assertEqual(checks["case"]["evidence"]["sha256"], result["sha256"])

    @unittest.skipUnless(find_spec("reportlab") and find_spec("pypdf"), "optional PDF libraries")
    def test_pdf_review_uses_pdf_fingerprint_and_pdf_claim_location(self):
        from reportlab.pdfgen.canvas import Canvas
        pdf = self.root / "memo.pdf"
        paper = Canvas(str(pdf))
        inventory = self.read("revised-claims.json")
        for index, row in enumerate(inventory["claims"]):
            paper.drawString(36, 720 - index * 30, row["draft"]["quote"])
        paper.save()
        inventory["final_sha256"] = sha256(pdf)
        write_json(self.root, "pdf-claims.json", inventory)
        write_json(self.root, "pdf-case.json", {"inventory": "pdf-claims.json"})
        plan = write_json(self.root, "pdf-final.json", {"case": {"plan": "pdf-case.json"}})
        result = review_final.review(pdf, plan)
        case = next(check for check in result["checks"] if check["name"] == "case")
        self.assertEqual(case["status"], "mapped_only", case)
        self.assertEqual(case["evidence"]["anchors"]["final_sha256"], sha256(pdf))
        self.assertEqual(case["evidence"]["anchors"]["claims"][0]["draft"]["location"]["physical_page"], 1)


if __name__ == "__main__":
    unittest.main()
