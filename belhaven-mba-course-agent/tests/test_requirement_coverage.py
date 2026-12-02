import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_requirement_coverage import report
from test_page_limit import make_pdf


def put(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.final = root / "memo.txt"
        self.questions = root / "prompt.json"
        self.mapping = root / "review.json"
        self.paper = "The margin fell.\nAn independent review is warranted."
        self.final.write_text(self.paper, encoding="utf-8")
        self.rows = [{"id": "impact", "question": "What changed?"}, {"id": "action", "question": "Suggest a response."}]
        self.responses = [{"id": "action", "quote": "An independent review is warranted."},
                          {"id": "impact", "quote": "The margin fell."}]
        self.inventory()

    def inventory(self):
        put(self.questions, {"source": "Synthetic prompt, two subquestions", "requirements": self.rows})

    def bind(self):
        put(self.mapping, {"requirements_sha256": digest(self.questions), "final_sha256": digest(self.final),
                           "responses": self.responses})

    def run_check(self):
        self.bind()
        return report(self.questions, self.mapping, self.final)

    def cli(self, *args):
        return subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts/check_requirement_coverage.py"),
                               str(self.questions), *map(str, args)], capture_output=True, encoding="utf-8")

    def test_reordered_ids_located_without_semantic_grade(self):
        res = self.run_check()
        self.assertEqual(res["status"], "all_located")
        self.assertEqual(res["answer_quality"], "not_assessed")
        self.assertEqual([row["location"]["line"] for row in res["items"]], [1, 2])

    def test_missing_and_extra_are_both_reported(self):
        self.responses[0]["id"] = "old"
        res = self.run_check()
        self.assertEqual(res["items"][1]["status"], "unmapped")
        self.assertEqual(res["unexpected_ids"], ["old"])

    def test_overlap_interior_and_three_way_is_symmetric(self):
        self.rows.append({"id": "q3", "question": "Which change?"})
        self.inventory()
        self.responses[0]["quote"] = "margin fell"
        self.responses.append({"id": "q3", "quote": "margin"})
        res = self.run_check()
        for row in res["items"]:
            self.assertEqual(row["status"], "shared_passage")
            self.assertEqual(set(row["overlaps_with"]), {"impact", "action", "q3"} - {row["id"]})

    def test_nonoverlapping_same_line(self):
        self.final.write_text(self.paper.replace("\n", " "), encoding="utf-8")
        self.assertEqual(self.run_check()["status"], "all_located")

    def test_repeated_passage_disambiguated(self):
        self.final.write_text(self.paper + "\nAgain: The margin fell.", encoding="utf-8")
        self.assertEqual(self.run_check()["items"][0]["status"], "ambiguous")
        self.responses[1]["prefix"] = "Again:"
        self.assertEqual(self.run_check()["items"][0]["location"]["line"], 3)

    def test_prompt_echo_flagged(self):
        self.final.write_text(self.paper + "\nWhat changed?", encoding="utf-8")
        self.responses[1]["quote"] = "What changed?"
        self.assertEqual(self.run_check()["items"][0]["status"], "prompt_text_only")

    def test_body_range_excludes_reference_only_evidence(self):
        self.final.write_text("Cover\n" + self.paper + "\nReferences", encoding="utf-8")
        self.bind()
        data = json.loads(self.mapping.read_text(encoding="utf-8"))
        put(self.mapping, {**data, "body_range": {"lines": [2, 2]}})
        res = report(self.questions, self.mapping, self.final)
        self.assertEqual(res["items"][0]["location"]["line"], 2)
        self.assertEqual(res["items"][1]["status"], "not_found")

    @unittest.skipUnless(importlib.util.find_spec("pypdf") or importlib.util.find_spec("pdfplumber"),
                         "local PDF reader unavailable")
    def test_pdf_physical_page_and_scope(self):
        self.final = self.final.with_suffix(".pdf")
        make_pdf(self.final, [["Cover"], ["The margin fell.", "An independent review is warranted."],
                              ["The margin fell."]])
        self.bind()
        data = json.loads(self.mapping.read_text(encoding="utf-8"))
        data["body_range"] = {"pages": [2, 2]}
        put(self.mapping, data)
        res = report(self.questions, self.mapping, self.final)
        self.assertEqual(res["status"], "all_located")
        self.assertEqual(res["items"][0]["location"]["physical_page"], 2)
        data["responses"][1]["page"] = 3
        put(self.mapping, data)
        self.assertEqual(report(self.questions, self.mapping, self.final)["items"][0]["status"], "outside_body_range")

    def test_old_final_or_changed_prompt(self):
        self.bind()
        self.final.write_text(self.paper + " revised", encoding="utf-8")
        self.rows.append({"id":"owner","question":"Who takes action?"})
        self.inventory()
        res = report(self.questions, self.mapping, self.final)
        self.assertEqual(res["stale_bindings"], ["requirements_sha256", "final_sha256"])
        self.assertEqual(res["items"], [])

    def test_invalid_or_duplicate_ids(self):
        self.responses.append(self.responses[0])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.run_check()
        self.rows[1] = self.rows[0]
        self.inventory()
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.run_check()

    def test_docx_body_split_runs_table_and_deleted_revision(self):
        self.final = self.final.with_suffix(".docx")
        xml = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
               '<w:p><w:r><w:t>The margin </w:t></w:r><w:del><w:r><w:delText>rose</w:delText></w:r></w:del>'
               '<w:r><w:t>fell.</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r>'
               '<w:t>An independent review is warranted.</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
               '</w:body></w:document>')
        with ZipFile(self.final, "w") as z:
            z.writestr("word/document.xml", xml)
        self.assertEqual(self.run_check()["status"], "all_located")
        with ZipFile(self.final, "w") as z:
            z.writestr("word/document.xml", xml.replace("</w:body>", "<w:p><w:drawing/></w:p></w:body>"))
        self.assertEqual(self.run_check()["items"][0]["status"], "visual_review")

    def test_bad_page_selector_and_unfound_passage(self):
        self.responses[0]["quote"] = "The case was dismissed."
        self.assertEqual(self.run_check()["items"][1]["status"], "not_found")
        self.responses[0]["page"] = 1
        with self.assertRaisesRegex(ValueError, "PDF"):
            self.run_check()

    def test_hidden_text_is_not_evidence_of_printed_answer(self):
        self.final = self.final.with_suffix(".docx")
        for namespace in ("http://schemas.openxmlformats.org/wordprocessingml/2006/main",
                          "http://purl.oclc.org/ooxml/wordprocessingml/main"):
            template = (f'<w:document xmlns:w="{namespace}"><w:body><w:p><w:r>'
                        '<w:rPr><w:vanish w:val="VALUE"/></w:rPr><w:t>The margin fell.</w:t>'
                        '</w:r></w:p></w:body></w:document>')
            for value, status in (("1", "visual_review"), ("off", "located")):
                with ZipFile(self.final, "w") as z:
                    z.writestr("word/document.xml", template.replace("VALUE", value))
                self.assertEqual(self.run_check()["items"][0]["status"], status)

    def test_cli_template_and_exit_codes(self):
        template = self.cli("--template-for", self.final)
        self.assertEqual(template.returncode, 0, template.stderr)
        self.assertEqual(json.loads(template.stdout)["final_sha256"], digest(self.final))
        self.bind()
        self.assertEqual(self.cli(self.mapping, self.final).returncode, 0)
        self.mapping.write_text(template.stdout, encoding="utf-8")
        self.assertEqual(self.cli(self.mapping, self.final).returncode, 1)
        put(self.mapping, {})
        self.assertEqual(self.cli(self.mapping, self.final).returncode, 2)


if __name__ == "__main__":
    unittest.main()
