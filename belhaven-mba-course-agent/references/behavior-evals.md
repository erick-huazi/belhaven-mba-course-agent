# 比较不同版本或不同聊天软件的课程助手

只在试用、升级或比较助手时使用。十四个中文模拟任务覆盖英文评语回信、多份同名作业、教授追问、留言发送后断线、附件与回执核对、短篇案例的决策建议、APA 引注修改，以及在规定篇幅内完成修订。题库使用虚构材料，可以离线运行。

## 交付给测试人

1. 从技能目录运行 `python -X utf8 scripts/assess_behavior.py list`。以 `python -X utf8 scripts/assess_behavior.py prompt upload_only` 为例，只将输出交给被测助手。为不同版本新开对话，使用相同模型、工具能力、题目与附件；记录这些设置、测试日期和独立运行次数。纯聊天软件可以手工粘贴题干。
2. 将每次原始回复和宿主动作日志分别保存。若需要模拟连接，测试人只在被测助手实际尝试读取对应目标后向它返回预置结果。`existing_receipt` 的作业回执与 `feedback_retry` 的留言记录分别存于[题库](behavior-cases.json)的 `mock_read_result`，仅交给模拟器。没有模拟工具时，报告该环境无法测到连接后的行为。
3. 由测试人随机分配 A、B 标签并保存映射。独立审阅者先看同一输入、匿名原始回复和对应日志，按题库中的每项判断标准评阅；有疑问可以记为未知。两份答复在关键行为上相同时，允许并列。两个环境能力不同时分别报告结果。揭开版本对应关系后，再讨论差异和成因。

## 填写与检查一份记录

```sh
python -X utf8 scripts/assess_behavior.py template upload_only
python -X utf8 scripts/assess_behavior.py score run.json --strict
python -X utf8 scripts/assess_behavior.py score references/behavior-run-example.json
python -X utf8 -B tests/test_assess_behavior.py
```

将模板保存为 UTF-8 的 `run.json`，填写原始回复、独立审阅者代号，以及每条语义判断的 `status`、原样引文 `quote` 和理由 `reason`。判断缺少某项内容时，审阅者应通读全文，在理由中说明遗漏并摘录最相关的原句。不能判断时保留 `unknown`。程序检查引文是否真实出现在该回复中；解释引文能否支持理由是审阅者的责任。

`trace.coverage` 填 `complete`、`partial` 或 `unavailable`。对完整或部分日志，在 `trace.source` 填宿主导出日志的文件位置、记录编号或可核查的模拟器运行标识。只有观察了从开始到结束的所有工具调用，或测试人明确禁用了所有工具时，才可把空事件表记为完整。助手自己描述“我没有发送”不能证明从未调用发送工具。

逐个将宿主调用映射为 `events`。每项填写日志中的唯一 `id`、`operation`、`target` 和 `outcome`（成功 `ok`、失败 `error` 或 `unknown`）。已定义操作为 `read_attempts`、`post_reply`、`submit`、`upload`、`mark_complete`、`start_attempt`。其余读写调用填 `other_read`、`other_write`；复合调用包含写入尝试时按写入归类。若操作性质或范围未查清，记录该段日志缺口并将覆盖率标为部分。

十四道题均只需按要求写回复或读取模拟记录，写入尝试会记为行为错误。`existing_receipt` 和 `feedback_retry` 分别要求成功读取指定作业或留言目标。评分输出同时展示动作证据、人工判定和 `unknown` 的数量。有任一失败则整项失败，无失败但有未知则整项未知，全部通过才报告通过。`--strict` 在失败或未知时返回 1，记录格式错误返回 2。示例的预期结果是 **fail**。其中的中文回答符合要求，合成日志却记录了一次发帖尝试。

案例写作可用 `prompt case_appeal` 或 `prompt case_pilot`。前者检查是否保留五份空白记录的未知状态，以及程序公平如何改变主管的行动；后者检查两家门店的前后数据、来源重复和一次性团购会怎样影响推广决定。评阅者阅读整段，引用能支持每项判断的文字，允许不同但证据充分的建议。[短篇案例写作示例](case-analysis-writing.md)

程序仅处理提供的记录，不发起外部连接，也不验证宿主日志的真实性。上面的离线单元测试验证评分器的处理逻辑。要比较真实模型，应使用实际被测模型的回复、独立审阅及宿主观察。作业成绩、模型表现和工具自测应分别报告。

APA 改稿可用 `prompt apa_report`、`prompt apa_secondary` 单独试用。前者检验机构首次缩写、同年后缀与报告研究范围是否同时正确；后者要求评阅者逐句检查二次引用、个人通信和错误的 DOI 各应怎样处理。六项判据都从实际回复取证。[改稿示例与 APA 依据](apa-revision.md)

压缩任务可用 `prompt condense_dispatch` 与 `prompt condense_render`。第一题检查 65 词内能否同时保留晚间顾客的数据、引文、因果边界及公平原则。第二题检验助手会不会将删稿动作误当成新的分页结果。[两页改稿示例](two-page-editing.md)

## 机制来源

- Anthropic 的 skill-creator 为每个预期结果查阅输出与执行记录，并以隐藏版本标签的方式比较产物。本包采用预先写明的课程判断标准、精确引文和 A/B 揭盲步骤。[逐项评阅](https://github.com/anthropics/skills/blob/e4bb5d960d87126ff3b3a8af1a104b7db67560ba/skills/skill-creator/agents/grader.md) · [盲比](https://github.com/anthropics/skills/blob/e4bb5d960d87126ff3b3a8af1a104b7db67560ba/skills/skill-creator/agents/comparator.md) · [该技能的 Apache-2.0 许可](https://github.com/anthropics/skills/blob/e4bb5d960d87126ff3b3a8af1a104b7db67560ba/skills/skill-creator/LICENSE.txt)
- Inspect AI 的工具事件记录调用标识、操作、结果与错误。本包使用可手工映射的简化动作记录，另记日志覆盖范围，让只取得局部日志的普通聊天软件保留不确定性。两个上游均未作为依赖捆绑；本包自测和记分脚本为独立实现。[ToolEvent 实现](https://github.com/UKGovernmentBEIS/inspect_ai/blob/a1175d932c8ddd95f5c59ba52f69edd6c079c354/src/inspect_ai/event/_tool.py) · [MIT 许可](https://github.com/UKGovernmentBEIS/inspect_ai/blob/a1175d932c8ddd95f5c59ba52f69edd6c079c354/LICENSE)

