"""Run three fictional rubric reviews through the same commands used for real work."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from fingerprint_artifact import sha256


SCRIPTS = Path(__file__).resolve().parent


def run(folder, tool, *arguments, expected=0):
    process = subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPTS / tool),
                              *arguments], cwd=folder, capture_output=True, encoding="utf-8")
    if process.returncode != expected:
        raise RuntimeError(f"{tool} returned {process.returncode}: {process.stderr or process.stdout}")
    return process.stdout


def main():
    fixture = SCRIPTS.parent / "examples" / "rubric"
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in ("canvas.json", "memo.txt"):
            shutil.copyfile(fixture / name, root / name)
        run(root, "import_canvas_rubric.py", "canvas.json", "teacher.json")
        grade = "grade_rubric.py"
        args = ["--against", "teacher.json", "--evidence-root", "."]
        review = json.loads(run(root, grade, "--template", *args))
        digest = sha256(root / "memo.txt")
        review["final_sha256"] = digest
        # These two judgments are supplied by the fictional reviewer for this exercise.
        judgments = {
            "analysis": ("partial", "The memo reports the change but gives no alternative cause.",
                         "The fill rate increased from 75% to 90%."),
            "action": ("act", "The author specifies both the extension and a comparator.",
                       "Extend the pilot for two weeks and compare weekly results with a similar store.")
        }
        for row in review["criteria"]:
            rating, reason, quote = judgments[row["id"]]
            row["judgment"] = {"status": "assessed", "rating_id": rating,
                               "reviewer": "Practice reviewer", "reason": reason,
                               "evidence": [{"location": "memo.txt", "detail": reason, "quote": quote,
                                             "binding": {"path": "memo.txt", "sha256": digest}}]}

        def assess(data, expected):
            (root / "review.json").write_text(json.dumps(data), encoding="utf-8")
            return json.loads(run(root, grade, "review.json", *args, "--draft", "memo.txt",
                                  expected=expected))

        correct = assess(review, 0)
        wrong_points = copy.deepcopy(review)
        wrong_points["criteria"][0]["judgment"]["fraction"] = 5 / 6
        conflict = assess(wrong_points, 1)
        wrong_quote = copy.deepcopy(review)
        wrong_quote["criteria"][0]["judgment"]["evidence"][0]["quote"] = "Fewer stockouts explain the gain."
        missing = assess(wrong_quote, 1)
        print(json.dumps({"rated_review": correct, "conflicting_points": conflict,
                          "missing_evidence": missing}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
