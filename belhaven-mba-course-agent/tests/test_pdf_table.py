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
from check_pdf_table import compare_pdf


class PdfTableInputs(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.csv = self.root / "original.csv"
        self.pdf = self.root / "actual.pdf"
        self.csv.write_text("Market,Revenue (USD)\nEast,120\nWest,105\n", encoding="utf-8")
        self.pdf.write_bytes(b"%PDF-incomplete")
        self.rules = {"key": "Market", "columns": [{"name": "Revenue (USD)", "type": "number", "unit": "USD"}]}

    def check(self, page=2, table=1):
        return compare_pdf(self.csv, self.pdf, self.rules, page, table)

    def cli(self, *args):
        settings = self.root / "rules.json"
        settings.write_text(json.dumps(self.rules), encoding="utf-8")
        return subprocess.run([sys.executable, "-X", "utf8", "-B", str(SCRIPTS / "check_pdf_table.py"),
                               str(self.csv), str(self.pdf), str(settings), *args],
                              encoding="utf-8", capture_output=True)

    def test_unavailable_reader_retains_evidence_gap(self):
        with patch.dict(sys.modules, {"pdfplumber": None}):
            result = self.check()
        self.assertEqual(result["status"], "needs_review")
        self.assertIn("unavailable", result["unresolved"][0]["reason"])

    def test_invalid_selectors_and_missing_rule(self):
        self.assertEqual(self.cli("--page", "0").returncode, 2)
        self.assertEqual(self.cli().returncode, 2)
        self.rules["columns"] = []
        self.assertEqual(self.cli("--page", "1").returncode, 2)

    def test_source_binding_is_checked_before_pdf(self):
        self.rules["source_sha256"] = "0" * 64
        result = self.check()
        self.assertEqual(result["status"], "needs_review")
        self.assertIn("reference CSV changed", result["unresolved"][0]["reason"])


@unittest.skipUnless(find_spec("pdfplumber") and find_spec("reportlab"), "requires pdfplumber and reportlab")
class PdfTableFiles(unittest.TestCase):
    setUp = PdfTableInputs.setUp
    check = PdfTableInputs.check
    cli = PdfTableInputs.cli

    def build(self, rows=None, *, omit_grid=False, merge=False, second_table=False,
              cross=False, overlay=False, image=False, hidden=False):
        from reportlab.pdfgen.canvas import Canvas
        from reportlab.lib.utils import ImageReader
        from PIL import Image
        c = Canvas(str(self.pdf), pagesize=(480, 680))
        c.drawString(30, 640, "Summary on page one")
        c.showPage()
        rows = rows or [("Market", "Revenue (USD)"), ("West", "105.0"), ("East", "120.00")]

        def table(data, top):
            left, mid, right = 38, 170, 310
            bottom = top - 30*len(data)
            if not omit_grid:
                for x in (left, mid, right):
                    c.line(x, bottom, x, top - (30 if merge and x == mid else 0))
                for i in range(len(data)+1):
                    c.line(left, top-i*30, right, top-i*30)
            c.setFont("Helvetica", 10)
            for i, row in enumerate(data):
                c.drawString(left+6, top-i*30-19, row[0])
                x = mid-2 if cross and i == 1 else mid+6
                if hidden and i == 1:
                    text = c.beginText(x, top-i*30-19)
                    text.setTextRenderMode(3)
                    text.textOut(row[1])
                    text.setTextRenderMode(0)
                    c.drawText(text)
                else:
                    c.drawString(x, top-i*30-19, row[1])
            if overlay:
                c.setFillColorRGB(1, 1, 1)
                c.rect(mid+5, top-53, 30, 15, fill=1, stroke=0)
            if image:
                img = Image.new("RGB", (10, 8), "white")
                c.drawImage(ImageReader(img), mid+5, top-53, width=25, height=15)
        if second_table:
            table([("Group", "Note"), ("Budget", "Original")], 640)
        table(rows, 450)
        c.save()

    def test_reordered_cells_and_hash(self):
        self.build()
        result = self.check()
        self.assertEqual((result["status"], result["compared_cells"]), ("match", 2))
        self.assertTrue(result["row_order_changed"])
        self.assertEqual(result["pdf_location"]["physical_page"], 2)
        self.assertEqual(len(result["pdf_location"]["row_bounds"]), 3)
        self.assertEqual(len(result["final_sha256"]), 64)
        self.rules["row_order"] = "require"
        self.assertEqual(self.check()["status"], "different")

    def test_changed_wrong_source_and_omission(self):
        self.build([("Market", "Revenue (USD)"), ("West", "150.1"), ("North", "110")])
        result = self.check()
        self.assertEqual(result["missing_rows"], ["East"])
        self.assertEqual(result["extra_rows"], ["North"])
        self.assertEqual(result["status"], "different")
        cell = result["changed_cells"][0]
        self.assertEqual((cell["key"], cell["source_value"], cell["final_value"], cell["final_row"]),
                         ("West", "105", "150.1", 2))

    def test_require_page_and_table_identity(self):
        self.build(second_table=True)
        self.assertEqual(self.check(table=2)["status"], "match")
        self.assertEqual(self.check(table=1)["status"], "needs_review")
        for page, table in ((1,1), (3,1), (2,3)):
            self.assertEqual(self.check(page,table)["status"], "needs_review")

    def test_borderless_is_unknown_despite_perfect_words(self):
        self.build(omit_grid=True)
        self.assertEqual(self.check()["status"], "needs_review")
        self.assertEqual(self.check()["compared_cells"], 0)

    def test_merge_and_boundary_text_require_visual_review(self):
        for setting in ("merge", "cross"):
            self.build(**{setting: True})
            result = self.check()
            self.assertEqual(result["status"], "needs_review", setting)
            self.assertTrue(result["unresolved"])

    def test_graphic_covering_a_cell(self):
        for mode in ("image","overlay"):
            self.build(**{mode: True})
            self.assertEqual(self.check()["status"], "needs_review", mode)

    def test_invisible_digits_are_not_counted(self):
        self.build(hidden=True)
        result = self.check()
        self.assertEqual(result["status"], "needs_review")
        self.assertIn("rendering mode", result["unresolved"][0]["reason"])

    def test_scan_only_page(self):
        from PIL import Image
        from reportlab.pdfgen.canvas import Canvas
        from reportlab.lib.utils import ImageReader
        c = Canvas(str(self.pdf))
        c.drawImage(ImageReader(Image.new("RGB", (22,15), "white")), 20, 50, 200, 150)
        c.save()
        result = self.check(page=1)
        self.assertEqual(result["status"], "needs_review")
        self.assertIn("no extractable characters", result["unresolved"][0]["reason"])

    def test_mismatched_units_and_duplicate_keys(self):
        for rows in ([("Market", "Revenue (kUSD)"), ("West", "105"), ("East", "120")],
                     [("Market", "Revenue (USD)"), ("East", "120"), ("East", "105")]):
            self.build(rows)
            self.assertEqual(self.check()["status"], "needs_review")

    def test_real_cli(self):
        self.build()
        run = self.cli("--page", "2")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout)["pdf_location"]["physical_page"], 2)
        run = self.cli("--page", "1")
        self.assertEqual(run.returncode, 1)
        self.assertEqual(json.loads(run.stdout)["status"], "needs_review")


if __name__ == "__main__":
    unittest.main()
