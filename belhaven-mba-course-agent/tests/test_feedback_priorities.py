import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from feedback_priorities import summarize


class FeedbackTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.old = self.folder / "history.json"
        self.new = self.folder / "current.json"
        self.note = {"course": "term-a/E", "assignment": "one", "kind": "improve", "theme": "length",
                     **self.anchor("feedback.txt", "Keep to two pages.")}
        self.rule = {"theme": "length", **self.anchor("notice.txt", "Submit four to six pages.")}
        self.set_inputs([self.note], [self.rule])

    def anchor(self, name, text):
        data = text.encode()
        (self.folder / name).write_bytes(data)
        return dict(file=name, quote=text, sha256=hashlib.sha256(data).hexdigest())

    def set_inputs(self, notes, checks):
        self.old.write_text(json.dumps({"notes": notes}), encoding="utf-8")
        self.new.write_text(json.dumps({"course": "term-a/E", "assignment": "three", "checks": checks}),
                            encoding="utf-8")

    def run_check(self):
        return summarize(self.old, self.new)

    def test_current_limit_controls(self):
        row = self.run_check()["review_first"][0]
        self.assertEqual(row["check"], "Submit four to six pages.")
        self.assertEqual(row["improve_assignments"], ["one"])

    def test_old_scope_cannot_add_new_requirement(self):
        self.set_inputs([self.note], [])
        report = self.run_check()
        self.assertEqual(report["review_first"], [])
        self.assertEqual(len(report["history_only"]), 1)

    def test_case_sensitive_and_draft_not_reused(self):
        self.set_inputs([dict(self.note, course="term-b/E"), dict(self.note, assignment="three")], [self.rule])
        self.assertFalse(self.run_check()["review_first"])

    def test_duplicates_and_mixed_signals(self):
        note2 = {**self.note, "assignment": "two", "kind": "strength",
                 **self.anchor("feedback2.txt", "The length is appropriate.")}
        self.set_inputs([self.note, self.note, note2], [self.rule])
        row = self.run_check()["review_first"][0]
        self.assertEqual(len(row["notes"]), 2)
        self.assertEqual(row["strength_assignments"], ["two"])
        self.assertEqual(row["improve_assignments"], ["one"])

    def test_shared_source_claims_do_not_inflate_frequency(self):
        self.set_inputs([self.note, dict(self.note, assignment="two")], [self.rule])
        report = self.run_check()
        self.assertFalse(report["review_first"])
        self.assertEqual(len(report["unverified"]), 2)

    def test_stale_rule_keeps_feedback_historical(self):
        (self.folder / "notice.txt").write_text("Use one page.", encoding="utf-8")
        report = self.run_check()
        self.assertFalse(report["review_first"])
        self.assertEqual(report["unverified"][0]["reason"], "source_changed")
        self.assertTrue(report["history_only"])

    def test_missing_or_invented_quote(self):
        self.set_inputs([dict(self.note, quote="Write seven pages."), dict(self.note, file="missing.txt")],
                        [self.rule])
        self.assertEqual({r["reason"] for r in self.run_check()["unverified"]}, {"not_found", "missing_source"})

    def test_path_confinement(self):
        self.set_inputs([dict(self.note, file="../private.txt")], [])
        with self.assertRaises(ValueError):
            self.run_check()

    def test_valid_cli(self):
        result = subprocess.run([sys.executable, "-X", "utf8", "-B", str(SCRIPTS / "feedback_priorities.py"),
                                 str(self.old), str(self.new)], capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["review_first"][0]["theme"], "length")
