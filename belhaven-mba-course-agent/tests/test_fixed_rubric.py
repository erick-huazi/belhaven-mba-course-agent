"""Grade synthetic teacher levels through the public JSON CLI."""
import copy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


CLI = Path(__file__).resolve().parents[1] / "scripts" / "grade_rubric.py"


class FixedRubricTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.levels = [
            {"id": "full", "description": "Weighs competing explanations", "points": 3},
            {"id": "partial", "description": "Interprets the result", "points": 2,
             "long_description": "Discusses the change but does not test an alternative cause."},
            {"id": "none", "description": "No interpretation", "points": 0}]
        self.source = {
            "rubric": {"title": "Pilot memo", "source": {"location": "practice handout", "detail": "Appendix A"}},
            "criteria": [{"id": "analysis", "description": "Interpretation", "points": 3,
                          "long_description": "Interpret the pilot and test an alternative explanation.",
                          "ratings": self.levels},
                         {"id": "math", "description": "Calculation", "points": 2}]}
        self.judgment = {"status": "assessed", "reviewer": "Self-review", "reason": "No control group identified.",
                         "evidence": [{"location": "memo, paragraph 1", "detail": "Orders rose during the pilot."}]}
        self.review = self.template()
        self.review["criteria"][0]["judgment"] = dict(self.judgment, rating_id="partial")
        self.review["criteria"][1]["judgment"] = dict(self.judgment, fraction=1)

    def call(self, *args, status=0):
        proc = subprocess.run([sys.executable, "-X", "utf8", "-B", str(CLI), *args], cwd=self.root,
                              capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(proc.returncode, status, proc.stderr + proc.stdout)
        return json.loads(proc.stdout) if proc.stdout.strip() else proc.stderr

    def template(self, status=0):
        (self.root / "teacher.json").write_text(json.dumps(self.source), encoding="utf-8")
        return self.call("--template", "--against", "teacher.json", status=status)

    def check(self, status=0):
        (self.root / "review.json").write_text(json.dumps(self.review), encoding="utf-8")
        return self.call("review.json", "--against", "teacher.json", status=status)

    def test_fraction_derived_from_level_and_preserves_descriptors(self):
        row = self.template()["criteria"][0]
        self.assertEqual(row["long_description"], self.source["criteria"][0]["long_description"])
        self.assertEqual(row["ratings"], self.levels)
        report = self.check()
        self.assertEqual(report["criteria"][0]["rating"], self.levels[1])
        self.assertEqual(report["criteria"][0]["fraction"], 2 / 3)
        self.assertEqual(report["aggregate"]["earned_points"], 4)
        self.assertEqual(report["aggregate"]["maximum_weight"], 5)

    def test_zero_is_a_selected_level(self):
        self.review["criteria"][0]["judgment"].update(rating_id="none", fraction=0)
        self.assertEqual(self.check()["aggregate"]["earned_points"], 2)

    def test_fraction_without_selection_no_longer_earns_points(self):
        self.review["criteria"][0]["judgment"] = dict(self.judgment, fraction=0.8)
        result = self.check(1)
        self.assertIsNone(result["aggregate"])
        self.assertIn("rating_id", result["issues"][0]["detail"])

    def test_selected_level_must_match_submitted_fraction(self):
        self.review["criteria"][0]["judgment"]["fraction"] = 1
        self.assertIsNone(self.check(1)["aggregate"])
        self.review["criteria"][0]["judgment"]["fraction"] = 2 / 3
        self.assertEqual(self.check()["status"], "ready")

    def test_conflict_preserves_other_valid_rows_at_their_own_points(self):
        self.source["criteria"][1]["points"] = 4
        self.template()
        self.review["criteria"][1]["weight"] = 4
        self.review["criteria"][0]["judgment"]["fraction"] = 1
        result = self.check(1)
        self.assertEqual([i["id"] for i in result["issues"]], ["analysis"])
        self.assertIsNone(result["aggregate"])
        valid, = result["criteria"]
        self.assertEqual((valid["id"], valid["earned_points"], valid["weight"]), ("math", 4, 4))

    def test_all_conflicted_criteria_keep_the_total_pending(self):
        self.review["criteria"][0]["judgment"]["fraction"] = 1
        self.review["criteria"][1]["judgment"]["evidence"] = []
        result = self.check(1)
        self.assertEqual([i["id"] for i in result["issues"]], ["analysis", "math"])
        self.assertEqual(result["criteria"], [])
        self.assertIsNone(result["aggregate"])

    def test_selection_rejects_unknown_and_out_of_criterion_ids(self):
        change = self.review["criteria"][0]["judgment"]
        change["rating_id"] = "math"
        self.assertIn("math", self.check(1)["issues"][0]["detail"])
        change["rating_id"] = "full"
        self.review["criteria"][1]["judgment"]["rating_id"] = "full"
        self.assertIsNone(self.check(1)["aggregate"])

    def test_reorder_preserves_selection_and_different_id_at_same_score_is_valid(self):
        self.levels.append({"id": "another", "description": "Checks controls only", "points": 2})
        review = self.template()
        self.review["criteria"][0]["ratings"] = list(reversed(review["criteria"][0]["ratings"]))
        self.review["criteria"][0]["judgment"]["rating_id"] = "another"
        self.assertEqual(self.check()["criteria"][0]["rating"]["description"], "Checks controls only")

    def test_criterion_and_level_description_changes_block_aggregate(self):
        self.review["criteria"][0]["long_description"] += " Revised."
        self.review["criteria"][0]["ratings"][1]["long_description"] += " Revised."
        issues = self.check(1)["issues"]
        self.assertEqual({i["code"] for i in issues}, {"long_description_changed", "rating_scale_changed"})
        self.assertEqual(next(i["ratings"] for i in issues if i["code"] == "rating_scale_changed"), ["partial"])

    def test_removed_scale_and_added_level_or_changed_points_are_identified(self):
        row = self.review["criteria"][0]
        row.pop("ratings")
        self.assertEqual(self.check(1)["issues"][0]["ratings"], ["full", "none", "partial"])
        row["ratings"] = copy.deepcopy(self.levels)
        row["ratings"][1]["points"] = 2.9
        row["ratings"].append({"id": "bonus", "description": "Extra", "points": 1})
        self.assertEqual(self.check(1)["issues"][0]["ratings"], ["bonus", "partial"])

    def test_invalid_teacher_levels_are_rejected(self):
        variants = [[], self.levels[1:], [*self.levels, self.levels[0]],
                    [*self.levels, {"id": "odd", "description": "Odd", "points": True}],
                    [dict(self.levels[0], points=4)], [dict(self.levels[0], points=-1)],
                    [dict(self.levels[0], description=" ")]]
        for levels in variants:
            with self.subTest(levels=levels):
                self.source["criteria"][0]["ratings"] = levels
                self.assertIn("Invalid", self.template(2))

    def test_range_flag_is_not_read_as_fixed(self):
        self.source["criteria"][0]["criterion_use_range"] = True
        self.assertIs(self.template()["criteria"][0]["criterion_use_range"], True)
        self.source["criteria"][0]["criterion_use_range"] = False
        self.template()
        self.review["criteria"][0]["criterion_use_range"] = True
        self.assertIsNone(self.check(1)["aggregate"])

    def test_selected_level_still_requires_evidence(self):
        self.review["criteria"][0]["judgment"]["evidence"] = []
        self.review["criteria"].reverse()
        issue = self.check(1)["issues"][0]
        self.assertIn("evidence", issue["detail"])
        self.assertEqual(issue["id"], "analysis")

    def test_review_source_format_drift(self):
        self.review["rubric"]["source"]["format"] = "canvas-rubric-v1"
        self.assertEqual(self.check(1)["issues"], [{"code": "rubric_source_changed", "field": "format"}])

    def test_unassessed_level_suppresses_total(self):
        self.review["criteria"][0]["judgment"] = {"status": "unknown", "reason": "View of table is incomplete"}
        self.assertIsNone(self.check(1)["aggregate"])
        self.review["criteria"][0]["judgment"]["rating_id"] = "none"
        self.assertIn("cannot select", self.check(1)["issues"][0]["detail"])


if __name__ == "__main__":
    unittest.main()
