"""Regression cases for ordered Canvas range ratings and partial self-reviews."""
import copy
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from grade_rubric import InputError, compare_with_reference, grade, review_from_reference


class RangeRubricTests(unittest.TestCase):
    def setUp(self):
        self.ratings = [
            {"id": "excellent", "description": "Tests alternatives", "points": 10,
             "long_description": "Test an alternative explanation using an independent source."},
            {"id": "good", "description": "Explains decision", "points": 7.5},
            {"id": "basic", "description": "States decision", "points": 3.25}]
        self.source = {"rubric": {"title": "Practice pilot memo",
                                  "source": {"location": "Appendix A", "detail": "Instructor levels"}},
                       "criteria": [{"id": "reasoning", "description": "Case reasoning", "points": 10,
                                     "criterion_use_range": True, "ratings": self.ratings}]}
        self.baseline = review_from_reference(self.source)
        self.review = copy.deepcopy(self.baseline)
        self.judgment = {"status": "assessed", "rating_id": "good", "awarded_points": 6.3,
                         "reviewer": "Practice reviewer", "reason": "Explains the strategic decision.",
                         "evidence": [{"location": "Memo section 1", "detail": "Reasons for the decision."}]}
        self.review["criteria"][0]["judgment"] = self.judgment

    def compare(self):
        return compare_with_reference(self.review, self.baseline)

    def expect_error(self):
        result = self.compare()
        self.assertIsNone(result["aggregate"])
        self.assertEqual(result["issues"][0]["id"], "reasoning")
        self.assertNotIn("possible_points", result)

    def test_middle_level_reports_exact_value_and_next_level(self):
        result = self.compare()
        self.assertEqual(result["aggregate"]["earned_points"], 6.3)
        row = result["criteria"][0]
        self.assertEqual(row["fraction"], 0.63)
        self.assertEqual(row["rating"], self.ratings[1])
        self.assertEqual(row["next_level"], self.ratings[0])
        self.assertEqual(row["score_interval"], {"lower": 3.25, "upper": 7.5,
                                                "lower_inclusive": False, "upper_inclusive": True})

    def test_adjacent_boundaries_and_sub_cent_precision(self):
        cases = [(0, "basic"), (3.25, "basic"), (3.25001, "good"),
                 (7.5, "good"), (math.nextafter(7.5, 10), "excellent"), (10, "excellent")]
        for points, winner in cases:
            for rating in self.ratings:
                with self.subTest(points=points, rating=rating["id"]):
                    self.judgment.update(rating_id=rating["id"], awarded_points=points)
                    result = self.compare()
                    if winner == rating["id"]:
                        self.assertEqual(result["aggregate"]["earned_points"], points)
                    else:
                        self.assertIsNone(result["aggregate"])

    def test_zero_anchor_is_singleton_and_top_has_no_next_level(self):
        self.source["criteria"][0]["ratings"].append({"id": "zero", "description": "Missing", "points": 0})
        self.baseline = review_from_reference(self.source)
        self.review = copy.deepcopy(self.baseline)
        self.review["criteria"][0]["judgment"] = self.judgment
        self.judgment.update(rating_id="zero", awarded_points=0)
        row = self.compare()["criteria"][0]
        self.assertEqual(row["score_interval"], {"lower": 0, "upper": 0,
                                                "lower_inclusive": True, "upper_inclusive": True})
        self.judgment.update(rating_id="excellent", awarded_points=9.5)
        self.assertIsNone(self.compare()["criteria"][0]["next_level"])

    def test_single_level_covers_full_supported_domain(self):
        self.source["criteria"][0]["ratings"] = self.ratings[:1]
        self.baseline = review_from_reference(self.source)
        self.review = copy.deepcopy(self.baseline)
        self.review["criteria"][0]["judgment"] = self.judgment
        self.judgment.update(rating_id="excellent", awarded_points=0)
        self.assertEqual(self.compare()["aggregate"]["earned_points"], 0)

    def test_wrong_level_explains_award_boundaries_and_actual_teacher_level(self):
        self.judgment.update(rating_id="excellent", awarded_points=7.5)
        issue = self.compare()["issues"][0]
        self.assertEqual(issue["id"], "reasoning")
        for detail in ("7.5 is outside", "'excellent'", "(7.5, 10.0]",
                       "'good'", "Explains decision"):
            self.assertIn(detail, issue["detail"])
        self.judgment.update(rating_id="basic", awarded_points=math.nextafter(7.5, 10))
        detail = self.compare()["issues"][0]["detail"]
        self.assertIn("[0.0, 3.25]", detail)
        self.assertIn("'excellent'", detail)
        self.assertIn("7.500000000000001", detail)

    def test_only_level_no_invented_score(self):
        self.judgment.pop("awarded_points")
        self.judgment["status"] = "level_only"
        result = self.compare()
        self.assertIsNone(result["aggregate"])
        self.assertNotIn("earned_points", result["criteria"][0])
        self.assertEqual(result["issues"], [{"code": "range_points_pending", "id": "reasoning"}])
        self.assertIn("possible_points", result)
        self.assertFalse(grade(self.review)["complete"])

    def test_points_required_and_finite_nonnegative(self):
        self.judgment.pop("awarded_points")
        self.expect_error()
        for value in (None, "6", True, -1, 10.001, math.inf, math.nan):
            with self.subTest(value=value):
                self.judgment["awarded_points"] = value
                self.expect_error()

    def test_asserted_fraction_must_match_exact_award(self):
        self.judgment["fraction"] = 0.75
        self.expect_error()
        self.judgment["fraction"] = 0.63
        self.assertEqual(self.compare()["aggregate"]["earned_points"], 6.3)

    def test_unknown_and_level_only_with_numbers_are_invalid(self):
        self.judgment["status"] = "unknown"
        self.expect_error()
        self.judgment["status"] = "level_only"
        self.expect_error()
        self.judgment.pop("awarded_points")
        self.judgment["fraction"] = None
        self.expect_error()

    def test_level_only_needs_reviewer_reason_and_evidence(self):
        self.judgment.update(status="level_only")
        self.judgment.pop("awarded_points")
        for key in ("rating_id", "reviewer", "reason", "evidence"):
            with self.subTest(missing=key):
                previous = self.judgment.pop(key)
                self.expect_error()
                self.judgment[key] = previous

    def test_invalid_anchor_order_duplicates_empty_levels_and_boolean_flag(self):
        row = self.source["criteria"][0]
        for levels in ([], self.ratings[::-1],
                       [*self.ratings, {"id": "duplicate", "description": "same anchor", "points": 3.25}],
                       self.ratings[1:]):
            with self.subTest(levels=levels):
                row["ratings"] = levels
                with self.assertRaises(InputError):
                    review_from_reference(self.source)
        row.pop("ratings")
        with self.assertRaises(InputError):
            review_from_reference(self.source)
        row["ratings"] = self.ratings
        for flag in ("true", 1, None, 0):
            row["criterion_use_range"] = flag
            with self.subTest(flag=flag), self.assertRaises(InputError):
                review_from_reference(self.source)

    def test_turning_range_into_fixed_and_changing_order_block_scoring(self):
        row = self.review["criteria"][0]
        row.pop("criterion_use_range")
        self.assertEqual(self.compare()["issues"][0]["code"], "range_mode_changed")
        row["criterion_use_range"] = True
        row["ratings"].reverse()
        self.assertEqual(self.compare()["issues"][0]["code"], "invalid_rating_scale")

    def test_new_range_fields_do_not_silently_score_fixed_rows(self):
        row = self.source["criteria"][0]
        row["criterion_use_range"] = False
        self.baseline = review_from_reference(self.source)
        self.review = copy.deepcopy(self.baseline)
        self.review["criteria"][0]["judgment"] = self.judgment
        self.expect_error()
        self.judgment.pop("awarded_points")
        self.judgment["status"] = "level_only"
        self.expect_error()


if __name__ == "__main__":
    unittest.main()
