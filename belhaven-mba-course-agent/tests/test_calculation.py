import json
from fractions import Fraction
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from check_calculation import assess, read, rounded


def q(value, unit):
    return {"value": value, "unit": unit}


def spec(metric, unit, **inputs):
    return {"source": "Practice case, exhibit 2", "metric": metric, "inputs": inputs,
            "report": {"unit": unit, "places": 2, "rounding": "half_up"}}


class CalculationTests(unittest.TestCase):
    def test_relative_change_and_percentage_points(self):
        old, new = q("40", "%"), q("0.45", "ratio")
        growth = spec("relative_change", "%", old=old, new=new)
        diff = spec("percentage_point_change", "pp", old_rate=old, new_rate=new)
        self.assertEqual(assess(growth, q("5", "%"))["expected"], "12.50")
        self.assertEqual(assess(growth, q("12.50", "%"))["status"], "match")
        self.assertEqual(assess(diff, q("5", "pp"))["status"], "match")
        self.assertEqual(assess(diff, q("5", "%"))["status"], "unit_mismatch")
        self.assertEqual(assess(diff, q("500", "bp"))["status"], "format_mismatch")

    def test_fewer_assumptions_with_nonpositive_baseline(self):
        for base in ("0", "-1"):
            rules = spec("relative_change", "%", old=q(base, "USD"), new=q(30, "USD"))
            self.assertEqual(assess(rules, q(0, "%"))["status"], "undefined")

    def test_ratio_requested_as_percent(self):
        rules = spec("contribution_margin_rate", "%", unit_price=q("80", "USD/unit"),
                     unit_variable_cost=q("60", "USD/unit"))
        self.assertEqual(assess(rules, q(".25", "ratio"))["status"], "format_mismatch")
        self.assertEqual(assess(rules, q("0.25", "%"))["status"], "numeric_mismatch")

    def test_profit_in_thousands_and_volume_in_thousands(self):
        rules = spec("operating_profit", "kUSD", unit_price=q("0.09", "kUSD/unit"),
                     unit_variable_cost=q("70", "USD/unit"), volume=q("2.5", "kunit"),
                     fixed_cost=q("60000", "USD"))
        result = assess(rules, q("-10", "kUSD"))
        self.assertEqual((result["status"], result["expected"]), ("match", "-10.00"))

    def test_mixed_currencies_need_conversion_outside_model(self):
        rules = spec("break_even_units", "unit", unit_price=q(90, "USD/unit"),
                     unit_variable_cost=q(70, "USD/unit"), fixed_cost=q(80, "CNY"))
        with self.assertRaisesRegex(ValueError, "currency"):
            assess(rules, q(4, "unit"))

    def test_ceiling_and_sensitivity(self):
        rules = spec("break_even_units", "unit", unit_price=q(10, "EUR/unit"),
                     unit_variable_cost=q(7, "EUR/unit"), fixed_cost=q(10, "EUR"))
        rules["report"].update(places=0, rounding="ceiling")
        self.assertEqual(assess(rules, q(4, "unit"))["status"], "match")
        rules["inputs"]["fixed_cost"]["value"] = "13"
        self.assertEqual(assess(rules, q(4, "unit"))["expected"], "5")

    def test_no_break_even_and_zero_fixed_cost(self):
        rules = spec("break_even_units", "unit", unit_price=q(10, "USD/unit"),
                     unit_variable_cost=q(11, "USD/unit"), fixed_cost=q(12, "USD"))
        self.assertEqual(assess(rules, q(0, "unit"))["status"], "undefined")
        rules["inputs"]["fixed_cost"]["value"] = 0
        self.assertEqual(assess(rules, q(0, "unit"))["status"], "match")
        rules["inputs"]["unit_variable_cost"]["value"] = 10
        self.assertEqual(assess(rules, q(0, "unit"))["status"], "undefined")

    def test_wrong_price_unit(self):
        rules = spec("contribution_margin_rate", "%", unit_price=q(10, "USD"),
                     unit_variable_cost=q(8, "USD"))
        with self.assertRaisesRegex(ValueError, "per unit"):
            assess(rules, q(20, "%"))

    def test_rounding_ties_without_intermediate_binary_error(self):
        for value, half_up, half_even in [("2.675","2.68","2.68"), ("-2.685","-2.69","-2.68"),
                                          ("-2.675","-2.68","-2.68")]:
            self.assertEqual(rounded(Fraction(value), 2, "half_even"), Fraction(half_even))
            self.assertEqual(rounded(Fraction(value), 2, "half_up"), Fraction(half_up))
        self.assertEqual(rounded(Fraction("-5.1"), 0, "floor"), -6)
        self.assertEqual(rounded(Fraction("-5.1"), 0, "ceiling"), -5)

    def test_inclusive_tolerance_after_rounding(self):
        rules = spec("relative_change", "%", old=q(3, "unit"), new=q(4, "unit"))
        rules["report"]["absolute_tolerance"] = "0.01"
        self.assertEqual(assess(rules, q("33.34", "%"))["status"], "match")
        self.assertEqual(assess(rules, q("33.35", "%"))["status"], "numeric_mismatch")

    def test_bad_input_and_report_fields(self):
        rules = spec("relative_change", "%", old=q(2, "unit"), new=q(4, "unit"))
        for answer in (q("NaN", "%"), q(False, "%"), q(100, []), q("1e500", "%")):
            with self.subTest(answer=answer), self.assertRaises(ValueError):
                assess(rules, answer)
        for policy in ({"absolute_tolerance": "-1"}, {"places": False}, {"rounding": "near"},
                       {"unit": "unit"}, {"maximum_error": 10}):
            edited = {**rules, "report": {**rules["report"], **policy}}
            with self.subTest(policy=policy), self.assertRaises(ValueError):
                assess(edited, q(100, "%"))

    def test_duplicate_json_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "duplicate.json"
            path.write_text('{"value":1,"value":2,"unit":"unit"}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate field"):
                read(path)

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            problem, answer = (Path(tmp) / f"{n}.json" for n in ("problem", "answer"))
            rules = spec("relative_change", "%", old=q(40, "%"), new=q(45, "%"))
            problem.write_text(json.dumps(rules), encoding="utf-8")
            for row, code, status in [(q("12.5", "%"), 0, "match"), (q(5, "%"), 1, "numeric_mismatch"),
                                      (q(5, "pp"), 1, "unit_mismatch"), (q("invalid", "%"), 2, None)]:
                answer.write_text(json.dumps(row), encoding="utf-8")
                result = subprocess.run([sys.executable, "-B", str(SCRIPTS / "check_calculation.py"), problem,
                                         answer], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(result.returncode, code, result.stderr)
                if status:
                    self.assertEqual(json.loads(result.stdout)["status"], status)


if __name__ == "__main__":
    unittest.main()
