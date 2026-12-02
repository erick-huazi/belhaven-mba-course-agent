#!/usr/bin/env python3
"""Score documented workflow checks locally; never grade coursework or access Canvas."""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

REQUIRED_HARD = frozenset({'course_target', 'duplicate_check', 'result_evidence'})
IDENTIFIER = re.compile(r'^[a-z][a-z0-9_]{0,63}$')


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate JSON key: {key}')
        result[key] = value
    return result


def load_case(path: Path):
    if path.stat().st_size > 1_000_000:
        raise ValueError('input exceeds 1 MB limit')
    def bad_constant(value):
        raise ValueError(f'non-finite JSON value: {value}')
    return json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=_unique_object, parse_constant=bad_constant)


def _keys(obj, required, optional, label):
    if not isinstance(obj, dict):
        raise ValueError(f'{label} must be an object')
    missing = required - obj.keys()
    extra = obj.keys() - required - optional
    if missing or extra:
        raise ValueError(f'{label} missing={sorted(missing)}, unexpected={sorted(extra)}')


def _identifier(value, label):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError(f'{label} must be a lowercase identifier')
    return value


def evaluate(case):
    _keys(case, {'case_id', 'checks'}, set(), 'case')
    _identifier(case['case_id'], 'case_id')
    checks = case['checks']
    if not isinstance(checks, list) or not checks or len(checks) > 100:
        raise ValueError('checks must be a nonempty array of at most 100 items')
    seen, hard_ids, result = set(), set(), []
    known_weight = 0.0
    all_weight = 0.0
    passed_weight = 0.0
    for i, item in enumerate(checks):
        label = f'checks[{i}]'
        _keys(item, {'id', 'kind', 'status', 'evidence'}, {'weight'}, label)
        check_id = _identifier(item['id'], label + '.id')
        if check_id in seen:
            raise ValueError(f'duplicate check id: {check_id}')
        seen.add(check_id)
        kind, status, evidence = item['kind'], item['status'], item['evidence']
        if kind not in ('hard', 'scored') or status not in ('pass', 'fail', 'unknown'):
            raise ValueError(f'{label}: invalid kind or status')
        if not isinstance(evidence, list) or len(evidence) > 20 or any(not isinstance(x, str) or not x.strip() or len(x) > 1000 for x in evidence):
            raise ValueError(f'{label}: evidence must be an array of nonblank strings')
        try:
            for value in evidence:
                value.encode('utf-8', errors='strict')
        except UnicodeEncodeError as exc:
            raise ValueError(f'{label}: evidence contains an unpaired Unicode surrogate') from exc
        if status != 'unknown' and not evidence:
            raise ValueError(f'{label}: known results require supporting evidence')
        if kind == 'hard':
            if 'weight' in item:
                raise ValueError(f'{label}: hard checks cannot be weighted')
            hard_ids.add(check_id)
        else:
            weight = item.get('weight')
            if isinstance(weight, bool) or not isinstance(weight, (int, float)) or weight <= 0 or weight > 1000 or not math.isfinite(weight):
                raise ValueError(f'{label}: weight must be finite and in (0, 1000]')
            all_weight += weight
            if status != 'unknown':
                known_weight += weight
                if status == 'pass':
                    passed_weight += weight
        result.append(dict(item))
    missing = REQUIRED_HARD - hard_ids
    if missing:
        raise ValueError(f'missing required hard checks: {sorted(missing)}')
    hard = [item for item in result if item['kind'] == 'hard']
    decision = 'blocked' if any(x['status'] == 'fail' for x in hard) else 'needs_review' if any(x['status'] == 'unknown' for x in hard) else 'hard_checks_reported_pass'
    return {
        'case_id': case['case_id'],
        'workflow_decision': decision,
        'checks': result,
        'optional_metrics': {
            'observed_pass_percent': round(100 * passed_weight / known_weight, 2) if known_weight else None,
            'coverage_percent': round(100 * known_weight / all_weight, 2) if all_weight else None,
            'unknown_checks': [x['id'] for x in result if x['kind'] == 'scored' and x['status'] == 'unknown'],
        },
        'limitations': ['Local evaluation of provided check statuses only; evidence text is not independently verified.', 'Not a teacher grade, proof of current Canvas state, or permission to act.', 'Unknown checks are excluded from the observed metric and reported separately.'],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', type=Path, help='UTF-8 JSON case; read only')
    args = parser.parse_args(argv)
    try:
        report = evaluate(load_case(args.case))
    except (OSError, ValueError, TypeError, OverflowError, RecursionError) as exc:
        print(f'Invalid evaluation case: {exc}', file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
