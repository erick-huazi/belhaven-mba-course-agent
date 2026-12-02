import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from check_case_rates import compare

TABLE = "period,group,events,total\nbefore,Routine,60,80\nbefore,Complex,5,20\nafter,Routine,16,20\nafter,Complex,24,80\n"


class CaseRateTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "排班 数据.csv"
        self.path.write_text(TABLE, encoding="utf-8-sig")

    def run_table(self, **kw):
        return compare(self.path, "before", "after", **kw)

    def test_pooled_decline_despite_improvement_in_each_group(self):
        result = self.run_table(expect="all_down")
        self.assertEqual(result["status"], "claim_conflicts_with_counts")
        self.assertTrue(result["strict_reversal"])
        self.assertEqual(result["pooled_change_pp"], "-25.000")
        self.assertEqual(result["within_at_before_weights_pp"], "5.000")
        self.assertEqual(result["mix_remainder_pp"], "-30.000")
        self.assertEqual(result["after_at_before_weights_pct"], "70.000")
        self.assertEqual(self.run_table(expect="pooled_down")["status"], "claim_matches_counts")

    def test_identical_within_rates_and_changed_weights_is_not_strict_reversal(self):
        self.path.write_text(TABLE.replace("16,20","15,20").replace("24,80","20,80"))
        result = self.run_table()
        self.assertEqual(result["within_at_before_weights_pp"], "0.000")
        self.assertFalse(result["strict_reversal"])
        self.assertEqual(result["pooled_change_pp"], result["mix_remainder_pp"])

    def test_observed_union_and_declared_inventory(self):
        self.assertEqual(self.run_table(groups=["Routine","Complex","Other"])["status"], "needs_data")
        self.assertEqual(self.run_table(groups=["Routine"])["issues"][0], {"unexpected_groups":["Complex"]})
        self.path.write_text(TABLE.replace("after,Complex,24,80\n", ""))
        result = self.run_table()
        self.assertEqual(result["status"], "needs_data")
        self.assertNotIn("within_at_before_weights_pp", result)
        self.assertEqual(result["observed_totals"]["after"]["total"],20)

    def test_true_zero_rate_and_undefined_denominator_are_distinct(self):
        for line, status in (("0,80","calculated"), ("0,0","needs_data")):
            with self.subTest(line=line):
                self.path.write_text(TABLE.replace("24,80",line))
                self.assertEqual(self.run_table()["status"], status)

    def test_unrounded_values_decide_direction(self):
        self.path.write_text("period,group,events,total\nbefore,A,1,1000000\nafter,A,2,1000000\n")
        result = self.run_table(expect="all_up")
        self.assertEqual(result["status"], "claim_matches_counts")
        self.assertEqual(result["pooled_change_pp"], "0.000")
        self.assertEqual(result["pooled_direction"], "up")
        self.assertFalse(result["strict_reversal"])

    def test_reordered_localized_headers_other_period_ignored(self):
        self.path.write_text("渠道,合计,季度,按时,注释\n甲,10,before,2,ok\n甲,10,after,3,ok\n甲,5,other,2,old\n",encoding="utf8")
        result = self.run_table(columns=["季度","渠道","按时","合计"],expect="pooled_up")
        self.assertEqual(result["status"], "claim_matches_counts")
        self.assertEqual(result["other_period_rows_skipped"],1)

    def test_input_version_and_wrong_period(self):
        digest = hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.assertEqual(self.run_table(expected_sha256=digest)["status"], "calculated")
        self.assertEqual(self.run_table(expected_sha256="0"*64)["status"], "wrong_version")
        self.assertEqual(compare(self.path,"Q1","Q2")["status"],"needs_data")

    def test_invalid_cells_and_duplicate_keys(self):
        for content in (TABLE+"after,Complex,4,9\n",TABLE.replace("24,80","81,80"),
                        TABLE.replace("24,80","1.2,80"),TABLE.replace("events,total","total,total")):
            with self.subTest(content=content), self.assertRaises(ValueError):
                self.path.write_text(content)
                self.run_table()

    def test_cli_exit_codes(self):
        for args, code in ((["--expect","pooled_down"],0),(["--expect","all_down"],1),
                           (["--columns","x","y","a","z"],2)):
            p=subprocess.run([sys.executable,"-X","utf8","-B",str(SCRIPTS/"check_case_rates.py"),str(self.path),
                              "--before","before","--after","after",*args],capture_output=True,encoding="utf-8")
            self.assertEqual(p.returncode,code,p.stderr)
            if code < 2:
                self.assertEqual(len(json.loads(p.stdout)["groups"]),2)


if __name__ == "__main__":
    unittest.main()
