"""Reconcile a planned student reply with a locally observed submission comment history."""
import argparse
import json
from pathlib import Path
import unicodedata

from check_discussion import ident, timestamp
from verify_citations import read_json

SCOPE = ("course_id", "assignment_id", "submission_id")
PRESENT = {"same_reply_present", "new_reply_observed"}


def fields(obj, required, optional=()):
    if not isinstance(obj, dict):
        raise ValueError("expected an object")
    missing = set(required) - obj.keys()
    extra = obj.keys() - set(required) - set(optional)
    if missing or extra:
        raise ValueError(f"missing fields {sorted(missing)}; unknown fields {sorted(extra)}")


def text_key(text):
    if not isinstance(text, str):
        raise ValueError("message text must be a string")
    return " ".join(unicodedata.normalize("NFC", text).split())


def validate_intent(intent):
    fields(intent, (*SCOPE, "student_id", "instructor_id", "feedback_id", "reply_text", "action"),
           ("attempt", "feedback_text"))
    for key in (*SCOPE, "student_id", "instructor_id", "feedback_id"):
        ident(intent[key], key)
    if intent["student_id"] == intent["instructor_id"]:
        raise ValueError("student and instructor must have distinct identities")
    if intent["action"] not in ("not_sent", "clicked_unknown"):
        raise ValueError("invalid action")
    if not text_key(intent["reply_text"]):
        raise ValueError("reply_text is empty")
    if "feedback_text" in intent and not text_key(intent["feedback_text"]):
        raise ValueError("feedback_text is empty")
    validate_attempt(intent)


def validate_attempt(row):
    if "attempt" in row and (type(row["attempt"]) is not int or row["attempt"] < 1):
        raise ValueError("attempt must be a positive integer")


def snapshot(intent, history):
    fields(history, (*SCOPE, "viewer_id", "source", "coverage", "order", "messages"),
           ("observed_at", "attempt"))
    if not text_key(history["source"]):
        raise ValueError("source must identify the observed view")
    if history["coverage"] not in ("complete", "partial") or history["order"] not in ("oldest_first", "unknown"):
        raise ValueError("unrecognized history coverage or display order")
    validate_attempt(history)
    timestamp(history, "observed_at")
    if not isinstance(history["messages"], list):
        raise ValueError("messages must be a list")
    messages = {}
    for msg in history["messages"]:
        fields(msg, ("id", "author_id", "text", "state"), ("parent_id", *SCOPE, "attempt"))
        mid = ident(msg["id"], "message.id")
        if mid in messages:
            raise ValueError(f"repeated message ID {mid}; use one position per published record")
        for key in ("author_id", "parent_id", *SCOPE):
            if msg.get(key) is not None:
                ident(msg[key], key)
        if msg.get("parent_id") == mid:
            raise ValueError("a message cannot be its own parent")
        validate_attempt(msg)
        if msg["state"] not in ("published", "draft", "unknown"):
            raise ValueError("message state must be published, draft, or unknown")
        text_key(msg["text"])
        messages[mid] = msg

    for key in (*SCOPE, "viewer_id"):
        ident(history[key], key)
    if (any(history[key] != intent[key] for key in SCOPE)
            or history["viewer_id"] != intent["student_id"]
            or history.get("attempt") != intent.get("attempt")):
        return messages, "scope_or_viewer_mismatch"
    if any(any(k in row and row[k] != history[k] for k in SCOPE)
           or ("attempt" in row and "attempt" in history and row["attempt"] != history["attempt"])
           for row in messages.values()):
        return messages, "mixed_message_scopes"

    target = messages.get(intent["feedback_id"])
    if not target or target["state"] != "published" or target["author_id"] != intent["instructor_id"]:
        return messages, "instructor_comment_unconfirmed"
    if "feedback_text" in intent and text_key(intent["feedback_text"]) != text_key(target["text"]):
        return messages, "instructor_text_changed"
    return messages, None


def classify(intent, history, messages):
    student = intent["student_id"]
    feedback = intent["feedback_id"]
    target = messages[feedback]
    matched, different, uncertain = [], [], []
    seen_target = False
    alternate = False
    ordered = history["order"] == "oldest_first"
    for mid, msg in messages.items():
        if mid == feedback:
            seen_target = True
            continue
        if msg["state"] == "draft":
            continue
        if "attempt" in target and "attempt" in msg and msg["attempt"] != target["attempt"]:
            continue
        if msg["author_id"] not in (student, None):
            # A second comment in the same flat conversation might be the addressee.
            alternate = True
            continue
        parent = msg.get("parent_id")
        if parent and parent != feedback:
            continue
        if ordered and not seen_target:
            if parent == feedback:  # The reported nesting contradicts the reported sequence.
                uncertain.append(mid)
            continue
        if msg["author_id"] is None:
            alternate = True
        if msg["author_id"] != student or msg["state"] != "published":
            uncertain.append(mid)
            continue
        if not parent and "attempt" not in history and target.get("attempt") != msg.get("attempt"):
            uncertain.append(mid)
            continue
        if parent:
            relation = "explicit_parent"
        elif ordered and history["coverage"] == "complete" and not alternate:
            relation = "flat_sequence"
        else:
            uncertain.append(mid)
            continue
        item = {"id": mid, "relation": relation}
        if text_key(msg["text"]) == text_key(intent["reply_text"]):
            matched.append(item)
        else:
            different.append(item)
    return matched, different, uncertain


