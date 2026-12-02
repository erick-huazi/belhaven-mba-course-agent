"""End-to-end tests for routed drafts and post-click evidence."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from demo_feedback_review import examples, write
from review_feedback import review


class ReviewFeedbackTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        examples(self.root)

    def read(self, name):
        return json.loads((self.root / name).read_text(encoding="utf-8"))

    def run_review(self, drafts="drafts.json"):
        return review(self.root / "comments.json", self.root / drafts, self.root / "threads.json")

    def cli(self, *args):
        return subprocess.run([sys.executable, "-X", "utf8", "-B", str(SCRIPTS / "review_feedback.py"),
                               "comments.json", *args], cwd=self.root, capture_output=True, encoding="utf-8")

    def test_verified_and_unconfirmed_same_batch(self):
        result = self.run_review()
        self.assertEqual(result["status"], "needs_review")
        first, second = [r["history_result"] for r in result["items"]]
        self.assertEqual(first["status"], "new_reply_observed")
        self.assertEqual(first["relation"], "flat_sequence")
        self.assertEqual(second["status"], "outcome_unknown")
        self.assertEqual(result["histories_selected"], 2)

    def test_preserves_original_body_not_reconstructed_or_casefolded(self):
        drafts = self.read("drafts.json")
        drafts["drafts"][0]["reply"] = "Thank you. My next question would be how long a replacement usually takes."
        write(self.root, "drafts.json", drafts)
        self.assertEqual(self.run_review()["items"][0]["history_result"]["status"], "outcome_unknown")

    def test_edited_teacher_message_with_same_id_and_existing_reply(self):
        history = self.read("observed-1.json")
        history["messages"][0]["text"] += " Please verify the year."
        write(self.root, "observed-1.json", history)
        row = self.run_review()["items"][0]["history_result"]
        self.assertEqual(row["reason"], "instructor_text_changed")
        self.assertEqual(row["status"], "needs_review")

    def test_selected_attempt_must_match(self):
        history = self.read("observed-1.json")
        history["attempt"] = 2
        write(self.root, "observed-1.json", history)
        self.assertEqual(self.run_review()["items"][0]["history_result"]["reason"], "scope_or_viewer_mismatch")

    def test_missing_snapshot_keeps_independent_verified_result(self):
        (self.root / "observed-2.json").unlink()
        result = self.run_review()
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["items"][0]["history_result"]["status"], "new_reply_observed")
        self.assertEqual(result["items"][1]["history_result"]["status"], "incomplete")

    def test_swapped_text_never_becomes_history_evidence(self):
        result = self.run_review("swapped.json")
        self.assertTrue(all(row["history_result"]["status"] == "unpaired_draft" for row in result["items"]))
        self.assertTrue(all("reply" not in row for row in result["items"]))

    def test_copy_preserves_good_draft_when_other_is_missing(self):
        drafts = self.read("drafts.json")
        first = drafts["drafts"].pop(0)
        write(self.root, "partial.json", drafts)
        proc = self.cli("partial.json", "--copy-text")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn(drafts["drafts"][0]["reply"], proc.stdout)
        self.assertNotIn(first["reply"], proc.stdout)
        self.assertNotIn("exact", proc.stdout)
        self.assertIn("missing_draft", proc.stderr)

    def test_no_history_needed_to_deliver_drafts(self):
        proc = self.cli("drafts.json", "--copy-text")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(all(r["reply"] in proc.stdout for r in self.read("drafts.json")["drafts"]))
        self.assertEqual(proc.stderr, "")

    def test_two_comments_on_one_assignment_have_separate_copy_labels(self):
        for name, field in (("comments.json", "comments"), ("drafts.json", "drafts")):
            data = self.read(name)
            data[field][1]["assignment"] = data[field][0]["assignment"]
            write(self.root, name, data)
        proc = self.cli("drafts.json", "--copy-text")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Cooling case · 1", proc.stdout)
        self.assertIn("Cooling case · 2", proc.stdout)
        self.assertNotIn("T1", proc.stdout)

    def test_repeated_unknown_or_forged_thread_bindings_rejected(self):
        plan = self.read("threads.json")["threads"]
        for rows in ([plan[0], plan[0]], [{**plan[0], "assignment": "other case"}],
                     [{**plan[0], "reply_text": "an unrelated message"}]):
            with self.subTest(rows=rows):
                write(self.root, "threads.json", {"threads": rows})
                proc = self.cli("drafts.json", "--threads", "threads.json")
                self.assertEqual(proc.returncode, 2)
                self.assertFalse(proc.stdout)

    def test_same_file_cannot_be_source_and_drafts(self):
        merged = {**self.read("comments.json"), **self.read("drafts.json")}
        write(self.root, "combined.json", merged)
        with self.assertRaises(ValueError):
            review(self.root / "combined.json", self.root / "combined.json")


if __name__ == "__main__":
    unittest.main()
