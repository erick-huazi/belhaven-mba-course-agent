#!/usr/bin/env python3
"""Compare a frozen assignment-to-file plan with a local Belhaven task ledger."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path, PureWindowsPath
import re
import sys

from assess_local_task import assess
from audit_current_state import digest
from evaluate_agent_run import load_case


HASH = re.compile(r'[0-9a-fA-F]{64}')


def index_tasks(document, source):
    tasks = document.get('tasks') if isinstance(document, dict) else None
    if not isinstance(tasks, list) or (source == 'expected' and not tasks):
        raise ValueError(f'{source} must contain a task list; the expected list must be nonempty')
    by_id = defaultdict(list)
    for i, row in enumerate(tasks):
        if not isinstance(row, dict):
            raise ValueError(f'{source} task {i} must be an object')
        key = tuple(str(row.get(field, '')) for field in ('course_id', 'assignment_id'))
        if not all(x.isascii() and x.isdigit() for x in key):
            raise ValueError(f'{source} task {i} requires numeric course_id and assignment_id')
        by_id[key].append(row)
    return by_id


def reviewed_file(row):
    for field in ('name', 'filename', 'sha256'):
        if not isinstance(row.get(field), str) or not row[field].strip():
            raise ValueError(f'expected task requires nonempty {field}')
    filename = row['filename']
    if (PureWindowsPath(filename).name != filename or ':' in filename
            or filename in {'.', '..'} or not HASH.fullmatch(row['sha256'])):
        raise ValueError('expected task requires a basename and a full SHA-256')
    if 'shared_file_reason' in row and not isinstance(row['shared_file_reason'], str):
        raise ValueError('shared_file_reason must be text')


def snapshot(path):
    fingerprint = digest(path) if path.stat().st_size <= 1_000_000 else None
    doc = load_case(path)
    if digest(path) != fingerprint:
        raise ValueError('input changed while reading; use stable inputs')
    return doc, fingerprint


def compare_batch(expected_path: Path, state_path: Path, evidence_root: Path | None = None):
    if expected_path.samefile(state_path):
        raise ValueError('use a separate, independently reviewed expected plan')
    plan, plan_sha = snapshot(expected_path)
    state, state_sha = snapshot(state_path)
    expected = index_tasks(plan, 'expected')
    candidates = index_tasks(state, 'candidate')
    owners = defaultdict(set)
    for key, rows in expected.items():
        for row in rows:
            reviewed_file(row)
            owners[row['sha256'].lower()].add(key)

    unauthorized_sharing = set()
    for keys in owners.values():
        if len(keys) > 1:
            reasons = {row.get('shared_file_reason', '').strip() for k in keys for row in expected[k]}
            if len(reasons) != 1 or '' in reasons:
                unauthorized_sharing.update(keys)

    results = []
    for key in dict.fromkeys([*expected, *candidates]):
        planned_rows, actual_rows = expected.get(key, []), candidates.get(key, [])
        issues = []
        item = {'course_id': key[0], 'assignment_id': key[1], 'issues': issues}
        results.append(item)
        if len(planned_rows) != 1:
            issues.append('duplicate_expected_target' if planned_rows else 'unexpected_target')
        if len(actual_rows) != 1:
            issues.append('duplicate_candidate_target' if actual_rows else 'missing_target')
        if key in unauthorized_sharing:
            issues.append('shared_reviewed_file_without_common_reason')
        if len(planned_rows) == 1:
            item['expected_name'] = planned_rows[0]['name']
            item['expected_filename'] = planned_rows[0]['filename']
        # Even when row identity is ambiguous, preserve positive/uncertain local submission history.
        if any(row.get('submitted') is True for row in actual_rows):
            history = 'recorded_submitted'
        elif any(row.get('user_reported_submitted') is True or row.get('submission_outcome_unknown') is True
                 for row in actual_rows):
            history = 'requires_reconciliation'
        else:
            history = 'no_positive_local_record'
        item['local_history'] = history

        if len(planned_rows) == len(actual_rows) == 1:
            planned, actual = planned_rows[0], actual_rows[0]
            if isinstance(actual.get('url'), str):
                local = assess(state_path, *key, evidence_root, target_only=True)
                if local['ledger']['sha256'] != state_sha:
                    raise ValueError('candidate ledger changed during the batch check')
                audit = local['local_audit']
            else:
                audit = {'errors': ['Candidate URL must be text.'], 'warnings': []}
            for field in ('user_reported_submitted', 'submission_outcome_unknown'):
                if field in actual and not isinstance(actual[field], bool):
                    audit['errors'].append(f'{field} must be true or false when present.')
            if audit['errors']:
                issues.append('local_evidence_error')
                item['local_errors'] = audit['errors']
            if audit['warnings']:
                item['local_warnings'] = audit['warnings']
            if planned['name'] != actual.get('name'):
                issues.append('assignment_name_mismatch')
            file_ref = actual.get('final_file') or actual.get('review_file') or actual.get('file')
            filename = PureWindowsPath(file_ref).name if isinstance(file_ref, str) else None
            item['candidate_filename'] = filename
            if planned['filename'] != filename:
                issues.append('filename_mismatch')
            candidate_sha = actual.get('sha256') or actual.get('review_sha256')
            candidate_sha = candidate_sha.lower() if isinstance(candidate_sha, str) else ''
            if planned['sha256'].lower() != candidate_sha:
                if owners.get(candidate_sha):
                    issues.append('artifact_for_other_target')
                    item['candidate_hash_expected_for'] = [
                        {'course_id': c, 'assignment_id': a} for c, a in sorted(owners[candidate_sha])
                    ]
                else:
                    issues.append('reviewed_version_mismatch')
        if issues:
            item['status'] = 'needs_review'
        elif history == 'recorded_submitted':
            item['status'] = 'skip_recorded_submission'
        elif history == 'requires_reconciliation':
            item['status'] = 'reconcile_submission'
        else:
            item['status'] = 'local_match'

    if digest(expected_path) != plan_sha or digest(state_path) != state_sha:
        raise ValueError('input changed during batch check; use stable inputs')
    return {'status': 'local_match' if all(r['status'] == 'local_match' for r in results) else 'needs_review',
            'scope': 'Local file and ledger comparison only. Live submission status and authorization are unknown.',
            'expected_sha256': plan_sha, 'candidate_ledger_sha256': state_sha, 'items': results}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('expected', type=Path, help='Previously reviewed mapping from each target to a final file and hash')
    p.add_argument('candidate', type=Path, help='Candidate task-list ledger for exactly this batch')
    p.add_argument('--evidence-root', type=Path, help='Permitted files directory, defaults to candidate ledger directory')
    args = p.parse_args(argv)
    try:
        result = compare_batch(args.expected, args.candidate, args.evidence_root)
    except (OSError, ValueError, TypeError, RecursionError, UnicodeError) as exc:
        print(f'Cannot compare batch: {exc}', file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0 if result['status'] == 'local_match' else 1


if __name__ == '__main__':
    raise SystemExit(main())
