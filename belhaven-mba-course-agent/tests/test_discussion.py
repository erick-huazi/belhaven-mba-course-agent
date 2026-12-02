import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_discussion import assess


class DiscussionTests(unittest.TestCase):
    def setUp(self):
        self.rules = json.loads((ROOT / "references/discussion-rules.json").read_text(encoding="utf-8"))
        self.obs = json.loads((ROOT / "references/discussion-observation.json").read_text(encoding="utf-8"))

    def check(self):
        return assess(self.rules, self.obs)

    def row(self, post_id):
        return next(row for row in self.obs["posts"] if row["id"] == post_id)

    def test_cli_example_nested_peer_and_unsorted_order(self):
        self.obs["posts"].reverse()
        self.assertEqual(self.check()["checks"]["replies"]["confirmed_peers"],
                         {"peer-B": ["answerB"], "peer-A": ["answerA"]})
        proc = subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts/check_discussion.py"),
                               str(ROOT / "references/discussion-rules.json"),
                               str(ROOT / "references/discussion-observation.json")],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["decision"], "met")

    def test_self_instructor_and_repeat_peer(self):
        for peer, expected in [("me", "not_met"), ("peer-A", "not_met"), ("prof", "not_met"),
                               ("unidentified", "unknown")]:
            with self.subTest(peer=peer):
                self.obs["roles"]["prof"] = "other"
                self.row("B")["author_id"] = peer
                result = self.check()["checks"]["replies"]
                self.assertEqual(result["status"], expected)
                self.assertEqual(set(result["confirmed_peers"]), {"peer-A"})

    def test_missing_parent_and_partial_snapshot(self):
        self.row("answerB")["parent_id"] = "unavailable-parent"
        self.assertEqual(self.check()["checks"]["replies"]["status"], "unknown")
        self.obs["posts"].remove(self.row("answerB"))
        self.obs["coverage"] = "partial"
        self.assertEqual(self.check()["checks"]["replies"]["status"], "unknown")

    def test_partial_sufficient_replies(self):
        self.obs["coverage"] = "partial"
        result = self.check()["checks"]
        self.assertEqual(result["replies"]["status"], "met")
        self.assertEqual(result["initial"]["status"], "unknown")

    def test_due_comparison_different_offsets(self):
        reply = self.row("answerB")
        reply["created_at"] = "2026-03-07T15:59:00Z"
        self.assertEqual(self.check()["checks"]["replies"]["status"], "met")
        reply["created_at"] = "2026-03-07T15:59:01Z"
        self.assertEqual(self.check()["checks"]["replies"]["status"], "not_met")
        reply.pop("created_at")
        self.assertEqual(self.check()["checks"]["replies"]["status"], "unknown")

    def test_short_first_cannot_be_replaced_with_later_long_post(self):
        second = dict(self.row("mine"), id="second", created_at="2026-03-04T15:00:00Z",
                      body_as_of="2026-03-04T15:00:00Z")
        self.obs["posts"].insert(0, second)
        self.row("mine")["text"] = "Short"
        self.assertEqual(self.check()["checks"]["initial"]["status"], "not_met")
        second["created_at"] = self.row("mine")["created_at"]
        self.assertEqual(self.check()["checks"]["initial"]["status"], "unknown")

    def test_edit_after_cutoff_and_absent_historical_evidence(self):
        mine = self.row("mine")
        mine["body_as_of"] = "2026-03-05T09:00:00Z"
        self.assertEqual(self.check()["checks"]["initial"]["status"], "unknown")
        mine.pop("body_as_of")
        self.assertEqual(self.check()["checks"]["initial"]["status"], "unknown")

    def test_explicit_language_rule_and_html(self):
        mine = self.row("mine")
        mine["text"] = "负责任。"
        self.assertEqual(self.check()["checks"]["initial"]["status"], "unknown")
        self.rules["initial"]["count_mode"] = "han_characters"
        self.assertEqual(self.check()["checks"]["initial"]["count"], 3)
        mine["text"] = "<p>负责任。</p>"
        self.assertEqual(self.check()["checks"]["initial"]["status"], "unknown")

    def test_short_replies_and_unavailable_history(self):
        self.rules["replies"].update(minimum=2, count_mode="english_words")
        for identifier in ("answerA", "answerB"):
            row = self.row(identifier)
            row.update(text="Agreed wholeheartedly.", body_as_of=row["created_at"])
        self.assertEqual(self.check()["checks"]["replies"]["status"], "met")
        self.row("answerB")["text"] = "Agreed."
        self.assertEqual(self.check()["checks"]["replies"]["status"], "not_met")
        self.row("answerB").pop("body_as_of")
        self.assertEqual(self.check()["checks"]["replies"]["status"], "unknown")

    def test_pending_before_deadline(self):
        self.obs["captured_at"] = "2026-03-06T22:00:00+08:00"
        self.obs["posts"].remove(self.row("answerB"))
        self.assertEqual(self.check()["decision"], "pending")

    def test_no_double_count_from_duplicate_rows(self):
        self.obs["posts"].append(dict(self.row("answerA")))
        self.assertEqual(self.check()["checks"]["replies"]["confirmed_peers"]["peer-A"], ["answerA"])
        self.obs["posts"][-1]["author_id"] = "someone"
        with self.assertRaises(ValueError):
            self.check()

    def test_target_time_and_graph_conflicts(self):
        for spec, row, field, value in [
            ("topic", None, "topic_id", "other"), ("scope", "mine", "course_id", "other"),
            ("cycle", "mine", "parent_id", "mine"), ("clock", "mine", "created_at", "2026-03-04T14:00:00"),
            ("impossible", "answerB", "created_at", "2026-03-03T14:00:00Z")
        ]:
            with self.subTest(case=spec):
                item = self.obs if row is None else self.row(row)
                original = item.copy()
                item[field] = value
                with self.assertRaises(ValueError):
                    self.check()
                item.clear()
                item.update(original)

    def test_draft_deleted_and_missing_parent_marker(self):
        self.row("mine")["status"] = "draft"
        self.assertEqual(self.check()["checks"]["initial"]["status"], "not_met")
        self.row("mine")["status"] = "posted"
        self.row("mine").pop("parent_id")
        self.assertEqual(self.check()["checks"]["initial"]["status"], "unknown")
        self.row("mine")["parent_id"] = None
        self.row("answerB")["status"] = "deleted"
        self.assertEqual(self.check()["checks"]["replies"]["status"], "not_met")

    def test_participation_without_timing_or_length_rule(self):
        self.rules["initial"] = {}
        self.row("mine").pop("created_at")
        self.assertEqual(self.check()["checks"]["initial"]["status"], "met")
        self.rules["initial"].update(minimum=3, count_mode="english_words")
        self.assertEqual(self.check()["checks"]["initial"]["status"], "met")

    def test_unrecognized_rule_cannot_silently_pass(self):
        self.rules["minimum_total_likes"] = 2
        with self.assertRaises(ValueError):
            self.check()

    def test_observed_student_must_match_when_provided(self):
        self.obs["student_id"] = "me"
        self.assertEqual(self.check()["decision"], "met")
        self.obs["student_id"] = "another-student"
        with self.assertRaisesRegex(ValueError, "student_id"):
            self.check()


if __name__ == "__main__":
    unittest.main()
