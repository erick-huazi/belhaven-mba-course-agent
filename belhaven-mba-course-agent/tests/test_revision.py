import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_revision import calculate, fingerprints
from test_page_limit import make_pdf


class RevisionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.inventory, self.mapping, self.before, self.after = [folder / x for x in
            ("comments.json", "observed.json", "before.txt", "after.txt")]
        self.before.write_text("Start\nMargins rose.\nEnd", encoding="utf-8")
        self.after.write_text("Start\nUnit cost fell.\nEnd", encoding="utf-8")
        self.comments = {"course": "demo/E", "assignment": "memo", "source": "Instructor comments attempt 1",
                         "requests": [{"id": "R1", "comment": "Discuss unit costs."}]}
        self.mapping_row = {"id": "R1", "action": "replace", "before": "Margins rose.", "after": "Unit cost fell."}

    def bind(self, *rows):
        self.inventory.write_text(json.dumps(self.comments), encoding="utf-8")
        self.mapping.write_text(json.dumps({**fingerprints(self.inventory, self.before, self.after),
                                            "changes": list(rows)}), encoding="utf-8")

    def inspect(self, *rows):
        self.bind(*rows)
        return calculate(self.inventory, self.mapping, self.before, self.after)

    def cli(self, *args):
        return subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts/check_revision.py"),
                               str(self.inventory), *map(str, args)], capture_output=True, encoding="utf-8")

    def test_added_and_location(self):
        out = self.inspect({"id": "R1", "action": "add", "after": "Unit cost fell."})
        self.assertEqual(out["status"], "text_changes_observed")
        self.assertEqual(out["semantic_quality"], "not_assessed")
        row = out["items"][0]
        self.assertEqual(row["status"], "added")
        self.assertEqual(row["evidence"]["after"]["in_after"]["location"]["line"], 2)

    def test_removed_and_still_present(self):
        row = {"id": "R1", "action": "remove", "before": "Margins rose."}
        self.assertEqual(self.inspect(row)["items"][0]["status"], "removed")
        self.after.write_text("A revised heading.\nMargins rose.", encoding="utf-8")
        self.assertEqual(self.inspect(row)["items"][0]["status"], "still_present")

    def test_existing_text_not_added(self):
        row = {"id": "R1", "action": "add", "after": "End"}
        result = self.inspect(row)
        self.assertEqual(result["items"][0]["status"], "already_present")
        self.assertEqual(result["status"], "needs_review")

    def test_replacement_with_same_diff_region(self):
        self.assertEqual(self.inspect(self.mapping_row)["items"][0]["status"], "replaced")

    def test_unrelated_change_regions(self):
        self.after.write_text("Start\nEnd\nUnit cost fell.", encoding="utf-8")
        out = self.inspect(self.mapping_row)
        self.assertEqual(out["items"][0]["status"], "different_change_regions")

    def test_repeated_after_quote(self):
        self.after.write_text("Unit cost fell.\nUnit cost fell.", encoding="utf-8")
        row = self.inspect(self.mapping_row)["items"][0]
        self.assertEqual(row["status"], "ambiguous_or_unreadable")
        self.assertEqual(row["evidence"]["after"]["in_after"]["status"], "ambiguous")

    def test_unknown_old_and_new_quotes(self):
        for field, diagnosis in (("before", "original_text_missing"), ("after", "new_text_missing")):
            with self.subTest(field=field):
                self.assertEqual(self.inspect(dict(self.mapping_row, **{field: "Missing text"}))["items"][0]["status"],
                                 diagnosis)

    def test_task_set_is_independent_of_mapping(self):
        self.comments["requests"].append({"id": "R2", "comment": "Use a shorter paragraph."})
        out = self.inspect(self.mapping_row, {"id": "R3", "action": "manual"})
        self.assertEqual(out["unexpected_ids"], ["R3"])
        self.assertEqual([r["status"] for r in out["items"]], ["replaced", "unmapped"])

    def test_same_file_does_not_fake_revision(self):
        self.after = self.before
        out = self.inspect({"id": "R1", "action": "add", "after": "Margins rose."})
        self.assertEqual(out["status"], "needs_review")

    def test_wrong_versions_stale(self):
        self.bind(self.mapping_row)
        result = calculate(self.inventory, self.mapping, self.after, self.before)
        self.assertEqual(set(result["stale_bindings"]), {"after_sha256", "before_sha256"})
        self.assertFalse(result["items"])
        self.comments["assignment"] = "other"
        self.inventory.write_text(json.dumps(self.comments), encoding="utf-8")
        self.assertEqual(calculate(self.inventory, self.mapping, self.before, self.after)["stale_bindings"],
                         ["feedback_sha256"])

    def test_manual_remains_pending_and_duplicate_ids_rejected(self):
        result = self.inspect({"id": "R1", "action": "manual"})
        self.assertEqual(result["items"][0]["status"], "manual_review")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.inspect(self.mapping_row, self.mapping_row)
        with self.assertRaisesRegex(ValueError, "action"):
            self.inspect(dict(self.mapping_row, action="add"))

    @unittest.skipUnless(importlib.util.find_spec("docx"), "DOCX fixture generator unavailable")
    def test_real_word_file_with_table(self):
        from docx import Document
        self.before, self.after = self.before.with_suffix(".docx"), self.after.with_suffix(".docx")
        for path, line in ((self.before, "Margins rose."), (self.after, "Unit cost fell.")):
            doc = Document()
            doc.add_paragraph("Case memo")
            doc.add_table(rows=1, cols=1).cell(0, 0).text = line
            doc.sections[0].header.paragraphs[0].text = "Unrelated header."
            doc.save(path)
        out = self.inspect(self.mapping_row)
        self.assertEqual(out["status"], "text_changes_observed")
        self.assertEqual(out["readers"]["after"], "docx_body")

    @unittest.skipUnless(importlib.util.find_spec("pypdf") or importlib.util.find_spec("pdfplumber"),
                         "local PDF reader unavailable")
    def test_pdf_real_page_and_repeated_lines(self):
        self.before, self.after = self.before.with_suffix(".pdf"), self.after.with_suffix(".pdf")
        make_pdf(self.before, [["Cover"], ["Margins rose."]])
        make_pdf(self.after, [["Cover"], ["Unit cost fell."]])
        result = self.inspect(self.mapping_row)["items"][0]
        self.assertEqual(result["status"], "replaced")
        self.assertEqual(result["evidence"]["after"]["in_after"]["location"]["physical_page"], 2)

    def test_cli_template_and_codes(self):
        self.bind(self.mapping_row)
        template = self.cli("--template-for", self.before, self.after)
        self.assertEqual(template.returncode, 0, template.stderr)
        self.assertEqual(self.cli(self.mapping, self.before, self.after).returncode, 0)
        self.mapping.write_text(template.stdout, encoding="utf-8")
        self.assertEqual(self.cli(self.mapping, self.before, self.after).returncode, 1)
        self.mapping.write_text("{}", encoding="utf-8")
        self.assertEqual(self.cli(self.mapping, self.before, self.after).returncode, 2)


if __name__ == "__main__":
    unittest.main()
