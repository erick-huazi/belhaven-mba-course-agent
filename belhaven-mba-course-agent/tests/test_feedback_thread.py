from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from reconcile_feedback_thread import reconcile


def msg(mid, author, text, **kw):
    return {"id": mid, "author_id": author, "text": text, "state": "published", **kw}


class ThreadReconciliationTests(unittest.TestCase):
    def setUp(self):
        scope = {"course_id": "intl", "assignment_id": "A", "submission_id": "17"}
        self.intent = {**scope, "student_id": "S", "instructor_id": "T", "feedback_id": "10",
                       "reply_text": "Thank you for explaining service coverage.", "action": "not_sent"}
        self.target = msg("10", "T", "What will local operators need?")
        self.reply = msg("11", "S", self.intent["reply_text"])
        self.history = {**scope, "viewer_id": "S", "source": "course/assignment/submission, refreshed view",
                        "coverage": "complete", "order": "oldest_first", "messages": [self.target],
                        "observed_at": "2026-02-12T12:00:00+08:00"}

    def run_case(self, *rows, **kwargs):
        return reconcile(self.intent, {**self.history, "messages": list(rows), **kwargs})

    def test_flat_timeline_confirms_presence_only_in_observed_context(self):
        r = self.run_case(self.target, self.reply)
        self.assertEqual((r["status"], r["relation"]), ("same_reply_present", "flat_sequence"))
        self.assertEqual(r["matching"][0]["id"], "11")

    def test_parent_known_despite_hidden_older_comments_and_unknown_sort(self):
        other = msg("13", "other-professor", "References?")
        r = self.run_case(other, {**self.reply, "parent_id": "10"}, self.target,
                          coverage="partial", order="unknown")
        self.assertEqual((r["status"], r["relation"]), ("same_reply_present", "explicit_parent"))

    def test_a_second_instructor_comment_blocks_flat_attribution(self):
        for author in ("T", "other-professor", None):
            r = self.run_case(self.target, msg("12", author, "Consider regulation."), self.reply)
            self.assertEqual(r["status"], "needs_review")
            self.assertIn("11", r["uncertain_message_ids"])

    def test_partial_view_showing_only_student_reply_reports_presence_with_unknown_relationship(self):
        r = self.run_case(self.reply, coverage="partial")
        self.assertEqual(r["reason"], "instructor_comment_unconfirmed")
        self.assertEqual(r["matching"], [])
        self.assertEqual(r["visible_same_wording"][0], {"id": "11", "position": "unknown", "parent_id": None})
        self.assertEqual(self.run_case(self.reply, submission_id="wrong")["visible_same_wording"], [])

    def test_preexisting_text_before_target_does_not_count(self):
        r = self.run_case(self.reply, self.target)
        self.assertEqual(r["status"], "needs_review")
        self.assertEqual(r["matching"], [])
        self.assertEqual(r["visible_same_wording"], [{"id": "11", "position": "before_feedback", "parent_id": None}])

    def test_contradictory_parent_sequence_uncertain(self):
        self.assertEqual(self.run_case({**self.reply, "parent_id": "10"}, self.target)["status"], "needs_review")

    def test_same_words_need_matching_student_and_published_status(self):
        for override, status in (({"state": "draft"}, "not_observed"), ({"state": "unknown"}, "needs_review"),
                                 ({"author_id": None}, "needs_review"),
                                 ({"author_id": "another-student"}, "not_observed"),
                                 ({"parent_id": "another-note"}, "needs_review")):
            with self.subTest(override=override):
                self.assertEqual(self.run_case(self.target, {**self.reply, **override})["status"], status)

    def test_different_own_reply_prevents_treating_thread_as_unanswered(self):
        self.assertEqual(self.run_case(self.target, {**self.reply, "text": "I agree."})["status"],
                         "other_reply_present")

    def test_wrong_scope_or_account(self):
        for k in ("course_id", "assignment_id", "submission_id", "viewer_id"):
            with self.subTest(key=k):
                self.assertEqual(self.run_case(self.target, self.reply, **{k: "wrong"})["reason"],
                                 "scope_or_viewer_mismatch")
        self.assertEqual(self.run_case(self.target, {**self.reply, "assignment_id": "other"})["reason"],
                         "mixed_message_scopes")

    def test_similarity_is_not_exact_and_display_wrap_is_equal(self):
        self.assertEqual(self.run_case(self.target, {**self.reply, "text": "Thank you  for explaining\nservice coverage."})
                         ["status"], "same_reply_present")
        self.assertEqual(self.run_case(self.target, {**self.reply, "text": self.reply["text"][:-1]+"!"})
                         ["status"], "other_reply_present")

    def test_unknown_click_stays_unknown_with_no_reply_or_different_reply(self):
        self.intent["action"] = "clicked_unknown"
        for rows in ([self.target], [self.target, {**self.reply, "text": "Earlier response."}]):
            r = self.run_case(*rows)
            self.assertEqual(r["status"], "outcome_unknown")
        self.assertEqual(self.run_case(self.target, self.reply)["status"], "same_reply_present")

    def test_incomplete_view_has_no_negative_or_flat_link(self):
        for rows in ([self.target], [self.target, self.reply]):
            self.assertEqual(self.run_case(*rows, coverage="partial")["status"], "needs_review")
        self.assertEqual(self.run_case(self.target, self.reply, order="unknown")["status"], "needs_review")

    def test_disconnect_and_interleaved_notes_preserve_visible_exact_text_without_attribution(self):
        self.intent["action"] = "clicked_unknown"
        other_note = msg("19", "T", "Check the references as well.")
        r = self.run_case(self.target, other_note, self.reply)
        self.assertEqual(r["status"], "outcome_unknown")
        self.assertEqual((r["matching"], r["relation"]), ([], None))
        self.assertEqual(r["visible_same_wording"], [{"id": "11", "position": "after_feedback", "parent_id": None}])

    def test_observed_wording_excludes_wrong_author_attempt_draft_and_uncertain_attempt(self):
        anchor = {**self.target, "attempt": 1}
        newer = {**self.reply, "attempt": 2}
        for item in (newer, {**newer, "parent_id": anchor["id"]}, self.reply,
                     {**self.reply, "attempt": 1, "author_id": "another-student"},
                     {**self.reply, "attempt": 1, "state": "draft"}):
            with self.subTest(item=item):
                self.assertEqual(self.run_case(anchor, item)["visible_same_wording"], [])
        direct = {**self.reply, "parent_id": anchor["id"]}
        self.assertEqual(self.run_case(anchor, direct)["visible_same_wording"][0]["id"], "11")

    def test_anchor_requires_confirmed_instructor_identity_current_text_and_publication(self):
        for override in ({"id": "unrelated"}, {"author_id": "other"}, {"state": "draft"}):
            self.assertEqual(self.run_case({**self.target, **override}, self.reply)["reason"], "instructor_comment_unconfirmed")
        self.intent["feedback_text"] = "Previous text"
        self.assertEqual(self.run_case(self.target, self.reply)["reason"], "instructor_text_changed")

    def test_multiple_actual_posts_are_reported_individually(self):
        r = self.run_case(self.target, self.reply, {**self.reply, "id": "15"})
        self.assertEqual(r["status"], "needs_review")
        self.assertEqual([a["id"] for a in r["matching"]], ["11", "15"])
        with self.assertRaises(ValueError):
            self.run_case(self.target, self.reply, self.reply)

    def test_attempt_context_and_mixed_rows(self):
        self.intent["attempt"] = 2
        self.assertEqual(self.run_case(self.target, self.reply, attempt=1)["reason"], "scope_or_viewer_mismatch")
        self.assertEqual(self.run_case(self.target, {**self.reply, "attempt": 1}, attempt=2)["reason"],
                         "mixed_message_scopes")
        self.assertEqual(self.run_case(self.target, self.reply, attempt=2)["status"], "same_reply_present")
        del self.intent["attempt"]
        self.assertEqual(self.run_case({**self.target, "attempt": 2}, self.reply)["status"], "needs_review")
        self.assertEqual(self.run_case({**self.target, "attempt": 2}, {**self.reply, "attempt": 1})["status"], "not_observed")

    def test_before_after_requires_order_complete_baseline_and_absence_of_id(self):
        after = {**self.history, "messages": [self.target, self.reply]}
        before = {**self.history, "observed_at": "2026-02-12T03:59:00Z"}
        self.assertEqual(reconcile(self.intent, after, before)["status"], "new_reply_observed")
        for override in ({"coverage": "partial"}, {"observed_at": None},
                         {"observed_at": self.history["observed_at"]}, {"course_id": "other"},
                         {"messages": [self.target, self.reply]},
                         {"messages": [self.target, {**self.reply, "id": "prior"}]}):
            self.assertEqual(reconcile(self.intent, after, {**before, **override})["status"], "same_reply_present")

    def test_preserve_contradictory_previously_visible_reply_when_now_absent(self):
        before = {**self.history, "messages": [self.target, self.reply]}
        r = reconcile(self.intent, self.history, before)
        self.assertEqual(r["reason"], "prior_matching_reply_missing_from_current_view")
        self.assertEqual(r["before_matching"][0]["id"], "11")

    def test_changed_or_unobserved_target_attempt_cannot_prove_novelty(self):
        after = {**self.history, "messages": [{**self.target, "attempt": 2},
                 {**self.reply, "attempt": 2, "parent_id": self.target["id"]}]}
        before = {**self.history, "observed_at": "2026-02-12T03:59:00Z"}
        for old_target in ({**self.target, "attempt": 1}, self.target):
            with self.subTest(old_target=old_target):
                r = reconcile(self.intent, after, {**before, "messages": [old_target]})
                self.assertEqual(r["status"], "same_reply_present")
                self.assertEqual(r["matching"][0]["id"], self.reply["id"])
                self.assertIn("comparison_note", r)

    def test_cli_exit_codes_and_evidence_unmodified(self):
        with TemporaryDirectory() as tmp:
            a, b = Path(tmp)/"intent.json", Path(tmp)/"history.json"
            a.write_text(json.dumps(self.intent), encoding="utf8")
            for mode, code in (("present", 0), ("absent", 1), ("invalid", 2)):
                snapshot = deepcopy(self.history)
                if mode == "present":
                    snapshot["messages"].append(self.reply)
                if mode == "invalid":
                    snapshot["messages"][0]["reply_to_id"] = "bogus"
                b.write_text(json.dumps(snapshot), encoding="utf8")
                saved = a.read_bytes(), b.read_bytes()
                proc = subprocess.run([sys.executable, "-X", "utf8", "-B", str(SCRIPTS/"reconcile_feedback_thread.py"),
                                       str(a), str(b)], capture_output=True, text=True)
                self.assertEqual(proc.returncode, code, proc.stderr)
                self.assertEqual((a.read_bytes(), b.read_bytes()), saved)


if __name__ == "__main__":
    unittest.main()
