from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from demo_apa_review import examples
from demo_final_review import write_json
from fingerprint_artifact import sha256
import review_apa
from review_final import review as review_final


class FinalApaTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "引用 样本"
        self.root.mkdir()
        examples(self.root)
        self.doc = self.root / "revised.docx"
        self.catalog = self.root / "library.json"

    def test_paired_labels_with_wrong_doi_require_revision(self):
        doc = self.root / "paired.docx"
        result = review_apa.review(doc, self.catalog)
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["pairing"]["status"], "matched")
        self.assertEqual(result["catalog"]["rows"][0]["status"], "field_conflict")
        self.assertIn("DOI 指向不同作品", review_apa.summary_text(result))
        self.assertEqual(review_apa.review(doc)["status"], "matched_in_scope")

    def test_summary_locates_printed_year_and_suggests_bibliography(self):
        result = review_apa.review(self.root / "initial.docx", self.catalog)
        text = review_apa.summary_text(result)
        for part in ("Chen", "2021", "2020", "Rivera", "paragraph"):
            self.assertIn(part, text)

    def test_bad_or_changed_catalog_keeps_visible_pairings(self):
        self.catalog.write_text('{"id":"one","id":"two"}', encoding="utf-8")
        result = review_apa.review(self.doc, self.catalog)
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["pairing"]["status"], "matched")
        with patch.object(review_apa, "sha256", side_effect=["a","one","two","a"]):
            self.catalog.write_text('[{"id":"1","title":"A title"}]', encoding="utf-8")
            self.assertEqual(review_apa.review(self.doc, self.catalog)["catalog"]["status"], "input_changed")

    def test_file_fingerprint_mismatch_and_mid_read_replace(self):
        self.assertEqual(review_apa.review(self.doc, expected_sha256="f"*64)["status"], "wrong_version")
        with patch.object(review_apa, "sha256", side_effect=["a","b"]):
            self.assertEqual(review_apa.review(self.doc)["status"], "input_changed")

    def test_review_apa_save_utf8_and_protect_inputs(self):
        command = [sys.executable, "-X", "utf8", "-B", str(SCRIPTS / "review_apa.py"),
                   str(self.doc), "--catalog", str(self.catalog), "--output"]
        output = self.root / "核对.json"
        subprocess.run(command + [str(output)], check=True, capture_output=True)
        self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["status"], "matched_in_scope")
        previous = sha256(self.doc)
        self.assertEqual(subprocess.run(command + [str(self.doc)], capture_output=True).returncode, 2)
        self.assertEqual(previous, sha256(self.doc))

    def test_all_three_drafts_at_normal_word_entrypoint(self):
        for name, expected in (("initial", "needs_review"), ("paired", "needs_review"),
                               ("revised", "selected_checks_passed")):
            with self.subTest(name=name):
                doc = self.root / (name + ".docx")
                result = review_final(doc, self.root / (name + "-plan.json"))
                self.assertEqual(result["status"], expected, result)
                row = next(r for r in result["checks"] if r["name"] == "apa")
                self.assertEqual(row["evidence"]["sha256"], sha256(doc))

    @unittest.skipUnless(find_spec("reportlab") and find_spec("pypdf"), "optional PDF libraries")
    def test_pdf_entrypoint_uses_citations_on_physical_pages(self):
        from reportlab.pdfgen.canvas import Canvas
        path = self.root / "paper.pdf"
        pdf = Canvas(str(path))
        pdf.drawString(40, 600, "Chen (2020) discussed reporting channels.")
        pdf.showPage()
        pdf.drawString(40, 700, "References")
        pdf.drawString(40, 620, "Chen, M. (2020). Internal reporting channels. Field Press.")
        pdf.save()
        plan = write_json(self.root, "plan.json", {"apa": {}})
        result = review_final(path, plan)
        row = next(r for r in result["checks"] if r["name"] == "apa")
        self.assertEqual(row["status"], "matched_in_scope", row)
        self.assertIn("1", row["evidence"]["pairing"]["citations"][0]["location"])
        self.assertIn("2", row["evidence"]["references"][0]["location"])

    def test_empty_paper_cannot_be_a_clean_result(self):
        path = self.root / "empty.txt"
        path.write_text("No citations here.", encoding="utf-8")
        self.assertEqual(review_apa.review(path)["status"], "needs_review")

    def test_personal_communication_only_does_not_require_a_reference_section(self):
        path = self.root / "interview.txt"
        text = "A manager explained the handoff (K. Lowe, personal communication, May 3, 2025)."
        path.write_text(text, encoding="utf-8")
        result = review_apa.review(path, self.catalog)
        self.assertEqual(result["status"], "matched_in_scope")
        self.assertEqual(result["catalog"]["status"], "no_reference_entries_expected")
        path.write_text(text + " Another source supported it (Wong, 2020).", encoding="utf-8")
        self.assertEqual(review_apa.review(path)["status"], "needs_review")
