"""Assess locally transcribed discussion requirements and observed Canvas posts."""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

MET, MISS, UNKNOWN = "met", "not_met", "unknown"


def ident(value, field):
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError(f"{field} needs a nonempty string ID")
    return value


def instant(value, field):
    if not isinstance(value, str):
        raise ValueError(f"{field} needs an ISO timestamp")
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.utcoffset() is None or "T" not in value:
        raise ValueError(f"{field} requires an explicit UTC offset and date/time")
    return dt


def timestamp(row, field):
    return None if row.get(field) is None else instant(row[field], field)


def integer(value, field):
    if type(value) is not int or value < 1:
        raise ValueError(f"{field} must be a positive integer")
    return value


def post_rows(observation, now):
    entries = observation.get("posts")
    if not isinstance(entries, list):
        raise ValueError("posts must be an array")
    posts = {}
    for row in entries:
        if not isinstance(row, dict):
            raise ValueError("each post must be an object")
        post_id = ident(row.get("id"), "post.id")
        if post_id in posts and row != posts[post_id]:
            raise ValueError("conflicting versions of the same post ID; select one observation")
        for field in ("course_id", "topic_id"):
            if field in row and row[field] != observation[field]:
                raise ValueError("post belongs to a different course or topic")
        if row.get("parent_id") is not None:
            ident(row["parent_id"], "parent_id")
        if row.get("author_id") is not None:
            ident(row["author_id"], "author_id")
        created, body_at = timestamp(row, "created_at"), timestamp(row, "body_as_of")
        if any(dt and dt > now for dt in (created, body_at)):
            raise ValueError("post timestamp after captured_at")
        if created and body_at and body_at < created:
            raise ValueError("body_as_of predates the post")
        if row.get("status") not in ("posted", "draft", "deleted", "unknown", None):
            raise ValueError("unrecognized post status")
        posts[post_id] = row

    checked = set()
    for post_id in posts:
        chain = set()
        node = post_id
        while node in posts and node not in checked:
            if node in chain:
                raise ValueError("cycle in discussion tree")
            chain.add(node)
            parent_id = posts[node].get("parent_id")
            if parent_id in posts:
                child_time = timestamp(posts[node], "created_at")
                parent_time = timestamp(posts[parent_id], "created_at")
                if child_time and parent_time and child_time < parent_time:
                    raise ValueError("reply predates its parent")
            node = parent_id
        checked.update(chain)
    return posts


def timeframe(row, start, due):
    created = timestamp(row, "created_at")
    if created is None:
        return UNKNOWN if start or due else MET
    if (start and created < start) or (due and created > due):
        return MISS
    return MET


def measure(row, mode):
    text = row.get("text")
    if not isinstance(text, str) or re.search(r"<[A-Za-z/][^>]*>", text):
        return None
    if mode == "english_words":
        # This explicit policy counts apostrophe and hyphen compounds as one word.
        if any(ch.isalpha() and not ch.isascii() for ch in text):
            return None
        return len(re.findall(r"[A-Za-z0-9]+(?:['’‐‑-][A-Za-z0-9]+)*", text))
    if mode == "han_characters":
        return sum("\u3400" <= ch <= "\u4dbf" or "\u4e00" <= ch <= "\u9fff"
                   or 0x20000 <= ord(ch) <= 0x2EBEF for ch in text)
    return None


def result_when_short(complete, unresolved, due, now):
    if not complete or unresolved:
        return UNKNOWN
    if due and now < due:
        return "pending"
    return MISS


def length_check(row, spec, due, now):
    minimum = spec.get("minimum")
    if minimum is None:
        return {"status": MET}
    content_time = timestamp(row, "body_as_of") or now
    if due and content_time > due:
        return {"status": UNKNOWN, "reason": "text at the deadline is not established"}
    count = measure(row, spec["count_mode"])
    if count is None:
        return {"status": UNKNOWN, "reason": "manual word count or plain text needed"}
    return {"status": MET if count >= minimum else MISS,
            "count": count, "minimum": minimum, "count_mode": spec["count_mode"]}


def check_initial(posts, student, complete, now, start, spec):
    due = timestamp(spec, "due_at")
    minimum = spec.get("minimum")
    candidates, ambiguous = [], []
    for row in posts.values():
        if row.get("author_id") not in (student, None) or row.get("status") in ("draft", "deleted"):
            continue
        if row.get("parent_id") is not None or timeframe(row, start, due) == MISS:
            continue
        confirmed = (row.get("author_id") == student and row.get("status") == "posted"
                     and "parent_id" in row and timeframe(row, start, due) == MET)
        if confirmed and minimum is None:
            return {"status": MET, "observed_post": row["id"], "created_at": row.get("created_at")}
        if confirmed:
            candidates.append(row)
        else:
            ambiguous.append(row)
    if not candidates:
        return {"status": result_when_short(complete, bool(ambiguous), due, now),
                "reason": "no confirmed on-time standalone initial post in the observation"}
    if len(candidates) > 1:
        if any(timestamp(row, "created_at") is None for row in candidates):
            return {"status": UNKNOWN, "reason": "cannot order multiple standalone posts"}
        candidates.sort(key=lambda row: timestamp(row, "created_at"))
    chosen = candidates[0]
    first = timestamp(chosen, "created_at")
    ambiguous_first = any(first is None or timestamp(r, "created_at") is None or timestamp(r, "created_at") <= first
                          for r in ambiguous)
    tied = len(candidates) > 1 and timestamp(candidates[1], "created_at") == first
    # An earlier unseen post could change whose words are counted, but not the fact of participation.
    result = {"status": MET, "observed_post": chosen["id"], "created_at": chosen.get("created_at")}
    if not complete or tied or ambiguous_first:
        return {**result, "status": UNKNOWN, "reason": "earliest eligible standalone post is not established"}
    length = length_check(chosen, spec, due, now)
    if length["status"] == MISS:
        length["status"] = result_when_short(True, False, due, now)
    return {**result, **length}


