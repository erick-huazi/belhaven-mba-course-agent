import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from check_deadlines import compare

TARGET = {"course_id": "42", "assignment_id": "23"}
NOTICE = {**TARGET, "due_at": "2026-11-21T23:59+08:00"}
CANVAS = {**TARGET, "scope": "student_effective", "due_at": "2026-11-21T15:59:00Z"}


class DeadlineTests(unittest.TestCase):
    def test_personal_notice_needs_same_student(self):
        personal = dict(NOTICE, student_id="student-A")
        self.assertEqual(compare(personal, dict(CANVAS, student_id="student-A"))["status"], "match")
        with self.assertRaisesRegex(ValueError, "student_id differs"):
            compare(personal, dict(CANVAS, student_id="student-B"))
        result = compare(personal, CANVAS)
        self.assertTrue(result["notice_recipient_unverified"])
        self.assertEqual(result["status"], "unknown")

    def need_chicago(self):
        try:
            ZoneInfo("America/Chicago")
        except ZoneInfoNotFoundError:
            self.skipTest("Chicago IANA data unavailable")

    def test_beijing_and_utc_agree(self):
        result = compare(NOTICE, CANVAS)
        self.assertEqual(result["status"], "match")
        self.assertEqual(result["dates"]["due_at"]["notice"]["raw"], NOTICE["due_at"])
        self.assertEqual(result["dates"]["due_at"]["canvas"]["display"], "2026-11-21T23:59:00+08:00")

    def test_different_calendar_days(self):
        notice = dict(NOTICE, due_at="2026-11-22T00:35+08:00")
        result = compare(notice, dict(CANVAS, due_at="2026-11-21T16:35Z"))
        self.assertEqual(result["status"], "match")
        self.assertEqual(compare(NOTICE, dict(CANVAS, due_at="2026-11-22T16:35Z"))["status"], "conflict")

    def test_same_minute_precision(self):
        result = compare(NOTICE, dict(CANVAS, due_at="2026-11-21T15:59:59Z"))
        self.assertEqual(result["status"], "match")
        self.assertEqual(result["dates"]["due_at"]["comparison_precision_us"], 60_000_000)
        self.assertEqual(compare(dict(NOTICE, due_at="2026-11-21T23:59:00+08:00"),
                                 dict(CANVAS, due_at="2026-11-21T15:59:59Z"))["status"], "conflict")

    def test_unlock_does_not_substitute_for_due(self):
        canvas = {**TARGET, "scope": "student_effective", "lock_at": NOTICE["due_at"]}
        result = compare(NOTICE, canvas)
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(result["dates"]["due_at"]["canvas"]["state"], "unobserved")
        self.assertEqual(result["dates"]["lock_at"]["comparison"], "canvas_only")

    def test_day_only_and_unknown_zone(self):
        for source in ("2026-11-21", "2026-11-21T15:59", "2026-11-21T15:59-00:00"):
            with self.subTest(source=source):
                self.assertEqual(compare(NOTICE, dict(CANVAS, due_at=source))["status"], "unknown")
        self.assertEqual(compare(NOTICE, dict(CANVAS, due_at="2026-11-21T15:59", zone="CST"))["status"], "unknown")

    def test_unknown_scope_and_defaults_stay_provisional(self):
        for scope in ("unknown", "course_default"):
            r = compare(NOTICE, dict(CANVAS, scope=scope, due_at="2026-11-20T15:59Z"))
            self.assertEqual(r["status"], "unknown")
            self.assertEqual(r["dates"]["due_at"]["comparison"], "different")

    def test_confirmed_no_date(self):
        self.assertEqual(compare(NOTICE, dict(CANVAS, due_at=None))["status"], "conflict")
        self.assertEqual(compare(dict(NOTICE, due_at=None), dict(CANVAS, due_at=None))["status"], "match")

    def test_broken_window(self):
        result = compare(NOTICE, dict(CANVAS, unlock_at="2026-11-22T00:00+08:00"))
        self.assertEqual(result["status"], "conflict")
        self.assertEqual(result["window_conflicts"][0]["source"], "canvas")

    def test_target_and_phase_mixups_rejected(self):
        for change in (dict(course_id="other"), dict(assignment_id="new"), dict(stage="initial")):
            with self.assertRaises(ValueError):
                compare(NOTICE, dict(CANVAS, **change))
        self.assertEqual(compare(dict(NOTICE, stage="replies"), dict(CANVAS, stage="replies"))["status"], "match")

    def test_refuses_misspelled_time_field(self):
        with self.assertRaises(ValueError):
            compare(dict(NOTICE, lockat="2026-11-07T09:00Z"), CANVAS)

    def test_dst_fold_preserves_two_possibilities(self):
        self.need_chicago()
        r = compare(NOTICE, dict(CANVAS, zone="America/Chicago", due_at="2026-11-01T01:30"))
        self.assertEqual(r["status"], "unknown")
        self.assertEqual(r["dates"]["due_at"]["canvas"]["possible_utc"],
                         ["2026-11-01T06:30:00+00:00", "2026-11-01T07:30:00+00:00"])

    def test_dst_gap_is_not_advanced_to_next_hour(self):
        self.need_chicago()
        r = compare(NOTICE, dict(CANVAS, zone="America/Chicago", due_at="2026-03-08T02:30"))
        self.assertEqual(r["dates"]["due_at"]["canvas"]["reason"], "nonexistent local time")

    def test_known_offsets_disambiguate(self):
        notice = dict(NOTICE, due_at="2026-11-01T14:30+08:00")
        for offset, status in (("-05:00", "match"), ("-06:00", "conflict")):
            self.assertEqual(compare(notice, dict(CANVAS, due_at="2026-11-01T01:30" + offset))["status"], status)

    def test_named_zone_in_summer_and_winter(self):
        self.need_chicago()
        for day, hour in (("2026-07-11", "10:59"), ("2026-11-21", "09:59")):
            notice = dict(NOTICE, due_at=f"{day}T23:59+08:00")
            canvas = dict(CANVAS, zone="America/Chicago", due_at=f"{day}T{hour}")
            self.assertEqual(compare(notice, canvas)["status"], "match")

    def test_missing_tzdata_has_recovery(self):
        with patch("check_deadlines.ZoneInfo", side_effect=ZoneInfoNotFoundError("unavailable")):
            r = compare(NOTICE, dict(CANVAS, zone="America/Chicago", due_at="2026-11-21T09:59"))
            self.assertIn("verified offset", r["dates"]["due_at"]["canvas"]["reason"])
            self.assertEqual(compare(NOTICE, CANVAS)["status"], "match")

    def test_actual_cli_status_and_invalid_input(self):
        with TemporaryDirectory() as temp:
            a, b = Path(temp) / "notice.json", Path(temp) / "canvas.json"
            a.write_text(json.dumps(NOTICE), encoding="utf-8")
            def invoke():
                return subprocess.run([sys.executable, "-X", "utf8", "-B", str(SCRIPTS / "check_deadlines.py"),
                                       str(a), str(b)], capture_output=True, encoding="utf-8")
            b.write_text(json.dumps(CANVAS), encoding="utf-8")
            result = invoke()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["status"], "match")
            b.write_text(json.dumps(dict(CANVAS, scope="unknown")), encoding="utf-8")
            self.assertEqual(invoke().returncode, 1)
            b.write_text('{"course_id":"A","course_id":"B"}', encoding="utf-8")
            self.assertEqual(invoke().returncode, 2)


if __name__ == "__main__":
    unittest.main()
