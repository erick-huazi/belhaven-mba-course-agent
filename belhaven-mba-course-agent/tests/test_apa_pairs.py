from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from apa_pairs import audit


def check(text, *entries):
    body = [{"text": line, "location": f"paragraph {i}"} for i, line in enumerate(text.splitlines(), 1)]
    refs = [{"authors": authors.split("|"), "year": year, "text": authors, "location": f"R{i}"}
            for i, (authors, year) in enumerate(entries, 1)]
    return audit(body, refs)


def statuses(result):
    return [item["status"] for item in result["citations"]]


class ApaPairsTests(unittest.TestCase):
    def test_mixed_citation_forms_and_paired_author_order(self):
        a = check("According to Cooper (2008), records matter (Ng & Lee, 2020, pp. 8–12; Grant et al., 2022).",
                  ("Cooper", "2008"), ("Ng|Lee", "2020"), ("Grant|Hart|Young", "2022"))
        self.assertEqual(a["status"], "matched", a)
        self.assertEqual([row["matches"] for row in a["citations"]], [["R1"], ["R2"], ["R3"]])
        self.assertEqual(a["citations"][1]["locator"], "pp. 8–12")
        self.assertEqual(a["citations"][0]["location"], "paragraph 1")
        reversed_pair = check("See Lee and Ng (2020).", ("Ng|Lee", "2020"))
        self.assertEqual(statuses(reversed_pair), ["missing_reference"])

    def test_et_al_conserves_author_count_and_collisions(self):
        a = check("(Ng et al., 2021)", ("Ng|Lin|Lee", "2021"), ("Ng|Joy|Dee", "2021"), ("Ng|Bai", "2021"))
        self.assertEqual(statuses(a), ["ambiguous"])
        self.assertEqual(a["citations"][0]["matches"], ["R1", "R2"])
        self.assertEqual([r["location"] for r in a["uncited"]], ["R3"])
        self.assertEqual(len(a["unconfirmed"]), 2)
        full = check("(Ng, Lin, et al., 2021)", ("Ng|Lin|Lee", "2021"), ("Ng|Joy|Dee", "2021"))
        self.assertEqual(full["citations"][0]["matches"], ["R1"])

    def test_same_author_year_suffixes_and_multiple_years(self):
        a = check("(Cooper, 2008, 2010a, b)", ("Cooper", "2008"), ("Cooper", "2010a"), ("Cooper", "2010b"))
        self.assertEqual(statuses(a), ["matched"]*3)
        self.assertEqual(a["status"], "matched")
        b = check("(Cooper, 2010)", ("Cooper", "2010a"), ("Cooper", "2010b"))
        self.assertEqual(statuses(b), ["year_mismatch"])
        self.assertEqual(b["citations"][0]["suggestions"][0]["year"], "2010a")

    def test_candidate_dates_not_confirmed_and_orphan_separate(self):
        a = check("Ng (2021) disagreed.", ("Ng", "2020"), ("Lee", "2021"))
        self.assertEqual(statuses(a), ["year_mismatch"])
        self.assertEqual(a["citations"][0]["matches"], [])
        self.assertEqual(a["citations"][0]["suggestions"], [{"location": "R1", "year": "2020"}])
        self.assertEqual([r["location"] for r in a["unconfirmed"]], ["R1"])
        self.assertEqual([r["location"] for r in a["uncited"]], ["R2"])

    def test_group_abbreviations_require_source_in_document(self):
        name = "World Health Organization"
        for first in ("(World Health Organization [WHO], 2020)", "World Health Organization (WHO, 2020)",
                      "World Health Organization (WHO) confirmed this (WHO, 2020)"):
            with self.subTest(first=first):
                a = check(first + ".\nLater estimates changed (WHO, 2022).",
                          (name, "2020"), (name, "2022"))
                self.assertEqual(a["status"], "matched", a)
        self.assertEqual(statuses(check("(WHO, 2020)", (name, "2020"))), ["possible_group_author"])

    def test_abbreviation_used_for_two_institutions(self):
        a = check("(North Planning Commission [NPC], 2020). (Nevada Planning Council [NPC], 2024). (NPC, 2020).",
                  ("North Planning Commission", "2020"), ("Nevada Planning Council", "2024"))
        self.assertEqual(statuses(a), ["matched", "matched", "ambiguous"])

    def test_unicode_names_compounds_and_undated(self):
        a = check("According to O’Neil and van Dijk (n.d.), the records differ (García‐Ríos, 2022).",
                  ("O'Neil|van Dijk", "n.d."), ("García-Ríos", "2022"))
        self.assertEqual(a["status"], "matched", a)

    def test_personal_communications_in_text_only(self):
        a = check("(T. Ng, personal communication, April 12, 2024; Hart, 2018).",
                  ("Hart", "2018"))
        self.assertEqual(statuses(a), ["personal_communication", "matched"])
        self.assertEqual(a["status"], "matched")
        b = check("T. Ng (personal communication, April 12, 2024) explained the situation.")
        self.assertEqual(statuses(b), ["personal_communication"])

    def test_unresolved_fragment_does_not_suppress_valid_neighbour(self):
        a = check("(unidentified memo; Peng 2022; Lee, 2020)", ("Lee", "2020"))
        self.assertEqual(statuses(a), ["unresolved", "unresolved", "matched"])
        self.assertEqual(a["status"], "needs_review")

    def test_locators_do_not_create_dates(self):
        a = check("(Ng, 2020, pp. 10–14, 19–21)", ("Ng", "2020"))
        self.assertEqual(statuses(a), ["matched"])
        self.assertEqual(a["citations"][0]["locator"], "pp. 10–14, 19–21")
        self.assertEqual(statuses(check("(Ng, 2020, p. 8, 2022)", ("Ng", "2020"))), ["unresolved"])

    def test_unmatched_report_records_absent_detection(self):
        self.assertEqual(check("There are 2020 observations.")["issues"][0]["code"], "no_detected_citations")

    def test_closed_month_ranges_are_not_author_dates(self):
        for time_window in ("January 2020 to December 2022", "Nov. 2020–JAN. 2021",
                            "May 2018 through Sept 2019", "June 2019 - July 2019"):
            with self.subTest(window=time_window):
                a = check(f"Surveys ran ({time_window}). The estimate held (May, 2020).", ("May", "2020"))
                self.assertEqual(statuses(a), ["matched"])
                self.assertEqual(a["citations"][0]["author"], "May")
                self.assertEqual(a["status"], "matched")
        a = check("(May 2020 to Winters 2022; May, 2020).", ("May", "2020"))
        self.assertEqual(statuses(a), ["unresolved", "matched"])

    def test_undefined_shorthand_locates_candidates_without_confirming_them(self):
        first = "Special Investigative Committee of the Board of Directors of WorldCom, Inc."
        second = "U.S. Securities and Exchange Commission"
        other = "Stock Exchange Council"
        a = check("(Special Investigative Committee, 2003; SEC, 2003)", (first, "2003"),
                  (second, "2003"), (other, "2003"), (other, "2010"))
        self.assertEqual(statuses(a), ["possible_group_author", "possible_group_author"])
        self.assertEqual(a["citations"][0]["suggestions"][0]["authors"], [first])
        self.assertEqual([s["location"] for s in a["citations"][1]["suggestions"]], ["R2", "R3"])
        self.assertEqual(a["citations"][1]["matches"], [])
        self.assertEqual([s["location"] for s in a["uncited"]], ["R4"])
        self.assertEqual(len(a["unconfirmed"]), 3)
        self.assertEqual(statuses(check("(JD, 2019)", ("Jean Dillon", "2019"))), ["missing_reference"])
        self.assertEqual(statuses(check("Cooper (SEC, 2020)", ("Cooper", "2020"), (second, "2020"))),
                         ["possible_group_author"])

    def test_full_group_name_at_end_of_narrative(self):
        org = "U.S. Securities and Exchange Commission"
        a = check(f"According to the {org} (2003), the entries were reviewed.", (org, "2003"))
        self.assertEqual(a["citations"][0]["author"], org)
        self.assertEqual(statuses(a), ["matched"])

    def test_explicit_multiword_institution_short_form_survives_terminal_suffix_point(self):
        name = "Special Investigative Committee of the Board of Directors of WorldCom, Inc"
        short = "Special Investigative Committee"
        sample = f"({name}. [{short}], 2003). ({short}, 2003, pp. 288–289)."
        self.assertEqual(check(sample, (name, "2003"))["status"], "matched")
        self.assertEqual(statuses(check(f"({short}, 2003)", (name, "2003"))), ["possible_group_author"])
        self.assertEqual(statuses(check(f"({name}. [Review], 2003). (Review, 2003)", (name, "2003"))),
                         ["unresolved", "missing_reference"])
        self.assertEqual(statuses(check(sample, (name, "2000"))), ["unresolved", "missing_reference"])

    def test_initials_disambiguate_same_surname_with_real_reference_text(self):
        body = [{"location": "body", "text": "J. Lee (2019) and M. A. Lee (2019) reached different conclusions."}]
        refs = [{"location": "R1", "text": "Lee, J. (2019). Audit procedure.", "year": "2019", "authors": ["Lee"]},
                {"location": "R2", "text": "Lee, M. A. (2019). Oversight review.", "year": "2019", "authors": ["Lee"]}]
        a = audit(body, refs)
        self.assertEqual([r["matches"] for r in a["citations"]], [["R1"], ["R2"]])
        self.assertEqual(a["status"], "matched")
        refs[0]["text"] = "No initials registered."
        self.assertEqual(statuses(audit(body, refs)), ["ambiguous", "ambiguous"])

    def test_secondary_citation_only_requires_the_work_consulted(self):
        for passage in ("(Hart, 1998, as cited in Lee, 2022, p. 15)",
                        "Hart (1998, as cited in Lee, 2022, p. 15)"):
            with self.subTest(passage=passage):
                a = check(passage, ("Lee", "2022"))
                self.assertEqual(a["status"], "matched", a)
                self.assertEqual(a["citations"][0]["author"], "Lee")
                self.assertIn("Hart", a["citations"][0]["primary_mentioned"])
                self.assertEqual(a["citations"][0]["locator"], "p. 15")

    def test_broken_parentheses_keep_other_matches_and_a_warning(self):
        a = check("(Ng, 2022). Something else (Hart, 2018", ("Ng", "2022"))
        self.assertEqual(statuses(a), ["matched"])
        self.assertEqual(a["issues"][0]["code"], "incomplete_or_nested_parentheses")
        self.assertEqual(a["status"], "needs_review")

    def test_communication_in_entity_name_is_not_an_exemption(self):
        a = check("(Personal Communication Commission, 2018)", ("Personal Communication Commission", "2018"))
        self.assertEqual(statuses(a), ["matched"])

    def test_repeated_use_separates_paragraphs_and_no_orphan_for_confirmed_candidate(self):
        a = check("(Hart, 2018)\nAs Hart (2017) explained.", ("Hart", "2018"))
        self.assertEqual(statuses(a), ["matched", "year_mismatch"])
        self.assertEqual([r["location"] for r in a["citations"]], ["paragraph 1", "paragraph 2"])
        self.assertEqual(a["unconfirmed"], [])


if __name__ == "__main__":
    unittest.main()
