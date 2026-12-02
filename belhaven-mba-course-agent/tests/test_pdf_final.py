import hashlib
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from review_final import review, selected
from test_page_limit import make_pdf


class PdfReviewPlanTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pdf = self.root / "稿件.pdf"
        make_pdf(self.pdf, [["Cover sheet."], ["Independent audit findings."], ["Review the financing decision."]])

    def plan(self, data):
        path = self.root / "plan.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def command(self, *args):
        return subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "review_final.py"),
                               str(self.pdf), *map(str, args)], capture_output=True, encoding="utf-8")

    def test_candidate_pin_prevents_dispatch(self):
        result = review(self.pdf, self.plan({"expected_sha256": "f" * 64}))
        self.assertEqual(result["status"], "wrong_version")
        self.assertEqual(result["checks"], [])

    def test_word_rejects_each_pdf_only_operation(self):
        cases = ({"appearance": {"reference": "reference.pdf"}}, {"page_limit": {"max_pages": 2, "to_end": True}},
                 {"export": {"source": "original.docx"}}, {"tables": [
                     {"source": "data.csv", "rules": "rules.json", "table": 1, "page": 2}]})
        for plan in cases:
            with self.subTest(plan=plan), self.assertRaises(ValueError):
                selected(plan, self.root, self.root / "final.docx")

    def test_pdf_tables_identified_by_physical_page_and_one_based_table(self):
        table = {"source": "case.csv", "rules": "rules.json", "table": 1}
        for bad in (table, {**table, "page": True}, {**table, "page": 0}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                selected({"tables": [bad]}, self.root, self.pdf)
        items = [{**table, "page": 1}, {**table, "page": 2}]
        tasks = selected({"tables": items}, self.root, self.pdf)
        self.assertEqual([t[0] for t in tasks], ["pdf", "page-1-table-1", "page-2-table-1"])
        self.assertEqual(tasks[2][2][-2:], ["--page", "2"])
        with self.assertRaises(ValueError):
            selected({"tables": [items[0], items[0]]}, self.root, self.pdf)

    def test_appearance_reference_cannot_alias_selected_candidate(self):
        plan = self.plan({"appearance": {"reference": self.pdf.name}})
        with self.assertRaises(ValueError):
            review(self.pdf, plan)

    def test_page_limit_needs_one_explicit_body_boundary(self):
        for bad in ({"max_pages": 2}, {"max_pages": 2, "to_end": False, "first_body_page": 2},
                    {"max_pages": 2, "end_heading": "References"}, {"max_pages": 2, "to_end": True,
                     "first_body_page": 1, "end_heading": "References"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                selected({"page_limit": bad}, self.root, self.pdf)

    @unittest.skipUnless(find_spec("pypdf"), "pypdf needed for the default PDF check")
    def test_default_is_pdf_only_and_fingerprint_matches_candidate(self):
        before = hashlib.sha256(self.pdf.read_bytes()).hexdigest()
        run = self.command()
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result["status"], "selected_checks_passed")
        self.assertEqual(result["selected_checks"], ["pdf"])
        self.assertEqual(result["sha256"], before)
        self.assertEqual(result["checks"][0]["evidence"]["sha256"], before)

    @unittest.skipUnless(find_spec("pypdf"), "pypdf needed to count physical pages")
    def test_to_end_counts_body_after_cover_and_exposes_failures(self):
        policy = {"max_pages": 2, "to_end": True, "first_body_page": 2}
        for maximum, decision, code in ((2, "within_limit", 0), (1, "over_limit", 1)):
            with self.subTest(maximum=maximum):
                run = self.command("--plan", self.plan({"page_limit": {**policy, "max_pages": maximum}}))
                self.assertEqual(run.returncode, code, run.stderr)
                page_check = json.loads(run.stdout)["checks"][1]
                self.assertEqual(page_check["status"], decision)
                self.assertEqual(page_check["evidence"]["body_pages"], [2, 3])

    @unittest.skipUnless(find_spec("pypdf"), "pypdf needed for PDF structure check")
    def test_missing_visual_reference_does_not_hide_independent_page_limit_issue(self):
        run = self.command("--plan", self.plan({"page_limit": {"max_pages": 1, "to_end": True, "first_body_page": 2},
                                                "appearance": {"reference": "missing.pdf"}}))
        self.assertEqual(run.returncode, 2, run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result["status"], "incomplete")
        outcomes = {row["name"]: row["outcome"] for row in result["checks"]}
        self.assertEqual(outcomes, {"pdf": "examined", "appearance": "incomplete", "page_limit": "review"})

    @unittest.skipUnless(find_spec("pypdf"), "pypdf needed for PDF structure check")
    def test_stale_page_map_exposes_missing_evidence_and_preserves_structure_result(self):
        path = self.root / "map.json"
        path.write_text(json.dumps({"pdf_sha256": "0"*64, "reviewed_by": "practice", "total_pdf_pages": 3,
                                    "pages": ["excluded", "body", "body"]}), encoding="utf-8")
        report = review(self.pdf, self.plan({"page_limit": {"max_pages": 2, "page_map": path.name}}))
        self.assertEqual(report["status"], "incomplete")
        checks = {item["name"]: item for item in report["checks"]}
        self.assertEqual(checks["pdf"]["outcome"], "examined")
        self.assertIn("SHA-256", checks["page_limit"]["evidence"]["reason"])

    @unittest.skipUnless(all(find_spec(x) for x in ("pypdf", "pypdfium2", "PIL")),
                         "pypdf and renderer required for actual end-to-end comparison")
    def test_stale_reference_pin_is_distinct_from_a_wrong_final_file(self):
        approved = self.root / "approved.pdf"
        approved.write_bytes(self.pdf.read_bytes())
        current = hashlib.sha256(self.pdf.read_bytes()).hexdigest()
        report = review(self.pdf, self.plan({"expected_sha256": current, "appearance": {
            "reference": approved.name, "reference_sha256": "a"*64}}))
        self.assertEqual(report["status"], "needs_review")
        self.assertEqual(report["checks"][1]["status"], "reference_changed")
        self.assertEqual(report["checks"][0]["status"], "clear")


if __name__ == "__main__":
    unittest.main()
