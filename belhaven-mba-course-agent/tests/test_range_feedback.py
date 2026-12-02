import copy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from demo_range_review import exercise
from grade_rubric import compare_with_reference, review_from_reference
from rubric_bounds import possible_total
from rubric_feedback import feedback_text, write_feedback
from rubric_passages import check_draft


class RangeFeedbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.output = Path(cls.folder.name) / "student-feedback.md"
        cls.reports = exercise(cls.output)

    def test_partial_total_reflects_both_endpoints(self):
        report = self.reports["level_only"]
        self.assertIsNone(report["aggregate"])
        self.assertEqual(report["possible_points"], {"lower": "6.25", "upper": "8.5",
                         "lower_inclusive": False, "upper_inclusive": True, "maximum": "10"})
        self.assertEqual(report["criteria"][0]["next_level"]["id"], "explain")
        self.assertEqual([p["status"] for p in report["draft"]["passages"]], ["located", "located"])
        self.assertEqual(self.reports["selected_endpoint"]["aggregate"]["earned_points"], 8.5)
        self.assertIsNone(self.reports["other_endpoint"]["aggregate"])
        self.assertNotIn("possible_points", self.reports["other_endpoint"])

    def test_feedback_contains_real_quotes_and_next_teacher_descriptor(self):
        text = self.output.read_text(encoding="utf-8")
        self.assertIn("(6.25, 8.5]", text)
        self.assertIn("75% to 90%", text)
        self.assertIn("Identify a competing explanation", text)
        self.assertIn("stockout logs", text)
        self.assertIn("第 2 行", text)
        with self.assertRaises(FileExistsError):
            write_feedback(self.reports["selected_endpoint"], self.output)
        self.assertEqual(self.output.read_text(encoding="utf-8"), text)

    def test_decimal_sum_with_two_noninteger_boundaries(self):
        def selected(lo, hi, closed):
            return {"status": "level_only", "weight": 1, "score_interval":
                    {"lower": lo, "upper": hi, "lower_inclusive": closed, "upper_inclusive": True}}
        result = possible_total([selected(0.1, 0.4, False), selected(0.2, 0.3, True)])
        self.assertEqual((result["lower"], result["upper"]), ("0.3", "0.7"))
        self.assertFalse(result["lower_inclusive"])
        result = possible_total([selected(0, 0, True), {"status": "assessed", "weight": 1, "earned_points": 1}])
        self.assertEqual((result["lower"], result["upper"], result["lower_inclusive"]), ("1", "1", True))

    def test_changed_draft_suppresses_previously_located_ranges(self):
        report = copy.deepcopy(self.reports["level_only"])
        path = Path(self.folder.name) / "changed.txt"
        path.write_text("Different final draft.", encoding="utf-8")
        check_draft(report, {"final_sha256": "1" * 64}, path)
        self.assertNotIn("possible_points", report)
        self.assertIsNone(report["aggregate"])
        self.assertNotIn("(6.25, 8.5]", feedback_text(report))
        self.assertNotIn("建议修改", feedback_text(report))

    def test_percentage_row_combines_using_decimal_input_values(self):
        mixed = [{"status": "assessed", "weight": 3, "fraction": 0.1, "earned_points": 3 * 0.1},
                 {"status": "level_only", "weight": 1, "score_interval":
                  {"lower": 0.2, "upper": 1, "lower_inclusive": False, "upper_inclusive": True}}]
        limits = possible_total(mixed)
        self.assertEqual((limits["lower"], limits["upper"]), ("0.5", "1.3"))

    def test_exact_report_does_not_show_binary_float_artifacts(self):
        teacher = {"rubric": {"title": "Practice case", "source": {"location": "practice.txt",
                              "detail": "two criteria"}}, "criteria": [
                  {"id": "a", "description": "Case", "points": 3},
                  {"id": "b", "description": "Decision", "points": 1}]}
        template = review_from_reference(teacher)
        review = copy.deepcopy(template)
        for row, fraction in zip(review["criteria"], [0.1, 0.2]):
            row["judgment"] = {"status": "assessed", "fraction": fraction, "reviewer": "Reviewer",
                               "reason": "Practice judgment", "evidence": [{"location": "draft", "detail": "Finding"}]}
        report = compare_with_reference(review, template)
        self.assertEqual(report["criteria"][0]["earned_points"], 0.3)
        self.assertEqual(report["aggregate"]["earned_points"], 0.5)

    def test_missing_quote_for_level_only_row_suppresses_interval(self):
        path = Path(self.folder.name) / "draft.txt"
        path.write_text("The decision still stands.", encoding="utf-8")
        report = copy.deepcopy(self.reports["level_only"])
        review = {"criteria": [{"id": ident, "judgment": {"evidence": [{"quote": q}]}}
                               for ident, q in (("analysis", "A missing sentence."),
                                                ("decision", "The decision still stands."))]}
        check_draft(report, review, path)
        self.assertNotIn("possible_points", report)
        self.assertEqual(report["criteria"][0]["draft_evidence_status"], "needs_review")
        self.assertEqual(report["criteria"][1]["draft_evidence_status"], "located")
