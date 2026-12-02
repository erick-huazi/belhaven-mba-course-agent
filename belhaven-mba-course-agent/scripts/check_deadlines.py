"""Compare independently transcribed assignment dates at their displayed precision."""
import argparse
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

UTC = timezone.utc
FIELDS = ("unlock_at", "due_at", "lock_at")
STAMP = re.compile(
    r"\d{4}-\d{2}-\d{2}[T ]\d\d:\d\d(?::(?P<sec>\d\d)(?:\.(?P<frac>\d{1,6}))?)?"
    r"(?P<offset>Z|[+-]\d\d:\d\d)?", re.ASCII
)


def tz_for(name):
    if name in ("Z", "UTC", "+00:00"):
        return UTC
    if not isinstance(name, str) or not name.strip():
        raise ValueError("timezone not recorded")
    if re.fullmatch(r"[+-]\d\d:\d\d", name):
        hours, minutes = int(name[1:3]), int(name[4:])
        if hours > 23 or minutes > 59 or name == "-00:00":
            raise ValueError("invalid or unknown UTC offset")
        return timezone((1 if name[0] == "+" else -1) * timedelta(hours=hours, minutes=minutes))
    if "/" not in name:
        raise ValueError("use a numeric UTC offset or an identified IANA Area/City")
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError as exc:
        raise ValueError("IANA zone unavailable: verify spelling and system tzdata, or supply a verified offset") from exc


def wall_instants(wall, zone):
    candidates = set()
    for fold in (0, 1):
        instant = wall.replace(tzinfo=zone, fold=fold).astimezone(UTC)
        if instant.astimezone(zone).replace(tzinfo=None) == wall:
            candidates.add(instant)
    return sorted(candidates)


def read_stamp(raw, zone, display_zone):
    info = {"raw": raw, "state": "unknown"}
    if raw is None:
        return {"raw": None, "state": "no_date"}, None, None
    if not isinstance(raw, str):
        raise ValueError("dates must be ISO strings or null")
    m = STAMP.fullmatch(raw)
    if not m:
        return {**info, "reason": "full ISO calendar date and time needed"}, None, None
    frac = m["frac"]
    tick = 10 ** (6 - len(frac)) if frac else (1_000_000 if m["sec"] else 60_000_000)
    try:
        if m["offset"]:
            # An explicit offset describes this individual stamp; source zone is for naive rows.
            tz_for(m["offset"])
            instant = datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(UTC)
        else:
            info["source_zone"] = zone
            candidates = wall_instants(datetime.fromisoformat(raw), tz_for(zone))
            if len(candidates) != 1:
                reason = "ambiguous local time" if candidates else "nonexistent local time"
                return {**info, "reason": reason, "possible_utc": [c.isoformat() for c in candidates]}, None, None
            instant = candidates[0]
        value = {**info, "state": "time", "utc": instant.isoformat(),
                 "display": instant.astimezone(display_zone).isoformat(), "precision_us": tick}
    except (ValueError, OverflowError) as err:
        return {**info, "reason": str(err)}, None, None
    return value, instant, tick


