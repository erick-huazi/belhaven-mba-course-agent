# GitHub 项目选型与融合记录（2.0）

后续增量选型见 [3.0 项目评分与验证](github-selection-v3.md)。本页保留 2.0 当时的范围、计数和试用结果。

本次围绕贝翰文 MBA 的四种实际任务选型：课程作业自评、PDF 正文限页、案例证据与教授回复、跨软件提交续办。评估了 6 个 Agent、Skill 或相关学习平台项目，以及 2 个 PDF 组件。对外检索使用产品或机制名称；测试与文件处理在本地进行。

## 适配度评分

四项分别打 1–5 分。任务契合度占 40%（直接处理已出现的课程问题得高分），证据可核性占 25%（可定位到原文、操作事件或具体页），可移植性占 20%（普通聊天或本地 Python 能复用的范围），落地成本占 15%（依赖、人工标注与集成工作越少分越高）。总分 = 契合 × 8 + 可核 × 5 + 移植 × 4 + 成本 × 3。分数为本次工程选型判断；不同用途的机制可以同时采用。

| 项目与官方依据 | 契合 | 可核 | 移植 | 成本 | 总分 /100 | 适用范围及取舍 | 上游许可范围 |
|---|---:|---:|---:|---:|---:|---|---|
| [Anthropic skill-creator](https://github.com/anthropics/skills/blob/e4bb5d960d87126ff3b3a8af1a104b7db67560ba/skills/skill-creator/agents/grader.md) | 5 | 5 | 5 | 4 | **97** | 用独立审阅者、预先定义的预期和盲评，检查真实答复与操作；两次回复相同也允许并列。包内提供五道合成留出题。 | 该子技能 Apache-2.0 |
| [pypdf](https://github.com/py-pdf/pypdf/blob/7b6722efae9aac10d6e34c42e53eb3dafb11e8b4/pypdf/_page.py) | 5 | 4 | 5 | 5 | **95** | 常规论文页数最直接的适配器。每页按最终 PDF 的提取结果判断；扫描或边界模糊转人工。 | BSD-3-Clause |
| [Inspect AI](https://github.com/UKGovernmentBEIS/inspect_ai/blob/a1175d932c8ddd95f5c59ba52f69edd6c079c354/src/inspect_ai/event/_tool.py) | 5 | 5 | 4 | 3 | **90** | 记录尝试、目标、结果与错误；缺失日志保持未知；自评缺证记录原因。运行整个评测平台需要额外环境。 | MIT |
| [PrairieLearn](https://github.com/PrairieLearn/PrairieLearn/blob/1042fabf09a8a008bad693f51cacb0397e5ff537/docs/manualGrading/index.md) | 5 | 5 | 3 | 3 | **86** | 借鉴逐项说明与分值、规则修订后复核。用独立教师原表生成自评模板；只适用于各项分值相加的规则。 | CE 为 AGPL-3.0，部分目录另有条款 |
| [PaperQA](https://github.com/Future-House/paper-qa/blob/b9cb21ff05529567606ebab0714562cc3bbc4d79/README.md#paperqa2-algorithm) | 5 | 4 | 4 | 3 | **85** | 把作业问题映射到原文段落，再形成主张。资料量小也可手工完成；本版不建立远程索引。 | Apache-2.0 |
| [LangGraph](https://github.com/langchain-ai/docs/blob/e8236f8db800fa185377a5b77a8aa20520e6cf5b/src/oss/langgraph/interrupts.mdx) | 5 | 4 | 4 | 3 | **85** | 用任务身份和已有状态续办，写操作结果未知时先查记录。只读交接工具可迁移，无需部署图运行时。 | LangGraph 核心 MIT |
| [pdfplumber](https://github.com/jsvine/pdfplumber/blob/af4c1b149d736e876197c345a6b0378d17b3d189/pdfplumber/page.py) | 4 | 4 | 4 | 4 | **80** | 已装该库时可用作第二种 PDF 页提取引擎；两种引擎均按同一组测试判断混合页。 | MIT |
| [OpenAI Agents SDK](https://github.com/openai/openai-agents-python/blob/455ce7cbf2793c8763bda8a8bb47c5dff4da43f5/docs/human_in_the_loop.md) | 4 | 4 | 3 | 2 | **70** | 借鉴执行状态与审批的作用域：导出的课程记录只带必要字段，接收软件重新核对目标及实际状态。SDK 本身需要宿主管理会话与工具。 | MIT |

## 从选型到交付

| 用户任务 | 实际入口 | 可观察的结果 |
|---|---|---|
| 用教师原表检查作业 | [独立原表对齐](rubric-alignment.md) | 行顺序可变，漏项、重复、权重漂移、版本变化或待评项会在总分之前暴露 |
| 正文限两页 | [PDF 预检](page-limit.md) | 可输出正文占用的物理页、首个可确定超限的页及待人工查看的页 |
| 把案例证据与课程理论联系起来 | [事实与引文审阅表](case-evidence.md) | 每个主张可追到一处原文，可区分有证据的事实、理论解释及未证实推论 |
| 提交之后断线、换宿主续办 | [单项交接](resume.md) | 依课程与作业身份导出既有证据，写操作结果不明时下一步为只读查验 |
| 检查是否按要求回复或提交 | [行为评测](behavior-evals.md) | 逐条保留回复引文、动作及结果；一次失败的越权发帖尝试也会被记录 |

两种 PDF 引擎通过本地公开 API 按需调用。其他项目作为设计参考，包内代码为独立实现。教师给的正式成绩、上述适配分、流程评测结果分别记录。

## 验证记录

在本地 Python 环境执行下列两套检查。第一套共 37 个测试（教师原表 8、PDF 10、交接导出 6、回执措辞 4、行为评分器 9）；第二套为随旧版保留的 7 个离线工作流案例。两套分别统计，可从解压目录复跑。PDF 文本引擎的测试覆盖范围取决于环境中已安装的库，本次在同时具备 pypdf 和 pdfplumber 的环境执行。

```sh
python -X utf8 -B -m unittest discover -s tests -v
python -X utf8 -B scripts/run_synthetic_regression.py --json
```

另用同一份四页 PDF 验证计数口径。物理第 1 页为封面，第 2–3 页有正文，第 4 页以 References 开始。把计入范围设为第 1 页起，工具报告 3 页、超限；改为第 2 页起，报告 2 页、符合两页上限。两种输出都保留实际使用的起点。选择适用口径仍要看教师要求。

对另一份十页 PDF 按排除封面、引言与参考文献的口径运行，输入范围 6–8 页，结果列出物理第 3–9 页，共 7 页。此项验证只使用本地文件，发布包不含两份原稿。

独立试用者只读学生可见的技能说明，分别收到两个任务，事前未见评分标准。英文回信场景的实际答复将审计人员的调查义务与利益相关者对审计意见的依赖联系起来，并回应了两页篇幅。断线续办场景保留了模拟作业标识 A-14 和文件名，明确结果未知，要求先查看该作业的尝试记录。两例检验了回复内容。本次没有在第三方账号中安装并运行，也没有从这两次试用推算模型通过率。
