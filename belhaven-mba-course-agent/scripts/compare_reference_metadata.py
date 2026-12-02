"""Compare one draft CSL-JSON record to a separately obtained bibliographic record."""
import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path


def normalized(value):
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        return ""
    return " ".join(unicodedata.normalize("NFC", str(value)).casefold().split())


def doi(value):
    return re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", normalized(value))


def year(record):
    issued = record.get("issued")
    parts = issued.get("date-parts") if isinstance(issued, dict) else None
    if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0]:
        first = normalized(parts[0][0])
        return first if re.fullmatch(r"[1-9][0-9]{3}", first) else ""
    return ""


def equality(a, b):
    if not a or not b:
        return "unknown"
    return "match" if a == b else "conflict"


def names(record):
    authors = record.get("author")
    return authors if isinstance(authors, list) and authors else []


def author_check(a, b):
    if not a or not b:
        return "unknown"
    checks = []
    for left, right in zip(a, b):
        if not isinstance(left, dict) or not isinstance(right, dict):
            checks.append("unknown")
            continue
        if left.get("literal") or right.get("literal"):
            checks.append(equality(normalized(left.get("literal")), normalized(right.get("literal"))))
            continue
        checks.append(equality(normalized(left.get("family")), normalized(right.get("family"))))
        for part in ("non-dropping-particle", "dropping-particle", "suffix"):
            if left.get(part) or right.get(part):
                checks.append(equality(normalized(left.get(part)), normalized(right.get(part))))
        x, y = (normalized(r.get("given")) for r in (left, right))
        result = equality(x, y)
        if result == "conflict":
            # A short or omitted middle name can be compatible without proving identity.
            xs, ys = (re.findall(r"[^\W_]+", s, re.UNICODE) for s in (x, y))
            compatible = xs and ys and all(
                i == j or (i[0] == j[0] and min(len(i), len(j)) == 1)
                for i, j in zip(xs, ys)
            )
            if compatible:
                result = "unknown"
        checks.append(result)
    if len(a) != len(b):
        checks.append("unknown")
    return "conflict" if "conflict" in checks else "unknown" if "unknown" in checks else "match"


def compare(draft, source, same_bytes=False):
    fields = {}

    def add(field, left, right, status=None):
        fields[field] = {"draft": left, "source": right, "status": status or equality(left, right)}

    for key in ("title", "type"):
        add(key, normalized(draft.get(key)), normalized(source.get(key)))
    add("author", names(draft), names(source), author_check(names(draft), names(source)))
    add("year", year(draft), year(source))
    for key in ("DOI", "edition", "container-title", "publisher"):
        convert = doi if key == "DOI" else normalized
        a, b = (convert(record.get(key)) for record in (draft, source))
        if a or b:
            add(key, a, b)
    results = {field["status"] for field in fields.values()}
    if "conflict" in results:
        status = "conflict"
    elif same_bytes or "unknown" in results:
        status = "needs_review"
    else:
        status = "fields_match"
    return {"status": status, "identical_input_bytes": same_bytes, "fields": fields}


def load_record(path, selector):
    data = path.read_bytes()
    def unique_fields(pairs):
        record = {}
        for key, value in pairs:
            if key in record:
                raise ValueError(f"{path.name}: duplicate field {key}")
            record[key] = value
        return record
    value = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique_fields)
    records = value if isinstance(value, list) else [value]
    if not all(isinstance(r, dict) for r in records):
        raise ValueError(f"{path.name}: expected CSL-JSON record objects")
    if selector is not None:
        records = [r for r in records if str(r.get("id", "")) == selector]
    if len(records) != 1:
        raise ValueError(f"{path.name}: select exactly one record with a unique id")
    return records[0], hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("--draft-id")
    parser.add_argument("--source-id")
    args = parser.parse_args()
    try:
        draft, a = load_record(args.draft, args.draft_id)
        source, b = load_record(args.source, args.source_id)
    except (OSError, ValueError) as err:
        parser.exit(2, f"{err}\n")
    result = compare(draft, source, a == b)
    result["input_sha256"] = {"draft": a, "source": b}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {"fields_match": 0, "needs_review": 1, "conflict": 1}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