def elapsed_us(instant):
    delta = instant - datetime(1970, 1, 1, tzinfo=UTC)
    return (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds


def read_field(record, field, display_zone):
    if field not in record:
        return {"state": "unobserved"}, None, None
    return read_stamp(record[field], record.get("zone"), display_zone)


def compare_field(notice, canvas, field, display_zone):
    a, left, pa = read_field(notice, field, display_zone)
    b, right, pb = read_field(canvas, field, display_zone)
    row = {"notice": a, "canvas": b}
    if field not in notice:
        verdict = "canvas_only"
    elif a["state"] in ("unknown", "unobserved") or b["state"] in ("unknown", "unobserved"):
        verdict = "unknown"
    elif left is None or right is None:
        verdict = "match" if left is right else "different"
    else:
        precision = max(pa, pb)
        # Compare the UTC bucket visible to both sources, preserving finer raw data in the report.
        same = elapsed_us(left) // precision == elapsed_us(right) // precision
        verdict = "match" if same else "different"
        row["comparison_precision_us"] = precision
        if not same:
            row["earlier_source"] = "notice" if left < right else "canvas"
    return {**row, "comparison": verdict}


def window_conflicts(rows):
    errors = []
    for source in ("notice", "canvas"):
        for first, second in (("unlock_at", "due_at"), ("due_at", "lock_at"), ("unlock_at", "lock_at")):
            if first not in rows or second not in rows:
                continue
            a, b = rows[first][source], rows[second][source]
            if a["state"] != "time" or b["state"] != "time":
                continue
            tick = max(a["precision_us"], b["precision_us"])
            if elapsed_us(datetime.fromisoformat(a["utc"])) // tick > elapsed_us(datetime.fromisoformat(b["utc"])) // tick:
                errors.append({"source": source, "later_field": first, "earlier_field": second})
    return errors


def compare(notice, canvas, display="+08:00"):
    if not isinstance(notice, dict) or not isinstance(canvas, dict):
        raise ValueError("each source must be a JSON object")
    for side in (notice, canvas):
        extra = set(side) - {*FIELDS, "course_id", "assignment_id", "student_id", "stage", "scope", "zone", "source"}
        if extra:
            raise ValueError(f"unrecognized fields: {sorted(extra)}")
        for key in ("course_id", "assignment_id"):
            if not isinstance(side.get(key), str) or not side[key].strip() or side[key] != side[key].strip():
                raise ValueError(f"{key} needs a nonblank string ID")
        if "stage" in side and (not isinstance(side["stage"], str) or not side["stage"].strip()):
            raise ValueError("stage needs a nonblank string if present")
        if "student_id" in side and (not isinstance(side["student_id"], str) or not side["student_id"].strip()
                                     or side["student_id"] != side["student_id"].strip()):
            raise ValueError("student_id needs a nonblank identifier without surrounding spaces")
    target = ("course_id", "assignment_id", "stage")
    if any(notice.get(k) != canvas.get(k) for k in target):
        raise ValueError("course, assignment, or stage differs; select matching sources")
    if "student_id" in notice and "student_id" in canvas and notice["student_id"] != canvas["student_id"]:
        raise ValueError("student_id differs between the notice and Canvas observation")
    recipient_unknown = "student_id" in notice and "student_id" not in canvas
    if not any(f in notice for f in FIELDS):
        raise ValueError("notice must specify at least one date field")
    scope = canvas.get("scope", "unknown")
    if scope not in ("student_effective", "course_default", "unknown"):
        raise ValueError("unrecognized Canvas scope")
    display_zone = tz_for(display)
    rows = {f: compare_field(notice, canvas, f, display_zone) for f in FIELDS if f in notice or f in canvas}
    statuses = {r["comparison"] for r in rows.values()}
    errors = window_conflicts(rows)
    if scope != "student_effective" or recipient_unknown:
        status = "unknown"
    elif "different" in statuses or errors:
        status = "conflict"
    elif "unknown" in statuses:
        status = "unknown"
    else:
        status = "match"
    return {"status": status, "target": {k: notice[k] for k in target if k in notice},
            "canvas_scope": scope, "notice_recipient_unverified": recipient_unknown,
            "display_zone": display, "dates": rows, "window_conflicts": errors,
            "sources": {k: v.get("source") for k, v in (("notice", notice), ("canvas", canvas))}}


def unique_fields(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("duplicate JSON field: " + key)
        data[key] = value
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("notice", type=Path)
    parser.add_argument("canvas", type=Path)
    parser.add_argument("--display-zone", default="+08:00")
    args = parser.parse_args()
    try:
        if args.notice.samefile(args.canvas):
            raise ValueError("supply separate notice and Canvas evidence")
        values = [json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields)
                  for p in (args.notice, args.canvas)]
        result = compare(*values, args.display_zone)
    except (OSError, ValueError, RecursionError) as err:
        parser.exit(2, f"{err}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "match" else 1


if __name__ == "__main__":
    raise SystemExit(main())
