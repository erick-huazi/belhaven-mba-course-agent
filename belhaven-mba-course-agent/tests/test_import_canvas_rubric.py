"""Offline integration tests using an invented MBA case rubric."""
import copy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from grade_rubric import InputError
from import_canvas_rubric import import_file


class CanvasRubricImportTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        inbox = self.root / "来源"
        inbox.mkdir()
        self.source = inbox / "canvas.json"
        self.destination = self.root / "teacher.json"
        self.raw = {
            "title": "Supplier choice memo", "points_possible": 5.5,
            "data": [
                {"id": 12, "points": 5.5, "description": "Explain the decision",
                 "long_description": "Compare the case evidence and the rejected alternative.",
                 "criterion_use_range": False, "ignore_for_scoring": False,
                 "ratings": [
                     {"id": 0, "description": "Justified", "points": 5.5,
                      "criterion_id": "12", "long_description": "Evidence supports a specific choice."},
                     {"id": "23", "description": "Developing", "points": 2.5},
                     {"id": 17, "description": "Missing", "points": 0}]},
                {"id": "attendance", "description": "Optional tutorial", "points": 10,
                 "ignore_for_scoring": True, "ratings": []}],
            "assessments": [{"assessor_id": 644, "score": 3.75, "data": [
                {"comments": "Private instructor message", "artifact_id": "private-attempt"}]}],
            "associations": [{"title": "Private course title"}],
        }

    def save(self, obj):
        self.source.write_text(json.dumps(obj), encoding="utf-8-sig")

    def run_cli(self, script, *args):
        return subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPTS / script), *map(str, args)],
                              capture_output=True, encoding="utf-8", cwd=self.root, timeout=15)

    def test_offline_source_to_teacher_to_template(self):
        self.save(self.raw)
        result = self.run_cli("import_canvas_rubric.py", self.source, self.destination, "--evidence-root", ".")
        self.assertEqual(result.returncode, 0, result.stderr)
        teacher = json.loads(self.destination.read_text(encoding="utf-8"))
        self.assertEqual(teacher["total_points"], 5.5)
        self.assertEqual(teacher["rubric"]["source"]["format"], "canvas-rubric-v1")
        self.assertEqual(teacher["rubric"]["source"]["binding"],
                         {"path": "来源/canvas.json", "sha256": sha256(self.source.read_bytes()).hexdigest()})
        self.assertEqual([row["id"] for row in teacher["unscored_criteria"]], ["attendance"])
        row, = teacher["criteria"]
        self.assertNotIn("criterion_use_range", row)  # Preserve fixed references exported by v12.
        self.assertEqual((row["id"], row["long_description"]), ("12", self.raw["data"][0]["long_description"]))
        self.assertEqual([rating["id"] for rating in row["ratings"]], ["0", "23", "17"])
        self.assertEqual(row["ratings"][0]["long_description"], self.raw["data"][0]["ratings"][0]["long_description"])
        public = self.destination.read_text(encoding="utf-8") + result.stdout
        for hidden in ("assessments", "assessor_id", "Private instructor message", "private-attempt",
                       "Private course title", "3.75"):
            self.assertNotIn(hidden, public)
        proc = self.run_cli("grade_rubric.py", "--template", "--against", self.destination, "--evidence-root", ".")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows = json.loads(proc.stdout)["criteria"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["judgment"]["status"], "not_assessed")
        self.assertEqual(rows[0]["ratings"], row["ratings"])

    def test_original_byte_change_invalidates_reference(self):
        self.save(self.raw)
        import_file(self.source, self.destination)
        self.source.write_bytes(self.source.read_bytes() + b" ")
        proc = self.run_cli("grade_rubric.py", "--template", "--against", self.destination,
                            "--evidence-root", self.source.parent)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("SHA-256", proc.stderr)

    def test_matching_reference_and_review_edits_cannot_override_canvas_original(self):
        self.save(self.raw)
        import_file(self.source, self.destination, self.root)
        teacher = json.loads(self.destination.read_text(encoding="utf-8"))
        result = self.run_cli("grade_rubric.py", "--template", "--against", self.destination, "--evidence-root", ".")
        review = json.loads(result.stdout)
        for changed in (teacher, review):
            row = changed["criteria"][0]
            row["ratings"][0]["description"] = "Choice alone earns full credit"
            row["ratings"][0]["points"] = 8
        teacher["total_points"] = teacher["criteria"][0]["points"] = 8
        review["criteria"][0]["weight"] = 8
        self.destination.write_text(json.dumps(teacher), encoding="utf-8")
        (self.root / "review.json").write_text(json.dumps(review), encoding="utf-8")
        for action in ("--template", "review.json"):
            with self.subTest(action=action):
                proc = self.run_cli("grade_rubric.py", action, "--against", self.destination, "--evidence-root", ".")
                self.assertEqual(proc.returncode, 2, proc.stderr + proc.stdout)
                self.assertIn("differs from the bound Canvas rubric", proc.stderr)
                self.assertFalse(proc.stdout)

    def test_incoherent_levels_and_row_ids(self):
        for label, change in [
            ("wrong criterion", lambda data: data[0]["ratings"][0].update(criterion_id="21")),
            ("repeated level", lambda data: data[0]["ratings"][1].update(id="0")),
            ("repeated row after normalization", lambda data: data[1].update(id="12")),
            ("duplicate unscored row", lambda data: data.append(copy.deepcopy(data[1]))),
            ("ratings absent", lambda data: data[0].pop("ratings")),
            ("best level below maximum", lambda data: data[0]["ratings"][0].update(points=5)),
            ("level above maximum", lambda data: data[0]["ratings"][0].update(points=6)),
            ("negative level", lambda data: data[0]["ratings"][2].update(points=-1)),
            ("boolean id", lambda data: data[0]["ratings"][2].update(id=True)),
        ]:
            with self.subTest(label=label):
                raw = copy.deepcopy(self.raw)
                change(raw["data"])
                self.save(raw)
                with self.assertRaises(ValueError):
                    import_file(self.source, self.destination)
                self.assertFalse(self.destination.exists())

    def test_range_import_preserves_anchors_and_source_replay(self):
        row = self.raw["data"][0]
        row["criterion_use_range"] = True
        self.save(self.raw)
        proc = self.run_cli("import_canvas_rubric.py", self.source, self.destination, "--evidence-root", ".")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        teacher = json.loads(self.destination.read_text(encoding="utf-8"))
        imported, = teacher["criteria"]
        self.assertIs(imported["criterion_use_range"], True)
        self.assertEqual([(r["id"], r["points"]) for r in imported["ratings"]],
                         [("0", 5.5), ("23", 2.5), ("17", 0)])
        self.assertEqual(imported["ratings"][0]["long_description"], row["ratings"][0]["long_description"])
        proc = self.run_cli("grade_rubric.py", "--template", "--against", self.destination, "--evidence-root", ".")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        copied, = json.loads(proc.stdout)["criteria"]
        self.assertIs(copied["criterion_use_range"], True)
        self.assertEqual(copied["ratings"], imported["ratings"])
        imported.pop("criterion_use_range")
        self.destination.write_text(json.dumps(teacher), encoding="utf-8")
        proc = self.run_cli("grade_rubric.py", "--template", "--against", self.destination, "--evidence-root", ".")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("differs from the bound Canvas rubric", proc.stderr)

    def test_duplicate_range_anchors_prevent_publishing(self):
        row = self.raw["data"][0]
        row["criterion_use_range"] = True
        row["ratings"][1]["points"] = row["ratings"][0]["points"]
        self.save(self.raw)
        with self.assertRaises(ValueError):
            import_file(self.source, self.destination)
        self.assertFalse(self.destination.exists())

    def test_nonadditive_and_hidden_modes(self):
        for field, value in [("points_possible", 15.5), ("points_possible", True),
                             ("free_form_criterion_comments", True), ("hide_points", True),
                             ("hide_score_total", True), ("free_form_criterion_comments", "false")]:
            with self.subTest(field=field, value=value):
                self.save(dict(self.raw, **{field: value}))
                with self.assertRaises(ValueError):
                    import_file(self.source, self.destination)
        for field, value in [("criterion_use_range", 1), ("criterion_use_range", "false"),
                             ("ignore_for_scoring", 0), ("points", True)]:
            with self.subTest(field=field, value=value):
                raw = copy.deepcopy(self.raw)
                raw["data"][0][field] = value
                self.save(raw)
                with self.assertRaises(ValueError):
                    import_file(self.source, self.destination)
        self.assertFalse(self.destination.exists())

    def test_wrong_source_and_evidence_root(self):
        for obj in ([self.raw], {"rubric_assessment": self.raw["assessments"][0]}, {}):
            with self.subTest(kind=type(obj).__name__):
                self.save(obj)
                with self.assertRaises(ValueError):
                    import_file(self.source, self.destination)
        self.save(self.raw)
        unrelated = self.root / "unrelated"
        unrelated.mkdir()
        with self.assertRaises(ValueError):
            import_file(self.source, self.destination, unrelated)
        self.assertFalse(self.destination.exists())

    def test_existing_file_is_preserved_and_duplicate_json_keys_rejected(self):
        self.save(self.raw)
        self.destination.write_bytes(b"keep this first version")
        with self.assertRaises(FileExistsError):
            import_file(self.source, self.destination)
        self.assertEqual(self.destination.read_bytes(), b"keep this first version")
        self.source.write_text('{"title":"one","title":"two"}', encoding="utf-8")
        with self.assertRaisesRegex(InputError, "duplicate"):
            import_file(self.source, self.root / "new.json")


if __name__ == "__main__":
    unittest.main()
