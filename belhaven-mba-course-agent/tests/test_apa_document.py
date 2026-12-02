"""Exercise the bibliography boundary, source identities and real document readers."""
from importlib.util import find_spec
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from apa_document import extract
from check_page_limit import PageText
from test_claim_sources import docx
from test_page_limit import make_pdf


class ApaDocumentTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def from_text(self, text, ext=".txt"):
        path = self.folder / ("actual" + ext)
        path.write_text(text, encoding="utf-8")
        return extract(path)

    def test_names_nodate_dates_markdown_heading_and_source_lines(self):
        data = self.from_text(
            "We discuss references in class.\n## References\n"
            "O’Neil, É., de la Cruz, A.-M., & Wang, B. (2021b). Governance.\n"
            "World Health Organization. (n.d.). Standards.\n"
            "U.S. Securities and Exchange Commission. (2022, June 25). Audit report.\n", ".md")
        self.assertEqual([r["authors"] for r in data["references"]], [
            ["O’Neil", "de la Cruz", "Wang"], ["World Health Organization"], ["U.S. Securities and Exchange Commission"]])
        self.assertEqual([r["year"] for r in data["references"]], ["2021b", "n.d.", "2022"])
        self.assertEqual(data["references"][2]["location"], "line 5")
        self.assertEqual(data["issues"], [])

    def test_body_citations_broken_across_text_lines(self):
        data = self.from_text("The report (Lee,\n2020) found this.\nLee\n(2020) also wrote more.\nReferences\n"
                              "Lee, A. (2020). Research.\n")
        self.assertEqual(data["body"], [
            {"text": "The report (Lee, 2020) found this.", "location": "line 1 – line 2"},
            {"text": "Lee (2020) also wrote more.", "location": "line 3 – line 4"}])

    def test_wrapped_authors_title_and_link_stay_in_one_record(self):
        data = self.from_text("References\nXu, S.,\n& Lee, B. (2023). A detailed\n"
                              "review of market entries.\nhttps://example.org/report\nWu, J. (2024). Next.\n")
        self.assertEqual(len(data["references"]), 2)
        row = data["references"][0]
        self.assertEqual(row["authors"], ["Xu", "Lee"])
        self.assertTrue(row["text"].endswith("https://example.org/report"))
        self.assertEqual(row["location"], "line 2 – line 5")

    def test_two_sections_do_not_silently_claim_full_coverage(self):
        data = self.from_text("References\nIntroduction.\nText (Lee, 2020).\nReferences\nLee, A. (2020). Title.\n"
                              "Appendix A\nA table uses Li (2025).")
        self.assertEqual({r["code"] for r in data["issues"]}, {"multiple_reference_headings", "supplement_after_references"})
        self.assertEqual(data["body"][-1]["location"], "line 7")
        self.assertNotIn("table", data["references"][0]["text"])

    def test_publisher_line_and_standalone_next_author_have_different_boundaries(self):
        data = self.from_text("References\nXu, S. (2021). Cases in finance.\nUniversity Press.\n"
                              "Reporting Council.\n(2020). Annual statistics.")
        self.assertEqual(data["issues"], [])
        self.assertTrue(data["references"][0]["text"].endswith("University Press."))
        self.assertEqual(data["references"][1]["location"], "line 4 – line 5")

    def test_supplement_with_colon_title_reenters_body(self):
        data = self.from_text("References\nWu, J. (2021). Source.\nAppendix: Supporting data\n(Wu, 2021)")
        self.assertEqual(data["body"], [{"text": "(Wu, 2021)", "location": "line 4"}])

    def test_repeated_bibliography_heading_retains_refs_on_both_pages(self):
        data = self.from_text("Body.\nReferences\nWu, J. (2021). Book.\nReferences\nLiu,\nA. (2010). Earlier book.")
        self.assertEqual([r["authors"] for r in data["references"]], [["Wu"], ["Liu"]])
        self.assertEqual(data["references"][1]["location"], "line 5 – line 6")
        self.assertEqual([r["code"] for r in data["issues"]], ["multiple_reference_headings"])

    def test_missing_heading_or_unknown_authors_and_dates_are_not_clean(self):
        self.assertIn("reference_heading_missing", [r["code"] for r in self.from_text("We cite references.")["issues"]])
        data = self.from_text("References\nTsai, M. (2022). Operations.\nKo, A. Missing date.\n"
                              "Unknown title. (2020). Publisher.\nLin, C. (2019).")
        self.assertEqual([r["authors"] for r in data["references"]], [["Tsai"], ["Lin"]])
        self.assertEqual([r["code"] for r in data["issues"]],
                         ["unparsed_reference", "author_needs_review", "reference_details_missing"])

    def test_word_table_body_and_hidden_markup(self):
        p = self.folder / "final.docx"
        rows = ("<w:p><w:r><w:t>First paragraph.</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r>"
                "<w:t>Table source (Lee, 2021).</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
                "<w:p><w:r><w:rPr><w:vanish/></w:rPr><w:t>Hidden</w:t></w:r></w:p>"
                "<w:p><w:r><w:t>References</w:t></w:r></w:p><w:p><w:r><w:t>Lee, A. (2021). Service."
                "</w:t></w:r></w:p>")
        docx(p, rows)
        data = extract(p)
        self.assertEqual(data["body"][1], {"text":"Table source (Lee, 2021).", "location":"paragraph 2"})
        self.assertEqual(data["references"][0]["location"], "paragraph 5")
        self.assertIn("visual_review", [r["code"] for r in data["issues"]])

    @unittest.skipUnless(find_spec("pypdf") or find_spec("pdfplumber"), "PDF reader required")
    def test_pdf_reference_spans_physical_pages(self):
        p = self.folder / "final.pdf"
        make_pdf(p, [["Evidence (Xu, 2020).", "References", "Xu, A. (2020). Regional"],
                     ["performance and service outcomes.", "Liu, C. (2019). Separate."]])
        data = extract(p)
        self.assertEqual(data["references"][0]["location"], "page 1, line 3 – page 2, line 1")
        self.assertIn("service outcomes.", data["references"][0]["text"])
        self.assertEqual(data["body"][0]["location"], "page 1, line 1")

    def test_partial_pdf_with_unreadable_page_preserves_known_work(self):
        pages = [PageText("", True), PageText("References\nChen, A. (2016). Controls.", False)]
        with patch("apa_document.read_body", return_value=(pages, "pypdf")):
            data = extract(self.folder / "paper.pdf")
        self.assertEqual(data["issues"][0]["location"], "page 1")
        self.assertEqual(data["references"][0]["authors"], ["Chen"])
