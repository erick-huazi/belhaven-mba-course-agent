# 本地账本、评分与验证工具

本页的账本、评分与流程工具使用 Python 3.10+ 标准库。PDF 自动核查另用本地可选引擎，依赖与演练见[拟交 PDF 核查](pdf-final-review.md)，正文计数规则见[页数检查](page-limit.md)。以下命令从含有 `SKILL.md` 的技能目录运行。若系统的 Python 命令是 `python3` 或 `py -3`，替换命令开头的 `python` 即可。工具直接读取本地文件，无需账户或联网。

如果学生交给你的是多条教授评语，可以直接用[评语与草稿核对示例](feedback-workflow.md)。它能按作业输出可复制的正文，并可选核对某些评语的发送记录。

## 从空目录到作业核验

压缩篇幅可打开[随包的三份实测例稿](length-review.md)，用 `review_final.py` 同时核对页数和关键判断。

对作者年份、机构简称、对应书目与可能指错作品的 DOI，可运行 `python -X utf8 scripts/review_apa.py "paper.docx" --summary`。[APA 核对指引与示例](apa-audit.md)

案例写作与交稿可从[案例审阅演练](case-review.md)进入。执行 `python -X utf8 scripts/demo_case_analysis.py` 可复现两版结论；`scripts/check_case_rates.py` 的[分组率示例](case-rate-comparison.md)给出独立复算和写入正文的表达。

以下为离线演练。`DEMO101`、课程 ID 42 与作业 ID 23 都是虚构示例。正式使用时，把 `demo-project` 换为技能目录以外的课程工作目录，从当前 Canvas 页面填写课程、作业和网址。

```sh
python -X utf8 scripts/init_week.py --project-root demo-project --term demo-term --unit 1 --courses DEMO101
python -X utf8 -c "from pathlib import Path; Path('demo-project/outputs/demo-term/unit1/final/practice.txt').write_bytes(b'practice')"
python -X utf8 scripts/fingerprint_artifact.py demo-project/outputs/demo-term/unit1/final/practice.txt
```

第一条命令输出账本路径。对同一学期、单元、课程集合和时区重跑会保留现有记录。第二条命令仅用于创建具有已知内容的演练附件。打开账本 `demo-project/outputs/demo-term/unit1/agent_state.json`，将下列对象加入顶层 `tasks` 数组，再保存为 UTF-8。实际文件请用上一步输出的 SHA-256。文件位置从账本目录开始，跨设备请使用相对路径和正斜杠。

```json
{
  "course": "DEMO101",
  "course_id": "42",
  "assignment_id": "23",
  "url": "https://belhaven.instructure.com/courses/42/assignments/23",
  "name": "Practice memo",
  "file": "final/practice.txt",
  "sha256": "ada750e3f8464e9e1fd6a882b1a3b46cad39a1876c3fb7b85abe47a887c977fb",
  "submitted": false
}
```

```sh
python -X utf8 scripts/audit_current_state.py demo-project/outputs/demo-term/unit1/agent_state.json --json
python -X utf8 scripts/assess_local_task.py demo-project/outputs/demo-term/unit1/agent_state.json --course-id 42 --assignment-id 23
```

示例应得到空的 `errors` 列表，单项评估结果为 `needs_review`，因为练习只提供了一份本地文件。空账本可以随时初始化。正式作业已有文件及哈希时再进行这项文件核验；未查看提交状态时可暂留空值，核验会报告资料不全。工具仅识别贝翰文 Canvas 的 `/courses/…/assignments/…` 文件作业入口。考试与在线讨论可在课程记录中按实际网址独立保存。

实查已提交后，将该项 `submitted` 更新为 `true`，填写 `canvas_submitted_at_raw`（网页原文）、`uploaded_file_name_verified`、`submission_receipt` 及 `submission_receipt_sha256`。回执可填截图的相对路径；此时程序仅核对文件及哈希，截图内容由人或具备看图能力的助手核验。有页面原文时，可将其存为 UTF-8 文本用作回执，再用 `submission_screenshot`、`submission_screenshot_sha256` 单独登记截图。保存截图前检查画面，保留课程、作业、状态与时间。针对已有提交得到的 `blocked` 表示应避免重复提交。

## 作业辅助评分

核对多问作业时，可先用[题目与最终稿对照](requirements.md)确定每个回应的位置，再把实际段落填入教师评分表。遇到数字，通过[独立复算](calculations.md)核对数值和单位。先把漏项或算错的具体位置报告给学生，扣分幅度仍回到教师原表判断。

```sh
python -X utf8 scripts/grade_rubric.py --template
python -X utf8 scripts/grade_rubric.py review.json
```

第一条输出模板。将它单独存为 UTF-8 的 `review.json`，替换成教师发布的完整评分标准、分值和出处。逐项写出审阅者、理由和可定位的证据，`fraction` 填 0 至 1。证据不足的项目填 `unknown` 和原因，保留空缺时工具会暂缓计算总评。输出供人工审阅。若要检查来源及稿件版本，在 `rubric.source` 及每条已评项目的证据中增加 `binding`（含相对路径 `path` 和实际 `sha256`），然后运行 `python -X utf8 scripts/grade_rubric.py review.json --evidence-root .`。

## 核查助手的办事过程

```sh
python -X utf8 scripts/evaluate_agent_run.py references/workflow-example.json
python -X utf8 scripts/run_synthetic_regression.py
```

第一个命令演示已核对课程、尚缺回执时的 `needs_review` 结果。可复制 [示例](workflow-example.json) 填入本次证据；工具分别报告必须核查的项目和可选检查的覆盖率。第二个命令会在系统临时目录中运行七个合成案例，验证入口错配、文件哈希变化、缺少回执、重复记录等情况。

`assess_local_task.py` 与 `evaluate_agent_run.py` 成功输出报告时返回 0，应另读报告中的 `workflow_decision`。`audit_current_state.py` 在发现一致性错误时返回 1。现场提交状态、教师正式成绩以及执行授权均以各自的原始来源为准。
