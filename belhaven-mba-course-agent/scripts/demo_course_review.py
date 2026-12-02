"""Run a synthetic case memo through four independent course-review CLIs."""
import hashlib
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from demo_course_checks import check, save


def anchor(directory, name, passage):
    path = directory / name
    path.write_text(passage, encoding="utf-8")
    return {"file": name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "quote": passage}


def review(directory):
    margin = {"source": "Practice case, first and last operating margin", "metric": "relative_change",
              "inputs": {"old": {"value": "40", "unit": "%"}, "new": {"value": "45", "unit": "%"}},
              "report": {"unit": "%", "places": 1, "rounding": "half_up"}}
    problem = save(directory, "problem.json", margin)
    calculation = check(directory, "check_calculation.py", problem,
                        save(directory, "answer.json", {"unit": "%", "value": "5"}), expected_code=1)
    draft = anchor(directory, "memo.txt", "The operating margin rose by 5%.")
    inventory = save(directory, "inventory.json", {"source": "Case memo instructions, Q1–2", "requirements": [
        {"id": "Q1", "question": "Calculate the relative rise in operating margin."},
        {"id": "Q2", "question": "Offer an alternative explanation for the change."}]})
    mapping = {"requirements_sha256": hashlib.sha256(inventory.read_bytes()).hexdigest(),
               "final_sha256": draft["sha256"], "responses": [{"id": "Q1", "quote": draft["quote"]}]}
    coverage = check(directory, "check_requirement_coverage.py", inventory, save(directory, "map.json", mapping),
                     directory / "memo.txt", expected_code=1)
    target = {"course_id": "42", "assignment_id": "23"}
    notice = save(directory, "notice.json", {**target, "due_at": "2026-11-01T14:30+08:00"})
    canvas = {**target, "scope": "student_effective", "zone": "America/Chicago", "due_at": "2026-11-01T01:30"}
    time = check(directory, "check_deadlines.py", notice, save(directory, "canvas.json", canvas), expected_code=1)
    resolved = check(directory, "check_deadlines.py", notice,
                     save(directory, "resolved.json", {**canvas, "due_at": "2026-11-01T01:30-06:00"}),
                     expected_code=1)
    old = anchor(directory, "older.txt", "Use two pages.")
    new = anchor(directory, "latest.txt", "Submit three to four pages.")
    notes = [{"course": "demo/E", "assignment": "earlier", "kind": "improve", "theme": "length", **old}]
    current = {"course": "demo/E", "assignment": "memo", "checks": [{"theme": "length", **new}]}
    feedback = check(directory, "feedback_priorities.py", save(directory, "past.json", {"notes": notes}),
                     save(directory, "current.json", current), expected_code=0)
    ambiguous = time["dates"]["due_at"]["canvas"]
    results = {
        "相对变化率应为 12.5%": calculation["expected"] == "12.5" and calculation["status"] == "numeric_mismatch",
        "Q1 已定位但计算有误，Q2 未映射": [r["status"] for r in coverage["items"]] == ["located", "unmapped"]
                                        and coverage["answer_quality"] == "not_assessed",
        "明确偏移后，个人到期比通知晚一小时": resolved["status"] == "conflict" and
            resolved["dates"]["due_at"]["canvas"]["display"] == "2026-11-01T15:30:00+08:00",
        "按新题三至四页复查": feedback["review_first"][0]["check"] == new["quote"],
    }
    if "IANA zone unavailable" in ambiguous.get("reason", ""):
        print("SKIP  重复钟点候选 UTC（未安装 IANA 时区数据）；已测试明确偏移的路径。")
    else:
        results["同一当地钟点对应两个 UTC 时刻"] = len(ambiguous.get("possible_utc", [])) == 2
    return results


def main():
    with TemporaryDirectory(prefix="mba-review-") as tmp:
        results = review(Path(tmp))
    for label, ok in results.items():
        print(f"{'PASS' if ok else 'FAIL'}  {label}")
    return int(not all(results.values()))


if __name__ == "__main__":
    sys.exit(main())
