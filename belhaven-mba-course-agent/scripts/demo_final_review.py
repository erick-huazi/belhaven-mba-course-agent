"""Create an inspectable synthetic return-for-revision case and exercise the review CLI."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED

from fingerprint_artifact import sha256

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml."
CLAIM = "Unit costs fell as the plant used less energy per unit."
NEW = "The supplier invoice and production log would distinguish price effects from input savings."
QUESTION = "Explain what might have caused the margin change."


def paragraph(text):
    return f"<w:p><w:r><w:t>{escape(text)}</w:t></w:r></w:p>"


def word_document(path, amounts, extra, has_comment=False):
    table = ["<w:tbl><w:tblPr/><w:tblGrid><w:gridCol w:w=\"3500\"/><w:gridCol w:w=\"3500\"/></w:tblGrid>"]
    for row in [("Market", "Revenue (USD)"), *amounts]:
        table.append("<w:tr>" + "".join("<w:tc>" + paragraph(s) + "</w:tc>" for s in row) + "</w:tr>")
    table.append("</w:tbl>")
    body = paragraph(CLAIM) + paragraph(extra) + "".join(table)
    if has_comment:
        body += ('<w:p><w:commentRangeStart w:id="0"/><w:r><w:t>Source pending.</w:t></w:r>'
                 '<w:commentRangeEnd w:id="0"/><w:r><w:commentReference w:id="0"/></w:r></w:p>')
    write_word_body(path, body, has_comment)


def write_word_body(path, body, has_comment=False):
    override = f'<Override PartName="/word/comments.xml" ContentType="{MIME}comments+xml"/>' if has_comment else ""
    with ZipFile(path, "w", ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", f'<Types xmlns="{CT}"><Default Extension="rels" '
                   'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   f'<Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" '
                   f'ContentType="{MIME}document.main+xml"/>{override}</Types>')
        z.writestr("_rels/.rels", f'<Relationships xmlns="{PKG}"><Relationship Id="rId1" Type="{REL}officeDocument" '
                   'Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", f'<w:document xmlns:w="{W}"><w:body>{body}<w:sectPr/></w:body></w:document>')
        if has_comment:
            z.writestr("word/_rels/document.xml.rels", f'<Relationships xmlns="{PKG}"><Relationship Id="rId2" '
                       f'Type="{REL}comments" Target="comments.xml"/></Relationships>')
            z.writestr("word/comments.xml", f'<w:comments xmlns:w="{W}"><w:comment w:id="0" w:author="Reviewer">'
                       f'{paragraph("Verify the regional revenue before filing.")}</w:comment></w:comments>')


def write_json(root, name, data):
    path = root / name
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def examples(root):
    before = root / "before.docx"
    word_document(before, [("East", "120"), ("West", "105")], "Pricing may have changed.")
    (root / "source.csv").write_text("Market,Revenue (USD)\nEast,120\nWest,105\n", encoding="utf-8")
    rules = {"key": "Market", "columns": [{"name": "Revenue (USD)", "unit": "USD", "type": "number"}]}
    write_json(root, "table-rules.json", rules)
    teacher = write_json(root, "teacher.json", {"course": "demo-economics", "assignment": "case",
                         "source": "Synthetic instructor note on the prior attempt", "requests": [
                         {"id": "R1", "comment": "Add a way to test your proposed explanation."}]})
    inventory = write_json(root, "questions.json", {"source": "Synthetic case assignment",
                           "requirements": [{"id": "Q1", "question": QUESTION}]})
    for label, flawed in (("flagged", True), ("corrected", False)):
        file = root / f"{label}.docx"
        word_document(file, [("West", "150" if flawed else "105"), ("East", "120")],
                      "{{SOURCE}}" if flawed else NEW, has_comment=flawed)
        digest = sha256(file)
        write_json(root, f"{label}-revision.json", {"feedback_sha256": sha256(teacher), "before_sha256": sha256(before),
                   "after_sha256": digest, "changes": [{"id": "R1", "action": "add", "after": CLAIM if flawed else NEW}]})
        write_json(root, f"{label}-answers.json", {"requirements_sha256": sha256(inventory), "final_sha256": digest,
                   "responses": [{"id": "Q1", "quote": CLAIM}]})
        write_json(root, f"{label}-plan.json", {"expected_sha256": digest,
                   "tables": [{"table": 1, "source": "source.csv", "rules": "table-rules.json"}],
                   "coverage": {"inventory": "questions.json", "mapping": f"{label}-answers.json"},
                   "revision": {"feedback": "teacher.json", "mapping": f"{label}-revision.json", "before": before.name}})


def run_example(root):
    command = [sys.executable, "-X", "utf8", "-B", str(Path(__file__).with_name("review_final.py"))]
    for label, expected in (("flagged", 1), ("corrected", 0)):
        result = subprocess.run(command + [f"{label}.docx", "--plan", f"{label}-plan.json"], cwd=root,
                                capture_output=True, encoding="utf-8")
        if result.returncode != expected:
            raise ValueError((result.stderr or result.stdout)[:3000])
        report = json.loads(result.stdout)
        decisions = {row["name"]: row["outcome"] for row in report["checks"]}
        wanted = dict.fromkeys(("word", "table-1", "revision", "coverage"), "examined")
        if label == "flagged":
            wanted.update({"word": "review", "table-1": "review", "revision": "review"})
        if decisions != wanted:
            raise ValueError(f"{label}: unexpected results {decisions}")
        print(label, report["status"], decisions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--examples", type=Path, help="keep the sample files in a new directory")
    args = parser.parse_args()
    try:
        if args.examples:
            args.examples.mkdir(parents=True, exist_ok=False)
            examples(args.examples)
            run_example(args.examples)
        else:
            with TemporaryDirectory(prefix="mba-final-demo-") as tmp:
                examples(Path(tmp))
                run_example(Path(tmp))
    except (OSError, ValueError) as err:
        parser.exit(1, f"{err}\n")


if __name__ == "__main__":
    main()
