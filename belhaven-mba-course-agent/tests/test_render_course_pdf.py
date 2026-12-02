from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from demo_final_review import write_word_body, paragraph
from fingerprint_artifact import sha256
import render_course_pdf as renderer


class RenderCourseTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.source = self.base / "交稿 & 已复核.docx"
        write_word_body(self.source, paragraph("Keep the source."))
        self.destination = self.base / "待核稿.pdf"
        self.binary = patch.object(renderer, "office_program", return_value="office-test")
        self.binary.start()
        self.addCleanup(self.binary.stop)

    def simulate(self, command, timeout):
        draft = Path(command[-1])
        self.assertEqual(draft.name, self.source.name)
        self.assertNotEqual(draft, self.source)
        self.assertTrue(command[1].startswith("-env:UserInstallation=file:"))
        self.assertIn("pdf:writer_pdf_Export", command)
        output = Path(command[command.index("--outdir")+1]) / draft.with_suffix(".pdf").name
        output.write_bytes(b"%PDF-1.4\nexample stub\n%%EOF\n")

    def test_snapshot_provenance_and_same_name_unicode_output(self):
        with patch.object(renderer, "run_office", side_effect=self.simulate):
            result = renderer.render(self.source, self.destination)
        self.assertEqual(result["source_sha256"], sha256(self.source))
        self.assertEqual(result["pdf_sha256"], sha256(self.destination))

    def test_existing_output_never_replaced(self):
        self.destination.write_bytes(b"previous")
        with self.assertRaises(FileExistsError):
            renderer.render(self.source, self.destination)
        self.assertEqual(self.destination.read_bytes(), b"previous")

    def test_concurrent_publication_wins_without_overwrite(self):
        def concurrent(command, timeout):
            self.simulate(command, timeout)
            self.destination.write_bytes(b"winner")
        with patch.object(renderer, "run_office", side_effect=concurrent), self.assertRaises(FileExistsError):
            renderer.render(self.source, self.destination)
        self.assertEqual(self.destination.read_bytes(), b"winner")

    def test_altered_draft_during_render_has_no_published_output(self):
        def changing(command, timeout):
            self.simulate(command, timeout)
            self.source.write_bytes(b"changed")
        with patch.object(renderer, "run_office", side_effect=changing), self.assertRaisesRegex(ValueError, "changed"):
            renderer.render(self.source, self.destination)
        self.assertFalse(self.destination.exists())

    def test_exited_without_pdf_is_failure(self):
        with patch.object(renderer, "run_office"), self.assertRaisesRegex(ValueError, "without a PDF"):
            renderer.render(self.source, self.destination)
        self.assertFalse(self.destination.exists())
