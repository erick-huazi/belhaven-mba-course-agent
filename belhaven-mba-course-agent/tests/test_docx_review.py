import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from check_docx_review import inspect, PREFIX, W, W14, W15, STRICT_W


def package(path, body, extras=(), namespace=W):
    content = [("/word/document.xml", PREFIX+"document.main+xml",
                f'<w:document xmlns:w="{namespace}"><w:body>{body}</w:body></w:document>'), *extras]
    types = "http://schemas.openxmlformats.org/package/2006/content-types"
    rels = "http://schemas.openxmlformats.org/package/2006/relationships"
    office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
    with ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", f'<Types xmlns="{types}">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   + "".join(f'<Override PartName="{name}" ContentType="{kind}"/>' for name, kind, _ in content)
                   + "</Types>")
        z.writestr("_rels/.rels", f'<Relationships xmlns="{rels}"><Relationship Id="r1" Type="{office}" '
                   'Target="word/document.xml"/></Relationships>')
        for name, _, xml in content:
            z.writestr(name[1:], xml)
    return path


def para(text):
    return f'<w:p><w:r><w:t>{text}</w:t></w:r></w:p>'


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "定稿 01.docx"

    def check(self, body, extras=(), **kwargs):
        return inspect(package(self.path, body, extras), **kwargs)

    def test_tracking_switch_is_separate_from_pending_revisions(self):
        setting = ("/word/settings.xml", PREFIX+"settings+xml",
                   f'<w:settings xmlns:w="{W}"><w:trackRevisions/></w:settings>')
        result = self.check(para("Final version."), [setting])
        self.assertTrue(result["tracking_enabled"])
        self.assertEqual(result["status"], "clear")
        off = self.check(para("Done."), [(setting[0], setting[1], setting[2].replace("/>", ' w:val="off"/>'))])
        self.assertFalse(off["tracking_enabled"])

    def test_replacement_and_deleted_placeholder(self):
        body = '<w:p><w:del w:id="1"><w:r><w:delText>TODO</w:delText></w:r></w:del><w:ins w:id="2">' \
               '<w:r><w:t>final</w:t></w:r></w:ins></w:p>'
        result = self.check(body)
        self.assertEqual(result["counts"], {"tracked_revision": 2})
        self.assertEqual({f["markup"] for f in result["findings"]}, {"ins", "del"})

    def test_accepting_leaves_plain_text(self):
        result = self.check('<w:p w:rsidR="00000001"><w:r><w:t>Final wording.</w:t></w:r></w:p>')
        self.assertEqual(result["status"], "clear")

    def test_format_and_move_revisions(self):
        result = self.check('<w:p><w:pPr><w:pPrChange w:id="3"/></w:pPr><w:moveFrom w:id="4"><w:r>'
                            '<w:t>{{CUT}}</w:t></w:r></w:moveFrom></w:p>')
        self.assertEqual(result["counts"], {"tracked_revision": 2})

    def test_split_markers_paragraph_boundaries_and_custom_marker(self):
        body = para("{{N")[:-6] + '<w:r><w:t>AME}}</w:t></w:r></w:p>' + para("{{not") + para("joined}}")
        result = self.check(body + para("改为实际案例"), markers=["改为实际案例"])
        self.assertEqual([(r["marker"], r["paragraph"]) for r in result["findings"]], [("{{NAME}}", 1), ("改为实际案例", 4)])

    def test_native_placeholder_and_disabled_property(self):
        content = '<w:sdt><w:sdtPr><w:showingPlcHdr/></w:sdtPr><w:sdtContent>' \
                  '<w:r><w:t>Choose here</w:t></w:r></w:sdtContent></w:sdt>'
        self.assertEqual(self.check("<w:p>"+content+"</w:p>")["counts"], {"placeholder": 1})
        self.assertEqual(self.check("<w:p>"+content.replace("PlcHdr/>",'PlcHdr w:val="0"/>')+"</w:p>")["status"], "clear")

    def test_content_typed_header_and_strict_wordml(self):
        header = ("/word/unusual.xml", PREFIX+"header+xml", f'<w:hdr xmlns:w="{W}">{para("[Enter date]")}</w:hdr>')
        self.assertEqual(self.check(para("Done"), [header])["findings"][0]["part"], "word/unusual.xml")
        self.assertEqual(inspect(package(self.path, para("TBD"), namespace=STRICT_W))["counts"], {"placeholder": 1})

    def test_retained_resolved_comments_and_anchor_deduplication(self):
        comments = ("/word/comments.xml", PREFIX+"comments+xml", f'<w:comments xmlns:w="{W}" xmlns:w14="{W14[1:-1]}">'
                    '<w:comment w:id="7"><w:p/><w:p w14:paraId="A10"/></w:comment></w:comments>')
        states = ("/word/commentsExtended.xml", "application/vnd.ms-word.commentsExtended+xml",
                  f'<e:commentsEx xmlns:e="{W15[1:-1]}"><e:commentEx e:paraId="A10" e:done="1"/></e:commentsEx>')
        p = '<w:p><w:commentRangeStart w:id="7"/><w:r><w:t>Text.</w:t></w:r><w:commentRangeEnd w:id="7"/>' \
            '<w:r><w:commentReference w:id="7"/></w:r></w:p>'
        report = self.check(p, [comments, states])
        self.assertEqual(report["counts"], {"comment": 1})
        item = report["findings"][0]
        self.assertEqual(item["resolution"], "marked_resolved")
        self.assertEqual(len(item["anchor_locations"]), 1)

    def test_orphan_anchor(self):
        report = self.check('<w:p><w:r><w:commentReference w:id="5"/></w:r></w:p>')
        self.assertFalse(report["findings"][0]["comment_content_present"])
        self.assertEqual(report["status"], "needs_review")

    def test_alt_chunk_requires_inspection(self):
        self.assertEqual(self.check("<w:altChunk/>")["findings"][0]["kind"], "external_content_review")

    def test_cli_and_unchanged_bytes(self):
        def call():
            return subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPTS/"check_docx_review.py"), str(self.path)],
                                  capture_output=True, encoding="utf-8")
        package(self.path, para("Finished."))
        self.assertEqual(call().returncode, 0)
        package(self.path, para("TODO"))
        digest = hashlib.sha256(self.path.read_bytes()).hexdigest()
        result = call()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout)["sha256"], digest)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(), digest)
        self.path.write_bytes(b"not a document")
        self.assertEqual(call().returncode, 2)

    def test_real_word_package_written_by_python_docx(self):
        try:
            from docx import Document
        except ImportError:
            self.skipTest("python-docx unavailable for integration fixture")
        doc = Document()
        doc.add_paragraph("Discussion complete.")
        doc.save(self.path)
        self.assertEqual(inspect(self.path)["status"], "clear")
        doc.sections[0].header.paragraphs[0].text = "{{COURSE}}"
        if not hasattr(doc, "add_comment"):
            self.skipTest("python-docx 1.2+ needed to produce a real comment")
        doc.add_comment(runs=doc.paragraphs[0].runs, text="Adjust here.", author="Instructor", initials="I")
        doc.save(self.path)
        findings = inspect(self.path)["findings"]
        self.assertEqual({r["kind"] for r in findings}, {"comment", "placeholder"})
        comment = next(r for r in findings if r["kind"] == "comment")
        self.assertTrue(comment["comment_content_present"])
        self.assertEqual(comment["anchor_locations"][0]["paragraph"], 1)


if __name__ == "__main__":
    unittest.main()
