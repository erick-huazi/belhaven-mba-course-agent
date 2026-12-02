import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from check_condensed_draft import review
from demo_final_review import write_word_body, paragraph
from fingerprint_artifact import sha256
from test_page_limit import make_pdf


class CondensedDraftTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.before = self.root / "较长初稿.txt"
        self.after = self.root / "精简稿.txt"
        self.mapping = self.root / "保留项.json"
        self.before.write_text("The pilot reduced waiting for day staff only.\n"
                               "Managers should keep the appeal channel open.\nRedundant introduction.", encoding="utf8")
        self.after.write_text("Retain the appeal channel.\nWaits fell for day staff only.", encoding="utf8")
        self.plan = {"before_sha256": sha256(self.before), "after_sha256": sha256(self.after), "items": [
            {"id": "scope", "label": "Evidence is limited to one group",
             "before": "for day staff only", "after": "for day staff only"},
            {"id": "action", "label": "The recommended action",
             "before": "keep the appeal channel open", "after": {"quote": "Retain the appeal channel."}}]}

    def save(self):
        self.mapping.write_text(json.dumps(self.plan, ensure_ascii=False), encoding="utf8")

    def run_review(self):
        self.save()
        return review(self.before, self.after, self.mapping)

    def update_after(self, content):
        self.after.write_text(content, encoding="utf8")
        self.plan["after_sha256"] = sha256(self.after)

    def test_reordered_conclusion_and_altered_wording_are_traceable(self):
        result = self.run_review()
        self.assertEqual(result["status"], "wording_located")
        self.assertEqual(result["meaning"], "not_assessed")
        scope, decision = result["items"]
        self.assertEqual((scope["expected_wording"], decision["expected_wording"]), ("same", "rewritten"))
        self.assertEqual((scope["before"]["location"]["line"], scope["after"]["location"]["line"]), (1, 2))
        self.assertIn("Waits fell", scope["after"]["context"]["before"])

    def test_dropped_qualifier_is_not_hidden_by_retained_recommendation(self):
        self.update_after("Retain the appeal channel.\nWaits fell for all staff.")
        result = self.run_review()
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["items"][0]["after"]["status"], "not_found")
        self.assertEqual(result["items"][1]["status"], "wording_located")

    def test_verbatim_fragment_can_be_negated_without_semantic_assessment(self):
        self.update_after("The review does not say waits fell for day staff only.\nRetain the appeal channel.")
        result = self.run_review()
        self.assertEqual(result["meaning"], "not_assessed")
        self.assertIn("does not say", result["items"][0]["after"]["context"]["before"])

    def test_duplicate_or_typo_needs_review_without_fuzzy_substitution(self):
        self.update_after("Retain the appeal channel.\nWaits fell for day staff only.\nIt worked for day staff only.")
        result = self.run_review()
        self.assertEqual(result["items"][0]["after"]["status"], "ambiguous")
        self.plan["items"][0]["after"] = {"quote": "for day staff only", "prefix": "Waits fell"}
        self.assertEqual(self.run_review()["status"], "wording_located")
        self.plan["items"][0]["after"] = "for day-staff only"
        self.assertEqual(self.run_review()["items"][0]["after"]["status"], "not_found")

    def test_source_passage_must_exist_in_old_draft(self):
        self.plan["items"][1]["before"] = "a recommendation never made"
        item = self.run_review()["items"][1]
        self.assertEqual(item["before"]["status"], "not_found")
        self.assertEqual(item["after"]["status"], "located")

    def test_lost_qualification_in_the_selected_claim_is_not_found_in_another_sentence(self):
        self.update_after("Waits fell for all staff. The form is for day staff only.\nRetain the appeal channel.")
        row = self.plan["items"][0]
        row.update(before="The pilot reduced waiting for day staff only.", after="Waits fell for all staff.",
                   keep_with_claim=["day staff only"])
        result = self.run_review()
        self.assertEqual(result["status"], "needs_review")
        item = result["items"][0]
        self.assertEqual(item["after"]["status"], "located")
        self.assertEqual(item["keep_with_claim"][0]["after"]["status"], "missing_from_passage")
        self.assertEqual(item["keep_with_claim"][0]["before"]["status"], "present_in_passage")

    def test_explicitly_reworded_qualification_is_located_in_the_new_passage(self):
        self.update_after("Only day staff saw shorter waits.\nRetain the appeal channel.")
        row = self.plan["items"][0]
        row.update(before="The pilot reduced waiting for day staff only.", after="Only day staff saw shorter waits.",
                   keep_with_claim=[{"before": "day staff only", "after": "Only day staff"}])
        self.assertEqual(self.run_review()["status"], "wording_located")

    def test_exclude_appendix_using_range(self):
        self.update_after("Retain the appeal channel.\nWaiting changed.\nAppendix\nWaits fell for day staff only.")
        self.plan["after_range"] = {"lines": [1, 2]}
        result = self.run_review()
        self.assertEqual(result["items"][0]["after"]["status"], "not_found")

    def test_duplicate_file_content_or_same_path_cannot_verify_a_revision(self):
        shutil.copyfile(self.before, self.after)
        self.plan["after_sha256"] = sha256(self.after)
        self.assertEqual(self.run_review()["status"], "same_artifact")
        self.assertEqual(review(self.before, self.before, self.mapping)["status"], "same_artifact")

    @unittest.skipUnless(importlib.util.find_spec("pypdf") or importlib.util.find_spec("pdfplumber"), "PDF reader")
    def test_mixed_page_boundary_blocks_reference_title_preserves_original_locations(self):
        self.after = self.root / "精简稿.pdf"
        make_pdf(self.after, [["First page"], ["Retain the appeal channel.", "References",
                                              "A guide for day staff only."], ["A later appendix"]])
        self.plan.update(after_sha256=sha256(self.after), after_range={"pages": [2, 3]},
                         after_end_heading="References")
        self.plan["items"][0]["after"] = {"quote": "for day staff only", "page": 2}
        result = self.run_review()
        self.assertEqual(result["after"]["end_heading"]["location"], {"line": 2, "physical_page": 2})
        self.assertEqual(result["items"][0]["after"]["status"], "not_found")
        hit = result["items"][1]["after"]
        self.assertEqual((hit["location"]["physical_page"], hit["location"]["line"]), (2, 1))
        self.assertNotIn("References", hit["context"]["after"])
        self.plan["items"][0]["after"] = {"quote": "A later appendix", "page": 3}
        self.assertEqual(self.run_review()["items"][0]["after"]["status"], "outside_body_range")

    def test_multiple_or_missing_end_headings_never_grant_a_usable_body_window(self):
        self.plan.update(after_end_heading="References", after_range={"lines": [1, 2]})
        for ending, status in (("Background references follow.", "end_heading_not_found"),
                               ("REFERENCES\nA source.\nReferences", "end_heading_ambiguous")):
            self.update_after("Retain the appeal channel.\nWaits fell for day staff only.\n" + ending)
            result = self.run_review()
            self.assertEqual(result["status"], "needs_review")
            self.assertEqual(result["after"]["end_heading"]["status"], status)
            self.assertEqual(result["items"][0]["before"]["status"], "located")
            self.assertNotIn("location", result["items"][0]["after"])

    def test_before_boundary_blocks_source_seen_only_in_bibliography(self):
        self.before.write_text("An audit.\nReferences\nKeep controls for day staff only.", encoding="utf-8")
        self.plan.update(before_sha256=sha256(self.before), before_end_heading="References")
        result = self.run_review()
        self.assertEqual(result["items"][0]["before"]["status"], "not_found")
        self.assertEqual(result["items"][0]["after"]["status"], "located")

    @unittest.skipUnless(importlib.util.find_spec("pypdf") or importlib.util.find_spec("pdfplumber"), "PDF reader")
    def test_empty_page_leaves_global_heading_uniqueness_open(self):
        self.after = self.root / "scan.pdf"
        make_pdf(self.after, [["Case", "References"], []])
        self.plan.update(after_sha256=sha256(self.after), after_end_heading="References")
        result = self.run_review()
        self.assertEqual(result["after"]["end_heading"]["status"], "end_heading_visual_review")
        self.assertEqual(result["status"], "needs_review")

    def test_stale_binding_preserves_other_draft_evidence(self):
        self.after.write_text("changed after selection", encoding="utf8")
        result = self.run_review()
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["after"]["status"], "version_mismatch")
        self.assertEqual(result["items"][0]["before"]["status"], "located")
        self.assertNotIn("location", result["items"][0]["after"])

    def test_missing_file_not_reported_as_lost_text(self):
        self.after.unlink()
        result = self.run_review()
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["items"][0]["after"]["status"], "unreadable")

    def test_file_replaced_while_collecting_locations(self):
        from check_condensed_draft import find_passage
        def replace_after_read(doc, selector, bounds):
            result = find_passage(doc, selector, bounds)
            if doc.path == self.after:
                self.after.write_text("another revision", encoding="utf8")
            return result
        with patch("check_condensed_draft.find_passage", side_effect=replace_after_read):
            result = self.run_review()
        self.assertEqual(result["status"], "input_changed")
        self.assertNotIn("context", result["items"][0]["after"])
        self.assertIn("location", result["items"][0]["before"])

    def test_empty_duplicate_and_unpinned_inventories_rejected(self):
        for items, new_pin in (([], None), ([self.plan["items"][0]] * 2, None), (self.plan["items"], "deadbeef")):
            with self.subTest(items=items, pin=new_pin):
                self.plan["items"] = items
                if new_pin:
                    self.plan["before_sha256"] = new_pin
                with self.assertRaises(ValueError):
                    self.run_review()

    @unittest.skipUnless(importlib.util.find_spec("pypdf") or importlib.util.find_spec("pdfplumber"), "PDF reader")
    def test_word_to_pdf_across_pages_and_explicit_sheet_index(self):
        self.before = self.root / "初稿.docx"
        self.after = self.root / "终稿.pdf"
        write_word_body(self.before, paragraph("Evidence from three sites only.") + paragraph("Act now."))
        make_pdf(self.after, [["Cover sheet"], ["Act now.", "Three sites only."]])
        self.plan.update(before_sha256=sha256(self.before), after_sha256=sha256(self.after), items=[
            {"id": "sample", "label": "Sample size", "before": "three sites only",
             "after": {"quote": "Three sites only.", "page": 2}}])
        result = self.run_review()
        self.assertEqual(result["status"], "wording_located")
        self.assertEqual(result["items"][0]["after"]["location"]["physical_page"], 2)
        self.plan["items"][0]["after"]["page"] = 1
        self.assertEqual(self.run_review()["status"], "needs_review")

    def test_cli_utf8_protects_inputs_and_preserves_selected_version(self):
        self.save()
        output = self.root / "结果.json"
        args = [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "check_condensed_draft.py"), str(self.before),
                str(self.after), str(self.mapping), "--output"]
        subprocess.run(args + [str(output)], check=True, capture_output=True)
        self.assertEqual(json.loads(output.read_text(encoding="utf8"))["status"], "wording_located")
        original = self.before.read_bytes()
        self.assertEqual(subprocess.run(args + [str(self.before)], capture_output=True).returncode, 2)
        self.assertEqual(self.before.read_bytes(), original)
