import copy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from check_feedback_batch import compare, compare_files


def record(assignment, **fields):
    return {"course": "Demo", "assignment": assignment, "comment_id": "1", **fields}


class BatchFeedbackTests(unittest.TestCase):
    def setUp(self):
        self.sources = {"comments": [
            record("Warehouse", instructor="Avery Stone", text="Good work. Explain the repair lead time."),
            record("Alliance", instructor="Drew Chen", text="Good work. Discuss the shared network.")]}

        self.drafts = {"drafts": [
            record("Warehouse", quote={"exact": "repair lead time"}, reply="Thank you, Professor Stone. The delay could keep equipment idle."),
            record("Alliance", quote={"exact": "shared network"}, reply="Dear Dr. Chen, that partnership could reach smaller stores.")]}

    def run_batch(self):
        return compare(self.sources, self.drafts)

    def issues(self):
        return [item["issues"] for item in self.run_batch()["items"]]

    def test_separately_verified_quotes_need_not_appear_in_publishable_reply(self):
        self.drafts["drafts"].reverse()
        result = self.run_batch()
        self.assertEqual(result["status"], "matched")
        self.assertEqual([i["assignment"] for i in result["items"]], ["Warehouse", "Alliance"])
        self.assertEqual(result["items"][0]["anchor_matches"][0]["first_span"]["line"], 1)

    def test_swapped_comment_excerpt_names_its_actual_target(self):
        a, b = self.drafts["drafts"]
        a["quote"], b["quote"] = b["quote"], a["quote"]
        items = self.run_batch()["items"]
        self.assertEqual([row["issues"] for row in items], [["anchor_in_other_comment"]]*2)
        self.assertEqual(items[0]["anchor_matches"][0]["assignment"], "Alliance")

    def test_foreign_literal_in_body_detected_even_with_correct_anchor_fields(self):
        self.drafts["drafts"][0]["reply"] = "The shared network would help reach smaller stores."
        items = self.run_batch()["items"]
        self.assertIn("reply_contains_other_anchor", items[0]["issues"])
        self.assertEqual(items[0]["other_anchor_targets"], [{"course":"Demo","assignment":"Alliance","comment_id":"1"}])

    def test_shared_text_requires_context(self):
        first = self.drafts["drafts"][0]
        first["quote"] = {"exact":"Good work."}
        self.assertIn("ambiguous_anchor", self.issues()[0])
        first["quote"]["suffix"] = "Explain the"
        self.assertEqual(self.run_batch()["status"], "matched")

    def test_repeated_same_comment_wording_uses_prefix(self):
        self.sources["comments"][0]["text"] = "Before: lower costs. After: lower costs."
        self.drafts["drafts"][0]["quote"] = {"exact":"lower costs"}
        self.assertEqual(self.run_batch()["items"][0]["anchor_matches"][0]["count"], 2)
        self.drafts["drafts"][0]["quote"]["prefix"] = "After:"
        self.assertEqual(self.run_batch()["status"], "matched")

    def test_target_identity_includes_course_assignment_and_comment(self):
        a, b = self.sources["comments"]
        b.update(course="Seminar", assignment=a["assignment"])
        self.drafts["drafts"][1].update(course="Seminar", assignment=a["assignment"])
        self.assertEqual(self.run_batch()["status"], "matched")
        b.update(course="Demo", comment_id="second")
        self.drafts["drafts"][1].update(course="Demo", comment_id="second")
        self.assertEqual(self.run_batch()["status"], "matched")

    def test_distinct_target_tuples_not_flat_string_concatenation(self):
        for row in [self.sources["comments"][0], self.drafts["drafts"][0]]:
            row.update(course="A|B", assignment="C")
        for row in [self.sources["comments"][1], self.drafts["drafts"][1]]:
            row.update(course="A", assignment="B|C")
        self.assertEqual(self.run_batch()["status"], "matched")

    def test_missing_extra_and_duplicate_targets_are_not_silently_merged(self):
        a, b = self.drafts["drafts"]
        self.drafts["drafts"] = [a, copy.deepcopy(a), {**b, "comment_id":"wrong"}]
        items = self.run_batch()["items"]
        self.assertIn("duplicate_draft", items[0]["issues"])
        self.assertIn("missing_draft", items[1]["issues"])
        self.assertEqual(set(items[2]["issues"]), {"extra_draft", "anchor_in_other_comment"})
        self.sources["comments"].append(copy.deepcopy(self.sources["comments"][0]))
        self.assertIn("duplicate_source", self.issues()[0])

    def test_deduplicate_reply_body_after_case_and_whitespace_normalization(self):
        self.drafts["drafts"][0]["reply"] = "Thank you\u00a0for the feedback."
        self.drafts["drafts"][1]["reply"] = "THANK YOU for\nthe feedback."
        for row in self.run_batch()["items"]:
            self.assertIn("same_reply_other_target", row["issues"])
            self.assertNotEqual(row["assignment"], row["same_reply_targets"][0]["assignment"])

    def test_unicode_accents_typographic_whitespace_and_word_boundaries(self):
        self.sources["comments"][0]["text"] = "Étudiez le pre\u0301avis.\r\n按税后净额计算。"
        d = self.drafts["drafts"][0]
        d["quote"] = {"exact":"préavis.\u202f按税后"}
        result = self.run_batch()["items"][0]
        self.assertEqual(result["issues"], [])
        self.assertEqual(result["anchor_matches"][0]["first_span"]["end_line"], 2)
        d["quote"] = {"exact":"avis"}
        self.assertIn("anchor_not_found", self.issues()[0])
        d["quote"] = {"exact":"税后净额"}
        self.assertEqual(self.issues()[0], [])

    def test_no_fuzzy_match_or_fabricated_excerpt(self):
        self.drafts["drafts"][0]["quote"] = {"exact":"repair delivery time"}
        self.assertIn("anchor_not_found", self.issues()[0])
        self.drafts["drafts"][0].pop("quote")
        self.assertIn("missing_anchor", self.issues()[0])

    def test_unverified_or_wrong_name_and_neutral_greetings(self):
        reply = self.drafts["drafts"][0]
        reply["reply"] = "Thank you, Professor Chen. I see the issue."
        self.assertIn("greeting_names_other_instructor", self.issues()[0])
        del self.sources["comments"][0]["instructor"]
        self.assertIn("unverified_greeting", self.issues()[0])
        reply["reply"] = "Dr. Ramos, thank you for the suggestion."
        self.assertIn("unverified_greeting", self.issues()[0])
        reply["reply"] = "Thank you for your feedback."
        self.assertEqual(self.issues()[0], [])

    def test_empty_draft_list_returns_missing_target_evidence(self):
        self.drafts["drafts"] = []
        self.assertEqual(self.issues(), [["missing_draft"], ["missing_draft"]])

    def test_common_openings_checked_against_two_distinct_signatures(self):
        reply = self.drafts["drafts"][0]
        for opening in ("Hi Dr. Chen,", "Hi there, Dr. Chen!", "Hello, Professor Chen,",
                        "Dear Prof. Chen:", "Thanks, Dr Chen.", "Thank you for the feedback, Drew Chen.",
                        "Thank you for your feedback, Professor Chen."):
            with self.subTest(opening=opening):
                reply["reply"] = opening + " I will check repair times."
                self.assertIn("greeting_names_other_instructor", self.issues()[0])
        for opening in ("Hi Dr. Stone,", "Thanks for the feedback, Avery Stone.", "Dear Stone,"):
            with self.subTest(opening=opening):
                reply["reply"] = opening + " I will check repair times."
                self.assertEqual(self.issues()[0], [])

    def test_signature_mention_in_prose_does_not_count_as_an_address(self):
        reply = self.drafts["drafts"][0]
        for prose in ("Dr. Chen studied repair times.", "Professor Chen found a useful example, too.",
                      "Dr. Chen, who led the study, measured the wait.",
                      "Thank you. Professor Chen made a similar point.",
                      "Thank you for the feedback, especially the point about parts.",
                      "Thanks for explaining what Dr. Chen measured."):
            with self.subTest(prose=prose):
                reply["reply"] = prose
                self.assertEqual(self.issues()[0], [])

    def test_missing_content_invalid_schema_and_ambiguous_fields(self):
        for invalid in ({"quotes":[]}, {"drafts":[record("Warehouse", reply=" ")]}, {"drafts":[
                record("Warehouse", reply="Thanks!", quote={"exct":"Good work."})]}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                compare(self.sources, invalid)

    def test_cli_codes_and_inputs_unchanged(self):
        with TemporaryDirectory() as tmp:
            src, draft = (Path(tmp)/s for s in ("comments.json", "drafts.json"))
            cmd = [sys.executable, "-X", "utf8", "-B", str(SCRIPTS/"check_feedback_batch.py"), str(src), str(draft)]
            src.write_text(json.dumps(self.sources), encoding="utf-8-sig")
            original = src.read_bytes()
            draft.write_text(json.dumps(self.drafts), encoding="utf-8")
            result = subprocess.run(cmd, capture_output=True, encoding="utf-8")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(json.loads(result.stdout)["comments_sha256"]), 64)
            draft.write_text('{"drafts":[]}', encoding="utf-8")
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 1)
            draft.write_text('{"drafts":[],"drafts":[]}', encoding="utf-8")
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 2)
            self.assertEqual(src.read_bytes(), original)
            with self.assertRaises(ValueError):
                compare_files(src, src)


if __name__ == "__main__":
    unittest.main()
