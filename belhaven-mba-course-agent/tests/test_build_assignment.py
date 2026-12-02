"""Exercise the portable homework writer through its CLI and the Word package."""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import build_assignment as builder


class BuildAssignmentTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "课堂题目.json"
        self.output = self.root / "课堂 作业.docx"
        self.spec = {"title": "Memo", "sections": [{"heading": "Case", "paragraphs": ["Evidence."]}]}

    def save(self, value):
        self.source.write_text(json.dumps(value, ensure_ascii=True), encoding="utf-8-sig")

    def cli(self):
        return subprocess.run(
            [sys.executable, "-B", "-S", "-X", "utf8", str(SCRIPTS / "build_assignment.py"),
             str(self.source), str(self.output)],
            cwd=self.root, capture_output=True, encoding="utf-8", check=False)

    def test_real_cli_bom_unicode_and_no_site_packages(self):
        self.save(self.spec)
        run = self.cli()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), {
            "status": "created", "source": self.source.name, "source_sha256": builder.sha256(self.source),
            "file": self.output.name, "sha256": builder.sha256(self.output), "sections": 1})
        with ZipFile(self.output) as archive:
            for name in archive.namelist():
                ET.fromstring(archive.read(name))
            root = ET.fromstring(archive.read("word/document.xml"))
            self.assertEqual([t.text for t in root.iter(f"{{{builder.W}}}t")], ["Memo", "Case", "Evidence."])

    def test_native_tables_labels_order_and_runs(self):
        self.spec.update({"lang": "zh", "line_spacing": 2, "student": "姓名", "course": "课程", "instructor": "教师", "date": "某日",
                          "references": ["读本 A", "读本 B"], "ai_disclosure": "使用说明原文。"})
        self.spec["sections"] = [{"heading": "一", "paragraphs": ["A < B & X\nY\tZ"]},
                                 {"heading": "二", "tables": [
                                     {"caption": "表一", "headers": ["方案", "人数"],
                                      "rows": [["甲", 12], ["", 3.5]]}]}]
        self.save(self.spec)
        builder.build(self.source, self.output)
        n = {"w": builder.W}
        with ZipFile(self.output) as archive:
            root = ET.fromstring(archive.read("word/document.xml"))
            styles = ET.fromstring(archive.read("word/styles.xml"))
            word = "{%s}" % builder.W
            self.assertEqual([x.text for x in root.findall(".//w:t", n)], [
                "Memo", "姓名", "课程", "教师", "某日", "一", "A < B & X", "Y", "Z", "二", "表一",
                "方案", "人数", "甲", "12", "3.5", "AI 使用说明", "使用说明原文。", "参考文献", "读本 A", "读本 B"])
            self.assertIsNotNone(root.find(".//w:br", n))
            self.assertIsNotNone(root.find(".//w:tab", n))
            self.assertEqual([len(r.findall("w:tc", n)) for r in root.findall(".//w:tr", n)], [2, 2, 2])
            self.assertIsNotNone(root.find(".//w:trPr/w:tblHeader", n))
            self.assertEqual(styles.find(".//w:lang", n).get(word + "val"), "zh-CN")
            normal = styles.find("w:style[@" + word + "styleId='Normal']", n)
            self.assertEqual(normal.find("w:pPr/w:spacing", n).get(word + "line"), "480")
            reference = styles.find("w:style[@" + word + "styleId='Reference']", n)
            self.assertEqual(reference.find("w:basedOn", n).get(word + "val"), "Normal")
            self.assertIsNone(reference.find("w:pPr/w:spacing", n))
            self.assertIsNotNone(styles.find(".//w:ind[@" + word + "hanging='720']", n))

    def test_invalid_data_never_published(self):
        cases = [[], {}, {**self.spec, "extra": 1}, {**self.spec, "lang": "xx"},
                 {**self.spec, "sections": []}, {**self.spec, "references": [" "]},
                 {**self.spec, "ai_disclosure": None}, {**self.spec, "student": "\u0000"},
                 {**self.spec, "line_spacing": True}, {**self.spec, "line_spacing": "double"}]
        for section in [{"heading": "x"}, {"heading": "\ud800", "paragraphs": ["x"]},
                        {"heading": "x", "paragraphs": "not-an-array"},
                        {"heading": "x", "paragraphs": [""]}]:
            cases.append({**self.spec, "sections": [section]})
        for table in [{"headers": ["x"], "rows": []}, {"headers": ["x"], "rows": [[]]},
                      {"headers": ["x"], "rows": [[True]]}, {"headers": ["x"], "rows": [[float("nan")]]},
                      {"headers": ["x"] * 64, "rows": [["y"] * 64]}]:
            cases.append({**self.spec, "sections": [{"heading": "x", "tables": [table]}]})
        for case in cases:
            with self.subTest(case=case):
                self.save(case)
                with self.assertRaises(ValueError):
                    builder.build(self.source, self.output)
                self.assertFalse(self.output.exists())

    def test_duplicate_field_fails_cli_cleanly(self):
        self.source.write_text('{"title":"A","title":"B","sections":[]}', encoding="utf-8")
        run = self.cli()
        self.assertEqual(run.returncode, 2)
        self.assertIn("Duplicate JSON field", run.stderr)
        self.assertNotIn("Traceback", run.stderr)
        self.assertFalse(self.output.exists())

    def test_existing_output_and_wrong_extension(self):
        self.save(self.spec)
        self.output.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            builder.build(self.source, self.output)
        self.assertEqual(self.output.read_bytes(), b"existing")
        with self.assertRaises(ValueError):
            builder.build(self.source, self.root / "assignment.txt")

    def test_changed_source_does_not_publish(self):
        self.save(self.spec)
        real_writer = builder.write_package

        def changing_writer(*args):
            real_writer(*args)
            self.save({**self.spec, "title": "Edited"})

        with patch.object(builder, "write_package", changing_writer):
            with self.assertRaisesRegex(ValueError, "input changed"):
                builder.build(self.source, self.output)
        self.assertFalse(self.output.exists())

    def test_concurrent_writers_publish_one_complete_file(self):
        self.save(self.spec)
        barrier = threading.Barrier(2)
        original_publish = builder.publish_new

        def race(candidate, destination):
            barrier.wait(timeout=10)
            original_publish(candidate, destination)

        def try_build():
            try:
                return builder.build(self.source, self.output)["sha256"]
            except FileExistsError:
                return None

        with patch.object(builder, "publish_new", race), ThreadPoolExecutor(max_workers=2) as workers:
            outcomes = list(workers.map(lambda _: try_build(), range(2)))
        self.assertCountEqual(outcomes, [None, builder.sha256(self.output)])
        with ZipFile(self.output) as archive:
            self.assertIsNone(archive.testzip())


if __name__ == "__main__":
    unittest.main()
