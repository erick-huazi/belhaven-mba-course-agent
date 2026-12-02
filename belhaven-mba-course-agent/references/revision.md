# 按教授评语核对同一作业的返修

适用于“替我看看这次是否真的改了”“回复教授前核实哪些修改可以说已经完成”。先保存评语对应的原提交稿和准备返交的最终稿，从同一作业的原始反馈逐项抄录教授评语。对建议的合理性、修改的质量及是否回应了教师本意，仍需读原题和相关段落。若只是起草一段感谢教授的回复，直接按教授原话回复即可。

## 最短可运行演练

在工作目录保存以下三个 UTF-8 文件。文件名分别是 `feedback.json`、`before.txt`、`after.txt`。

```json
{"course":"Practice MBA","assignment":"Cost case memo","source":"Instructor feedback, attempt 1","requests":[{"id":"R1","comment":"Offer an alternative explanation for the margin change."}]}
```

```text
The margin rose.
```

```text
The margin rose.
Unit cost may have fallen even if prices stayed flat.
```

从含 `SKILL.md` 的目录运行下列命令，将路径换成实际位置。把第一条命令打印的完整 JSON 以 UTF-8 保存为 `map.json`。模板会记录题单、前稿和后稿的三个 SHA-256。将模板的 `changes` 数组替换成示例所示，保留其余字段。

```sh
python -X utf8 scripts/check_revision.py feedback.json --template-for before.txt after.txt
```

```json
[{"id":"R1","action":"add","after":"Unit cost may have fallen even if prices stayed flat."}]
```

```sh
python -X utf8 scripts/check_revision.py feedback.json map.json before.txt after.txt
```

该例会返回 `text_changes_observed`，并在 R1 展示 `added`、后稿原句和行号。可对着该段复核后再写“我补充了单位成本变化这一替代解释”。如果原稿已有该句，结果会是 `already_present`；若程度或因果推断依旧过强，继续修改作答。

## 为每条评语选择一种核查

| action | 输入 | 可以核实的变化 |
|---|---|---|
| `add` | `after` 写后稿中新增的一段原话 | 在前稿可读正文中查无此段，在后稿唯一命中 |
| `remove` | `before` 写原稿删掉的一段原话 | 原稿唯一命中，后稿可读正文中查无此段 |
| `replace` | `before`、`after` 分别写实际替换前后的短句 | 两个摘录在各自版本唯一，另一稿无该摘录，并落在同一处连续行替换区 |
| `manual` | 仅写 `id`、`action` | 记录有待人工判断的排版、论证或解释性回应 |

摘录应包含足够上下文，能在所属版本中唯一定位。若教授要求在原话之后加一句，而原话仍被保留，可以按 `add` 核对新句。保留教师的每一条评语，包括暂未修改、需要解释或基于具体理由保留原文的项目；没有对应记录的评语会显示 `unmapped`。若修订同时移动了段落，行级差异可能拆成两个区域，`different_change_regions` 提醒审阅者查看上下文。一个长段落内的两个改动可能位于同一行替换区，仍要核对两处内容是否确实对应。

支持 UTF-8 TXT 和 Markdown、DOCX 的主体段落和表格，以及带文字层的 PDF。DOCX 的正文按显示插入、略去删除的文本视图提取；附注、页眉页脚、字段和排版应查看最终渲染，交付件中的修订痕迹可用[Word 审阅检查](docx-review.md)核实。PDF 的位置使用物理页，带图片或缺少可读文字时保留 `ambiguous_or_unreadable` 等结果。适用原先的[题目覆盖定位规则](requirements.md)。书目与对应句子应按实际印刷页和来源另行确认。

`stale_bindings` 会列出哪个文件指纹发生变化，包括对调两稿、误取其他作业的已记录版本、教师评语清单更新。模板生成前应从作业页和已知提交记录核对课程、作业、尝试和文件，模板只固定所选字节。只有一句论文片段已发生变化，也不能代替对整条评语是否得到恰当回应的判断。结果中的 `semantic_quality` 保留为 `not_assessed`。退出码为 0（所列文字变化均已观察到）、1（有待核项）、2（输入无效）。

只有聊天功能时，提供教师原话以及修改前后的对应段落。助手可逐项给出“已看到的具体变化、仍缺的修改、能写进回复教授的话”。没有看到原稿时只描述新版目前写了什么。

## 机制与来源

`responding-to-reviewers` 用独立评论编号、可核实的改动和回复之间的对应建立逐条记录。本功能保留可以回到两版原文的改变证据，省去期刊决定和投稿信流程。[变更台账](https://github.com/akontadakis/paper-skills/blob/d6e6238e256353b92d290af70135fe74c1412138/responding-to-reviewers/references/change-ledger-file.md)

实现调用标准库 `difflib.SequenceMatcher.get_opcodes()` 识别对应的连续行差异，并复用现有的[原文查找](citations.md)及稿件指纹；运行核心功能只需本地 Python。PDF 文本提取沿用便携包已有的可选引擎。[CPython 差异算法实现](https://github.com/python/cpython/blob/5dbe2ac850b7b180685ed6008d5b9d459fd4934f/Lib/difflib.py#L492-L545)
