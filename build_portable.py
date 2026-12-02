"""Build the local skill ZIP and host-neutral prompt from the maintained skill folder."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
import os

OUT = Path(__file__).resolve().parent
NAME = "belhaven-mba-course-agent"
SKILL = OUT / NAME
PROMPT = "MBA课程助手-通用Agent指令.txt"
COPILOT = NAME + ".agent.md"
WORKBUDDY_DIR = OUT / "workbuddy"


def write_archive(path, members):
    with ZipFile(path, "w") as archive:
        for member, data in sorted(members.items()):
            info = ZipInfo(f"{NAME}/{member}")
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED)
    with ZipFile(path) as archive:
        if archive.testzip() or any(archive.read(f"{NAME}/{key}") != value
                                    for key, value in members.items()):
            raise ValueError(f"Archive validation failed: {path.name}")


def main():
    entry = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    begin = entry.index("你是贝翰文大学 MBA 课程助手。")
    end = entry.index("\n## 可选的本地工具", begin)
    prompt_text = entry[begin:end].strip().replace(
        "[Word 交付说明](references/assignment-delivery.md)",
        "同名 Skill 中的 Word 交付说明（references/assignment-delivery.md）"
    )
    prompt = (prompt_text + "\n").encode("utf-8")
    profile = (
        f"---\nname: {NAME}\n"
        "description: 贝翰文大学 MBA 课程助手，帮助核对作业、准备与审阅交稿、分别回复教授评语和核实提交回执。\n"
        "---\n\n" + prompt.decode("utf-8") +
        "\n如果本项目安装了同名 Skill，可按其 SKILL.md 选用对应检查工具；按当前宿主实际提供的文件、浏览器和课程连接能力工作。\n"
    ).encode("utf-8")
    members = {"AGENT.txt": prompt, "SKILL.md": entry.encode("utf-8"),
               f"integrations/copilot/{COPILOT}": profile}
    # Include explicitly selected fictional coursework only.
    for key in ("examples/workbuddy/assignment.json", "examples/workbuddy/brief.md",
                "examples/rubric/canvas.json", "examples/rubric/canvas-range.json",
                "examples/rubric/memo.txt", "examples/rubric/range-feedback.md"):
        path = SKILL / key
        if path.is_symlink() or not path.resolve().is_relative_to(SKILL.resolve()):
            raise ValueError(f"Example must be local: {key}")
        members[key] = path.read_bytes()
    for version in ("original", "missing", "revised"):
        suffixes = [".docx", ".pdf", "-plan.json"]
        if version != "original":
            suffixes.append("-items.json")
        for suffix in suffixes:
            key = "examples/length-review/" + version + suffix
            path = SKILL / key
            if path.is_symlink() or not path.resolve().is_relative_to(SKILL.resolve()):
                raise ValueError(f"Example must be local: {key}")
            members[key] = path.read_bytes()
    for pattern in ("scripts/*.py", "tests/test_*.py", "references/*.md", "references/*.json",
                    "references/export-difference-example.png"):
        for path in SKILL.glob(pattern):
            if path.is_symlink() or not path.resolve().is_relative_to(SKILL.resolve()):
                raise ValueError(f"Resource must be local: {path.name}")
            members[path.relative_to(SKILL).as_posix()] = path.read_bytes()
    with TemporaryDirectory(dir=OUT) as temp:
        work = Path(temp)
        archive = work / f"{NAME}.zip"
        write_archive(archive, members)
        wb_members = dict(members)
        wb_members["course-workflow.md"] = members["SKILL.md"]
        wb_members["SKILL.md"] = (WORKBUDDY_DIR / "SKILL.md").read_bytes()
        workbuddy = work / "workbuddy.zip"
        write_archive(workbuddy, wb_members)
        (work / PROMPT).write_bytes(prompt)
        (work / COPILOT).write_bytes(profile)
        os.replace(archive, OUT / archive.name)
        os.replace(workbuddy, WORKBUDDY_DIR / archive.name)
        os.replace(work / PROMPT, OUT / PROMPT)
        os.replace(work / COPILOT, OUT / COPILOT)
    print(f"{len(members)} files packaged in {NAME}.zip")
    print(f"{len(wb_members)} files packaged in workbuddy/{NAME}.zip")


if __name__ == "__main__":
    main()
