"""Write a student's local Markdown review after the draft evidence check."""
from collections import defaultdict
from html import escape
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from render_course_pdf import publish_new


EVIDENCE_MESSAGES = {
    "reviewed_draft_changed": "定稿与审阅记录中的版本不同，需重新核对原句。",
    "draft_passage_not_found": "在定稿中未找到所引原句。",
    "draft_passage_ambiguous": "原句出现多次，补充紧邻的上文或下文。",
    "draft_passage_visual_review": "请打开对应页面，目视复核图片或扫描内容。",
    "draft_passage_unmapped": "尚未提供可在定稿定位的引句。",
    "draft_passage_different_file": "证据指向另一个文件，需核对实际定稿。",
}


def plain(value):
    text = escape(" ".join(str(value).split()), quote=False)
    return re.sub(r"([\\`*_\[\]~|])", r"\\\1", text)


def number(value):
    return str(value).removesuffix(".0")


def interval(bounds):
    left = "[" if bounds["lower_inclusive"] else "("
    right = "]" if bounds["upper_inclusive"] else ")"
    return f'{left}{number(bounds["lower"])}, {number(bounds["upper"])}{right}'


def feedback_text(report):
    draft = report["draft"]
    lines = ["# 作业定稿自评", "", f'核对文件为 {plain(draft["file"])}。']
    if report.get("aggregate") is not None:
        total = report["aggregate"]
        lines += ["", f'自评总分为 **{number(total["earned_points"])} / {number(total["maximum_weight"])}**。']
    elif report.get("possible_points") is not None:
        bounds = report["possible_points"]
        lines += ["", f'依已核档位，合计可取 **{interval(bounds)}**，满分 {bounds["maximum"]}。'
                  "方括号包含端点，圆括号排除端点。具体总分待确定。"]
    else:
        lines += ["", "总分待核。请复查下列评分项及对应稿件。"]

    passages = defaultdict(list)
    for item in draft["passages"]:
        passages[item["id"]].append(item)
    for row in report.get("criteria", []):
        lines += ["", f'## {plain(row["description"])}（{plain(row["id"])}）', ""]
        if row.get("draft_evidence_status") != "located":
            lines.append("该项的定稿依据仍待核对。")
            if row["status"] in ("unknown", "not_assessed"):
                lines.append(plain(row["reason"]))
            for item in passages[row["id"]]:
                if item["status"] != "located" and item.get("quote"):
                    lines += ["", f'待复核的引句为“{plain(item["quote"])}”。']
            continue
        if row.get("rating"):
            lines.append(f'所选档位为 **{plain(row["rating"]["description"])}**。')
        if row["status"] == "assessed":
            lines.append(f'分项自评为 {number(row["earned_points"])} / {number(row["weight"])}。')
        elif row["status"] == "level_only":
            lines.append(f'该档的可取分值为 {interval(row["score_interval"])}。')
        lines += ["", plain(row["reason"])]
        for item in passages[row["id"]]:
            loc = item["location"]
            page = f'第 {loc["physical_page"]} 页，' if "physical_page" in loc else ""
            lines += ["", f'> {plain(item["quote"])}', "", f'见定稿{page}第 {loc["line"]} 行。']
        higher = row.get("next_level")
        if higher:
            lines += ["", f'上一档的要求为 **{plain(higher["description"])}**。']
            if higher.get("long_description"):
                lines.append(plain(higher["long_description"]))
        if row.get("revision_action"):
            lines += ["", "**建议修改**", "", plain(row["revision_action"])]

    problems = [issue for issue in report["issues"] if issue["code"] != "range_points_pending"]
    if problems:
        lines += ["", "## 待核项目", ""]
        for issue in problems:
            detail = EVIDENCE_MESSAGES.get(issue["code"]) or issue.get("detail") or issue["code"]
            lines.append(f'- {plain(issue.get("id", draft["file"]))} — {plain(detail)}')
    return "\n".join(lines) + "\n"


def write_feedback(report, destination):
    if destination.suffix.lower() != ".md":
        raise ValueError("--feedback-md requires a new .md file")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"choose a new Markdown file: {destination}")
    with TemporaryDirectory() as tmp:
        source = Path(tmp) / "review.md"
        source.write_text(feedback_text(report), encoding="utf-8")
        publish_new(source, destination)
