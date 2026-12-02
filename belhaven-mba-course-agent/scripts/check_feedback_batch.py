"""Check sources and routing for a batch of instructor feedback drafts, without posting."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import unicodedata

from fingerprint_artifact import sha256
from verify_citations import compact, locations, read_json

KEY = ("course", "assignment", "comment_id")


def target(key):
    return dict(zip(KEY, key))


def clean_text(value):
    return compact(unicodedata.normalize("NFC", value))


def string(record, field):
    value = record.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} requires nonblank text")
    return value


def index(document, field):
    rows = document.get(field) if isinstance(document, dict) else None
    if not isinstance(rows, list) or (field == "comments" and not rows):
        raise ValueError(f"supply a {field} list; the source list must be nonempty")
    by_target = defaultdict(list)
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError(f"each {field} row must be an object")
        key = tuple(string(row, k) for k in KEY)
        if any(v != v.strip() for v in key):
            raise ValueError(f"{field} target fields must have no surrounding whitespace")
        if field == "comments":
            string(row, "text")
            if "instructor" in row:
                string(row, "instructor")
        else:
            string(row, "reply")
            if "quote" in row:
                selector = row["quote"]
                if not isinstance(selector, dict) or set(selector) - {"exact", "prefix", "suffix"}:
                    raise ValueError("quote accepts exact, prefix and suffix")
                string(selector, "exact")
                if any(not isinstance(v, str) for v in selector.values()):
                    raise ValueError("all quote fields must be strings")
        by_target[key].append(row)
    return by_target


def lexical_letter(ch):
    # Space-delimited alphabets need a word boundary. A Chinese evidence phrase
    # can legitimately appear next to other Han characters without spaces.
    return ch.isdigit() or ch == "_" or unicodedata.name(ch, "").startswith(
        ("LATIN ", "CYRILLIC ", "GREEK ", "COMBINING "))


def find_spans(text, selector):
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    exact, prefix, suffix = (clean_text(selector.get(field, "")) for field in ("exact", "prefix", "suffix"))
    lines = text.split("\n")
    for span in locations(text, exact, prefix, suffix):
        first, last = lines[span["line"] - 1], lines[span["end_line"] - 1]
        begin, end = span["column"] - 1, span["end_column"]
        if begin and lexical_letter(first[begin - 1]) and lexical_letter(exact[0]):
            continue
        if end < len(last) and lexical_letter(last[end]) and lexical_letter(exact[-1]):
            continue
        yield span


def check_anchor(key, selector, sources, item):
    if not selector:
        item["issues"].append("missing_anchor")
        return False
    matches = []
    own = 0
    for owner, records in sources.items():
        for source_number, row in enumerate(records, 1):
            spans = find_spans(row["text"], selector)
            first = next(spans, None)
            if first is not None:
                n = 1 + sum(1 for _ in spans)
                matches.append({**target(owner), "source_row_for_target": source_number,
                                "count": n, "first_span": first})
                if owner == key:
                    own += n
    item["anchor_matches"] = matches
    if own == 0:
        item["issues"].append("anchor_in_other_comment" if matches else "anchor_not_found")
    elif own != 1 or len(matches) != 1:
        item["issues"].append("ambiguous_anchor")
    else:
        return True
    return False


def signed_names(name):
    value = re.sub(r"^(?:professor|prof\.?|dr\.?)\s+", "", clean_text(name).casefold())
    return {value, value.split()[-1]}


def name_like(value):
    words = clean_text(value).split()
    return bool(words) and all(word[0].isupper() and
                               all(c.isalpha() or c in "-'’" for c in word) for word in words)


def check_greeting(instructor, reply, other_names, item):
    opening = reply.strip()
    match = re.match(
        r"(?:(?P<intro>hi(?: there)?|hello|dear|(?:thank you|thanks)(?: for (?:the|your) feedback)?)"
        r"(?:[ \t]*,[ \t]*|[ \t]+))?"
        r"(?:(?P<title>professor|prof\.?|dr\.?)[ \t]+)?"
        r"(?P<name>[^.,!?:;\r\n]+)(?=[.,!?:;\r\n]|$)", opening, flags=re.I)
    if not match or not (match["intro"] or match["title"]):
        return
    addressed = clean_text(match["name"]).casefold()
    if instructor and addressed in signed_names(instructor):
        return
    if not match["intro"] and re.match(r",\s*(?:who|whom|whose)\b", opening[match.end():], re.I):
        return
    if addressed in other_names:
        issue = "greeting_names_other_instructor" if instructor else "unverified_greeting"
    elif match["title"] and (match["intro"] or name_like(match["name"])):
        # Bare titles can also introduce prose such as "Professor Chen studied delays."
        issue = "unverified_greeting"
    else:
        return
    item["issues"].append(issue)
    item["greeting"] = match["name"].strip()


def compare(comments, drafts):
    sources = index(comments, "comments")
    replies = index(drafts, "drafts")
    names = {alias for rows in sources.values() for row in rows if "instructor" in row
             for alias in signed_names(row["instructor"])}
    body_owners = defaultdict(set)
    for key, records in replies.items():
        for row in records:
            body_owners[clean_text(row["reply"]).casefold()].add(key)
    items = {}
    unique_cues = {}
    for key in dict.fromkeys([*sources, *replies]):
        comments_for_key = sources.get(key, [])
        drafts_for_key = replies.get(key, [])
        issues = []
        item = {**target(key), "source_count": len(comments_for_key), "draft_count": len(drafts_for_key),
                "issues": issues}
        items[key] = item
        if len(comments_for_key) != 1:
            issues.append("duplicate_source" if comments_for_key else "extra_draft")
        if len(drafts_for_key) != 1:
            issues.append("duplicate_draft" if drafts_for_key else "missing_draft")
        if len(drafts_for_key) == 1:
            draft = drafts_for_key[0]
            copies = body_owners[clean_text(draft["reply"]).casefold()] - {key}
            if copies:
                issues.append("same_reply_other_target")
                item["same_reply_targets"] = [target(k) for k in sorted(copies)]
            if len(comments_for_key) <= 1:
                if check_anchor(key, draft.get("quote"), sources, item):
                    unique_cues[key] = draft["quote"]["exact"]
            if len(comments_for_key) == 1:
                check_greeting(comments_for_key[0].get("instructor"), draft["reply"], names, item)

    # Even when the evidence fields are correct, the literal text pasted into
    # a reply can belong to the other comment. Treat this as a review signal.
    for key in unique_cues:
        reply = replies[key][0]["reply"]
        foreign = []
        for owner, other_cue in unique_cues.items():
            if owner == key or not next(find_spans(reply, {"exact": other_cue}), None):
                continue
            if not next(find_spans(sources[key][0]["text"], {"exact": other_cue}), None):
                foreign.append(target(owner))
        if foreign:
            items[key]["issues"].append("reply_contains_other_anchor")
            items[key]["other_anchor_targets"] = foreign
    return {"status": "needs_review" if any(i["issues"] for i in items.values()) else "matched",
            "items": list(items.values()),
            "scope": "Local target and evidence alignment. Read replies for meaning, factual support and tone. "
                     "Canvas delivery has not been checked."}


def compare_files(comments, drafts):
    if comments.samefile(drafts):
        raise ValueError("use separate source and draft files")
    before = (sha256(comments), sha256(drafts))
    report = compare(read_json(comments), read_json(drafts))
    if before != (sha256(comments), sha256(drafts)):
        raise ValueError("input changed while checking; recheck the two files")
    return {**report, "comments_sha256": before[0], "drafts_sha256": before[1]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("comments", type=Path)
    cli.add_argument("drafts", type=Path)
    args = cli.parse_args()
    try:
        report = compare_files(args.comments, args.drafts)
    except (OSError, ValueError, RecursionError) as error:
        cli.exit(2, f"Invalid feedback batch: {error}\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(report["status"] != "matched")


if __name__ == "__main__":
    raise SystemExit(main())
