import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from apa_catalog import inspect, load_catalog, reconcile


def item(title="Control costs", author="Wong", year=2020, **more):
    return {"title": title, "author": [{"family": author}], "issued": {"date-parts": [[year]]}, **more}


def entry(text, year="2020", author="Wong"):
    return {"authors": [author], "year": year, "text": text, "location": "paragraph 7"}


class CatalogTests(unittest.TestCase):
    def test_match_by_org_and_doi_case_with_trailing_punctuation(self):
        catalog = {"org": item(title="Capital allocation", author="unused", DOI="10.5555/abc(a)")}
        catalog["org"]["author"] = [{"literal": "Reporting Council"}]
        r = inspect(entry("Reporting Council. (2020a). Capital allocation. https://doi.org/10.5555/ABC(a).",
                          "2020a", "Reporting Council"), catalog)
        self.assertEqual(r["status"], "checked_fields_agree")

    def test_doi_and_title_pointing_to_different_records(self):
        r = inspect(entry("Wong, K. (2020). Control costs. https://doi.org/10.5555/other"),
                    {"one": item(DOI="10.5555/one"), "two": item(title="Other", DOI="10.5555/other")})
        self.assertEqual(r["status"], "field_conflict")
        self.assertEqual(r["candidates"], ["one", "two"])

    def test_common_short_title_must_end_at_a_title_boundary(self):
        self.assertEqual(inspect(entry("Wong, K. (2020). Control costs: Field results."),
                                 {"short": item()})["status"], "unresolved")

    def test_unique_title_compared_independently_with_year_and_authors(self):
        r = inspect(entry("Wong, K. (2021). Control costs. Demo Press.", "2021"),
                    {"one": item(author="Li", DOI="10.5555/one")})
        self.assertCountEqual(r["issues"], ["author_sequence_differs", "catalog_doi_not_printed", "year_differs"])

    def test_identical_titles_multiple_records_need_independent_edition(self):
        catalog = {"second": item(edition=2), "third": item(edition="3")}
        self.assertEqual(inspect(entry("Wong, K. (2020). Control costs."), catalog)["status"], "ambiguous")
        # APA book titles place a parenthesized edition immediately after the title.
        r = inspect(entry("Wong, K. (2020). Control costs (3rd ed.). Demo Press."), catalog)
        self.assertEqual((r["status"], r["record_id"]), ("checked_fields_agree", "third"))
        r = inspect(entry("Wong, K. (2020). Control costs (2nd ed.)."), {"third": catalog["third"]})
        self.assertIn("edition_differs", r["issues"])

    def test_invalid_or_absent_metadata_remains_unresolved(self):
        r = inspect(entry("Wong, K. (n.d.). Control costs.", "n.d."), {"one": {"title": "Control costs"}})
        self.assertIn("catalog_year_unknown", r["issues"])
        self.assertIn("catalog_author_unknown", r["issues"])

    def test_duplicate_ids_rejected_and_unused_library_items_allowed(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "资料.json"
            def save(data):
                path.write_text(json.dumps(data), encoding="utf-8")
            save([item(id="12"), item(id="12")])
            with self.assertRaisesRegex(ValueError, "duplicate"):
                load_catalog(path)
            save([item(id="first"), item(title="Other", id="second")])
            doc = [entry("Wong, K. (2020). Control costs.")]
            self.assertEqual(reconcile(doc, path)["status"], "checked_fields_agree")

    def test_doi_alone_cannot_confirm_a_different_printed_title(self):
        r = inspect(entry("Wong, K. (2020). A different study. https://doi.org/10.5555/abc"),
                    {"one": item(DOI="10.5555/abc")})
        self.assertIn("title_not_confirmed", r["issues"])

    def test_registry_export_without_id_uses_normalized_doi(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "registry.json"
            path.write_text(json.dumps(item(DOI="https://doi.org/10.5555/Book")), encoding="utf-8")
            self.assertEqual(list(load_catalog(path)), ["10.5555/book"])
            path.write_text(json.dumps(item(DOI="not an identifier")), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "full DOI"):
                load_catalog(path)
