"""Offline regression cases. A PDF integration case runs for each available reader."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_page_limit import PageText, manual_roles, summarize, text_roles


def make_pdf(path, pages):
    """Write a small ASCII PDF with a text stream per physical page."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        ("<< /Type /Pages /Kids [" + " ".join(f"{4+2*i} 0 R" for i in range(len(pages)))
         + f"] /Count {len(pages)} >>").encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for page in pages:
        objects.append((f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                        f"/Resources << /Font << /F 3 0 R >> >> /Contents {len(objects)+2} 0 R >>").encode())
        stream = ("BT /F 12 Tf 15 TL 72 720 Td " +
                  " ".join(f"({line}) Tj T*" for line in page) + " ET").encode()
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")
    data = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(f"{i} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(data)
    data.extend(f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        data.extend(f"{offset:010} 00000 n \n".encode())
    data.extend(f"trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    path.write_bytes(data)


class PageLimitTests(unittest.TestCase):
    def result(self, lines, *, first=1, ignore=(), limit=2):
        pages = [PageText(text, False) for text in lines]
        return summarize(text_roles(pages, first, "References", list(ignore)), limit)

    def test_third_physical_page_with_cover(self):
        texts = ["Cover", "Analysis.", "Conclusion.", "References\nBibliography entry"]
        self.assertEqual(self.result(texts, first=2)["body_pages"], [2, 3])
        self.assertEqual(self.result(texts, first=1)["first_over_limit_page"], 3)

    def test_mixed_third_page(self):
        result = self.result(["Argument one.", "Argument two.", "One final sentence.\nReferences"])
        self.assertEqual(result["first_over_limit_page"], 3)
        self.assertEqual(result["roles_by_physical_page"][-1], "mixed")

    def test_running_header_at_boundary(self):
        pages = ["Argument.", "Other evidence.", "COURSE HEADER\n3\nReferences"]
        self.assertEqual(self.result(pages)["decision"], "needs_review")
        self.assertEqual(self.result(pages, ignore=["COURSE HEADER"])["decision"], "within_limit")

    def test_repeated_header_with_period(self):
        for header in ("WorldCom, Inc.", "This report is confidential."):
            pages = [header + "\nEvidence.", header + "\nFindings.", "3\n" + header + "\nReferences\nSource entry."]
            with self.subTest(header=header):
                self.assertEqual(self.result(pages)["decision"], "needs_review")
                self.assertEqual(self.result(pages, ignore=[header])["decision"], "within_limit")

    def test_ambiguous_name_and_short_genuine_conclusion(self):
        for label in ("Sample Holdings Ltd.", "Board of Directors.", "J. M. Carter."):
            self.assertEqual(self.result(["Evidence.", "Findings.", label + "\nReferences"])["unknown_pages"], [3])
        # Preserving the short sentence also matters when a header shares its page.
        pages = ["WorldCom, Inc.\nEvidence.", "WorldCom, Inc.\nFindings.",
                 "WorldCom, Inc.\nIt failed.\nReferences\nEntry."]
        self.assertEqual(self.result(pages)["first_over_limit_page"], 3)

    def test_short_spill_scan_and_blank(self):
        result = self.result(["Evidence.", "Analysis.", "continued\nReferences"])
        self.assertEqual(result["unknown_pages"], [3])
        roles = text_roles([PageText("Intro.", False), PageText("2", True),
                            PageText("", False), PageText("References", False)], 1, "References", [])
        self.assertEqual(summarize(roles, 3)["unknown_pages"], [2, 3])

    def test_no_silent_guess_of_boundary(self):
        for texts in (["Unrelated heading"], ["References", "References"]):
            with self.assertRaises(ValueError):
                self.result(texts)

    def test_visual_map(self):
        record = {"reviewed_by": "Example reviewer", "pdf_sha256": "demo", "total_pdf_pages": 3,
                  "pages": ["excluded", "body", "mixed"]}
        self.assertEqual(manual_roles(record, "demo", 3), record["pages"])
        for digest, count in (("other", 3), ("demo", 4)):
            with self.assertRaises(ValueError):
                manual_roles(record, digest, count)

    def test_minimum_excludes_cover_and_defers_unknown(self):
        self.assertEqual(summarize(["excluded", "body", "excluded"], 3, 2)["decision"], "under_limit")
        self.assertEqual(summarize(["body", "unknown", "excluded"], 3, 2)["decision"], "needs_review")
        self.assertEqual(summarize(["body", "mixed", "excluded"], 3, 2)["decision"], "within_limit")

    def test_cli(self):
        with tempfile.TemporaryDirectory(prefix="page-limit-test-") as directory:
            folder = Path(directory)
            pdf = folder / "sample 跨平台.pdf"
            make_pdf(pdf, [["Cover"], ["Main argument."], ["Analysis continues."],
                           ["The final sentence spills.", "References", "Example source."]])
            command = [sys.executable, "-X", "utf8", str(ROOT / "scripts" / "check_page_limit.py"),
                       str(pdf), "--max-pages", "2"]
            engines = [x for x in ("pypdf", "pdfplumber") if importlib.util.find_spec(x)]
            for engine in engines:
                with self.subTest(engine=engine):
                    proc = subprocess.run(command + ["--first-body-page", "2", "--end-heading", "References",
                                                      "--engine", engine], capture_output=True, encoding="utf8")
                    self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
                    self.assertEqual(json.loads(proc.stdout)["first_over_limit_page"], 4)
            record = {"reviewed_by": "Example reviewer", "pdf_sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(),
                      "total_pdf_pages": 4, "pages": ["excluded", "body", "body", "mixed"]}
            mapping = folder / "map.json"
            mapping.write_text(json.dumps(record), encoding="utf8")
            # -S hides site packages and exercises the standard-library fallback.
            proc = subprocess.run(command[:1] + ["-S"] + command[1:] + ["--page-map", str(mapping)],
                                  capture_output=True, encoding="utf8")
            result = json.loads(proc.stdout)
            self.assertEqual((proc.returncode, result["basis"], result["body_pages"]),
                             (1, "visual_page_map", [2, 3, 4]))


if __name__ == "__main__":
    unittest.main()
