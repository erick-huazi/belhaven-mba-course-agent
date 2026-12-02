"""Regression cases for independent batch plans and locally recorded submission history."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from assess_local_task import assess
from check_submission_batch import compare_batch, main


def sha(data):
    return hashlib.sha256(data).hexdigest()


class BatchChecks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.expected = self.root / 'approved.json'
        self.state = self.root / 'candidates.json'
        self.plan = []
        self.rows = []
        for num, name, content in [('21', 'Case A', b'a'), ('22', 'Case B', b'b')]:
            filename = f'{name}.docx'
            (self.root / filename).write_bytes(content)
            base = {'course_id': '10', 'assignment_id': num, 'name': name, 'sha256': sha(content)}
            self.plan.append(dict(base, filename=filename))
            self.rows.append(dict(base, file=filename, submitted=False,
                                  url=f'https://belhaven.instructure.com/courses/10/assignments/{num}'))

    def save(self):
        self.expected.write_text(json.dumps({'tasks': self.plan}), encoding='utf-8')
        self.state.write_text(json.dumps({'tasks': self.rows}), encoding='utf-8')

    def check(self):
        self.save()
        return compare_batch(self.expected, self.state)

    def test_clean_order_independent_cli(self):
        self.rows.reverse()
        self.save()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main([str(self.expected), str(self.state)]), 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result['status'], 'local_match')
        self.assertEqual([r['assignment_id'] for r in result['items']], ['21', '22'])

    def test_individually_correct_but_files_swapped(self):
        a, b = self.rows
        for key in ['file', 'sha256']:
            a[key], b[key] = b[key], a[key]
        result = self.check()
        self.assertEqual(result['status'], 'needs_review')
        for i, row in enumerate(result['items']):
            self.assertIn('artifact_for_other_target', row['issues'])
            self.assertEqual(row['candidate_hash_expected_for'][0]['assignment_id'], self.plan[1-i]['assignment_id'])
            self.assertEqual(assess(self.state, '10', row['assignment_id'])['local_audit']['errors'], [])

    def test_same_name_different_bytes_with_and_without_ledger_refresh(self):
        # Files may legitimately have the same basename in two different directories.
        for i in range(2):
            folder = self.root / str(i)
            folder.mkdir()
            source = self.root / self.rows[i]['file']
            (folder/'Final.docx').write_bytes(source.read_bytes())
            self.rows[i]['file'] = f'{i}/Final.docx'
            self.plan[i]['filename'] = 'Final.docx'
        self.assertEqual(self.check()['status'], 'local_match')
        (self.root/'1'/'Final.docx').write_bytes(b'edited')
        a, b = self.check()['items']
        self.assertEqual(a['status'], 'local_match')
        self.assertIn('local_evidence_error', b['issues'])
        # Existing default audit still covers the whole ledger; scoped mode isolates the unrelated row.
        self.assertTrue(assess(self.state, '10', '21')['local_audit']['errors'])
        self.assertEqual(assess(self.state, '10', '21', target_only=True)['local_audit']['errors'], [])
        self.rows[1]['sha256'] = sha(b'edited')
        self.assertIn('reviewed_version_mismatch', self.check()['items'][1]['issues'])

    def test_missing_extra_and_duplicate(self):
        self.rows[0]['assignment_id'] = '23'
        self.rows.append(self.rows[1].copy())
        result = {i['assignment_id']: i['issues'] for i in self.check()['items']}
        self.assertIn('missing_target', result['21'])
        self.assertIn('duplicate_candidate_target', result['22'])
        self.assertIn('unexpected_target', result['23'])

    def test_duplicate_plan_and_target_url_mismatch(self):
        self.plan.append(self.plan[1].copy())
        self.rows[0]['url'] = self.rows[1]['url']
        results = self.check()['items']
        self.assertIn('local_evidence_error', results[0]['issues'])
        self.assertIn('duplicate_expected_target', results[1]['issues'])

    def test_shared_file_requires_matching_reasons_from_plan(self):
        self.plan[1].update(filename=self.plan[0]['filename'], sha256=self.plan[0]['sha256'])
        self.rows[1].update(file=self.rows[0]['file'], sha256=self.rows[0]['sha256'])
        self.rows[0]['shared_file_reason'] = 'Ignored candidate-only exception'
        self.plan[0]['shared_file_reason'] = 'Instructor requires one common appendix'
        self.assertTrue(all('shared_reviewed_file_without_common_reason' in row['issues'] for row in self.check()['items']))
        self.plan[1]['shared_file_reason'] = self.plan[0]['shared_file_reason']
        self.assertEqual(self.check()['status'], 'local_match')

    def test_history_preserved_alongside_locality_and_errors(self):
        record = b'Case A\nCase A.docx\nSubmitted: Oct 22\n'
        (self.root/'receipt.txt').write_bytes(record)
        self.rows[0].update(submitted=True, submission_receipt='receipt.txt', submission_receipt_sha256=sha(record),
                            canvas_submitted_at_raw='Oct 22')
        self.assertEqual(self.check()['items'][0]['status'], 'skip_recorded_submission')
        for key in ('submission_outcome_unknown', 'user_reported_submitted'):
            self.rows[1][key] = True
            self.assertEqual(self.check()['items'][1]['status'], 'reconcile_submission')
            del self.rows[1][key]
        self.rows[0]['name'] = 'Wrong Homework'
        task = self.check()['items'][0]
        self.assertEqual(task['status'], 'needs_review')
        self.assertEqual(task['local_history'], 'recorded_submitted')
        self.assertIn('assignment_name_mismatch', task['issues'])

    def test_review_only_and_outside_root(self):
        self.rows[1]['file'] = '../outside.docx'
        self.assertIn('local_evidence_error', self.check()['items'][1]['issues'])
        self.rows[1]['file'] = self.plan[1]['filename']
        self.rows[1]['review_file'] = self.rows[1].pop('file')
        self.rows[1]['review_sha256'] = self.rows[1].pop('sha256')
        self.assertEqual(self.check()['status'], 'local_match')

    def test_bad_plan_missing_hash_and_identity(self):
        self.plan[0]['sha256'] = 'invalid'
        with self.assertRaises(ValueError):
            self.check()
        self.plan[0]['sha256'] = self.rows[0]['sha256']
        self.plan[0]['assignment_id'] = True
        with self.assertRaises(ValueError):
            self.check()

    def test_malformed_candidate_fields_do_not_mask_other_rows(self):
        self.rows[0].update(url=7, submission_outcome_unknown='false')
        affected, clear = self.check()['items']
        self.assertIn('local_evidence_error', affected['issues'])
        self.assertEqual(len(affected['local_errors']), 2)
        self.assertEqual(clear['status'], 'local_match')

    def test_cli_review_and_invalid_are_distinct(self):
        self.rows = []
        self.save()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main([str(self.expected), str(self.state)]), 1)
            self.assertEqual(main([str(self.expected), str(self.expected)]), 2)
            self.expected.write_text('{"tasks": [], "tasks": []}', encoding='utf-8')
            self.assertEqual(main([str(self.expected), str(self.state)]), 2)


if __name__ == '__main__':
    unittest.main()
