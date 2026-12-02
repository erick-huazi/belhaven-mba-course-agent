import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from rubric_passages import check_draft


class DraftRubricTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.draft = self.dir / "memo.txt"
        self.draft.write_text("Base case: keep the pilot.\nRisk case: keep the pilot.", encoding="utf-8")
        self.teacher = {"rubric": {"title": "Retail decision",
                                   "source": {"location": "case brief", "detail": "assessment grid"}},
                        "criteria": [{"id": "action", "description": "Give a recommendation", "points": 5}]}
        self.evidence = {"location": "memo", "detail": "The manager keeps the pilot.",
                         "quote": "keep the pilot.", "prefix": "Risk case:"}
        self.row = {"id": "action", "description": "Give a recommendation", "weight": 5,
                    "judgment": {"status": "assessed", "reviewer": "Sample reviewer",
                                 "fraction": 1, "reason": "Conditional action stated.", "evidence": [self.evidence]}}
        self.review = {"rubric": self.teacher["rubric"], "criteria": [self.row]}

    def run_review(self, exit_code, *extra):
        for name, item in (("source", self.teacher), ("review", self.review)):
            (self.dir / (name + ".json")).write_text(json.dumps(item), encoding="utf-8")
        result = subprocess.run([sys.executable, "-B", str(ROOT/"scripts/grade_rubric.py"),
                                 "review.json", "--against", "source.json", "--draft", self.draft.name,
                                 *extra], cwd=self.dir, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, exit_code, result.stderr + result.stdout)
        return json.loads(result.stdout) if result.stdout else {}

    def test_unique_context_resolves_to_actual_line(self):
        self.review["final_sha256"] = hashlib.sha256(self.draft.read_bytes()).hexdigest()
        res = self.run_review(0)
        self.assertEqual(res["aggregate"]["earned_points"], 5)
        self.assertEqual(res["draft"]["binding"], "matched")
        self.assertEqual(res["draft"]["passages"][0]["location"]["line"], 2)

    def test_packaged_practice_run(self):
        output = subprocess.check_output(
            [sys.executable, "-B", "-X", "utf8", str(ROOT/"scripts/demo_rated_review.py")],
            cwd=self.dir, encoding="utf-8")
        results = json.loads(output)
        self.assertEqual(results["rated_review"]["aggregate"]["earned_points"], 7)
        self.assertEqual(results["conflicting_points"]["status"], "needs_review")
        self.assertEqual(results["missing_evidence"]["issues"][0]["id"], "analysis")

    def test_multiple_matches_then_missing_quote_withhold_score(self):
        self.evidence.pop("prefix")
        result = self.run_review(1)
        self.assertIsNone(result["aggregate"])
        self.assertEqual(result["criteria"][0]["draft_evidence_status"], "needs_review")
        self.evidence["quote"] = "Expand across all stores."
        self.assertEqual(self.run_review(1)["issues"][0]["code"], "draft_passage_not_found")
        self.evidence.pop("quote")
        self.assertEqual(self.run_review(1)["issues"][0]["code"], "draft_passage_unmapped")

    def test_stale_or_malformed_fingerprint(self):
        self.review["final_sha256"] = "0" * 64
        self.assertEqual(self.run_review(1)["draft"]["binding"], "changed")
        self.review["final_sha256"] = "wrong"
        self.run_review(2)

    def test_evidence_found_only_outside_selected_body(self):
        self.review["body_range"] = {"lines": [1, 1]}
        result = self.run_review(1)
        self.assertEqual(result["issues"][0]["code"], "draft_passage_not_found")
        self.assertEqual(result["draft"]["body_range"], {"lines": [1, 1]})

    def test_changed_while_reading_invalidates_locations(self):
        report = {"issues": [], "criteria": [{"id": "action", "status": "assessed"}]}
        with patch("rubric_passages.sha256", side_effect=["a"*64, "b"*64]):
            result = check_draft(report, self.review, self.draft)
        self.assertEqual(result["draft"]["binding"], "changed_during_read")
        self.assertEqual(result["draft"]["passages"], [])
        self.assertIsNone(result["aggregate"])

    def test_docx_omits_deleted_content(self):
        self.draft = self.draft.with_suffix(".docx")
        ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        xml = (f'<w:document xmlns:w="{ns}"><w:body><w:p><w:r><w:t>Delay.</w:t></w:r>'
               '<w:del><w:r><w:t>Expand now.</w:t></w:r></w:del></w:p></w:body></w:document>')
        with ZipFile(self.draft, "w") as archive:
            archive.writestr("word/document.xml", xml)
        self.evidence.pop("prefix")
        self.evidence["quote"] = "Expand now."
        self.assertEqual(self.run_review(1)["issues"][0]["code"], "draft_passage_not_found")
        self.evidence["quote"] = "Delay."
        self.assertEqual(self.run_review(0)["draft"]["reader"], "docx_body")
