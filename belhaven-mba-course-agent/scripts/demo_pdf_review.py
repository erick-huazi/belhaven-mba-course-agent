"""Exercise a final PDF, its editable source, source data and a layout reference."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from demo_final_review import CLAIM, word_document, write_json
from fingerprint_artifact import sha256


def create_pdf(path, *, rows, sentence, flagged=False, covered=False, title="Review example"):
    from reportlab.pdfgen.canvas import Canvas
    paper = Canvas(str(path), pagesize=(510, 360), invariant=1)
    paper.setTitle(title)
    paper.setFont("Helvetica", 13)
    paper.drawString(36, 307, CLAIM)
    if not flagged:
        paper.drawString(36, 274, sentence)
    if covered:
        paper.setFillColorRGB(1, 1, 1)
        paper.rect(30, 267, 440, 26, fill=1, stroke=0)
    paper.showPage()
    boundaries = (42, 220, 390)
    top, step = 303, 34
    table = [("Market", "Revenue (USD)"), *rows]
    for column in boundaries:
        paper.line(column, top, column, top-len(table)*step)
    for index in range(len(table)+1):
        paper.line(boundaries[0], top-index*step, boundaries[-1], top-index*step)
    for i,(label, val) in enumerate(table):
        for x, content in zip(boundaries, (label, val)):
            paper.drawString(x+9, top-i*step-21, content)
    if flagged:
        paper.textAnnotation("Confirm source numbers before sending.", Rect=(421, 235, 440, 254))
    paper.showPage()
    paper.save()


def examples(root):
    sentence = "Lower input prices offer a second explanation."
    data = [("East", "140"), ("West", "105")]
    word_document(root/"source.docx", data, sentence)
    (root/"source.csv").write_text("Market,Revenue (USD)\nEast,140\nWest,105\n", encoding="utf-8")
    write_json(root, "rules.json", {"key":"Market", "columns":[{"name":"Revenue (USD)", "unit":"USD", "type":"number"}]})
    baseline = root/"layout-reference.pdf"
    create_pdf(baseline, rows=data, sentence=sentence, title="Synthetic layout reference")
    for label in ("flagged", "covered", "corrected"):
        pdf = root/f"{label}.pdf"
        values = [("East", "140"), ("West", "150")] if label=="flagged" else data
        create_pdf(pdf, rows=values, sentence=sentence, flagged=label=="flagged",
                   covered=label=="covered", title=label)
        write_json(root, f"{label}-plan.json", {
            "expected_sha256": sha256(pdf),
            "export": {"source":"source.docx"},
            "tables": [{"source":"source.csv", "rules":"rules.json", "page":2, "table":1}],
            "appearance":{"reference":baseline.name, "reference_sha256":sha256(baseline)},
            "page_limit":{"first_body_page":1, "to_end":True, "max_pages":2}})


def run_example(root):
    script = Path(__file__).with_name("review_final.py")
    for label, expected in (("flagged",1), ("covered",1), ("corrected",0)):
        proc = subprocess.run([sys.executable, "-X", "utf8", "-B", str(script), f"{label}.pdf",
                               "--plan", f"{label}-plan.json"], cwd=root, capture_output=True, encoding="utf-8")
        if not proc.stdout:
            raise ValueError(proc.stderr)
        result = json.loads(proc.stdout)
        rows = {r["name"]:r for r in result["checks"]}
        if proc.returncode != expected:
            raise ValueError(f"{label}: {[(k,v.get('status'),v.get('error')) for k,v in rows.items()]}")
        found = {k for k,v in rows.items() if v["outcome"] != "examined"}
        intended = {"flagged":{"pdf","export","appearance","page-2-table-1"},
                    "covered":{"appearance"}, "corrected":set()}[label]
        if found != intended:
            raise ValueError(f"{label}: expected {sorted(intended)}, observed {sorted(found)}")
        print(f"{label}: {result['status']}; checks requiring attention: {sorted(found)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--examples", type=Path, help="keep the example files in a new directory")
    args = parser.parse_args()
    try:
        if args.examples:
            args.examples.mkdir(parents=True, exist_ok=False)
            examples(args.examples)
            run_example(args.examples)
        else:
            with TemporaryDirectory(prefix="mba-pdf-demo-") as tmp:
                examples(Path(tmp))
                run_example(Path(tmp))
    except (OSError, ImportError, ValueError) as err:
        parser.exit(1, f"{err}\n")


if __name__ == "__main__":
    main()
