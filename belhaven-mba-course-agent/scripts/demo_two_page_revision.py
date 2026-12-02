"""Create three synthetic case memos and compare their actual Writer PDF exports."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from demo_final_review import write_json
from fingerprint_artifact import sha256
from render_course_pdf import render

DECISION = "I would keep the scheduling pilot at its two current depots for one more month."
EVIDENCE = "Among completed jobs, median delay fell from six hours to four."
LIMIT = "The dispatch log excludes cancelled jobs."
ALTERNATIVE = "Both depots also changed how they assigned urgent orders."
NEXT = "The service director should compare cancellations and waits by urgency before expanding the pilot."
DENOM = "Twenty of the 80 urgent orders remained open at the end of the second week."

CORE = [
    DECISION + " Drivers and customers bear the cost of an unreliable promise, while a supervisor who is evaluated on completed jobs can benefit when difficult jobs stay open. The board needs a measure that accounts for both groups.",
    EVIDENCE + " The median describes a shorter delay for the middle completed job. It says little about how long a customer at the back of the queue waited, or whether that customer ultimately received service. " + LIMIT,
    DENOM + " Some may have arrived late in the observation window. A comparison based on elapsed time since arrival would help distinguish new orders from cases that had already missed their promised deadline.",
    ALTERNATIVE + " The improvement might reflect the mix of orders sent to each depot. It could also reflect a genuine scheduling improvement for a comparable job. The existing totals cannot separate those explanations.",
    "A duty to treat urgent customers fairly changes the board's decision. The report should show the fraction still waiting at the promised time, alongside the median for finished orders. The same definition should apply at both depots, including days with unusually heavy demand.",
    NEXT + " Use the existing arrival and completion timestamps, retain unresolved cases, and follow each order for the same duration. I would support expansion if comparable urgent customers wait less without a rise in cancellations.",
    "The comparison also needs a decision rule for missing records. An order with a verified delivery time can count as completed. An order with no terminal event should remain in the denominator until staff reconcile it with dispatch records. Otherwise a depot could appear to serve urgent customers faster simply by closing their tickets in the system before the work is finished. Ask a supervisor at each site to review the unmatched orders against driver logs at the end of every shift. If the two sites disagree about how to classify an order, report both classifications and show whether the choice changes the recommendation."
]
EXTRA = [
    "The decision facing the board is a decision about whether it is appropriate at the present stage to extend the pilot beyond the two depots where it currently operates. In order to make that decision in an informed manner, the members of the board will need to think about what a reliable promise means to the people who rely on it.",
    "A median is a way of describing the middle observation when observations have been put into order. This means that a median can supply a description of what happened to the middle member of the group for which the statistic was calculated. It is worth keeping this characteristic of the measure in mind throughout the discussion presented here.",
    "The problem with drawing a conclusion about open jobs is related to the fact that the time at which an open job arrived may be different from the time at which another open job arrived. One would want to take this difference into account when making a comparison that involves jobs which were observed at the end of the week.",
    "The existence of more than one possible explanation makes it important to consider alternatives carefully. An alternative explanation is particularly important when the timing of one change coincides with the timing of another change and the available evidence has not been collected in a manner that makes the two changes readily distinguishable from each other.",
    "It is useful to remember that the duty of fair treatment is an ethical consideration that can inform the way in which an organization measures performance. Measures chosen by an organization can have consequences for the various individuals affected by the decisions of the organization. This is part of the reason that the choice of measures warrants the attention of the board.",
    "A further period of observation will give the service director an opportunity to collect information for the board. When the board meets again after that period of observation it will have the opportunity to return to the question of whether expansion should take place in light of what the service director has learned from reviewing the orders.",
    "The reconciliation step is a step that can be carried out at the end of a shift, because the end of a shift is an appropriate time at which local staff can review their records and identify discrepancies for further investigation."
]


def word(path, paragraphs):
    from docx import Document
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Inches(1)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Times New Roman", Pt(12)
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = 2
    normal.paragraph_format.first_line_indent = Inches(0.5)
    title = doc.styles["Title"]
    title.font.name, title.font.size, title.font.color.rgb = "Times New Roman", Pt(14), RGBColor(0, 0, 0)
    props = title.element.find(qn("w:pPr"))
    border = props.find(qn("w:pBdr")) if props is not None else None
    if border is not None:
        props.remove(border)
    doc.add_paragraph("Decision on the depot scheduling pilot", "Title")
    for text in paragraphs:
        doc.add_paragraph(text)
    doc.add_page_break()
    doc.add_paragraph("References")
    doc.add_paragraph("Operations team. (2025). Two-depot dispatch log [Fictional case exhibit].")
    doc.save(path)


def build(root, office=None):
    for label in ("original", "missing", "revised"):
        paragraphs = CORE.copy()
        if label == "original":
            paragraphs = [f"{text} {extra}" for text, extra in zip(CORE, EXTRA)]
        if label == "missing":
            paragraphs[1] = paragraphs[1].replace(" " + LIMIT, "")
        doc = root / f"{label}.docx"
        word(doc, paragraphs)
        pdf = doc.with_suffix(".pdf")
        render(doc, pdf, office)
    write_plans(root)


def write_plans(root):
    from diagnose_page_budget import diagnose
    limit = {"max_pages": 2, "first_body_page": 1, "end_heading": "References"}
    fragments = (("decision", DECISION), ("scope", LIMIT), ("denominator", DENOM),
                 ("alternative", ALTERNATIVE), ("action", NEXT))
    ranges = {}
    for label in ("original", "missing", "revised"):
        pdf = root / f"{label}.pdf"
        pages = diagnose(pdf, limit).get("body_pages", [])
        if not pages:
            raise ValueError(f"Cannot locate the body pages in {pdf.name}")
        ranges[label] = {"pages": [pages[0], pages[-1]]}
        plan = {"expected_sha256": sha256(pdf), "page_budget": limit}
        if label != "original":
            before = root / "original.pdf"
            mapping = write_json(root, f"{label}-items.json", {
                "before_sha256": sha256(before), "after_sha256": sha256(pdf),
                "before_range": ranges["original"], "after_range": ranges[label],
                "before_end_heading": "References", "after_end_heading": "References",
                "items": [{"id": key, "label": key, "before": text, "after": text} for key, text in fragments]})
            plan["condensation"] = {"before": before.name, "mapping": mapping.name}
        write_json(root, f"{label}-plan.json", plan)


def exercise(root, office):
    from review_final import review
    build(root, office)
    for label, expected in (("original", "over_limit"), ("missing", "within_limit"), ("revised", "within_limit")):
        report = review(root / f"{label}.pdf", root / f"{label}-plan.json")
        checks = {row["name"]: row["status"] for row in report["checks"]}
        print(label, checks)
        if checks["page_budget"] != expected:
            raise ValueError(f"Unexpected pagination with these local fonts and renderer: {report}")
        if label != "original" and (checks["condensation"] == "wording_located") != (label == "revised"):
            raise ValueError(f"Unexpected passage findings: {report}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--examples", type=Path, help="save all files in a new directory")
    parser.add_argument("--office", help="local LibreOffice executable")
    args = parser.parse_args()
    if args.examples:
        args.examples.mkdir(parents=True, exist_ok=False)
        exercise(args.examples, args.office)
    else:
        with TemporaryDirectory() as temp:
            exercise(Path(temp), args.office)


if __name__ == "__main__":
    main()
