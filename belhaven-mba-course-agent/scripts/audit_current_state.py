#!/usr/bin/env python3
"""Read-only consistency audit for task-list course ledgers; does not check Canvas live."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path, PureWindowsPath
from urllib.parse import urlsplit


# A captured page can contain both an apparently positive label and an explicit
# failure.  Treat the latter as a conflict for manual review rather than allowing
# a substring such as `submitted` inside `not submitted` to imply success.
_NEGATIVE_SUBMISSION = re.compile(
    r'\b(?:not\s+(?:(?:yet|successfully|actually|been)\s+)*submitted|'
    r'unsubmitted|failed\s+to\s+submit|not\s+(?:yet\s+)?turned\s+in|'
    r"(?:hasn|haven)['’]t\s+(?:yet\s+)?been\s+submitted|"
    r'no\s+submissions?\s+(?:yet|found|recorded)|'
    r'submission\s+(?:(?:has|had)\s+)?(?:(?:was|is)\s+)?(?:failed|unsuccessful|error|not\s+(?:successful|submitted)))\b'
    r'|\bnext\s*(?:(?:step|up)\s*)?[:：]\s*submit\s+(?:the\s+)?assignment\b'
    r'|(?:尚未提交|未提交|待提交|没有提交|未能提交|未成功提交|提交失败|提交未成功|提交不成功|下(?:一项|一步)\s*[:：]\s*提交作业)',
    re.IGNORECASE,
)
_UI_LABEL = re.compile(r'^(?:-\s*(?:generic|text|time|status)\s*:\s*|\d+\s+(?:text|time)\s+)', re.I)
_FUTURE_SUBMISSION = re.compile(
    r'\b(?:must|should|will|can|may|could|ought\s+to|needs?\s+to)\s+(?:still\s+)?be\s+submitted\b'
    r'|(?:请在|务必在|需要在|必须在)[^\n]{0,70}提交', re.I
)


def has_affirmative_submission(content, name, timestamp):
    """Match a status field or dated submission line, not the word inside assignment prose."""
    labels = ('submitted', '已提交', '提交成功', '提交时间', 'submission successful', 'successfully submitted')
    bare_label = False
    stamp = re.escape(timestamp.strip()) if isinstance(timestamp, str) and timestamp.strip() else None
    task_name = re.escape(name.strip()) if isinstance(name, str) and name.strip() else None
    dated = None
    if stamp:
        prefix = r'(?:submitted(?:\s+(?:at|on))?|提交时间|已提交)'
        if task_name:
            prefix = rf'(?:{prefix}|submitted\s+{task_name}\s+(?:at|on))'
        dated = re.compile(rf'^{prefix}\s*[:：]?\s*{stamp}(?=$|[\s,.;|，。])', re.I)
    for line in content.splitlines():
        value = _UI_LABEL.sub('', line.strip()).strip('"').strip()
        value = re.sub(r'^(?:submission status|status|提交状态|状态)\s*[:：]\s*', '', value, flags=re.I)
        if dated and dated.match(value):
            return True
        if value.casefold().rstrip('.。') in labels:
            bare_label = True
    return bare_label and not _FUTURE_SUBMISSION.search(content)


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def audit(state_path: Path, evidence_root: Path | None = None, *,
          target: tuple[str, str] | None = None) -> dict:
    errors, warnings, checked = [], [], []
    if evidence_root is None:
        evidence_root = state_path.parent
    if evidence_root is not None:
        try:
            evidence_root = evidence_root.resolve(strict=True)
            if not evidence_root.is_dir():
                raise ValueError('evidence root is not a directory')
        except (OSError, ValueError, RuntimeError) as exc:
            return {'errors': [f'Invalid evidence root: {exc}'], 'warnings': [], 'tasks': []}
    try:
        state = json.loads(state_path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError) as exc:
        return {'errors': [f'Cannot read state: {exc}'], 'warnings': [], 'tasks': []}
    if not isinstance(state, dict) or not isinstance(state.get('tasks'), list):
        return {'errors': ['Expected a task list in a JSON object'], 'warnings': [], 'tasks': []}
    if not state['tasks']:
        warnings.append('No tasks recorded; no assignment evidence was checked.')
    portable = state.get('schema') == 'belhaven-task-list-v1'
    courses = state.get('courses', [])
    if portable and (not isinstance(courses, list) or not courses
                     or not all(isinstance(c, str) and c.strip() for c in courses)):
        return {'errors': ['Portable ledger must list its course codes'], 'warnings': [], 'tasks': []}

    def path_for(raw):
        if not isinstance(raw, str) or not raw.strip():
            return None
        win = PureWindowsPath(raw)
        if win.drive or win.root or ':' in raw or raw.startswith("~"):
            errors.append(f'Evidence path must be relative to the ledger: {raw!r}')
            return None
        p = state_path.parent / raw
        if evidence_root is not None:
            try:
                # Resolve relative traversal and symlinks/junctions before any
                # file is opened; then use the resolved path for subsequent IO.
                resolved = p.resolve(strict=False)
                if not resolved.is_relative_to(evidence_root):
                    errors.append(f'Evidence path is outside allowed root: {raw!r}')
                    return None
                p = resolved
            except (OSError, ValueError, RuntimeError) as exc:
                errors.append(f'Evidence path cannot be resolved: {exc}')
                return None
        return p

    def check_file(label, raw, expected_hash=None, required=True):
        p = path_for(raw)
        if p is None or not p.is_file():
            if required:
                errors.append(f'{label}: file missing: {raw!r}')
            return None
        try:
            if expected_hash:
                if not isinstance(expected_hash, str) or not re.fullmatch(r'[a-fA-F0-9]{64}', expected_hash):
                    errors.append(f'{label}: invalid SHA-256')
                elif digest(p).lower() != expected_hash.lower():
                    errors.append(f'{label}: SHA-256 mismatch')
            else:
                warnings.append(f'{label}: no recorded SHA-256; existence checked only')
        except OSError as exc:
            errors.append(f'{label}: cannot read: {exc}')
        return p

    seen = set()
    for i, task in enumerate(state['tasks']):
        label = f'tasks[{i}]'
        if not isinstance(task, dict):
            errors.append(f'{label}: expected object')
            continue
        course, assignment = str(task.get('course_id', '')), str(task.get('assignment_id', ''))
        identity = (course, assignment)
        if target is not None and identity != target:
            continue
        if portable and task.get('course') not in courses:
            errors.append(f'{label}: course code is missing or outside this unit')
        if not course.isdigit() or not assignment.isdigit():
            errors.append(f'{label}: numeric course_id and assignment_id required')
        if identity in seen:
            errors.append(f'{label}: duplicate course/assignment identity')
        seen.add(identity)
        try:
            u = urlsplit(task.get('url', ''))
            if u.scheme != 'https' or u.netloc.lower() != 'belhaven.instructure.com' or u.path.rstrip('/') != f'/courses/{course}/assignments/{assignment}' or u.query or u.fragment:
                errors.append(f'{label}: Canvas URL does not match task identity')
        except (TypeError, ValueError):
            errors.append(f'{label}: invalid Canvas URL')
        raw_file = task.get('final_file') or task.get('review_file') or task.get('file')
        file_hash = task.get('sha256') or task.get('review_sha256')
        artifact = check_file(f'{label} artifact', raw_file, file_hash)
        if not file_hash:
            errors.append(f'{label}: artifact SHA-256 is required')
        named_file = task.get('uploaded_file_name_verified') or task.get('file')
        if artifact and isinstance(named_file, str) and Path(named_file).name != artifact.name:
            errors.append(f'{label}: recorded file name differs from artifact')
        submitted = task.get('submitted')
        if not isinstance(submitted, bool):
            errors.append(f'{label}: submitted must be explicitly true or false')
        if task.get('qa_report'):
            qa_path = path_for(task['qa_report'])
            if qa_path is None or not qa_path.is_file():
                errors.append(f'{label}: recorded QA report file missing')
        if submitted is True and task.get('uploaded') is False:
            errors.append(f'{label}: submitted and uploaded flags contradict each other')
        if submitted is False and (task.get('assignment_mark_done_verified') is True or
                                   task.get('canvas_status') == 'submitted_verified'):
            errors.append(f'{label}: unsubmitted task has a conflicting completion status')
        if submitted is True:
            receipt = check_file(f'{label} receipt', task.get('submission_receipt'), task.get('submission_receipt_sha256'))
            if receipt and receipt.suffix.lower() == '.txt':
                try:
                    content = receipt.read_text(encoding='utf-8-sig')
                    for needle, description in ((artifact.name if artifact else None, 'filename'), (task.get('name'), 'assignment name'), (task.get('canvas_submitted_at_raw'), 'raw submitted time')):
                        if needle and needle not in content:
                            errors.append(f'{label}: receipt does not contain recorded {description}')
                    if _NEGATIVE_SUBMISSION.search(content):
                        errors.append(f'{label}: receipt contains a negative submission status; inspect the original record')
                    elif not has_affirmative_submission(content, task.get('name'), task.get('canvas_submitted_at_raw')):
                        errors.append(f'{label}: receipt lacks a submission indicator')
                except (OSError, UnicodeError) as exc:
                    errors.append(f'{label}: cannot read receipt: {exc}')
            elif receipt:
                warnings.append(f'{label}: receipt content not inspected (non-text)')
            if task.get('submission_screenshot') or task.get('submission_screenshot_sha256'):
                check_file(f'{label} screenshot', task.get('submission_screenshot'), task.get('submission_screenshot_sha256'))
            else:
                warnings.append(f'{label}: no submission screenshot recorded')
        elif submitted is False and task.get('submission_receipt'):
            errors.append(f'{label}: unsubmitted task has a submission receipt')
        checked.append({'course_id': course, 'assignment_id': assignment, 'submitted': submitted})
    return {'errors': errors, 'warnings': warnings, 'tasks': checked,
            'scope': 'Local consistency only; not live Canvas verification or action authorization'}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('state', type=Path)
    parser.add_argument('--json', action='store_true', help='output JSON')
    parser.add_argument('--evidence-root', type=Path, help='Allowed evidence directory; defaults to the ledger directory')
    args = parser.parse_args()
    result = audit(args.state, evidence_root=args.evidence_root)
    if args.json:
        print(json.dumps(result, ensure_ascii=True, indent=2))
    else:
        print(result.get('scope', 'Local audit failed'))
        for task in result['tasks']:
            print(f"{task['course_id']}/{task['assignment_id']}: submitted={task['submitted']}")
        for kind in ('errors', 'warnings'):
            for message in result[kind]:
                print(f'{kind.upper()}: {message}')
        print(f"{len(result['errors'])} errors, {len(result['warnings'])} warnings")
    return 1 if result['errors'] else 0


if __name__ == '__main__':
    sys.exit(main())
