"""Exercise the claim locator on independently versioned drafts and originals."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_claim_sources import report
from check_requirement_coverage import locate
from fingerprint_artifact import sha256
from test_page_limit import make_pdf


def docx(path, body):
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    with ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", f'<w:document xmlns:w="{ns}"><w:body>{body}</w:body></w:document>')


class ClaimSourceTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.final = self.folder / "memo.md"
        self.source = self.folder / "records.txt"
        self.plan = self.folder / "audit.json"
        self.final.write_text("Sales grew.\nThe program caused the change.", encoding="utf8")
        self.source.write_text("At one test site\nsales grew by 8%. However,\ncontrol sites grew by 9%.", encoding="utf8")
        self.task = {"final_sha256": sha256(self.final),
                     "sources": [{"id": "records", "path": self.source.name, "sha256": sha256(self.source)}],
                     "claims": [{"id": "change", "draft": {"quote": "Sales grew."}, "evidence": [
                         {"source_id": "records", "role": "support", "quote": "sales grew by 8%"}]},
                         {"id": "cause", "draft": {"quote": "The program caused the change."}, "evidence": [
                         {"source_id": "records", "role": "qualify", "quote": "control sites grew by 9%."}]}]}

    def inspect(self):
        self.plan.write_text(json.dumps(self.task), encoding="utf8")
        return report(self.final, self.plan)

    def test_located_quote_includes_limiting_context_no_entailment(self):
        result = self.inspect()
        self.assertEqual(result["status"], "located")
        self.assertEqual(result["semantic_support"], "not_assessed")
        e = result["claims"][0]["evidence"][0]
        self.assertEqual((e["location"]["line"], e["evidence_id"]), (2, "E1"))
        self.assertIn("one test site", e["context"]["before"])
        self.assertIn("control sites grew by 9%", e["context"]["after"])
        self.assertEqual(result["sources"][0]["sha256"], sha256(self.source))
        self.assertEqual(result["plan_sha256"], sha256(self.plan))

    def test_multiple_roles_and_distinct_evidence_ids(self):
        self.task["claims"][1]["evidence"].extend([
            {"source_id": "records", "role": "contradict", "quote": "sales grew by 8%"},
            {"source_id": "records", "role": "insufficient", "quote": "one test site"}])
        row = self.inspect()["claims"][1]
        self.assertEqual(row["status"], "located")
        self.assertEqual([e["evidence_id"] for e in row["evidence"]], ["E1", "E2", "E3"])

    def test_unknown_source_or_empty_evidence_does_not_hide_other_claim(self):
        for evidence in ([], [{"source_id": "absent", "role": "context", "quote": "sales"}]):
            with self.subTest(evidence=evidence):
                self.task["claims"][1]["evidence"] = evidence
                result = self.inspect()
                self.assertEqual(result["status"], "needs_review")
                self.assertEqual([c["status"] for c in result["claims"]], ["located", "needs_review"])

    def test_stale_source_does_not_hide_sound_source(self):
        stale = self.folder / "old-source.txt"
        stale.write_text("Changed text", encoding="utf8")
        self.task["sources"].append({"id": "stale", "path": stale.name, "sha256": "a"*64})
        self.task["claims"][1]["evidence"][0]["source_id"] = "stale"
        result = self.inspect()
        self.assertEqual(result["sources"][1]["status"], "source_changed")
        self.assertEqual(result["claims"][1]["evidence"][0]["status"], "source_changed")
        self.assertEqual(result["claims"][0]["status"], "located")

    def test_unreadable_sources_have_per_item_status(self):
        for name in ("missing.txt", "broken.docx", "image.png"):
            file = self.folder / name
            if not name.startswith("missing"):
                file.write_bytes(b"Not a readable document.")
            self.task["sources"][0].update(path=name, sha256=sha256(file) if file.exists() else "f"*64)
            with self.subTest(name=name):
                result = self.inspect()
                self.assertEqual(result["sources"][0]["status"], "unreadable")
                self.assertEqual(result["claims"][0]["draft"]["status"], "located")

    def test_stale_draft_preserves_originals(self):
        self.final.write_text("different draft", encoding="utf8")
        row = self.inspect()["claims"][0]
        self.assertEqual(row["draft"]["status"], "draft_changed")
        self.assertEqual(row["evidence"][0]["status"], "located")
        self.assertEqual(row["status"], "needs_review")

    def test_copied_final_is_not_independent_evidence(self):
        self.source.write_bytes(self.final.read_bytes())
        for path in (self.source, self.final):
            self.task["sources"][0].update(path=path.name, sha256=sha256(path))
            with self.subTest(path=path):
                res = self.inspect()
                self.assertEqual(res["sources"][0]["status"], "same_as_draft")
                self.assertEqual(res["claims"][0]["evidence"][0]["status"], "same_as_draft")

    def test_duplicate_identifiers_ambiguous_plan(self):
        for key in ("claims", "sources"):
            self.task[key].append(self.task[key][0])
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "duplicate"):
                self.inspect()
            self.task[key].pop()

    def test_copy_of_source_has_locations_and_flags_shared_bytes(self):
        other = self.folder / "verbatim-copy.md"
        other.write_bytes(self.source.read_bytes())
        self.task["sources"].append({"id": "copy", "path": other.name, "sha256": sha256(other)})
        self.task["claims"][1]["evidence"][0]["source_id"] = "copy"
        result = self.inspect()
        self.assertEqual(result["status"], "located")
        self.assertEqual([s["same_bytes_as"] for s in result["sources"]], [["copy"], ["records"]])

    def test_file_replaced_during_inspection_invalidates_cached_locations(self):
        def modified(*args):
            self.source.write_text("A newer version", encoding="utf8")
            return locate(*args)
        with patch("check_claim_sources.locate", side_effect=modified):
            r = self.inspect()
        self.assertEqual(r["claims"][0]["draft"]["status"], "located")
        evidence = r["claims"][0]["evidence"][0]
        self.assertEqual(evidence["status"], "source_changed")
        self.assertNotIn("context", evidence)
        self.assertNotIn("location", evidence)

    def test_digest_and_selector_errors_fail_explicitly(self):
        for row in ({"quote": "sites", "pp": 1}, {"quote": "sites", "page": True}, {"quote": " "}):
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.task["claims"][0]["draft"] = row
                self.inspect()
        self.task["final_sha256"] = ""
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.inspect()

    def test_repeat_requires_context_and_same_page_coordinates(self):
        self.source.write_text("Year 1: sales grew by 8%.\nYear 2: sales grew by 8%.", encoding="utf8")
        self.task["sources"][0]["sha256"] = sha256(self.source)
        anchor = self.task["claims"][0]["evidence"][0]
        self.assertEqual(self.inspect()["claims"][0]["evidence"][0]["status"], "ambiguous")
        anchor["prefix"] = "Year 2:"
        item = self.inspect()["claims"][0]["evidence"][0]
        self.assertEqual(item["location"]["line"], 2)
        self.assertTrue(item["context"]["before"].endswith("Year 2: "))

    def test_english_word_boundary_and_multiline_extract(self):
        self.task["claims"][0]["evidence"][0]["quote"] = "ale"
        self.assertEqual(self.inspect()["claims"][0]["evidence"][0]["status"], "not_found")
        self.task["claims"][0]["evidence"][0]["quote"] = "site   sales"
        self.assertEqual(self.inspect()["claims"][0]["evidence"][0]["location"]["end_line"], 2)

    def test_word_table_and_hidden_runs(self):
        p = self.folder / "case.docx"
        body = ('<w:p><w:r><w:t>One location</w:t></w:r></w:p><w:tbl><w:tr><w:tc>'
                '<w:p><w:r><w:t>sales grew by 8%</w:t></w:r></w:p></w:tc></w:tr></w:tbl>')
        docx(p, body)
        self.task["sources"][0].update(path=p.name, sha256=sha256(p))
        item = self.inspect()["claims"][0]["evidence"][0]
        self.assertEqual(item["location"]["line"], 2)
        self.assertIn("One location", item["context"]["before"])
        docx(p, body.replace("<w:t>sales", "<w:rPr><w:vanish/></w:rPr><w:t>sales"))
        self.task["sources"][0]["sha256"] = sha256(p)
        self.assertEqual(self.inspect()["claims"][0]["evidence"][0]["status"], "visual_review")

    @unittest.skipUnless(importlib.util.find_spec("pypdf") or importlib.util.find_spec("pdfplumber"), "PDF reader")
    def test_pdf_physical_page_and_continuation_caveat(self):
        p = self.folder / "case.pdf"
        make_pdf(p, [["Startup note."], ["sales grew by 8%"], ["Only one quarter was observed."]])
        self.task["sources"][0].update(path=p.name, sha256=sha256(p))
        self.task["claims"][0]["evidence"][0]["page"] = 2
        item = self.inspect()["claims"][0]["evidence"][0]
        self.assertEqual(item["location"]["physical_page"], 2)
        self.assertIn("Only one quarter", item["context"]["next_page_start"])
        self.task["claims"][0]["evidence"][0]["page"] = 4
        self.assertEqual(self.inspect()["claims"][0]["evidence"][0]["status"], "page_out_of_range")

    def test_cli_output_is_utf8_repeatable_and_never_replaces_an_input(self):
        self.final.write_text("销售额增加。", encoding="utf8")
        self.task["final_sha256"] = sha256(self.final)
        self.task["claims"][0]["draft"]["quote"] = "销售额增加。"
        self.inspect()
        cli = [sys.executable, "-B", str(ROOT / "scripts/check_claim_sources.py"),
               str(self.final), str(self.plan), "--output"]
        dest = self.folder / "report.json"
        dest.write_text("previous version", encoding="utf8")
        proc = subprocess.run(cli + [str(dest)], capture_output=True)
        self.assertEqual((proc.returncode, proc.stdout), (1, b""), proc.stderr)
        payload = dest.read_bytes().decode("utf-8")
        self.assertIn("销售额增加。", payload)
        self.assertEqual(json.loads(payload)["claims"][0]["status"], "located")
        for path in (self.final, self.plan, self.source):
            previous = path.read_bytes()
            proc = subprocess.run(cli + [str(path)], capture_output=True)
            self.assertEqual(proc.returncode, 2, proc.stderr)
            self.assertEqual(path.read_bytes(), previous)

    def test_cli_exit_codes_and_inputs_preserved(self):
        self.inspect()
        original = self.final.read_bytes(), self.source.read_bytes()
        cli = [sys.executable, "-X", "utf8", "-B", str(ROOT/"scripts/check_claim_sources.py"),
               str(self.final), str(self.plan)]
        for expected in (0, 1, 2):
            proc = subprocess.run(cli, cwd=self.folder.parent, capture_output=True)
            self.assertEqual(proc.returncode, expected, proc.stderr)
            if expected == 0:
                self.task["claims"][0]["draft"]["quote"] = "unwritten"
                self.inspect()
            else:
                self.plan.write_text('{"claims":[],"claims":[]}', encoding="utf8")
        self.assertEqual((self.final.read_bytes(), self.source.read_bytes()), original)


if __name__ == "__main__":
    unittest.main()
