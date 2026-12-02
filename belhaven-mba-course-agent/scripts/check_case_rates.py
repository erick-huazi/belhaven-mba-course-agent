"""Compare two periods of event counts by group, including a fixed-mix comparison."""
import argparse
import csv
from fractions import Fraction
import hashlib
import io
import json
from pathlib import Path
import re

from check_calculation import fixed_string, rounded

COLUMNS = ("period", "group", "events", "total")
EXPECTATIONS = ("all_up", "all_down", "pooled_up", "pooled_down", "pooled_flat")


def percent(value):
    """Show percentages/percentage points to three decimals; use exact fractions for decisions."""
    return fixed_string(rounded(value * 100, 3, "half_up"), 3)


def direction(value):
    return "up" if value > 0 else "down" if value < 0 else "flat"


def tally(text):
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{1,30}", text.strip()):
        raise ValueError("each event count and denominator must be a nonnegative integer")
    return int(text)


def read_counts(raw, columns, periods):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header = reader.fieldnames or []
    if len(columns) != 4 or len(set(columns)) != 4 or set(columns) - set(header) or len(set(header)) != len(header):
        raise ValueError("select four distinct, existing CSV columns for period, group, events and total")
    cells = {}
    skipped = 0
    for row in reader:
        if None in row or any(row[k] is None for k in columns):
            raise ValueError(f"CSV row {reader.line_num} does not match the header")
        period, group, events, total = (row[k].strip() for k in columns)
        if not period or not group:
            raise ValueError(f"missing period or group on CSV row {reader.line_num}")
        if period not in periods:
            skipped += 1
            continue
        key = (period, group)
        if key in cells:
            raise ValueError(f"duplicate observation for {key}; check group definitions and subtotal rows")
        count, base = tally(events), tally(total)
        if count > base:
            raise ValueError(f"events exceed denominator for {key}; expected a subset of the total")
        cells[key] = (count, base)
    return cells, skipped


def cell(counts):
    if counts is None:
        return None
    events, total = counts
    return {"events": events, "total": total,
            "rate_pct": percent(Fraction(events, total)) if total else None}


def compare(path, before, after, *, columns=COLUMNS, groups=(), expect=None, expected_sha256=None):
    if not all(isinstance(k, str) and k.strip() == k and k for k in (before, after)) or before == after:
        raise ValueError("identify two distinct periods")
    if expect is not None and expect not in EXPECTATIONS:
        raise ValueError(f"expect must be one of {EXPECTATIONS}")
    if not isinstance(groups, (list, tuple)) or any(not isinstance(g, str) or not g.strip() or g != g.strip() for g in groups):
        raise ValueError("expected groups must be a list of nonblank labels")
    if len(groups) != len(set(groups)):
        raise ValueError("duplicate expected group")
    if not isinstance(columns, (list, tuple)) or any(not isinstance(c, str) or not c.strip() for c in columns):
        raise ValueError("supply CSV column names as a list")
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None:
        if not isinstance(expected_sha256, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", expected_sha256):
            raise ValueError("expected_sha256 requires a full SHA-256")
        if expected_sha256.lower() != digest:
            return {"status": "wrong_version", "sha256": digest, "expected_sha256": expected_sha256.lower()}
    periods = (before, after)
    counts, skipped = read_counts(raw, columns, periods)
    observed = {g for _, g in counts}
    labels = sorted(observed | set(groups))
    totals = {p: tuple(sum(row[i] for (period, _), row in counts.items() if period == p) for i in (0, 1))
              for p in periods}
    report = {"sha256": digest, "periods": list(periods), "columns": list(columns),
              "expectation": expect, "other_period_rows_skipped": skipped,
              "observed_totals": {p: cell(totals[p]) for p in periods},
              "group_basis": "specified inventory" if groups else "groups present in the selected CSV rows",
              "groups": [], "issues": []}
    if groups and observed - set(groups):
        report["issues"].append({"unexpected_groups": sorted(observed - set(groups))})
    if not counts:
        report["issues"].append("no rows for the selected periods")
    within = Fraction(0)
    signs = []
    for group in labels:
        a, b = (counts.get((p, group)) for p in periods)
        row = {"group": group, "before": cell(a), "after": cell(b)}
        if a is None or b is None or not a[1] or not b[1]:
            report["issues"].append({"unavailable_group_rate": group})
        else:
            delta = Fraction(*b) - Fraction(*a)
            signs.append(direction(delta))
            within += Fraction(a[1], totals[before][1]) * delta
            row.update(change_pp=percent(delta), direction=direction(delta))
        report["groups"].append(row)
    if report["issues"]:
        return {**report, "status": "needs_data"}
    baseline = Fraction(*totals[before])
    delta = Fraction(*totals[after]) - baseline
    sign = direction(delta)
    strict_reversal = (set(signs) == {"up"} and sign == "down") or (set(signs) == {"down"} and sign == "up")
    report.update(pooled_change_pp=percent(delta), pooled_direction=sign, strict_reversal=strict_reversal,
                  after_at_before_weights_pct=percent(baseline + within),
                  within_at_before_weights_pp=percent(within), mix_remainder_pp=percent(delta - within),
                  scope="Describes the selected counts with baseline denominator weights. Causation was not tested.")
    if expect is None:
        return {**report, "status": "calculated"}
    target, desired = expect.split("_")
    agrees = all(s == desired for s in signs) if target == "all" else sign == desired
    return {**report, "status": "claim_matches_counts" if agrees else "claim_conflicts_with_counts"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("table", type=Path)
    parser.add_argument("--before", required=True)
    parser.add_argument("--after", required=True)
    parser.add_argument("--columns", nargs=4, default=COLUMNS, metavar=("PERIOD", "GROUP", "EVENTS", "TOTAL"))
    parser.add_argument("--group", action="append", default=[], help="member of the expected group inventory")
    parser.add_argument("--expect", choices=EXPECTATIONS)
    parser.add_argument("--expected-sha256")
    args = parser.parse_args()
    try:
        result = compare(args.table, args.before, args.after, columns=args.columns, groups=args.group,
                         expect=args.expect, expected_sha256=args.expected_sha256)
    except (OSError, ValueError, csv.Error) as exc:
        parser.exit(2, f"Cannot compare rates: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] in {"calculated", "claim_matches_counts"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
