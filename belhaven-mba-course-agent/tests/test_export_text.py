import hashlib
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.sax.saxutils import escape
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_export_text import compare, tokens
from check_page_limit import PageText
from test_page_limit import make_pdf

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PDF_AVAILABLE = find_spec("pypdf") or find_spec("pdfplumber")


def para(text):
    return "<w:p><w:r><w:t>" + escape(text) + "</w:t></w:r></w:p>"


def write_word(path, paragraphs, *, header=None, extra=""):
    with ZipFile(path, "w") as z:
        body = "".join(para(line) for line in paragraphs) + extra
        if header is not None:
            body += '<w:sectPr><w:headerReference r:id="rh" w:type="default"/></w:sectPr>'
            z.writestr("word/_rels/document.xml.rels",
                       '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       f'<Relationship Id="rh" Type="{R}/header" Target="header1.xml"/></Relationships>')
            z.writestr("word/header1.xml", f'<w:hdr xmlns:w="{W}">{header}</w:hdr>')
        z.writestr("word/document.xml", f'<w:document xmlns:w="{W}" xmlns:r="{R}"><w:body>{body}</w:body></w:document>')


class ExportTextTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.word, self.pdf = (Path(tmp.name) / name for name in ("source.docx", "final.pdf"))
        self.paragraphs = ["The board met.", "Revenue was 105.", "The margin rose."]
        write_word(self.word, self.paragraphs)
        make_pdf(self.pdf, [self.paragraphs])

    def run_pdf(self, pages):
        if not PDF_AVAILABLE:
            self.skipTest("needs pypdf or pdfplumber")
        make_pdf(self.pdf, pages)
        return compare(self.word, self.pdf)

    def test_reflow_whitespace_without_text_changes(self):
        report = self.run_pdf([["The board   met.", "Revenue was"], ["105.", "The margin rose."]])
        self.assertEqual(report["status"], "text_matches")
        self.assertEqual(report["physical_pages"], 2)
        self.assertEqual(report["visual_layout"], "not_assessed")
        self.assertEqual(report["pdf_sha256"], hashlib.sha256(self.pdf.read_bytes()).hexdigest())

    def test_missing_paragraph_and_location(self):
        report = self.run_pdf([[self.paragraphs[0], self.paragraphs[-1]]])
        self.assertEqual(report["status"], "differences")
        change = report["differences"][0]
        self.assertEqual(change["operation"], "delete")
        self.assertEqual(change["source_paragraphs"]["from"], 2)
        self.assertEqual(change["pdf_physical_pages"], {"before": 1, "after": 1})

    def test_amount_change(self):
        result = self.run_pdf([[self.paragraphs[0]], ["Revenue was 150.", self.paragraphs[-1]]])
        delta = result["differences"][0]
        self.assertEqual(delta["source_paragraphs"]["tokens"], ["105"])
        self.assertEqual(delta["pdf_physical_pages"]["tokens"], ["150"])
        self.assertEqual(delta["pdf_physical_pages"]["from"], 2)

    def test_punctuation_case_or_whole_word_changes(self):
        for modified in ["Revenue was -105.", "Revenue was 105!", "REVENUE was 105.", "Revenuewas 105."]:
            with self.subTest(modified=modified):
                self.assertEqual(self.run_pdf([[self.paragraphs[0], modified, self.paragraphs[2]]])["status"],
                                 "differences")

    def test_added_text_and_reordered_paragraphs(self):
        inserted = self.run_pdf([self.paragraphs + ["Extra"]])
        self.assertEqual(inserted["differences"][0]["operation"], "insert")
        reordered = self.run_pdf([self.paragraphs[::-1]])
        self.assertEqual(reordered["status"], "differences")

    def test_supported_static_header_scoped_to_page_edge(self):
        write_word(self.word, self.paragraphs, header=para("Case memo"))
        report = self.run_pdf([["Case memo", self.paragraphs[0]], ["Case memo", *self.paragraphs[1:]]])
        self.assertEqual(report["status"], "text_matches")
        self.assertEqual([r["page"] for r in report["excluded_running_lines"]], [1, 2])
        report = self.run_pdf([[self.paragraphs[0], "Case memo", *self.paragraphs[1:]]])
        self.assertEqual(report["status"], "differences")

    def test_complex_or_ambiguous_source_margin(self):
        write_word(self.word, self.paragraphs, header='<w:p><w:fldSimple w:instr="NUMPAGES"/></w:p>')
        self.assertEqual(self.run_pdf([self.paragraphs])["status"], "needs_visual_review")
        write_word(self.word, self.paragraphs, header=para(self.paragraphs[0]))
        report = self.run_pdf([self.paragraphs])
        self.assertFalse(report["excluded_running_lines"])
        self.assertEqual(report["status"], "needs_visual_review")

    def test_bare_page_fields_require_matching_numeric_physical_page(self):
        simple = '<w:p><w:fldSimple w:instr=" PAGE "><w:r><w:t>1</w:t></w:r></w:fldSimple></w:p>'
        complex_page = ('<w:p><w:r><w:fldChar w:fldCharType="begin"/></w:r>'
                        '<w:r><w:instrText> PA</w:instrText><w:instrText>GE </w:instrText></w:r>'
                        '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r>'
                        '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>')
        for h in (simple, complex_page):
            write_word(self.word, self.paragraphs, header=h)
            report = self.run_pdf([["1", *self.paragraphs[:2]], ["2", self.paragraphs[2]]])
            self.assertEqual(report["status"], "text_matches")
            self.assertEqual([r["text"] for r in report["excluded_running_lines"]], ["1", "2"])
            wrong = self.run_pdf([["1", *self.paragraphs[:2]], ["7", self.paragraphs[2]]])
            self.assertEqual(wrong["status"], "differences")
        write_word(self.word, ["1", *self.paragraphs], header=simple)
        overlap = self.run_pdf([["1", *self.paragraphs]])
        self.assertEqual(overlap["status"], "needs_visual_review")
        self.assertEqual(overlap["ambiguous_page_numbers"], [1])
        write_word(self.word, self.paragraphs, header=simple, extra='<w:sectPr><w:pgNumType w:start="4"/></w:sectPr>')
        self.assertEqual(self.run_pdf([["4", *self.paragraphs]])["status"], "needs_visual_review")

    @unittest.skipUnless(find_spec("docx"), "needs python-docx to generate a Word office fixture")
    def test_word_generated_table_cells_follow_source_order(self):
        from docx import Document
        paper = Document()
        paper.add_paragraph("Revenue by market")
        table = paper.add_table(rows=2, cols=2)
        for i, pair in enumerate([("Area", "Sales"), ("East", "105")]):
            for j, value in enumerate(pair):
                table.cell(i, j).text = value
        paper.save(self.word)
        report = self.run_pdf([["Revenue by market", "Area Sales", "East 105"]])
        self.assertEqual(report["status"], "text_matches")
        delta = self.run_pdf([["Revenue by market", "Area Sales", "East 150"]])["differences"][0]
        self.assertEqual(delta["source_paragraphs"]["from"], 5)

    def test_visual_or_dynamic_source_content(self):
        for extra in ("<w:p><w:drawing/></w:p>", '<w:fldSimple w:instr="DATE"/>',
                      "<w:sectPr><w:cols w:num=\"2\"/></w:sectPr>", "<w:p><w:ins/></w:p>"):
            write_word(self.word, self.paragraphs, extra=extra)
            self.assertEqual(self.run_pdf([self.paragraphs])["status"], "needs_visual_review")

    def test_blank_and_image_pages(self):
        self.assertEqual(self.run_pdf([[], self.paragraphs])["uncertain_pdf_pages"], [1])
        with patch("check_export_text.read_pdf", return_value=(1, [PageText(" ".join(self.paragraphs), True)])):
            result = compare(self.word, self.pdf)
            self.assertEqual(result["difference_count"], 0)
            self.assertEqual(result["status"], "needs_visual_review")

    def test_unreadable_pdf_has_no_passing_verdict(self):
        with patch("check_export_text.read_pdf", side_effect=ValueError("unreadable")):
            result = compare(self.word, self.pdf)
            self.assertEqual(result["status"], "needs_visual_review")
            self.assertEqual(set(result["reader_errors"]), {"pypdf", "pdfplumber"})

    def test_unicode_boundaries(self):
        self.assertEqual(tokens("证据增加。"), tokens("证据\n增加。"))
        self.assertNotEqual(tokens("5.5%"), tokens("5,5%"))
        self.assertNotEqual(tokens("cost saving"), tokens("costsaving"))
        self.assertNotEqual(tokens("AB"), tokens("A B"))

    def test_hash_race(self):
        with patch("check_export_text.sha256", side_effect=["a", "b", "changed"]), \
             patch("check_export_text.read_pdf", return_value=(1, [PageText(" ".join(self.paragraphs), False)])):
            with self.assertRaisesRegex(ValueError, "changed"):
                compare(self.word, self.pdf)

    def test_cli_contract(self):
        self.run_pdf([self.paragraphs])
        cmd = [sys.executable, "-X", "utf8", "-B", str(ROOT / "scripts/check_export_text.py"), str(self.word)]
        def invoke():
            return subprocess.run(cmd + [str(self.pdf)], capture_output=True, encoding="utf-8")
        actual = invoke()
        self.assertEqual(actual.returncode, 0, actual.stderr)
        self.assertEqual(json.loads(actual.stdout)["status"], "text_matches")
        make_pdf(self.pdf, [["New"]])
        self.assertEqual(invoke().returncode, 1)
        self.pdf.write_bytes(b"Not a PDF")
        self.assertEqual(invoke().returncode, 2)
