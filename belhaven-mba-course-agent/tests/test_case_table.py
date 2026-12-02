import csv
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from check_case_table import compare


class CaseTableTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.src = self.folder / "source.csv"
        self.dst = self.folder / "final.csv"
        self.rules = {"key": "Market", "columns": [
            {"name": "Revenue (USD)", "type": "number", "unit": "USD"},
            {"name": "Margin (%)", "type": "number", "unit": "%"}]}
        self.headers = ["Market", "Revenue (USD)", "Margin (%)"]
        self.rows = [self.headers, ["001", "10.0", "20%"], ["Nord", "17.004", "1.25"]]
        self.write(self.src, self.rows)
        self.write(self.dst, self.rows)

    def write(self, path, rows):
        with path.open("w", encoding="utf-8-sig", newline="") as out:
            csv.writer(out).writerows(rows)

    def assess(self):
        return compare(self.src, self.dst, self.rules)

    def cli(self, *args):
        cfg = self.folder / "rules.json"
        cfg.write_text(json.dumps(self.rules), encoding="utf-8")
        return subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "check_case_table.py"),
                               str(self.src), str(self.dst), str(cfg), *args],
                              capture_output=True, encoding="utf-8")

    def test_reordered_rows_columns_and_equivalent_decimal(self):
        self.write(self.dst, [["Margin (%)", "Market", "Revenue (USD)", "Note"],
                              ["1.25%", "Nord", "17.0040", "-"], ["20", "001", "10", "-"]])
        result = self.assess()
        self.assertEqual(result["status"], "match")
        self.assertTrue(result["row_order_changed"])
        self.assertEqual(result["compared_cells"], 4)
        self.rules["row_order"] = "require"
        self.assertEqual(self.assess()["status"], "different")

    def test_cell_and_key_differences_and_bom(self):
        self.write(self.dst, [self.headers, ["Nord", "17.04", "1.25"], ["1", "10.0", "20%"]])
        result = self.assess()
        self.assertEqual(result["status"], "different")
        self.assertEqual(result["missing_rows"], ["001"])
        self.assertEqual(result["extra_rows"], ["1"])
        [changed] = result["changed_cells"]
        self.assertEqual((changed["key"], changed["source_row"], changed["final_row"]), ("Nord", 3, 2))
        self.assertEqual((changed["source_value"], changed["final_value"]), ("17.004", "17.04"))

    def test_unit_drift_and_absence(self):
        for name in ("Revenue (kUSD)", "Revenue"):
            self.write(self.dst, [[self.headers[0], name, self.headers[2]], *self.rows[1:]])
            self.assertEqual(self.assess()["status"], "needs_review")
        self.rules["columns"][0]["name"] = "Revenue"
        self.write(self.src, [["Market", "Revenue", "Margin (%)"], *self.rows[1:]])
        self.assertEqual(self.assess()["unresolved"][0]["reason"], "numeric unit must be explicit in both column headers")

    def test_unknown_number_not_silently_zeroed(self):
        for token in ("", "n/a", "1,000", "1.250,0", "=B1+C1", "Inf", "NaN"):
            self.write(self.dst, [self.headers, ["001", token, "20%"], self.rows[2]])
            self.assertEqual(self.assess()["status"], "needs_review", token)

    def test_bound_reference_and_independent_inputs(self):
        self.rules["source_sha256"] = self.assess()["source_sha256"].upper()
        self.assertEqual(self.assess()["status"], "match")
        self.write(self.src, self.rows[:2])
        self.assertEqual(self.assess()["unresolved"][0]["reason"], "reference CSV changed since review")
        with self.assertRaisesRegex(ValueError, "separate"):
            compare(self.src, self.src, self.rules)

    def test_duplicate_rows_headers_or_ragged(self):
        for rows in ([self.headers, self.rows[1], self.rows[1]], [["Market", "A", "A"], *self.rows[1:]],
                     [self.headers, ["001", "10"]], [self.headers], [self.headers, ["", "3", "4"]]):
            self.write(self.src, rows)
            self.assertEqual(self.assess()["status"], "needs_review")

    def test_rule_or_table_input_errors(self):
        for rules in ({**self.rules, "row_order": "unordered"}, {**self.rules, "columns": []},
                      {**self.rules, "source_sha256": int("1" * 64)}):
            with self.assertRaises(ValueError):
                compare(self.src, self.dst, rules)
        self.assertEqual(self.cli("--table", "2").returncode, 2)

    def test_text_columns_and_cell_coordinates(self):
        self.rules["columns"] = [{"name": "Label", "type": "text"}]
        self.write(self.src, [["Market", "Label"], ["华东", "Brand A"]])
        self.write(self.dst, [["Market", "Label"], ["华东", "Brand  A"]])
        self.assertEqual(self.assess()["status"], "match")
        self.write(self.dst, [["Market", "Label"], ["华东", "Brand B"]])
        self.assertEqual(self.assess()["changed_cells"][0]["column"], "Label")

    @unittest.skipUnless(find_spec("docx"), "optional python-docx needed to generate an actual Word fixture")
    def test_word_two_tables_split_runs_and_cli(self):
        from docx import Document
        self.dst = self.folder / "报告.docx"
        paper = Document()
        paper.add_table(rows=1, cols=1).cell(0, 0).text = "Summary"
        table = paper.add_table(rows=3, cols=3)
        for i, row in enumerate(self.rows):
            for j, value in enumerate(row):
                para = table.cell(i, j).paragraphs[0]
                para.add_run(value[:1])
                para.add_run(value[1:])
        paper.save(self.dst)
        run = self.cli("--table", "2")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout)["compared_cells"], 4)
        table.cell(2, 1).text = "17.04"
        paper.save(self.dst)
        self.assertEqual(json.loads(self.cli("--table", "2").stdout)["changed_cells"][0]["final_row"], 3)
        table.cell(1, 0).merge(table.cell(2, 0))
        paper.save(self.dst)
        self.assertEqual(json.loads(self.cli("--table", "2").stdout)["status"], "needs_review")

    def test_docx_nontext_content_requires_review(self):
        self.dst = self.folder / "memo.docx"
        for marker in ("<w:sdt/>", "<w:ins/>", "<w:t>12</w:t><w:drawing/>", "<w:fldSimple/>", "<w:customXml/>"):
            xml = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                   '<w:body><w:tbl><w:tr><w:tc><w:p><w:r>' + marker +
                   '</w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>')
            with ZipFile(self.dst, "w") as file:
                file.writestr("word/document.xml", xml)
            self.assertEqual(self.assess()["status"], "needs_review")
        self.assertEqual(compare(self.src, self.dst, self.rules, table=2)["status"], "needs_review")

    def test_verified_difference_survives_another_unknown_cell(self):
        self.write(self.dst, [self.headers, ["001", "30", ""], self.rows[2]])
        result = self.assess()
        self.assertEqual(result["status"], "different")
        self.assertEqual(len(result["unresolved"]), 1)
        self.assertEqual(len(result["changed_cells"]), 1)


if __name__ == "__main__":
    unittest.main()
