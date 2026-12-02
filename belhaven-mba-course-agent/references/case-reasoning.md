# 判断案例材料到底支持什么

当学生问“这段案例分析站得住吗”，先从拟交正文选出一句重要判断，读完它依赖的出处及上下文。把关键主张改写成能单独判断的句子。例如“董事会批准新制度，制度减少了违规”同时涉及一个决定和一个效果，两个问题需要分别找证据。草稿中原有的限定词、期间、对象和单位要随主张保留。

## 一个判断怎样写进论文

假设董事会记录说“本月批准独立审批”，现场抽查说“第二部门仍可自行批准采购”。如果学生写“两个部门都已实施独立审批”，第一份记录能确定批准日期，第二份对全面实施的说法提供了反证。审稿人可以建议直接改成“董事会本月批准了新制度。抽查时，第二部门仍保留自行批准采购的权限。”

如果题目还要求用课程框架分析，下一句可以写“按职责分离原则，采购人与审批人应能相互制约。我会先查第二部门的审批权限和实际订单，确认哪一步仍允许同一人完成。”读者由此知道课程原则如何影响一个具体决定。若案例没有说明采购经理的动机，就把动机作为待验证解释，并指出什么记录能帮助判断。在只有两页的作业中，可用这样一两句推理替换对理论定义的重复叙述。

## 需要留存审阅记录时

按照[来源定位说明](claim-sources.md)生成当前正文及独立来源的报告，保存为 `anchors.json`。先读报告中的原句、前后文及来源。第一条命令生成空模板；在 `review.json` 里补好判断后，再运行第二条命令。保留程序生成的主张 ID、证据 ID 和完整 `binding_sha256`。

```sh
python -X utf8 -B scripts/review_case_reasoning.py anchors.json --template --output review.json
python -X utf8 -B scripts/review_case_reasoning.py anchors.json review.json --output findings.json
```

在 `reviewer` 写明这次的审阅者，例如“学生自评”或“课程助手审阅”。每条 `readings` 对应原报告中该主张的一处摘录。同一份来源可以有多处摘录，每处都有自己的 ID。标出实际读出的作用，允许和最初选材时估计的作用不同。

`--output` 直接写 UTF-8，适用于 Windows PowerShell 5.1；省略时在终端显示 JSON。输出路径与本次读取的输入文件相同会报错。新建模板可选新的文件名，便于保留已填写的旧版记录。

| 单条材料的 `stance` | 怎样使用 |
|---|---|
| `support` | 材料直接支持主张中的关键断言。 |
| `limit` | 材料支持其中一部分，但对象、范围、单位或因果力度更窄。 |
| `contradict` | 材料就同一件事给出相反信息；注意期间及对象是否可比。 |
| `background` | 能交代背景，该摘录本身不足以佐证或推翻这个断言。 |
| `unresolved` 或 `unassessed` | 仍待阅读或无法判断，保留审阅缺口。 |

以下是可填入一条已有模板记录的内容。保留模板原有的 `id` 和指纹，证据编号按自己的报告填写。只有涉及课程框架时才需要 `framework`。其中 `criterion` 写用哪个判断标准，`decision` 写据此怎样处理当前案例，`stakeholder`、`tradeoff` 可按题意补充。它们是审阅者的说明，最终稿里实际写了哪些句子仍以正文为准。

```json
{
  "verdict": "contradicted",
  "reason": "部门二仍能自行批准。董事会表决只确定了授权日期，不能证明两个部门都已落实。",
  "readings": [
    {"evidence_id":"E1","stance":"background","note":"董事会批准政策。"},
    {"evidence_id":"E2","stance":"contradict","note":"抽查记录直接描述第二部门的现行权限。"}
  ],
  "revision": "交代批准与实施的时间差，删去两个部门均已落实的表述。",
  "framework": {
    "criterion": "职责分离要求采购与审批可相互制约。",
    "decision": "核对第二部门的角色权限与已批准采购单。",
    "stakeholder": "采购人员、审批人及承担资金风险的公司。"
  }
}
```

综合结论 `verdict` 可为 `supported`、`partial`、`contradicted`、`insufficient`。其中 `insufficient` 表示审阅者读过所列材料，仍不足以判定。它不同于某份来源尚未取得或从未审阅。理由 `reason` 写出材料和结论之间最关键的一步；如有竞争解释，可在 `competing_explanation` 中说明，并指出需要何种证据来区分。若材料同时有支持和反证，或判断充分支持但有来源限制了范围，用 `reconciliation` 解释时期、覆盖范围、直接证据及冲突取舍。程序能检查这条解释是否填写，解释在学理上是否成立还需读原文。

## 怎样解释结果

- `assessed` 表示所列主张的审阅记录符合检查条件。即使一条主张被判为 `contradicted`，也可以是一条完成的审阅记录。按每条 `verdict` 决定该补证、限定措辞还是改写。这里没有自动评分模型，也不会折算成教师分数。
- `needs_review` 会标明受影响的主张及原因。例如 `source_unverified:E2` 表示 E2 的原文或版本未核实，`review_binding_changed` 表示这条审阅依据的草稿或材料已变化。失效行保留可读的 `recorded_verdict`，当前有效 `verdict` 回到 `unassessed`；其他仍可核对的行单列。缺少或重复的行也会列出。
- 要核对换稿、换教材或新证据，应先对实际文件重新生成定位报告。离线审阅工具读取的是所提供的报告；保留的旧报告不能检测它生成以后原文件发生的变化。换稿后所有依赖旧稿的结论待核；单个来源变化只影响引用它的主张。
- 审阅覆盖范围取决于最初选入的主张和来源。可再通读整篇论文检查漏掉的主张、独立反证以及评分标准要求。教师的评分项和分值通过[评分表核对](rubric-alignment.md)处理。

命令行退出 0 表示成功生成模板或审阅记录齐全，退出 1 表示有待核项，退出 2 表示输入格式错误。只有聊天功能的宿主可直接使用本页前半部分的做法，给学生具体修订意见。

## 设计依据

K-Dense 的 Scientific Critical Thinking 从问题类型、比较对象和观察结果出发，要求说明证据局限及可行的修正。这里将这个方法用在经营和伦理决策中，保留人工判断。Anthropic 的 Knowledge Synthesis 促使审阅者呈现来源分歧并交代判断依据，因此多份相反材料不会按多数表决自动定论。[K-Dense Scientific Critical Thinking](https://github.com/K-Dense-AI/scientific-agent-skills/blob/a92663a0214b3b9fa1ba6b958284ffd919c00a0c/skills/scientific-critical-thinking/SKILL.md#L27-L44) · [Anthropic Knowledge Synthesis](https://github.com/anthropics/knowledge-work-plugins/blob/2d6f7e22dd25593f0f748010430ef86f19659735/enterprise-search/skills/knowledge-synthesis/SKILL.md)
