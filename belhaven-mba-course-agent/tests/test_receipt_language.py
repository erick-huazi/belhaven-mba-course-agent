"""Regression tests for interpreting submission language in a local text receipt."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / "scripts" / "audit_current_state.py"


class ReceiptLanguageTests(unittest.TestCase):
    def check_receipt(self, lines, valid):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            (folder / "memo.txt").write_bytes(b"test")
            data = ("Practice memo\nmemo.txt\n" + lines).encode("utf-8")
            (folder / "receipt.txt").write_bytes(data)
            task = {"course_id": "42", "assignment_id": "23",
                    "url": "https://belhaven.instructure.com/courses/42/assignments/23",
                    "name": "Practice memo", "file": "memo.txt",
                    "sha256": hashlib.sha256(b"test").hexdigest(), "submitted": True,
                    "submission_receipt": "receipt.txt", "canvas_submitted_at_raw": "09:00",
                    "submission_receipt_sha256": hashlib.sha256(data).hexdigest()}
            (folder / "ledger.json").write_text(json.dumps({"tasks": [task]}), encoding="utf-8")
            proc = subprocess.run([sys.executable, "-X", "utf8", "-B", str(CLI), "ledger.json", "--json"],
                                  cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=10)
            self.assertEqual(proc.returncode, 0 if valid else 1, proc.stdout + proc.stderr)
            self.assertEqual(not json.loads(proc.stdout)["errors"], valid)

    def test_due_instructions_are_not_receipts(self):
        for notice in ("The file must be submitted by 09:00.", "If submitted by 09:00 you qualify.",
                       "Submitted work is due by 09:00.", "请在 09:00 前提交，提交成功后会显示回执。",
                       "Submitted\nThe file should be submitted by 09:00."):
            with self.subTest(notice=notice):
                self.check_receipt(notice, False)

    def test_not_turned_in_overrides_apparent_receipt(self):
        for notice in ("Not turned in.", "No submissions yet", "The file hasn't been submitted.", "待提交"):
            with self.subTest(notice=notice):
                self.check_receipt("Submitted at 09:00\n" + notice, False)

    def test_real_status_shapes(self):
        for notice in ("Submitted 09:00", "Submitted Practice memo at 09:00 memo.txt",
                       "- generic: 提交时间 09:00", "79 text 提交时间 09:00 下一项：查看反馈",
                       "09:00\nStatus: Submitted", "09:00\n已提交"):
            with self.subTest(notice=notice):
                self.check_receipt(notice, True)

    def test_dated_confirmation_coexists_with_assignment_instructions(self):
        self.check_receipt("The file must be submitted by 11:00.\n- time: Submitted at 09:00", True)


if __name__ == "__main__":
    unittest.main()
