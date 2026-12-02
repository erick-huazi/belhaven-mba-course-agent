"""Exercise the same synthetic paper as it is revised, preserving independent library records."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from demo_final_review import paragraph, write_json, write_word_body
from fingerprint_artifact import sha256
from review_apa import review


def record(key, family, given, title, year, DOI=None):
    result = {"id": key, "type": "book", "title": title, "author": [{"family": family, "given": given}],
              "issued": {"date-parts": [[year]]}}
    if DOI:
        result["DOI"] = DOI
    return result


def examples(root):
    # Both works and identifiers are fictional, not literature recommendations.
    catalog = write_json(root, "library.json", [
        record("channels", "Chen", "Mei", "Internal reporting channels", 2020, "10.5555/mba-demo-one"),
        record("appeals", "Rivera", "Ana", "Reviewing appeals", 2019, "10.5555/mba-demo-two")])
    for label in ("initial", "paired", "revised"):
        missing = label == "initial"
        chen_year = "2021" if missing else "2020"
        doi_suffix = "mba-demo-one" if label == "revised" else "mba-demo-two"
        paragraphs = [
            f"Chen ({chen_year}) describes how a reporting channel was introduced.",
            "The appeal record identifies who reviewed the complaint (Rivera, 2019).",
            "References",
            f"Chen, M. (2020). Internal reporting channels. Field Press. https://doi.org/10.5555/{doi_suffix}",
        ]
        if not missing:
            paragraphs.append("Rivera, A. (2019). Reviewing appeals. Field Press. https://doi.org/10.5555/mba-demo-two")
        path = root / (label + ".docx")
        write_word_body(path, "".join(paragraph(t) for t in paragraphs))
        write_json(root, label + "-plan.json", {"expected_sha256": sha256(path), "apa": {"catalog": catalog.name}})


def exercise(root):
    examples(root)
    for label, pairing, library_status in (("initial", "needs_review", "needs_review"),
                                           ("paired", "matched", "needs_review"),
                                           ("revised", "matched", "checked_fields_agree")):
        result = review(root / (label + ".docx"), root / "library.json")
        actual = (result["pairing"]["status"], result["catalog"]["status"])
        expected = "matched_in_scope" if label == "revised" else "needs_review"
        if actual != (pairing, library_status) or result["status"] != expected:
            raise ValueError(result)
        print(f"{label}: {result['status']}; author/date pairs {actual[0]}; catalog {actual[1]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--examples", type=Path, help="keep files in a new example directory")
    args = parser.parse_args()
    if args.examples:
        args.examples.mkdir(parents=True, exist_ok=False)
        exercise(args.examples)
    else:
        with TemporaryDirectory() as folder:
            exercise(Path(folder))


if __name__ == "__main__":
    main()
