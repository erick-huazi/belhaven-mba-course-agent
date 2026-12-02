import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from export_handoff import export_task


class HandoffTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "agent_state.json"
        self.paper = self.root / "memo.txt"
        self.paper.write_bytes(b"draft")
        self.task = {
            "course_id": 42, "assignment_id": 23, "name": "Practice memo",
            "url": "https://belhaven.instructure.com/courses/42/assignments/23",
            "file": "memo.txt", "sha256": hashlib.sha256(self.paper.read_bytes()).hexdigest(),
            "submitted": False, "unrelated_profile_field": "private fixture",
        }

    def get(self, **updates):
        self.task.update(updates)
        self.path.write_text(json.dumps({"tasks": [self.task]}), encoding="utf-8")
        before = self.path.read_bytes()
        result = export_task(self.path, "42", "23")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertNotIn("private fixture", json.dumps(result))
        self.assertNotIn(str(self.root), json.dumps(result, ensure_ascii=False))
        return result

    def test_upload_and_lost_result(self):
        self.assertEqual(self.get(uploaded=True)["local_status"], "attachment_staged")
        self.assertEqual(self.get(submission_outcome_unknown=True)["local_status"],
                         "submission_needs_reconciliation")

    def test_unsubmitted_and_user_report(self):
        self.assertEqual(self.get()["local_status"], "no_submission_recorded")
        self.assertEqual(self.get(user_reported_submitted=True)["local_status"],
                         "submission_needs_reconciliation")

    def test_receipt_and_changed_artifact(self):
        receipt = self.root / "receipt.txt"
        receipt.write_bytes(b"Submitted Practice memo at 09:00 memo.txt")
        result = self.get(submitted=True, submission_receipt="receipt.txt",
                          submission_receipt_sha256=hashlib.sha256(receipt.read_bytes()).hexdigest(),
                          canvas_submitted_at_raw="09:00")
        self.assertEqual(result["local_status"], "historical_text_receipt_checked")
        self.assertEqual(result["artifact_sha256_checked"], self.task["sha256"])
        self.paper.write_bytes(b"new draft")
        result = self.get()
        self.assertEqual(result["local_status"], "local_evidence_conflict")
        self.assertIsNone(result["artifact_sha256_checked"])

    def test_wrong_target(self):
        with self.assertRaises(ValueError):
            self.get(url="https://belhaven.instructure.com/courses/42/assignments/99")

    def test_other_course_draft_missing_does_not_invalidate_target(self):
        expected = self.get(uploaded=True)
        incomplete = {"course_id": 43, "assignment_id": 24, "submitted": False}
        self.path.write_text(json.dumps({"tasks": [self.task, incomplete]}), encoding="utf-8")
        result = export_task(self.path, "42", "23")
        self.assertEqual(result["local_status"], expected["local_status"])
        self.assertEqual(result["artifact_sha256_checked"], expected["artifact_sha256_checked"])
        self.path.write_text(json.dumps({"tasks": [self.task, self.task]}), encoding="utf-8")
        with self.assertRaises(ValueError):
            export_task(self.path, "42", "23")

    def test_staged_attempt_wins_over_ambiguous_submitted_column(self):
        receipt = self.root / "receipt.txt"
        for status in ["Next: Submit assignment", "下一项：提交作业"]:
            with self.subTest(status=status):
                receipt.write_text(f"Submitted | Practice memo | 09:00 | memo.txt | {status}", encoding="utf-8")
                result = self.get(submitted=True, submission_receipt="receipt.txt",
                                  submission_receipt_sha256=hashlib.sha256(receipt.read_bytes()).hexdigest(),
                                  canvas_submitted_at_raw="09:00")
                self.assertEqual(result["local_status"], "local_evidence_conflict")


if __name__ == "__main__":
    unittest.main()
