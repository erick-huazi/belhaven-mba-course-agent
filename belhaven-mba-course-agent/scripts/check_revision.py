"""Check before-and-after textual evidence for independent instructor revision requests."""
import argparse
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
import sys
from zipfile import BadZipFile

from check_requirement_coverage import index, locate, read_body, required_text
from fingerprint_artifact import sha256
from verify_citations import compact, read_json


class Manuscript:
    def __init__(self, path):
        self.pages, self.reader = read_body(path)
        self.pdf = path.suffix.lower() == ".pdf"
        self.lines = []
        self.page_offsets = []
        for part in self.pages:
            self.page_offsets.append(len(self.lines))
            lines = part.text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
            self.lines.extend(compact(line) for line in lines)
        self.hits = {}

    def find(self, quote):
        if quote not in self.hits:
            self.hits[quote] = locate({"quote": quote}, self.pages, self.pdf, None)
        return self.hits[quote]

    def span(self, hit):
        location = hit["location"]
        offset = self.page_offsets[location.get("physical_page", 1) - 1]
        return offset + location["line"] - 1, offset + location["end_line"]


def inspect_item(change, before, after, opcodes):
    action = required_text(change, "action")
    fields = {"add": {"after"}, "remove": {"before"}, "replace": {"before", "after"}, "manual": set()}
    if action not in fields or set(change) - {"action", "id"} != fields[action]:
        raise ValueError("supply only the quote fields belonging to the selected action")
    if action == "manual":
        return {"action": action, "status": "manual_review"}

    evidence = {}
    for side in sorted(fields[action]):
        quote = required_text(change, side)
        evidence[side] = {"quote": quote, "in_before": before.find(quote), "in_after": after.find(quote)}
    result = {"action": action, "evidence": evidence}
    old = evidence.get("before")
    new = evidence.get("after")
    statuses = [entry[k]["status"] for entry in evidence.values() for k in ("in_before", "in_after")]
    if any(s not in {"located", "not_found"} for s in statuses):
        status = "ambiguous_or_unreadable"
    elif old and old["in_before"]["status"] != "located":
        status = "original_text_missing"
    elif new and new["in_after"]["status"] != "located":
        status = "new_text_missing"
    elif new and new["in_before"]["status"] == "located":
        status = "already_present"
    elif old and old["in_after"]["status"] == "located":
        status = "still_present"
    elif action == "replace":
        old_start, old_end = before.span(old["in_before"])
        new_start, new_end = after.span(new["in_after"])
        connected = any(tag == "replace" and i <= old_start < old_end <= j and k <= new_start < new_end <= l
                        for tag, i, j, k, l in opcodes)
        status = "replaced" if connected else "different_change_regions"
    else:
        status = "added" if action == "add" else "removed"
    return {**result, "status": status}


def inventory(path):
    data = read_json(path)
    rows = index(data, "requests")
    identity = {key: required_text(data, key) for key in ("course", "assignment", "source")}
    requests = {key: required_text(row, "comment") for key, row in rows.items()}
    return identity, requests


def fingerprints(feedback, before, after):
    return {"feedback_sha256": sha256(feedback), "before_sha256": sha256(before), "after_sha256": sha256(after)}


def calculate(feedback, mapping, before_path, after_path):
    hashes = fingerprints(feedback, before_path, after_path)
    identity, requests = inventory(feedback)
    claims = read_json(mapping)
    changes = index(claims, "changes", allow_empty=True)
    mismatch = []
    for field, digest in hashes.items():
        expected = required_text(claims, field)
        if not re.fullmatch("[A-Fa-f0-9]{64}", expected):
            raise ValueError(f"{field} needs a full SHA-256")
        if expected.lower() != digest:
            mismatch.append(field)
    result = {"target": identity, **hashes, "before_file": before_path.name, "after_file": after_path.name,
              "semantic_quality": "not_assessed", "items": [], "unexpected_ids": sorted(changes.keys() - requests)}
    if mismatch:
        return {**result, "status": "needs_review", "stale_bindings": mismatch}
    before, after = Manuscript(before_path), Manuscript(after_path)
    result["readers"] = {"before": before.reader, "after": after.reader}
    opcodes = ()
    if any(row.get("action") == "replace" for row in changes.values()):
        opcodes = SequenceMatcher(None, before.lines, after.lines, autojunk=False).get_opcodes()
    for key, comment in requests.items():
        finding = inspect_item(changes[key], before, after, opcodes) if key in changes else {"status": "unmapped"}
        result["items"].append({"id": key, "comment": comment, **finding})
    if hashes != fingerprints(feedback, before_path, after_path):
        raise ValueError("inputs changed during review; use stable copies")
    ok = not result["unexpected_ids"] and all(r["status"] in {"added", "removed", "replaced"} for r in result["items"])
    return {**result, "status": "text_changes_observed" if ok else "needs_review"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("feedback", type=Path)
    parser.add_argument("mapping", type=Path, nargs="?")
    parser.add_argument("before", type=Path, nargs="?")
    parser.add_argument("after", type=Path, nargs="?")
    parser.add_argument("--template-for", nargs=2, metavar=("BEFORE", "AFTER"), type=Path)
    args = parser.parse_args()
    try:
        if args.template_for:
            if args.mapping or args.before or args.after:
                parser.error("provide feedback and --template-for BEFORE AFTER")
            _, requests = inventory(args.feedback)
            result = {**fingerprints(args.feedback, *args.template_for),
                      "changes": [{"id": key, "action": "manual"} for key in requests]}
        else:
            if not args.mapping or not args.before or not args.after:
                parser.error("provide feedback, mapping, before and after files")
            result = calculate(args.feedback, args.mapping, args.before, args.after)
    except (ValueError, OSError, BadZipFile, RecursionError, TypeError) as err:
        parser.exit(2, f"Cannot check revision: {err}\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return int(result.get("status") == "needs_review")


if __name__ == "__main__":
    sys.exit(main())
