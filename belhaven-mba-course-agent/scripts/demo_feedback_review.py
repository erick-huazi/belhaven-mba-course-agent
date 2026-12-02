"""Create a synthetic two-assignment case and exercise the installed feedback review CLI."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def write(root, name, value):
    (root / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def examples(root):
    titles = ["Cooling case", "Retail case"]
    quotes = ["replacement compressors", "shared returns desk"]
    comments = [
        "Keeping replacement compressors nearby can reduce downtime for a dairy cooperative.",
        "A shared returns desk gives the partners a way to help customers after the sale.",
    ]
    replies = [
        "Thank you, Professor Hall. A cooperative could decide where to stock a spare by looking at how much milk it would lose while waiting for a repair.",
        "Thank you for raising the question of returns. I would ask whether a customer can bring a faulty item to either partner and get the same help.",
    ]
    targets = [dict(course="DEMO", assignment=title, comment_id=f"T{i}") for i, title in enumerate(titles, 1)]
    write(root, "comments.json", {"comments": [{**target, "instructor": "Ari Hall", "text": text}
                                               for target, text in zip(targets, comments)]})
    drafts = {"drafts": [{**target, "quote": {"exact": quote}, "reply": reply}
                         for target, quote, reply in zip(targets, quotes, replies)]}
    write(root, "drafts.json", drafts)
    swapped = deepcopy(drafts)
    for i, row in enumerate(swapped["drafts"]):
        row["quote"] = {"exact": quotes[1-i]}
    write(root, "swapped.json", swapped)
    plan = []
    for i, target in enumerate(targets):
        history_name = f"observed-{i+1}.json"
        observation = dict(course_id=target["course"], assignment_id=target["assignment"],
                           submission_id=f"work-{i+1}", viewer_id="student-A", attempt=1,
                           source=f"simulated open assignment {i+1}", coverage="complete",
                           order="oldest_first", observed_at="2025-01-12T11:45:00+00:00",
                           messages=[dict(id=target["comment_id"], author_id="teacher-A",
                                          state="published", text=comments[i])])
        entry = dict(**target, submission_id=observation["submission_id"], student_id="student-A",
                     instructor_id="teacher-A", action="clicked_unknown", attempt=1, history=history_name)
        if i == 0:
            entry["before"] = "prior-1.json"
            write(root, entry["before"], {**observation, "observed_at": "2025-01-12T11:40:00+00:00"})
        else:
            observation["coverage"] = "partial"
        observation["messages"].append(dict(id=f"M{i+1}", author_id="student-A" if i == 0 else "student-B",
                                            state="published", text=replies[i]))
        write(root, history_name, observation)
        plan.append(entry)
    write(root, "threads.json", {"threads": plan})


def run(root):
    cli = [sys.executable, "-X", "utf8", "-B", str(Path(__file__).with_name("review_feedback.py")), "comments.json"]
    cases = [(["swapped.json"], 1, "needs_review"), (["drafts.json"], 0, "checked"),
             (["drafts.json", "--threads", "threads.json"], 1, "needs_review")]
    for args, code, wanted in cases:
        proc = subprocess.run(cli + args, cwd=root, capture_output=True, encoding="utf-8")
        if proc.returncode != code:
            raise ValueError(proc.stderr or proc.stdout)
        report = json.loads(proc.stdout)
        if report["status"] != wanted:
            raise ValueError(f"unexpected result: {report}")
        if args[0] == "swapped.json" and not all("anchor_in_other_comment" in r["issues"] for r in report["items"]):
            raise ValueError("crossed source excerpts were not identified")
        history = [r["history_result"]["status"] for r in report["items"] if "history_result" in r]
        if "--threads" in args and history != ["new_reply_observed", "outcome_unknown"]:
            raise ValueError(f"unexpected history findings: {history}")
        print(" ".join(args), report["pairing"], *history)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--examples", type=Path, help="keep editable example files in a new directory")
    args = parser.parse_args()
    try:
        if args.examples:
            args.examples.mkdir(exist_ok=False)
            examples(args.examples)
            run(args.examples)
        else:
            with TemporaryDirectory() as tmp:
                examples(Path(tmp))
                run(Path(tmp))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
