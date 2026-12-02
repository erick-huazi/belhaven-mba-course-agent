# 8.0 GitHub 候选评分与案例实测

MBA624 教授曾指出，论文对 WorldCom 材料掌握得好，但需要把具体事例同课上的伦理框架联系得更紧，还要遵守两页上限。本轮选择能让作者核实一句话、压缩论证并据此改写的工具。检索及实施日期为 2026-11-27。各链接固定到实际查阅的上游版本。

## 九个候选

沿用 [7.0 的选型口径](github-selection-v7.md)。四栏依次为任务契合度、依据可核性、跨软件可移植性、落地成本（越省力分越高），每栏 1–5 分。总分等于各栏依次乘 8、5、4、3 后相加，满分 100。这是面向 MBA 助手的工程判断。每个候选对应一个具体 Skill 或项目；同一仓库中的两项 Skill 分别列出。

| 候选与维护方原文 | 契合 | 可核 | 移植 | 成本 | 总分 | 具体取舍 |
|---|---:|---:|---:|---:|---:|---|
| [AllenAI · SciFact](https://github.com/allenai/scifact/blob/a0d6b7f559a24bd6e8890eaa9c0dafc79cfe2cc6/doc/data.md) | 5 | 5 | 5 | 4 | 97 | 用主张、来源和支撑句的关系建立证据清单；支持、反驳和缺少证据分别记录。引入课程常见的“部分支持”。 |
| [K-Dense · Scientific Critical Thinking](https://github.com/K-Dense-AI/scientific-agent-skills/blob/a92663a0214b3b9fa1ba6b958284ffd919c00a0c/skills/scientific-critical-thinking/SKILL.md#L27-L44) | 5 | 4 | 5 | 5 | 95 | 写出能改变管理决定的混杂因素；将实际证据和解释分开评阅，记录理由、建议和影响的对象。 |
| [Anthropic · Knowledge Synthesis](https://github.com/anthropics/knowledge-work-plugins/blob/2d6f7e22dd25593f0f748010430ef86f19659735/enterprise-search/skills/knowledge-synthesis/SKILL.md) | 5 | 4 | 5 | 5 | 95 | 把相反证据并排给评阅者。结论保留某一来源时，解释不同来源在范围或口径上的差异。 |
| [Fairlearn · Assessment](https://github.com/fairlearn/fairlearn/blob/204c4279c584ad94afa731960b27cc2b92430432/docs/user_guide/assessment/common_fairness_metrics.rst#L116-L132) | 5 | 5 | 4 | 4 | 93 | 用组内、总体方向相反的情形检验课程案例。只需独立的 CSV，不需安装模型库。 |
| [K-Dense · Hypothesis Generation](https://github.com/K-Dense-AI/claude-scientific-writer/blob/529b9f73ab4b48925027145800d7b49e96ccfd3c/skills/hypothesis-generation/SKILL.md) | 4 | 4 | 5 | 5 | 87 | 在短篇管理建议中给出竞争解释和能区分它们的下一份记录。 |
| [Anthropic · Synthesize Research](https://github.com/anthropics/knowledge-work-plugins/blob/2d6f7e22dd25593f0f748010430ef86f19659735/product-management/skills/synthesize-research/SKILL.md) | 4 | 4 | 5 | 5 | 87 | 改写时追问“观察的是哪批人、哪个时期”；分开制度承诺、访谈和执行记录，并落到经理下一步行动。 |
| [FActScore](https://github.com/shmsw25/FActScore/blob/8a3a5c5b7f21ae6c11b8b4af8b5839980a58eac7/README.md) | 4 | 5 | 4 | 4 | 85 | 借鉴把复合句拆成可核主张。来源与评阅者保留在报告中；工具不据此估计全文正确率。 |
| [heaven · Direct Standardization](https://github.com/tagteam/heaven/blob/7fc4ebe3086694383340916afdfb435d7cb7ab07/R/standardize.rate.R#L116-L130) | 4 | 5 | 4 | 4 | 85 | 借鉴固定参照总体权重比较不同期间。针对商科比例用精确分数重算组内变化和构成余项，写明所用参照期。 |
| [Stanford OVAL · STORM](https://github.com/stanford-oval/storm/blob/ff1d26972a76f2a11401642cf9fd16276c59c7ca/README.md) | 3 | 4 | 3 | 2 | 62 | 多视角提问可启发讨论。本次材料由教师指定，两页内可用一个决策和一个替代解释作答，未引入该项目的在线长文生成流程。 |

上述八项方法已嵌入课程指令、离线程序、改稿示例或行为评测。本包分发本项目编写的实现和合成材料，运行其案例流程无需安装上述仓库或配置其云服务。

## 用同一份稿子检验两种问题

虚构原稿断言两个队列都变差，同时把全站下降归因于当天上线的排班系统。新工具能够准确找到这两句及其对应周报摘录。进一步阅读却能发现两个队列准时率都上升 5 个百分点。改前全站 65/100，改后 40/100。把组别权重固定在改前，改后应为 70%；观察到的总体变化 −25 个百分点可拆成组内 +5、构成余项 −30 个百分点。周报还显示同期修改了分流规则。计数反驳第一句话；审阅者说明第二句的因果证据不足。修订稿改写这两项判断，保留全站下降，补上经理要查的记录。两份稿子均通过独立的引文位置匹配；只有修订稿通过此示例所选的实质审阅。该结果代表一次可复现实验。[复跑两个版本](case-review.md)

## 独立试用

另一会话只拿到新题、实际 Skill 路径和分组计算工具的文件名。四组计数是城市准时 72/80 → 19/20，乡村 8/20 → 40/80。稿子声称“各队都退步”。试用者从临时 CSV 实际运行命令，读到 `claim_conflicts_with_counts`。它独立复算全体 80% → 59%，城市 90% → 95%，乡村 40% → 50%。固定改前城市与乡村 80:20 的权重，改后为 86%，组内 +6、构成余项 −27 个百分点。试用者建议董事会兼顾乡村用户的等待体验，先固定路由规则，在可比班次记录到达时队列长度和实际等待时间，再决定是否撤回系统。试用还发现工具在原首页难以找到，已把入口补到 Skill 首页、工具索引和写作示例。

两项新增行为题分别要求解释空白的申诉记录与两家试点门店的销售增长。八条人工判据检查实际给学生的段落是否对齐了证据范围、决策者、备选解释和下一步行动。可将真实的新答复交给另一位评阅者，保留依据及未评项。这一轮验证了工具与具体场景，未进行针对多种模型的整体写作质量对照。[试用方式](behavior-evals.md)

发布包在含有中文和空格的新目录解压，338 项测试通过，无跳过；相对 7.0 新增 48 项。实测涵盖拟交 Word 和 PDF 的正常入口、来源换版、同一文件副本、审阅意见与表格结果冲突、PowerShell 环境中的 UTF-8 输出。另从包内运行了案例、评语、Word 和 PDF 四套演练。117 个发布文件已与源码及两份独立导出核对，检查了 127 个本地文档链接和九行评分的加权计算。Copilot 项目配置通过路径、YAML 与指令一致性检查，未在 Copilot 客户端实载。回归测试可用 `python -X utf8 -B -m unittest discover -s tests -q` 复跑。
