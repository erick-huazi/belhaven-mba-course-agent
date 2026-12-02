"""Regression cases for local source anchors and independent citation inventories."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_page_limit import PageText
from verify_citations import MAX_LOCATIONS, reconcile_keys, verify_quote
from test_page_limit import make_pdf


class CitationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "source.txt"

    def write(self, content):
        self.source.write_bytes(content.encode("utf-8-sig"))

    def test_original_coordinates_and_fingerprint(self):
        self.write("Heading\r\n  The board   requested an\r\n independent audit.\r\n")
        digest = hashlib.sha256(self.source.read_bytes()).hexdigest()
        output = verify_quote(self.source, "requested an independent audit", expected_hash=digest)
        self.assertEqual(output["source_binding"], "matched")
        self.assertEqual(output["source_sha256"], digest)
        self.assertEqual(output["status"], "unique")
        self.assertEqual(output["locations"], [dict(line=2, column=15, end_line=3, end_column=18)])
        self.write("The board requested an independent audit.")
        self.assertEqual(verify_quote(self.source, "audit", expected_hash=digest)["status"], "source_changed")

    def test_context_disambiguates_and_case_is_exact(self):
        self.write("They requested an audit today.\nWe requested an audit yesterday.")
        self.assertEqual(verify_quote(self.source, "an audit")["status"], "ambiguous")
        item = verify_quote(self.source, "an audit", "We requested", "yesterday.")
        self.assertEqual((item["status"], item["locations"][0]["line"]), ("unique", 2))
        self.assertNotEqual(item["anchor_sha256"], verify_quote(self.source, "an audit")["anchor_sha256"])
        for query in ["AN audit", "an audit tomorrow"]:
            self.assertEqual(verify_quote(self.source, query)["status"], "not_found")

    def test_ascii_word_edges_and_cjk(self):
        self.write("unapproved. approvedly. 董事会依法审计。")
        self.assertEqual(verify_quote(self.source, "approved")["status"], "not_found")
        self.assertEqual(verify_quote(self.source, "依法审计")["status"], "unique")

    def test_location_count_is_not_capped(self):
        self.write(("audit\n") * (MAX_LOCATIONS + 4))
        result = verify_quote(self.source, "audit")
        self.assertEqual(result["match_count_in_text"], MAX_LOCATIONS + 4)
        self.assertEqual(len(result["locations"]), MAX_LOCATIONS)
        self.assertTrue(result["locations_truncated"])

    def test_invalid_requests(self):
        self.write("Audit")
        for kwargs in [dict(text=" "), dict(text="Audit", expected_hash="invalid"), dict(text="Audit", page=1)]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                verify_quote(self.source, **kwargs)
        with self.assertRaises(ValueError):
            verify_quote(self.root / "report.docx", "Audit")

    def test_scanned_pdf_requires_review_even_with_a_text_hit(self):
        pdf = self.root / "source.pdf"
        pdf.write_bytes(b"%PDF")
        pages = [PageText("Independent audit.", False), PageText("", True)]
        with patch("verify_citations.read_pdf", return_value=(2, pages)):
            result = verify_quote(pdf, "Independent audit")
            self.assertEqual((result["status"], result["pages_for_visual_review"]), ("partial_text", [2]))
            self.assertEqual(verify_quote(pdf, "Independent audit", page=1)["status"], "unique")
            with self.assertRaises(ValueError):
                verify_quote(pdf, "Independent audit", page=3)

    @unittest.skipUnless(importlib.util.find_spec("pypdf") or importlib.util.find_spec("pdfplumber"),
                         "No PDF text extractor installed")
    def test_real_pdf_page_and_no_join_across_pages(self):
        pdf = self.root / "source.pdf"
        make_pdf(pdf, [["Cover"], ["Required evidence."], ["Required evidence."]])
        self.assertEqual(verify_quote(pdf, "Required evidence")["status"], "ambiguous")
        hit = verify_quote(pdf, "Required evidence.", page=3)
        self.assertEqual((hit["status"], hit["locations"][0]["physical_page"]), ("unique", 3))
        self.assertEqual(verify_quote(pdf, "Cover Required")["status"], "not_found")

    def test_pandoc_excludes_references_and_metadata(self):
        def cite(*keys):
            return {"t": "Cite", "c": [[{"citationId": k} for k in keys], []]}

        draft = {"meta": {"nocite": cite("z")}, "blocks": [
            {"t": "Para", "c": [cite("a", "b"), {"t": "Note", "c": [cite("a")]}]},
            {"t": "Div", "c": [["refs", [], []], [cite("z")]]}]}
        result = reconcile_keys(draft, [{"id": "a"}, {"id": "b"}])
        self.assertEqual((result["status"], result["citation_occurrences"]), ("aligned", 3))

    def test_key_mismatches_in_both_directions_and_duplicates(self):
        result = reconcile_keys(["ref-A", "ref-A", "ref-B"], ["ref-A", "ref-A", "ref-b"])
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["missing_reference_keys"], ["ref-B"])
        self.assertEqual(result["uncited_reference_keys"], ["ref-b"])
        self.assertEqual(result["duplicate_reference_keys"], ["ref-A"])
        self.assertEqual(reconcile_keys([], [])["status"], "needs_review")
        with self.assertRaises(ValueError):
            reconcile_keys(["ref-A"], [{"title": "missing key"}])

    def cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "scripts/verify_citations.py"), *map(str, args)],
                              capture_output=True, check=False)

    def test_cli_evidence_and_exit_codes(self):
        self.write("The board requested an independent audit.")
        hit = self.cli("quote", self.source, "--text", "an independent audit")
        self.assertEqual(hit.returncode, 0, hit.stderr)
        self.assertEqual(json.loads(hit.stdout)["locations"][0]["column"], 21)
        self.assertEqual(self.cli("quote", self.source, "--text", "an audit committee").returncode, 1)
        self.assertEqual(self.cli("quote", self.source, "--text", "", "--sha256", "bad").returncode, 2)
        body, refs = self.root / "body.json", self.root / "refs.json"
        body.write_text('["board-report"]', encoding="utf-8")
        refs.write_text('[{"id":"board-report"}]', encoding="utf-8")
        self.assertEqual(self.cli("keys", body, refs).returncode, 0)
        refs.write_text('[{"id":"unrelated"}]', encoding="utf-8")
        mismatch = self.cli("keys", body, refs)
        self.assertEqual(mismatch.returncode, 1)
        self.assertEqual(json.loads(mismatch.stdout)["missing_reference_keys"], ["board-report"])
        refs.write_text('[{"id":"one","id":"two"}]', encoding="utf-8")
        self.assertEqual(self.cli("keys", body, refs).returncode, 2)


if __name__ == "__main__":
    unittest.main()
