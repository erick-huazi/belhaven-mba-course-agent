"""Run a synthetic course week through the same command-line tools used for real inputs."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

SCRIPTS = Path(__file__).resolve().parent


def save(directory, name, value):
    path = directory / name
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    return path


def check(directory, script, *args, expected_code):
    run = subprocess.run([sys.executable, "-X", "utf8", "-B", str(SCRIPTS / script), *map(str, args)],
                         cwd=directory, capture_output=True, encoding="utf-8")
    if run.returncode != expected_code:
        raise ValueError(f"{script}: exit {run.returncode}; {(run.stderr or run.stdout)[:800]}")
    return json.loads(run.stdout)


def evidence_demo(directory):
    book = {"id": "case", "type": "book", "title": "Ethics in Practice",
            "issued": {"date-parts": [[2020]]}, "author": [{"literal": "Case Institute"}], "edition": 2}
    draft = save(directory, "paper-ref.json", book)
    publisher = save(directory, "catalog.json", dict(book, id="catalog", edition=3))
    result = check(directory, "compare_reference_metadata.py", draft, publisher, expected_code=1)
    source = directory / "original.txt"
    source.write_text("The board received quarterly reports.\n", encoding="utf-8")
    quote = check(directory, "verify_citations.py", "quote", source, "--text",
                  "The board received quarterly reports and therefore knew about the fraud.", expected_code=1)
    corrected = check(directory, "verify_citations.py", "quote", source, "--text",
                      "The board received quarterly reports.", expected_code=0)
    keys = check(directory, "verify_citations.py", "keys", save(directory, "body.json", ["case", "memo"]),
                 save(directory, "bib.json", [book]), expected_code=1)
    return (result["fields"]["edition"]["status"] == "conflict" and quote["status"] == "not_found"
            and corrected["status"] == "unique" and keys["missing_reference_keys"] == ["memo"])


def forum_demo(directory):
    target = {"course_id": "42", "topic_id": "forum-4"}
    due = "2025-03-08T23:59:00+08:00"
    rules = save(directory, "rules.json", {**target, "student_id": "me", "replies": {"due_at": due, "distinct_peers": 2}})
    def post(key, author, parent):
        return {"id": key, "parent_id": parent, "author_id": author, "status": "posted",
                "created_at": "2025-03-06T12:00:00+08:00"}
    posts = [post("p1", "lee", None), post("r1", "me", "p1"), post("r2", "me", "p1")]
    observation = {**target, "captured_at": "2025-03-09T12:00:00+08:00", "roles": {"lee": "student"},
                   "coverage": "partial", "posts": posts}
    partial = check(directory, "check_discussion.py", rules, save(directory, "posts.json", observation),
                    expected_code=1)
    complete = check(directory, "check_discussion.py", rules,
                     save(directory, "full.json", dict(observation, coverage="complete")), expected_code=1)
    return (partial["decision"] == "unknown" and complete["decision"] == "not_met"
            and sorted(complete["checks"]["replies"]["confirmed_peers"]) == ["lee"])


def batch_demo(directory):
    planned, selected = [], []
    for ident, label in (("23", "A"), ("26", "B")):
        name = f"Case {label}"
        filename = f"Case-{label}.txt"
        content = f"Reviewed synthetic case {label}".encode("ascii")
        (directory / filename).write_bytes(content)
        sha = hashlib.sha256(content).hexdigest()
        target = {"course_id": "42", "assignment_id": ident, "name": name}
        planned.append({**target, "filename": filename, "sha256": sha})
        selected.append({**target, "file": filename, "sha256": sha, "submitted": False,
                         "url": f"https://belhaven.instructure.com/courses/42/assignments/{ident}"})
    plan = save(directory, "reviewed.json", {"tasks": planned})
    aligned = check(directory, "check_submission_batch.py", plan,
                    save(directory, "aligned.json", {"tasks": selected}), expected_code=0)
    for field in ("file", "sha256"):
        selected[0][field], selected[1][field] = selected[1][field], selected[0][field]
    swapped = check(directory, "check_submission_batch.py", plan,
                    save(directory, "actual.json", {"tasks": selected}), expected_code=1)
    return (aligned["status"] == "local_match" and len(swapped["items"]) == 2
            and all("artifact_for_other_target" in item["issues"] for item in swapped["items"]))


def main():
    with TemporaryDirectory(prefix="mba-course-demo-") as temp:
        directory = Path(temp)
        cases = {"引文、版次与漏列书目": evidence_demo, "同一同学的两次跟帖": forum_demo,
                 "两份案例选反及纠正": batch_demo}
        outcomes = {name: scenario(directory) for name, scenario in cases.items()}
    for name, passed in outcomes.items():
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
    return 0 if all(outcomes.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
