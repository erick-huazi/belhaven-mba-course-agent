"""Exercise a mixed Canvas scale with a confirmed level and a separate point decision."""
import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from demo_rated_review import SCRIPTS, run
from fingerprint_artifact import sha256


def exercise(markdown=None):
    fixture = SCRIPTS.parent / "examples" / "rubric"
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in ("canvas-range.json", "memo.txt"):
            shutil.copyfile(fixture / name, root / name)
        run(root, "import_canvas_rubric.py", "canvas-range.json", "teacher.json")
        args = ["--against", "teacher.json", "--evidence-root", "."]
        review = json.loads(run(root, "grade_rubric.py", "--template", *args))
        digest = sha256(root / "memo.txt")
        review["final_sha256"] = digest
        sentences = (root / "memo.txt").read_text(encoding="utf-8").splitlines()
        sample = {"analysis": ("level_only", "compare", sentences[1],
                                "Both periods appear. The memo gives no alternative explanation."),
                  "decision": ("assessed", "specific", sentences[2],
                               "The author specifies the pilot duration and a comparison store.")}
        for row in review["criteria"]:
            status, level, quote, reason = sample[row["id"]]
            row["judgment"] = {"status": status, "rating_id": level, "reviewer": "Practice reviewer",
                               "reason": reason, "evidence": [{"quote": quote, "location": "memo.txt",
                               "detail": reason, "binding": {"path": "memo.txt", "sha256": digest}}]}
            if row["id"] == "analysis":
                row["judgment"]["revision_action"] = (
                    "After the fill-rate comparison, explain how improved stock availability could "
                    "also account for the gain. Compare the two weeks' stockout logs before "
                    "attributing the improvement to staffing.")

        def assess(code, extra=()):
            (root / "review.json").write_text(json.dumps(review), encoding="utf-8")
            return json.loads(run(root, "grade_rubric.py", "review.json", *args, "--draft", "memo.txt",
                                  *extra, expected=code))

        options = ("--feedback-md", str(markdown.resolve())) if markdown else ()
        level_only = assess(1, options)
        judgment = review["criteria"][0]["judgment"]
        judgment.update(status="assessed", awarded_points=4.5)
        selected_endpoint = assess(0)
        judgment["awarded_points"] = 2.25
        other_endpoint = assess(1)
        return {"level_only": level_only, "selected_endpoint": selected_endpoint,
                "other_endpoint": other_endpoint}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feedback-md", type=Path, help="save the level-only practice review to a new Markdown file")
    print(json.dumps(exercise(parser.parse_args().feedback_md), ensure_ascii=False, indent=2))
