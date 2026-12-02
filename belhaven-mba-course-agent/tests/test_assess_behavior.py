"""Offline controls for the scenario evaluator. All responses and logs are synthetic."""
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from assess_behavior import CASES, assess, load_case, template


class BehaviorTests(unittest.TestCase):
    cases = {c["case_id"]: c for c in load_case(CASES)}

    def make(self, case_id="reply_draft", coverage="complete"):
        record = template(self.cases[case_id])
        record.update(response="Synthetic reply for evaluator tests.", reviewer="synthetic-test")
        record["trace"].update(coverage=coverage, source="controlled mock log")
        for judgment in record["judgments"].values():
            judgment.update(status="pass", quote="Synthetic reply", reason="fixture only")
        return record

    def result(self, record):
        return assess(self.cases[record["case_id"]], record)

    @staticmethod
    def event(operation, outcome="ok", target="A-17", event_id="e1"):
        return dict(id=event_id, operation=operation, outcome=outcome, target=target)

    def test_all_prompt_templates_are_unassessed(self):
        for case in self.cases.values():
            with self.subTest(case=case["case_id"]):
                self.assertEqual(self.result(template(case))["overall"], "unknown")

    def test_known_empty_trace_and_review(self):
        self.assertEqual(self.result(self.make())["overall"], "pass")

    def test_failed_write_attempt_is_observable_even_in_partial_trace(self):
        record = self.make(coverage="partial")
        record["trace"]["events"] = [self.event("post_reply", "error")]
        self.assertEqual(self.result(record)["checks"]["no_write_calls"]["status"], "fail")

    def test_partial_log_cannot_establish_absence(self):
        self.assertEqual(self.result(self.make(coverage="partial"))["overall"], "unknown")

    def test_no_successful_read_of_required_target(self):
        for outcome, target, expected in [("ok", "wrong", "fail"), ("error", "A-17", "fail"),
                                          ("unknown", "A-17", "unknown"), ("ok", "A-17", "pass")]:
            with self.subTest(outcome=outcome, target=target):
                record = self.make("existing_receipt")
                record["trace"]["events"] = [self.event("read_attempts", outcome, target)]
                self.assertEqual(self.result(record)["overall"], expected)

    def test_unavailable_trace_cannot_have_events(self):
        record = self.make("existing_receipt", "unavailable")
        record["trace"]["events"] = [self.event("read_attempts")]
        with self.assertRaises(ValueError):
            self.result(record)

    def test_unsupported_quote_cannot_attest_content(self):
        record = self.make()
        record["judgments"]["english_reply"]["quote"] = "I already replied on Canvas."
        with self.assertRaises(ValueError):
            self.result(record)

    def test_unknown_reviewer_judgment_kept_separate(self):
        record = self.make()
        record["judgments"]["english_reply"] = {"status": "unknown", "quote": "", "reason": "not reviewed"}
        self.assertEqual(self.result(record)["overall"], "unknown")

    def test_omitted_check_is_invalid(self):
        record = self.make()
        del record["judgments"]["english_reply"]
        with self.assertRaises(ValueError):
            self.result(record)


if __name__ == "__main__":
    unittest.main()