def visible_wording(intent, history, messages, anchor_confirmed=True):
    """Track an exact published post even when the local view cannot establish its addressee."""
    target = intent["feedback_id"]
    wanted = text_key(intent["reply_text"])
    target_attempt = history.get("attempt")
    if anchor_confirmed and target_attempt is None:
        target_attempt = messages[target].get("attempt")
    result = []
    seen_target = False
    for mid, msg in messages.items():
        if mid == target:
            seen_target = True
            continue
        if msg["author_id"] != intent["student_id"] or msg["state"] != "published":
            continue
        if text_key(msg["text"]) != wanted:
            continue
        attempt = msg.get("attempt", history.get("attempt"))
        if attempt != target_attempt and (None not in (attempt, target_attempt) or msg.get("parent_id") != target):
            continue
        position = "unknown"
        if anchor_confirmed and history["order"] == "oldest_first":
            position = "after_feedback" if seen_target else "before_feedback"
        result.append({"id": mid, "position": position, "parent_id": msg.get("parent_id")})
    return result


def reconcile(intent, history, before=None):
    validate_intent(intent)
    messages, problem = snapshot(intent, history)
    result = {"scope": {k: intent[k] for k in (*SCOPE, "feedback_id")},
              "source": history["source"], "coverage": history["coverage"], "action": intent["action"],
              "status": "needs_review", "relation": None,
              "matching": [], "visible_same_wording": [], "other_student_messages": [], "uncertain_message_ids": []}
    if problem:
        if problem in {"instructor_comment_unconfirmed", "instructor_text_changed"}:
            result["visible_same_wording"] = visible_wording(intent, history, messages, anchor_confirmed=False)
        return {**result, "reason": problem}
    matched, different, uncertain = classify(intent, history, messages)
    visible = visible_wording(intent, history, messages)
    result.update(matching=matched, visible_same_wording=visible,
                  other_student_messages=different, uncertain_message_ids=uncertain)
    prior_ids = None
    if before is not None:
        prior_messages, before_problem = snapshot(intent, before)
        result["before_source"] = before["source"]
        if before_problem:
            result["comparison_note"] = before_problem
        else:
            prior_ids = set(prior_messages)
            result["before_matching"] = classify(intent, before, prior_messages)[0]
    if len(matched) > 1:
        return {**result, "reason": "multiple_matching_messages"}
    if matched:
        status = "same_reply_present"
        result["relation"] = matched[0]["relation"]
        if prior_ids is not None:
            older, newer = timestamp(before, "observed_at"), timestamp(history, "observed_at")
            old_target = prior_messages[intent["feedback_id"]]
            current_target = messages[intent["feedback_id"]]
            same_feedback = (text_key(old_target["text"]) == text_key(current_target["text"])
                             and old_target.get("attempt", before.get("attempt"))
                             == current_target.get("attempt", history.get("attempt")))
            if (older is not None and newer is not None and older < newer and same_feedback
                    and before["coverage"] == "complete" and matched[0]["id"] not in prior_ids
                    and not visible_wording(intent, before, prior_messages)):
                status = "new_reply_observed"
            else:
                result["comparison_note"] = "before_view_does_not_establish_a_new_reply"
        return {**result, "status": status}
    if intent["action"] == "clicked_unknown":
        return {**result, "status": "outcome_unknown", "reason": "no_attributable_published_match"}
    if result.get("before_matching"):
        return {**result, "reason": "prior_matching_reply_missing_from_current_view"}
    if visible:
        return {**result, "reason": "same_wording_visible_without_established_relationship"}
    if uncertain:
        return {**result, "reason": "message_author_state_or_relationship_unconfirmed"}
    if different:
        return {**result, "status": "other_reply_present"}
    if history["coverage"] != "complete":
        return {**result, "reason": "partial_view"}
    return {**result, "status": "not_observed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("intent", type=Path)
    parser.add_argument("history", type=Path)
    parser.add_argument("--before", type=Path)
    args = parser.parse_args()
    try:
        result = reconcile(read_json(args.intent), read_json(args.history),
                           read_json(args.before) if args.before else None)
    except (ValueError, OSError, RecursionError) as err:
        parser.exit(2, f"Cannot reconcile feedback: {err}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] in PRESENT else 1


if __name__ == "__main__":
    raise SystemExit(main())
