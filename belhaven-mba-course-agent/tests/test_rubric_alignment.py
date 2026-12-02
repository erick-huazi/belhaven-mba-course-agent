"""End-to-end regression for the optional teacher-rubric comparison."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

CLI = Path(__file__).resolve().parents[1] / "scripts" / "grade_rubric.py"


class RubricAlignmentTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="mba-rubric-")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.source = {
            "rubric": {"title": "Practice memo", "source": {"location": "rubric.txt", "detail": "p. 1"}},
            "total_points": 15,
            "criteria": [{"id": "fact", "description": "Case facts", "points": 5},
                         {"id": "theory", "description": "Theory application", "points": 10}],
        }
        self.save("teacher.json", self.source)
        self.review = self.run_json(0, "--template", "--against", "teacher.json")
        self.judgment = {"status": "assessed", "fraction": 0.8, "reviewer": "Reviewer",
                         "reason": "The cited passage applies the theory.",
                         "evidence": [{"location": "draft.txt, paragraph 3", "detail": "Evidence passage"}]}
        for row in self.review["criteria"]:
            row["judgment"] = copy.deepcopy(self.judgment)

    def save(self, filename, value):
        (self.folder / filename).write_text(json.dumps(value), encoding="utf-8")

    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-X", "utf8", "-B", str(CLI), *args],
                              cwd=self.folder, capture_output=True, text=True, encoding="utf-8", timeout=15)

    def run_json(self, expected_exit, *args):
        proc = self.run_cli(*args)
        self.assertEqual(proc.returncode, expected_exit, proc.stderr + proc.stdout)
        return json.loads(proc.stdout)

    def check(self, expected_exit, *args):
        self.save("review.json", self.review)
        return self.run_json(expected_exit, "review.json", "--against", "teacher.json", *args)

    def test_reordered_complete_includes_real_zero_and_whitespace_wrap(self):
        self.review["criteria"].reverse()
        self.review["criteria"][1]["description"] = "Case\n facts"
        self.review["criteria"][1]["judgment"]["fraction"] = 0
        result = self.check(0)
        self.assertEqual(result["status"], "ready")
        self.assertFalse(result["official_grade"])
        self.assertEqual(result["aggregate"]["earned_points"], 8)
        self.assertEqual(result["aggregate"]["maximum_weight"], 15)

    def test_detects_missing_extra_duplicate_and_description_or_points_drift(self):
        first, extra = self.review["criteria"]
        first.update(description="Style", weight=6)
        extra["id"] = "bonus"
        self.review["criteria"].append(copy.deepcopy(first))
        result = self.check(1)
        self.assertIsNone(result["aggregate"])
        self.assertEqual({i["code"] for i in result["issues"]}, {
            "missing_criterion", "extra_criterion", "duplicate_criterion",
            "description_changed", "points_changed"})

    def test_source_drift(self):
        self.review["rubric"]["source"]["detail"] = "older edition"
        result = self.check(1)
        self.assertEqual(result["issues"][0]["code"], "rubric_source_changed")
        self.assertIsNone(result["aggregate"])

    def test_unassessed_reports_reason(self):
        self.review["criteria"][1]["judgment"] = {"status": "unknown", "reason": "Need page 2"}
        result = self.check(1)
        self.assertIsNone(result["aggregate"])
        self.assertEqual(result["issues"][0]["reason"], "Need page 2")
        self.assertEqual(result["issues"][0]["id"], "theory")

    def test_missing_evidence_suppresses_score(self):
        self.review["criteria"][1]["judgment"]["evidence"] = []
        result = self.check(1)
        self.assertIsNone(result["aggregate"])
        self.assertIn("evidence", result["issues"][0]["detail"])

    def test_bad_reference_is_rejected(self):
        for changed in ("duplicate", "total"):
            with self.subTest(changed=changed):
                source = copy.deepcopy(self.source)
                if changed == "duplicate":
                    source["criteria"][1]["id"] = "fact"
                else:
                    source["total_points"] = 14
                self.save("teacher.json", source)
                self.assertEqual(self.run_cli("--template", "--against", "teacher.json").returncode, 2)

    def test_bound_source_and_tampered_evidence(self):
        def binding(name, content):
            path = self.folder / name
            path.write_bytes(content)
            return {"path": name, "sha256": hashlib.sha256(content).hexdigest()}

        self.source["rubric"]["source"]["binding"] = binding("rubric.txt", b"rubric")
        self.save("teacher.json", self.source)
        self.review = self.run_json(0, "--template", "--against", "teacher.json", "--evidence-root", ".")
        self.judgment["evidence"][0]["binding"] = binding("draft.txt", b"evidence")
        for row in self.review["criteria"]:
            row["judgment"] = copy.deepcopy(self.judgment)
        self.assertEqual(self.check(0, "--evidence-root", ".")["binding_mode"], "local_hash_checked")
        (self.folder / "draft.txt").write_bytes(b"revised")
        self.assertIsNone(self.check(1, "--evidence-root", ".")["aggregate"])

    def test_legacy_cli_still_accepts_plain_review(self):
        self.save("review.json", self.review)
        result = self.run_json(0, "review.json")
        self.assertEqual(result["kind"], "local_rubric_review")
        self.assertAlmostEqual(result["aggregate"]["weighted_fraction"], 0.8)


if __name__ == "__main__":
    unittest.main()
