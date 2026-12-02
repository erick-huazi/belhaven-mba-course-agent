import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import diagnose_page_budget as budget
from check_page_limit import PageText
from fingerprint_artifact import sha256
from test_page_limit import make_pdf

ENGINES = [name for name in ("pypdf", "pdfplumber") if importlib.util.find_spec(name)]


class PageBudgetTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.pdf = self.root / "定稿 final.pdf"
        self.rule = {"first_body_page": 2, "end_heading": "References", "max_pages": 2}
        make_pdf(self.pdf, [["Cover"], ["First argument."], ["Second argument."],
                            ["4", "The risk remains.", "References", "Cited in prose."]])

    def mapping(self, roles, pdf_hash=None):
        path = self.root / "visual.json"
        path.write_text(json.dumps({"pages": roles, "total_pdf_pages": len(roles), "reviewed_by": "example reviewer",
                                    "pdf_sha256": sha256(self.pdf) if pdf_hash is None else pdf_hash}), encoding="utf-8")
        return path

    @unittest.skipUnless(ENGINES, "PDF reader needed")
    def test_two_real_pdf_readers_keep_physical_line_and_drop_bibliography(self):
        for engine in ENGINES:
            with self.subTest(engine=engine):
                report = budget.diagnose(self.pdf, dict(self.rule, engine=engine))
                self.assertEqual(report["status"], "over_limit", report)
                self.assertEqual(report["overflow_word_count"], 3)
                self.assertEqual(report["body_pages"], [2, 3, 4])
                page, = report["overflow_pages"]
                self.assertEqual(page["physical_page"], 4)
                self.assertEqual(page["lines"], [{"line": 2, "text": "The risk remains."}])
                self.assertNotIn("Cited in prose.", json.dumps(report))

    @unittest.skipUnless(ENGINES, "PDF reader needed")
    def test_two_overflow_pages_including_mixed_boundary(self):
        make_pdf(self.pdf, [["Cover"], ["Alpha begins."], ["We need evidence."],
                            ["Retain its source.", "References", "Exclude this book."]])
        report = budget.diagnose(self.pdf, dict(self.rule, max_pages=1))
        self.assertEqual([p["physical_page"] for p in report["overflow_pages"]], [3, 4])
        self.assertEqual(report["overflow_word_count"], 6)

    @unittest.skipUnless(ENGINES, "PDF reader needed")
    def test_repeated_header_suppresses_word_estimate_until_explicitly_excluded(self):
        make_pdf(self.pdf, [["Cover"], ["COURSE HEADER", "First argument."],
                            ["COURSE HEADER", "Second argument."],
                            ["COURSE HEADER", "Remaining proposal.", "References", "A book."]])
        result = budget.diagnose(self.pdf, self.rule)
        self.assertEqual(result["status"], "over_limit")
        self.assertIsNone(result["overflow_word_count"])
        self.assertEqual(result["overflow_pages"][0]["possible_running_lines"], [1])
        fixed = budget.diagnose(self.pdf, {**self.rule, "ignore_line":["COURSE HEADER"]})
        self.assertEqual(fixed["overflow_word_count"], 2)

    @unittest.skipUnless(ENGINES, "PDF reader needed")
    def test_unknown_page_keeps_confirmed_later_overflow_and_withholds_total(self):
        make_pdf(self.pdf, [["Cover"], ["Start here."], ["3"], ["Next argument."],
                            ["The evidence remains.", "References"]])
        result = budget.diagnose(self.pdf, self.rule)
        self.assertEqual(result["unknown_pages"], [3])
        self.assertEqual(result["status"], "over_limit")
        self.assertEqual(result["overflow_pages"][0]["physical_page"], 5)
        self.assertIsNone(result["overflow_word_count"])

    @unittest.skipUnless(ENGINES, "PDF reader needed")
    def test_minimum_and_exact_maximum_respect_assignment_rule(self):
        make_pdf(self.pdf, [["Cover"], ["Conclusion."], ["References", "A book."]])
        result = budget.diagnose(self.pdf, {**self.rule, "min_pages": 2})
        self.assertEqual(result["status"], "under_limit")
        self.assertEqual(result["overflow_word_count"], 0)
        self.assertEqual(budget.diagnose(self.pdf, dict(self.rule, max_pages=1))["status"], "within_limit")

    @unittest.skipUnless(ENGINES, "PDF reader needed")
    def test_missing_or_duplicate_heading_never_invents_a_boundary(self):
        make_pdf(self.pdf, [["Cover"], ["References"], ["Argument."], ["References"]])
        result = budget.diagnose(self.pdf, self.rule)
        self.assertEqual(result["status"], "needs_review")
        self.assertFalse(result["overflow_pages"])
        self.assertIn("found 2", result["reason"])

    def test_visual_map_only_counts_mixed_page_never_includes_unlocated_reference_text(self):
        path = self.mapping(["excluded", "body", "body", "mixed"])
        report = budget.diagnose(self.pdf, {"max_pages":2, "page_map":path.name})
        self.assertEqual(report["status"], "over_limit")
        self.assertIsNone(report["overflow_word_count"])
        self.assertEqual(report["overflow_pages"][0]["lines"], [])
        self.assertEqual(report["page_map_sha256"], sha256(path))
        if ENGINES:
            self.assertEqual(report["overflow_pages"][0]["status"], "body_boundary_unmarked")

    def test_map_without_reader_preserves_count_not_word_estimate(self):
        page_map = self.mapping(["body", "body", "mixed", "excluded"])
        with patch.object(budget, "read_pdf", side_effect=ImportError):
            result = budget.diagnose(self.pdf, {"max_pages":1, "page_map": page_map})
        self.assertEqual(result["status"], "over_limit")
        self.assertEqual([r["status"] for r in result["overflow_pages"]], ["text_unavailable"] * 2)
        self.assertIsNone(result["overflow_word_count"])

    def test_wrong_pdf_hash_or_mutation_discards_the_excerpt(self):
        page_map = self.mapping(["body"]*4, pdf_hash="old-version")
        self.assertEqual(budget.diagnose(self.pdf, {"max_pages":1, "page_map":page_map})["status"], "needs_review")
        with patch.object(budget, "sha256", side_effect=["first", "changed"]):
            result = budget.diagnose(self.pdf, self.rule)
        self.assertEqual(result["status"], "needs_review")
        self.assertFalse(result["overflow_pages"])

    def test_image_and_unsegmented_text_do_not_give_misleading_english_counts(self):
        for text, image, expected in (("Page 4", True, "visual_review"),
                                      ("论文还需核实。", False, "word_segmentation_needed")):
            page = PageText(text, image)
            report = budget.overflow_excerpt(1, "body", [page], [budget.field_lines(page, set())], None, set())
            self.assertEqual(report["status"], expected)
            self.assertIsNone(report["word_count"])

    @unittest.skipUnless(ENGINES, "PDF reader needed")
    def test_cli_to_end_accepts_spec_used_by_final_review(self):
        make_pdf(self.pdf, [["Cover"], ["First passage."], ["Independently verify the figures."]])
        command = [sys.executable, "-X", "utf8", "-B", str(SCRIPTS/"diagnose_page_budget.py"), str(self.pdf),
                   "--max-pages", "1", "--first-body-page", "2", "--to-end"]
        result = subprocess.run(command, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 1, result)
        self.assertEqual(json.loads(result.stdout)["overflow_word_count"], 4)

    def test_invalid_bounds_report_specific_error(self):
        for rule in (dict(self.rule, min_pages=3), dict(self.rule, first_body_page=False),
                     dict(self.rule, extra=2), dict(self.rule, to_end=True)):
            self.assertIn("reason", budget.diagnose(self.pdf, rule))