def check_replies(posts, roles, student, complete, now, start, spec):
    due = timestamp(spec, "due_at")
    needed = integer(spec.get("distinct_peers"), "replies.distinct_peers")
    peers, unresolved = {}, []
    for row in posts.values():
        author, status = row.get("author_id"), row.get("status")
        if author not in (student, None) or status in ("deleted", "draft"):
            continue
        timely = timeframe(row, start, due)
        if timely == MISS or ("parent_id" in row and row["parent_id"] is None):
            continue
        parent = posts.get(row.get("parent_id"), {})
        peer = parent.get("author_id")
        if peer == student or roles.get(peer) == "other":
            continue
        length = length_check(row, spec, due, now)
        if length["status"] == MISS:
            continue
        if (timely == MET and author == student and status == "posted" and
                length["status"] == MET and peer and roles.get(peer) == "student" and
                parent.get("status") == "posted"):
            peers.setdefault(peer, []).append(row["id"])
        else:
            unresolved.append(row["id"])
    decision = MET if len(peers) >= needed else result_when_short(complete, bool(unresolved), due, now)
    return {"status": decision, "confirmed_peers": peers, "required_peers": needed,
            "unresolved_reply_ids": unresolved}


def assess(requirements, observation):
    if not isinstance(requirements, dict) or not isinstance(observation, dict):
        raise ValueError("requirements and observation must be JSON objects")
    extra = set(requirements) - {"course_id", "topic_id", "student_id", "opens_at", "initial", "replies"}
    if extra:
        raise ValueError(f"Unsupported discussion rule: {sorted(extra)}")
    for field in ("course_id", "topic_id"):
        if ident(requirements.get(field), field) != observation.get(field):
            raise ValueError(f"target {field} differs between requirements and observation")
    student = ident(requirements.get("student_id"), "student_id")
    if "student_id" in observation and observation["student_id"] != student:
        raise ValueError("observed student_id differs from the student in the requirements")
    if observation.get("coverage") not in ("complete", "partial"):
        raise ValueError("observation coverage must be complete or partial")
    now = instant(observation.get("captured_at"), "captured_at")
    start = timestamp(requirements, "opens_at")
    complete = observation["coverage"] == "complete"
    posts = post_rows(observation, now)
    checks = {}
    for key in ("initial", "replies"):
        if key not in requirements:
            continue
        spec = requirements[key]
        if not isinstance(spec, dict):
            raise ValueError(f"{key} must be an object")
        supported = {"due_at", "minimum", "count_mode"}
        if key == "replies":
            supported.add("distinct_peers")
        if set(spec) - supported:
            raise ValueError(f"Unsupported {key} rule: {sorted(set(spec) - supported)}")
        if "minimum" in spec:
            integer(spec["minimum"], f"{key}.minimum")
            if spec.get("count_mode") not in ("english_words", "han_characters", "manual"):
                raise ValueError("choose an explicit count_mode for a length requirement")
        elif "count_mode" in spec:
            raise ValueError("count_mode requires a length minimum")
        due = timestamp(spec, "due_at")
        if due and start and due < start:
            raise ValueError("deadline precedes opening")
        if key == "initial":
            checks[key] = check_initial(posts, student, complete, now, start, spec)
        else:
            roles = observation.get("roles", {})
            if not isinstance(roles, dict) or any(v not in ("student", "other", "unknown") for v in roles.values()):
                raise ValueError("roles must map people to student, other, or unknown")
            checks[key] = check_replies(posts, roles, student, complete, now, start, spec)
    if not checks:
        raise ValueError("provide initial or replies requirements")
    states = [v["status"] for v in checks.values()]
    overall = next((s for s in (MISS, UNKNOWN, "pending") if s in states), MET)
    return {"decision": overall, "as_of": observation["captured_at"], "coverage": observation["coverage"],
            "target": {k: requirements[k] for k in ("course_id", "topic_id", "student_id")}, "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("requirements", type=Path)
    parser.add_argument("observation", type=Path)
    args = parser.parse_args()
    try:
        result = assess(json.loads(args.requirements.read_text(encoding="utf-8-sig")),
                        json.loads(args.observation.read_text(encoding="utf-8-sig")))
    except (ValueError, OSError) as exc:
        parser.exit(2, f"Invalid discussion evidence: {exc}\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["decision"] == MET else 1


if __name__ == "__main__":
    sys.exit(main())
