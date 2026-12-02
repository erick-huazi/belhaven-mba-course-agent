# 用教师原表校准作业自评

适用于每个评分项有独立最高分、各项相加得到总分的作业。先从当期官方评分表逐行抄录 ID（没有 ID 可依次编号）、原文名称及最高分，另存为 `teacher.json`。条件加分、倒扣制或多项择一的评分表需要按教师算法单独核对。独立保存教师原表或截图，用它核对抄录内容；工具不能识别一项从抄录和自评中同时遗漏的标准，原表列有总分时把它填入 `total_points` 以核对行分值和。

若当期原表含离散档位或已有 Canvas 原始评分表 JSON，可直接按[固定等级与定稿核验](rated-draft.md)操作。区间档可参考[区间得分与反馈](range-review.md)。以下短表仅用于演示。

```json
{
  "rubric": {
    "title": "Ethics case memo",
    "source": {
      "location": "rubric.txt",
      "detail": "Practice assignment, rubric section"
    }
  },
  "total_points": 15,
  "criteria": [
    {
      "id": "case",
      "description": "Use a specific case fact",
      "points": 5
    },
    {
      "id": "reasoning",
      "description": "Apply a course framework",
      "points": 10
    }
  ]
}
```

从技能目录生成与原表一一对应的待评记录。将第一个命令的输出以 UTF-8 保存为 `review.json`。

```sh
python -X utf8 scripts/grade_rubric.py --template --against teacher.json
python -X utf8 scripts/grade_rubric.py review.json --against teacher.json
```

审阅每行时填写 `judgment`。例如，某一段将事实与一条伦理义务联系起来，但仍未交代另一方承担的职责，可写成下面的记录。采用自己的判断并注明实际文件、页码和相关内容。

```json
{"status":"assessed","fraction":0.8,"reviewer":"Peer reviewer","reason":"Identifies the duty and connects it to the manager’s decision; the auditor’s distinct obligation needs evidence.","evidence":[{"location":"draft.pdf, p. 2, paragraph 3","detail":"The paragraph explains why the manager should disclose the conflict."}]}
```

- `ready`（退出码 0）表示提供的两份记录逐项匹配且审阅记录齐全。`aggregate.earned_points` 是自评得分，`maximum_weight` 是最高分。调换行序不会影响结果；用 ID 匹配，允许标准名称换行或空白差异。
- `needs_review`（退出码 1）保留问题代码。按 ID 核对缺项、重复、额外项、文字或分值变化。尚未审阅的项保留 `unknown` 或 `not_assessed` 及原因，真实零分则可填 `assessed` 与 `fraction: 0`。证据或评判记录不完整时总分为空。
- 退出码 2 表示输入或原表无效，如教师原表出现重复 ID、声明的总分与各行之和不符。先修正输入再执行。
- 若要绑定本地文件，在 `teacher.json` 的 `rubric.source` 中加入 `binding`（相对路径和 SHA-256），生成模板时加 `--evidence-root 工作目录`。自评表中每个已评条目的每条证据也需带绑定，复核时用同一参数。换稿后重新判断原证据能否支撑各项分数；工具仅核对文件字节、记录结构和数字。

旧版未带 `--against` 的评审文件仍可按原命令运行。处理正式评分表时优先使用独立原表，始终标注结果为作业自评。仅有聊天功能时也可逐行对照两张表，列出缺口后再决定能否给出总评。

## 把核查结果填回评分表

使用 3.0 的工具为教师评分项收集证据时，可按以下方式填写自评记录。工具输出或截图的位置填在对应行的 `judgment.evidence`，注明它能证明的范围。

| 当期教师评分项 | 可用证据 | 审阅者仍需判断 |
|---|---|---|
| 遵守两页限长 | [最终 PDF 的正文起止页](page-limit.md) | 封面、表格和参考文献如何计入，以本次要求为准 |
| 证据与案例分析 | [原句、来源版本以及前后文](citations.md) | 这段证据能否支持所述事实或动机，课程框架如何影响结论 |
| APA 引用与格式 | [来源键双向核对](citations.md)与[作者、年份和版次差异](metadata.md) | 排版、标点、作者与年份的实际呈现及重复来源 |
| 讨论参与 | [首帖与不同同学回复记录](discussion.md) | 达到发帖次数后，回复是否实质回应同学观点 |

例如教师要求两页且正文实际占三页，可明确记一条篇幅差异。扣多少分由该行的教师标准决定；缺少细则时给出修改要求和待评状态。只有在记录绑定到最终稿且已有人完成判断时，再填写该行自评分。

## 上游依据

PrairieLearn 将 rubric 条目说明与分值配对，并区分变更对已有评分的影响。这里采用独立原表与复核机制，按本课程的正向满分制自评。[官方手册](https://github.com/PrairieLearn/PrairieLearn/blob/1042fabf09a8a008bad693f51cacb0397e5ff537/docs/manualGrading/index.md) · [分项许可](https://github.com/PrairieLearn/PrairieLearn/blob/1042fabf09a8a008bad693f51cacb0397e5ff537/LICENSE)

Inspect AI 允许评分保留解释，并为无法评分的结果记录原因。这里以可读原因和问题代码表达缺证状态，方便人工修正。两个项目的设计均以 Python 标准库独立实现。[官方评分模型](https://github.com/UKGovernmentBEIS/inspect_ai/blob/201f804a4a7ab5b08efd18a4fbf03e4ce3f28309/src/inspect_ai/scorer/_metric.py) · [MIT 许可](https://github.com/UKGovernmentBEIS/inspect_ai/blob/201f804a4a7ab5b08efd18a4fbf03e4ce3f28309/LICENSE)
