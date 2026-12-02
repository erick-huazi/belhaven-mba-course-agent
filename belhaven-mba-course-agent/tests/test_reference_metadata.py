import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from compare_reference_metadata import compare, load_record


def book():
    return {"id": "draft", "type": "book", "title": "Études de cas",
            "author": [{"literal": "Case Institute"}, {"family": "Yu", "given": "Li"}],
            "issued": {"date-parts": [[2020]]}}


class MetadataTests(unittest.TestCase):
    def test_unicode_and_independent_ids(self):
        source = dict(book(), id="external", title=" E\u0301TUDES   DE CAS ")
        self.assertEqual(compare(book(), source)["status"], "fields_match")

    def test_title_conflict_even_with_matching_doi(self):
        a = dict(book(), DOI="doi: 10.0000/DEMO")
        b = dict(book(), DOI="https://doi.org/10.0000/demo", title="A different title")
        result = compare(a, b)
        self.assertEqual(result["fields"]["DOI"]["status"], "match")
        self.assertEqual(result["status"], "conflict")

    def test_distinct_doi_even_with_matching_title(self):
        self.assertEqual(compare(dict(book(), DOI="10.0000/a"),
                                 dict(book(), DOI="10.0000/b"))["status"], "conflict")

    def test_author_order(self):
        a = dict(book(), author=[{"family": s, "given": "Ann"} for s in ("Yu", "Lee")])
        self.assertEqual(compare(a, dict(a, author=list(reversed(a["author"]))))["status"], "conflict")

    def test_missing_initials_and_name_parts(self):
        for author in ([{"literal": "Case Institute"}],
                       [{"literal": "Case Institute"}, {"family": "Yu", "given": "L."}],
                       [{"literal": "Case Institute"}, {"family": "Yu", "given": "Li", "suffix": "Jr."}]):
            with self.subTest(author=author):
                self.assertEqual(compare(book(), dict(book(), author=author))["status"], "needs_review")

    def test_year_edition_and_incomplete_dates(self):
        self.assertEqual(compare(book(), dict(book(), issued={"date-parts": [[2021]]}))["status"], "conflict")
        self.assertEqual(compare(book(), dict(book(), issued={"literal": "Spring 2020"}))["status"], "needs_review")
        self.assertEqual(compare(book(), dict(book(), edition="2"))["status"], "needs_review")
        self.assertEqual(compare(dict(book(), edition=1), dict(book(), edition=2))["status"], "conflict")

    def test_identical_inputs(self):
        self.assertEqual(compare(book(), book(), same_bytes=True)["status"], "needs_review")

    def test_multiple_records_and_selectors(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "refs.json"
            path.write_text(json.dumps([book(), dict(book(), id="two")]), encoding="utf-8")
            self.assertEqual(load_record(path, "two")[0]["id"], "two")
            for key in (None, "unknown"):
                with self.assertRaises(ValueError):
                    load_record(path, key)
            path.write_text(json.dumps([book(), book()]), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_record(path, "draft")

    def test_cli_returns_field_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            left, right = (Path(tmp) / f"{s}.json" for s in ("draft", "source"))
            left.write_text(json.dumps(book()), encoding="utf-8")
            right.write_text(json.dumps(dict(book(), id="external")), encoding="utf-8")
            run = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / "compare_reference_metadata.py"),
                                  str(left), str(right)], capture_output=True, encoding="utf-8")
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(json.loads(run.stdout)["fields"]["title"]["status"], "match")

    def test_duplicate_fields_require_correction(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "book.json"
            path.write_text('{"id":"one","title":"Old","title":"New"}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate field title"):
                load_record(path, None)


if __name__ == "__main__":
    unittest.main()
