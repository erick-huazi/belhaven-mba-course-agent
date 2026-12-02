import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from check_pdf_review import inspect

try:
    from pypdf import PdfWriter
    from pypdf.generic import (ArrayObject, DictionaryObject, NameObject, NumberObject,
                               TextStringObject)
except ImportError:
    PdfWriter = None


def pdf_dict(**entries):
    return DictionaryObject({NameObject("/" + k): v for k, v in entries.items()})


def annotate(writer, page, subtype, **entries):
    annotation = pdf_dict(Type=NameObject("/Annot"), Subtype=NameObject("/" + subtype),
                          Rect=ArrayObject([NumberObject(n) for n in (0, 0, 10, 10)]), **entries)
    ref = writer._add_object(annotation)
    target = writer.pages[page]
    target.setdefault(NameObject("/Annots"), ArrayObject()).append(ref)
    return ref


@unittest.skipIf(PdfWriter is None, "optional PDF review dependency pypdf unavailable")
class ReviewPDFTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "最终 稿.pdf"
        self.writer = PdfWriter()
        self.writer.add_blank_page(width=200, height=200)

    def examine(self):
        self.writer.write(str(self.file))
        digest = hashlib.sha256(self.file.read_bytes()).hexdigest()
        report = inspect(self.file)
        self.assertEqual(report["sha256"], digest)
        self.assertEqual(hashlib.sha256(self.file.read_bytes()).hexdigest(), digest)
        return report

    def command(self, expected):
        run = subprocess.run([sys.executable, "-X", "utf8", "-B", str(SCRIPTS / "check_pdf_review.py"),
                              str(self.file)], capture_output=True, encoding="utf-8")
        self.assertEqual(run.returncode, expected, run.stderr)
        return json.loads(run.stdout)

    def test_navigation_is_not_review_markup(self):
        annotate(self.writer, 0, "Link", A=pdf_dict(S=NameObject("/URI"), URI=TextStringObject("https://example.org")))
        self.writer.add_outline_item("First page", 0)
        result = self.examine()
        self.assertEqual((result["status"], result["link_count"], result["outline_present"]), ("clear", 1, True))
        self.assertFalse(self.command(0)["findings"])

    def test_markup_keeps_physical_page_numbers(self):
        self.writer.add_blank_page(width=200, height=200)
        for name in ("Text", "Popup", "Highlight", "StrikeOut"):
            annotate(self.writer, 1, name)
        result = self.examine()
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["counts"], {"review_markup": 4})
        self.assertEqual({f["page"] for f in result["findings"]}, {2})
        self.assertEqual(self.command(1)["status"], "needs_review")

    def test_file_annotation_and_catalog_embedded_names(self):
        self.writer.add_attachment("draft-notes.txt", b"NOT_FOR_REPORT")
        annotate(self.writer, 0, "FileAttachment", FS=pdf_dict(F=TextStringObject("page-note.txt")))
        result = self.examine()
        self.assertEqual(result["counts"], {"embedded_file": 1, "file_attachment": 1})
        self.assertEqual({i["file_name"] for i in result["findings"]}, {"draft-notes.txt", "page-note.txt"})
        self.assertNotIn("NOT_FOR_REPORT", str(result))

    def test_associated_files_without_name_tree(self):
        self.writer.root_object[NameObject("/AF")] = ArrayObject(
            [self.writer._add_object(pdf_dict(F=TextStringObject("appendix.csv")))])
        result = self.examine()
        self.assertEqual(result["findings"], [{"kind": "associated_file", "file_name": "appendix.csv"}])

    def test_widget_inherits_name_and_value_with_no_value_leak(self):
        parent = pdf_dict(FT=NameObject("/Tx"), T=TextStringObject("Student"), V=TextStringObject("PRIVATE_VALUE"))
        parent_ref = self.writer._add_object(parent)
        widget = annotate(self.writer, 0, "Widget", Parent=parent_ref)
        parent[NameObject("/Kids")] = ArrayObject([widget])
        self.writer.root_object[NameObject("/AcroForm")] = self.writer._add_object(
            pdf_dict(Fields=ArrayObject([parent_ref])))
        result = self.examine()
        self.assertEqual(result["counts"], {"form_field": 1, "form_widget": 1})
        for found in result["findings"]:
            self.assertEqual((found["field"], found["value_state"]), ("Student", "present"))
        self.assertNotIn("PRIVATE_VALUE", str(result))

    def test_checkbox_off_blank_and_silent_orphan(self):
        annotate(self.writer, 0, "Widget", FT=NameObject("/Btn"), AS=NameObject("/Off"), T=TextStringObject("Consent"))
        annotate(self.writer, 0, "Widget", FT=NameObject("/Tx"), V=TextStringObject(""))
        annotate(self.writer, 0, "Widget")
        result = self.examine()
        self.assertEqual([x["value_state"] for x in result["findings"]], ["off", "empty", "absent"])
        self.assertEqual(result["status"], "needs_review")

    def test_unknown_annotation_does_not_pass(self):
        annotate(self.writer, 0, "CustomMarkup")
        result = self.examine()
        self.assertEqual(result["findings"][0]["kind"], "other_annotation")
        self.assertEqual(result["status"], "needs_review")

    def test_link_without_navigation_target_keeps_review_status(self):
        annotate(self.writer, 0, "Link")
        result = self.examine()
        self.assertEqual(result["link_count"], 1)
        self.assertEqual(result["findings"][0]["kind"], "other_link")

    def test_xfa_needs_native_review(self):
        self.writer.root_object[NameObject("/AcroForm")] = pdf_dict(XFA=TextStringObject("xfa-data"))
        self.assertEqual(self.examine()["findings"], [{"kind": "xfa_form"}])

    def test_malformed_field_tree_is_incomplete(self):
        self.writer.root_object[NameObject("/AcroForm")] = pdf_dict(Fields=TextStringObject("bad array"))
        result = self.examine()
        self.assertEqual(result["status"], "incomplete")

    def test_encrypted_and_corrupt_exit_two(self):
        self.writer.encrypt("dummy-only")
        self.assertEqual(self.examine()["reason"], "encrypted_pdf")
        self.assertEqual(self.command(2)["status"], "incomplete")
        self.file.write_bytes(b"not a readable PDF file")
        result = self.command(2)
        self.assertEqual((result["status"], result["reason"]), ("incomplete", "unreadable_input"))
        self.assertEqual(len(result["sha256"]), 64)


class DependencyTests(unittest.TestCase):
    def test_missing_dependency_reports_incomplete_with_fingerprint(self):
        with TemporaryDirectory() as tmp, patch.dict(sys.modules, {"pypdf": None}):
            file = Path(tmp) / "sample.pdf"
            file.write_bytes(b"%PDF-1.4")
            result = inspect(file)
        self.assertEqual((result["status"], result["reason"]), ("incomplete", "dependency_unavailable"))
        self.assertEqual(len(result["sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
