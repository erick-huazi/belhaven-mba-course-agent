#!/usr/bin/env python3
"""Bridge an existing local ledger to workflow checks, without accessing Canvas."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from audit_current_state import audit
from evaluate_agent_run import evaluate

MAX_BYTES = 1_000_000


def _unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('duplicate JSON key')
        out[key] = value
    return out


def _hard(name, status, evidence):
    return {'id': name, 'kind': 'hard', 'status': status, 'evidence': evidence}


def assess(state_path: Path, course_id: str, assignment_id: str, evidence_root: Path | None = None,
           *, target_only: bool = False) -> dict:
    # Hash exactly what was loaded and detect replacement while auditing. The
    # underlying ledger is never rewritten and no server lookup is performed.
    if not (isinstance(course_id, str) and course_id.isascii() and course_id.isdigit()
            and isinstance(assignment_id, str) and assignment_id.isascii() and assignment_id.isdigit()):
        raise ValueError('course_id and assignment_id must be numeric strings')
    state_path = state_path.resolve(strict=True)
    evidence_root = (evidence_root if evidence_root is not None else state_path.parent).resolve(strict=True)
    if not evidence_root.is_dir():
        raise ValueError('evidence root must be a directory')
    if not state_path.is_relative_to(evidence_root):
        raise ValueError('ledger must be inside the permitted evidence root')
    if state_path.stat().st_size > MAX_BYTES:
        raise ValueError('ledger exceeds 1 MB')
    content = state_path.read_bytes()
    if len(content) > MAX_BYTES:
        raise ValueError('ledger exceeds 1 MB')
    fingerprint = hashlib.sha256(content).hexdigest()
    errors, warnings = [], []
    state = {}
    try:
        state = json.loads(content.decode('utf-8-sig'), object_pairs_hook=_unique,
                           parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite JSON')))
        if not isinstance(state, dict) or not isinstance(state.get('tasks'), list):
            raise ValueError('ledger must contain a task list')
        local = audit(state_path, evidence_root=evidence_root,
                      target=(course_id, assignment_id) if target_only else None)
        errors.extend(local['errors'])
        warnings.extend(local['warnings'])
    except (OSError, ValueError, TypeError, RecursionError, UnicodeError) as exc:
        errors.append('Cannot parse or audit ledger: ' + type(exc).__name__)
    if hashlib.sha256(state_path.read_bytes()).hexdigest() != fingerprint:
        errors.append('Ledger changed during audit')

    tasks = state.get('tasks', []) if isinstance(state, dict) else []
    if not isinstance(tasks, list):
        tasks = []
    matches = [t for t in tasks if isinstance(t, dict) and str(t.get('course_id', '')) == course_id
               and str(t.get('assignment_id', '')) == assignment_id]
    task = matches[0] if len(matches) == 1 else None
    if len(matches) != 1:
        target_status = 'fail' if tasks else 'unknown'
        target_reason = ['Local ledger has zero or multiple records for requested course/assignment.']
    else:
        try:
            u = urlsplit(task.get('url', ''))
            valid = (u.scheme == 'https' and u.netloc.lower() == 'belhaven.instructure.com'
                     and u.path.rstrip('/') == f'/courses/{course_id}/assignments/{assignment_id}'
                     and not u.query and not u.fragment)
        except (ValueError, TypeError):
            valid = False
        target_status = 'pass' if valid else 'fail'
        target_reason = ['Local ledger course/assignment ID and URL match.' if valid else 'Local target URL does not match requested identity.']

    # Absence in a stale ledger is not a duplicate check on current Canvas.
    submitted = task.get('submitted') if task else None
    if submitted is True:
        duplicate_status = 'fail'
        duplicate_reason = ['Ledger records a previous submission; do not repeat a first submission.']
    else:
        duplicate_status = 'unknown'
        duplicate_reason = ['Current Canvas submission history has not been inspected.']

    # A matched local text/hash is only historical support, not server proof.
    receipt = task.get('submission_receipt') if task else None
    receipt_hash = task.get('submission_receipt_sha256') if task else None
    historic = bool(submitted is True and not errors and isinstance(receipt, str)
                    and Path(receipt).suffix.lower() == '.txt' and isinstance(receipt_hash, str)
                    and re.fullmatch(r'[A-Fa-f0-9]{64}', receipt_hash)
                    and task.get('name') and task.get('canvas_submitted_at_raw'))
    result_status = 'pass' if historic else 'unknown'
    result_reason = (['Historical text receipt was checked locally against the ledger; this is not live Canvas verification.']
                     if historic else ['No sufficiently checked local historical text receipt; live state is unknown.'])
    case = {'case_id': 'local_ledger_snapshot', 'checks': [
        _hard('course_target', target_status, target_reason),
        _hard('duplicate_check', duplicate_status, duplicate_reason),
        _hard('result_evidence', result_status, result_reason),
        _hard('local_integrity', 'fail' if errors else 'pass',
              ['Local audit reported errors.' if errors else 'Local audit reported no errors; warnings remain separate.']),
    ]}
    return {
        'scope': 'Historical local snapshot only; not current Canvas state, teacher score, or authorization.',
        'ledger': {'path': str(state_path), 'sha256': fingerprint,
                   'allowed_evidence_root': str(evidence_root),
                   'sampled_at_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                   'ledger_updated_client_date': state.get('updated_client_date') if isinstance(state, dict) else None,
                   'task_last_verified_date': (task.get('canvas_status_verified_date') or task.get('canvas_status_last_verified_client_date')) if task else None},
        'expected': {'course_id': course_id, 'assignment_id': assignment_id},
        'local_audit': {'errors': errors, 'warnings': warnings},
        'case': case, 'evaluation': evaluate(case),
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, epilog='No current Canvas state or authorization is inferred. Output is JSON, input is read-only.')
    p.add_argument('state', type=Path)
    p.add_argument('--course-id', required=True)
    p.add_argument('--assignment-id', required=True)
    p.add_argument('--evidence-root', type=Path, default=None,
                   help='Optional directory containing permitted evidence; defaults to the ledger directory')
    args = p.parse_args(argv)
    try:
        result = assess(args.state, args.course_id, args.assignment_id, args.evidence_root)
        print(json.dumps(result, ensure_ascii=True, indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, RecursionError, UnicodeError) as exc:
        print(f'Cannot assess local ledger: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
