import hashlib
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from compare_pdf_pages import compare_pages
from test_page_limit import make_pdf


@unittest.skipUnless(all(find_spec(x) for x in ("pypdfium2", "PIL")), "optional PDFium and Pillow needed")
class AppearanceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.original = self.folder / "approved.pdf"
        self.final = self.folder / "upload.pdf"
        make_pdf(self.original, [["Operating margin."]])
        self.final.write_bytes(self.original.read_bytes())
        self.fingerprint = hashlib.sha256(self.original.read_bytes()).hexdigest()

    def command(self, *args):
        return subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "compare_pdf_pages.py"),
                               str(self.original), str(self.final), *map(str, args)],
                              capture_output=True, encoding="utf-8")

    def test_verified_reference_and_distinct_bytes_can_render_identically(self):
        self.final.write_bytes(self.final.read_bytes() + b"\n% publication-copy\n")
        run = self.command("--reference-sha256", self.fingerprint.upper())
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual((result["status"], result["reference_binding"]), ("same_render", "matched"))
        self.assertNotEqual(result["reference_sha256"], result["final_sha256"])
        self.assertEqual(result["changed_pages"], [])

    @unittest.skipUnless(find_spec("pypdf"), "pypdf required to append vector graphics")
    def test_overlay_changes_pixels_while_extracted_text_stays_identical(self):
        from pypdf import PdfReader, PdfWriter
        from pypdf.generic import DecodedStreamObject, NameObject
        writer = PdfWriter(clone_from=self.original)
        page = writer.pages[0]
        stream = DecodedStreamObject()
        stream.set_data(page.get_contents().get_data() + b"\nq 1 1 1 rg 68 713 105 20 re f Q\n")
        page[NameObject("/Contents")] = writer._add_object(stream)
        writer.write(self.final)
        self.assertEqual(PdfReader(self.original).pages[0].extract_text(), PdfReader(self.final).pages[0].extract_text())
        previews = self.folder / "visual"
        run = self.command("--diff-dir", previews)
        self.assertEqual(run.returncode, 1, run.stderr)
        row = json.loads(run.stdout)["pages"][0]
        self.assertEqual((row["physical_page"], row["status"]), (1, "pixels_changed"))
        x1, y1, x2, y2 = row["bbox_pixels"]
        self.assertTrue(0 <= x1 < x2 and 0 <= y1 < y2)
        from PIL import Image
        with Image.open(previews / row["preview"]) as preview:
            self.assertEqual(preview.format, "PNG")
            self.assertGreater(preview.width, 2 * x2)

    @unittest.skipUnless(find_spec("pypdf"), "pypdf required to create annotation appearance")
    def test_annotation_appearance_is_included_in_render(self):
        from pypdf import PdfWriter
        from pypdf.generic import (ArrayObject, DecodedStreamObject, DictionaryObject,
                                   NameObject, NumberObject)
        writer = PdfWriter(clone_from=self.original)
        box = lambda numbers: ArrayObject([NumberObject(v) for v in numbers])
        appearance = DecodedStreamObject()
        appearance.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Form"),
                           NameObject("/BBox"): box([0, 0, 24, 24]), NameObject("/Resources"): DictionaryObject()})
        appearance.set_data(b"1 0 0 rg 0 0 24 24 re f")
        annotation = DictionaryObject({NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Square"),
                                       NameObject("/Rect"): box([50, 50, 74, 74]), NameObject("/F"): NumberObject(4),
                                       NameObject("/AP"): DictionaryObject({NameObject("/N"): writer._add_object(appearance)})})
        writer.pages[0][NameObject("/Annots")] = ArrayObject([writer._add_object(annotation)])
        writer.write(self.final)
        row = compare_pages(self.original, self.final)["pages"][0]
        self.assertEqual(row["status"], "pixels_changed")

    def test_dimension_change_even_without_new_text(self):
        # Equal-width ASCII replacement keeps the generated PDF cross-reference offsets valid.
        self.final.write_bytes(self.final.read_bytes().replace(b"612 792", b"612 795"))
        result = compare_pages(self.original, self.final)
        self.assertEqual(result["changed_pages"], [1])
        self.assertEqual(result["pages"][0]["status"], "page_size_changed")
        self.assertNotEqual(result["pages"][0]["reference_size"], result["pages"][0]["final_size"])

    def test_extra_and_missing_pages_each_have_a_physical_number(self):
        make_pdf(self.final, [["Operating margin."], ["New appendix."]])
        for left, right, expected in ((self.original, self.final, "extra_page"),
                                      (self.final, self.original, "missing_page")):
            result = compare_pages(left, right)
            self.assertEqual(result["changed_pages"], [2])
            self.assertEqual(result["pages"][1]["status"], expected)

    def test_stale_pin_rejects_an_otherwise_matching_render(self):
        previews = self.folder / "should-not-appear"
        run = self.command("--reference-sha256", "0" * 64, "--diff-dir", previews)
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertEqual(json.loads(run.stdout)["status"], "reference_changed")
        self.assertFalse(previews.exists())

    def test_empty_reference_pin_is_an_invalid_input(self):
        run = self.command("--reference-sha256", "")
        self.assertEqual(run.returncode, 2, run.stdout)
        self.assertEqual(json.loads(run.stdout)["status"], "incomplete")

    def test_no_self_reference_or_overwriting_previous_previews(self):
        with self.assertRaises(ValueError):
            compare_pages(self.original, self.original)
        existing = self.folder / "existing"
        existing.mkdir()
        marker = existing / "notes.txt"
        marker.write_bytes(b"preserve")
        run = self.command("--diff-dir", existing)
        self.assertEqual(run.returncode, 2, run.stdout)
        self.assertEqual(marker.read_bytes(), b"preserve")


if __name__ == "__main__":
    unittest.main()
