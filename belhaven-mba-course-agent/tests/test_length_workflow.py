from importlib.util import find_spec
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from demo_final_review import write_json
from fingerprint_artifact import sha256
from review_final import review


@unittest.skipUnless(find_spec("reportlab") and find_spec("pypdf"), "optional PDF engines")
class LengthWorkflow(unittest.TestCase):
    def setUp(self):
        from reportlab.pdfgen.canvas import Canvas
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.quote = "The pilot measured closed cases only."
        for label, lines in (("old", [["Start of the memo."], [self.quote], ["Keep the scope.", "References", "Case file."]]),
                             ("new", [["Decision on the pilot.", self.quote], ["References", "Case file."]]),
                             ("omitted", [["Decision on the pilot."], ["References", self.quote]])):
            pdf = Canvas(str(self.root / f"{label}.pdf"), invariant=1)
            for texts in lines:
                for i, text in enumerate(texts):
                    pdf.drawString(40, 660 - 30*i, text)
                pdf.showPage()
            pdf.save()

    def inspect(self, label):
        before, after = self.root / "old.pdf", self.root / f"{label}.pdf"
        spec = {"max_pages": 2, "first_body_page": 1, "end_heading": "References"}
        plan = {"page_budget": spec}
        if label != "old":
            mapping = write_json(self.root, "phrases.json", {
                "before_sha256": sha256(before), "after_sha256": sha256(after), "after_range": {"pages": [1,1]},
                "items": [{"id": "scope", "label": "Sampled unusually short cases", "before": self.quote,
                           "after": self.quote, "keep_with_claim": ["closed cases only"]}]})
            plan["condensation"] = {"before": before.name, "mapping": mapping.name}
        result = review(after, write_json(self.root, "plan.json", plan))
        return result["status"], {c["name"]: c for c in result["checks"]}

    def test_excludes_bibliography_from_mixed_page(self):
        status, rows = self.inspect("old")
        self.assertEqual(status, "needs_review")
        self.assertEqual(rows["page_budget"]["evidence"]["overflow_word_count"], 3)

    def test_shorter_but_passage_in_bibliography_still_requires_review(self):
        status, rows = self.inspect("omitted")
        self.assertEqual(rows["page_budget"]["status"], "within_limit")
        self.assertEqual(rows["condensation"]["status"], "needs_review")
        self.assertEqual(status, "needs_review")

    def test_revised_wording_and_pagination_verified_together(self):
        status, rows = self.inspect("new")
        self.assertEqual(status, "selected_checks_passed")
        self.assertEqual(rows["condensation"]["evidence"]["meaning"], "not_assessed")
