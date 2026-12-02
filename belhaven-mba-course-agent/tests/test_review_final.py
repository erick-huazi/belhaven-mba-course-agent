import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from demo_final_review import examples, write_json
from review_final import review


class FinalReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        examples(cls.root)

    def inspect(self, label, plan=None):
        return review(self.root / f"{label}.docx", plan or self.root / f"{label}-plan.json")

    def test_artifact_and_scoped_findings(self):
        report = self.inspect("flagged")
        self.assertEqual(report["status"], "needs_review")
        states = {r["name"]: r["outcome"] for r in report["checks"]}
        self.assertEqual(states, {"word": "review", "table-1": "review", "revision": "review", "coverage": "examined"})

    def test_fixed_file_with_reordered_table(self):
        report = self.inspect("corrected")
        self.assertEqual(report["status"], "selected_checks_passed")
        self.assertEqual(report["counts"], {"examined": 4})

    def test_default_does_not_claim_unselected_evidence(self):
        result = review(self.root / "corrected.docx")
        self.assertEqual(result["selected_checks"], ["word"])

    def test_wrong_version_never_runs_checks(self):
        result = self.inspect("flagged", self.root / "corrected-plan.json")
        self.assertEqual(result["status"], "wrong_version")
        self.assertEqual(result["checks"], [])

    def test_missing_input_preserves_other_results(self):
        plan = json.loads((self.root / "flagged-plan.json").read_text(encoding="utf-8"))
        plan["revision"]["mapping"] = "absent.json"
        result = self.inspect("flagged", write_json(self.root, "missing.json", plan))
        self.assertEqual(result["status"], "incomplete")
        outcomes = {r["name"]: r["outcome"] for r in result["checks"]}
        self.assertEqual(outcomes["revision"], "incomplete")
        self.assertEqual(outcomes["coverage"], "examined")
        self.assertEqual(outcomes["table-1"], "review")

    def test_bad_plan_key(self):
        plan = write_json(self.root, "bad.json", {"tabels": []})
        with self.assertRaisesRegex(ValueError, "unknown fields"):
            self.inspect("flagged", plan)

    def test_document_changed_during_check(self):
        path = self.root / "changing.docx"
        path.write_bytes((self.root / "corrected.docx").read_bytes())
        def mutate(label, script, args):
            path.write_bytes(b"new content")
            return {"name": label, "outcome": "examined"}
        with patch("review_final.execute", side_effect=mutate):
            self.assertEqual(review(path)["status"], "file_changed")

    def test_invalid_table_number_and_duplicate_targets(self):
        table = {"source": "source.csv", "table": 1, "rules": "table-rules.json"}
        for tables in ([dict(table, table=True)], [table, table]):
            plan = write_json(self.root, "invalid-table.json", {"tables": tables})
            with self.assertRaises(ValueError):
                self.inspect("flagged", plan)

    def test_word_hyphen_before_a_number_survives_the_full_pipeline(self):
        sample = self.root / "signed.docx"
        with ZipFile(self.root / "corrected.docx") as original, ZipFile(sample, "w") as changed:
            for entry in original.infolist():
                data = original.read(entry)
                if entry.filename == "word/document.xml":
                    data = data.replace(b"<w:t>105</w:t>", b"<w:noBreakHyphen/><w:t>105</w:t>")
                changed.writestr(entry, data)
        plan = write_json(self.root, "signed.json", {"tables": [
            {"table": 1, "source": "source.csv", "rules": "table-rules.json"}]})
        result = review(sample, plan)
        self.assertEqual(result["status"], "needs_review")
        uncertain = result["checks"][1]["evidence"]["unresolved"]
        self.assertEqual((uncertain[0]["key"], uncertain[0]["final_value"]), ("West", "\u2011105"))
