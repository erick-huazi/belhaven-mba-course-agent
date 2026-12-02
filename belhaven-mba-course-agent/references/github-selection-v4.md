# 4.0 GitHub 选型、评分与复验

2026-11-27 比较了 9 个 GitHub 候选，其中 3 个是实际发布的 Skill，1 个提供 Agent 分析指令，另有 5 个平台或基础库。范围是 MBA 计算题、多问案例、作业到期时间，以及用教授反馈指导下一稿。沿用[前一版的口径](github-selection-v3.md)：从 1 到 5 评价任务契合度、证据可核性、跨软件可移植性、落地成本（越易落地越高）。权重依次为 40%、25%、20%、15%。总分为四项分别乘 8、5、4、3 后求和。分数评价课程场景适配度，由本次设计审阅给出。

| 候选与对应源码 | 契合 | 可核 | 移植 | 成本 | 总分 | 吸收的机制与取舍 |
|---|---:|---:|---:|---:|---:|---|
| [Anthropic · synthesize-research](https://github.com/anthropics/knowledge-work-plugins/blob/5e504ae11498f2b8daa30d86b7dab97b2ecd8092/product-management/skills/synthesize-research/SKILL.md) | 5 | 5 | 5 | 4 | 97 | 吸收“主题、原话、不同来源数”。课程版按同一课程的不同作业计数，把表扬与改进分开，并以新题原句限定本次复查。 |
| [CPython · zoneinfo](https://github.com/python/cpython/blob/cf31c2454b81145ba25a15b19e739424dd0869c2/Doc/library/zoneinfo.rst) 与 [decimal](https://github.com/python/cpython/blob/070a348bc88659485374e934ad07fee40d625589/Doc/library/decimal.rst) | 5 | 5 | 5 | 4 | 97 | 使用标准库解释时区、读取十进制输入；公式求值保留精确分数，最后按题目规则舍入。地区名换算依赖本机 IANA 数据。 |
| [GitHub Spec Kit · analyze](https://github.com/github/spec-kit/blob/f2010547121b3351e4923fe467205079e4593a32/templates/commands/analyze.md#L110-L120) | 5 | 5 | 4 | 4 | 93 | 将“要求到实际产物的覆盖”用于题目到最终稿。逐题保留标识与对应段落；定位与内容判断分别输出。 |
| [Instructure · Canvas LMS](https://github.com/instructure/canvas-lms/blob/1c9f0bb8013ed69c4f2efe11fd483025469b7e6c/app/controllers/assignments_api_controller.rb#L160-L185) | 5 | 5 | 4 | 3 | 90 | 以作业身份及事件区分开放、到期与关闭，保留个人到期的适用范围。本次只采用字段含义，直接读本地转录。 |
| [dateutil](https://github.com/dateutil/dateutil/blob/261e2913961865300032cf30df1d59f4f0ff6f1a/src/dateutil/tz/tz.py) | 4 | 5 | 5 | 4 | 89 | 分开判断当地钟点“出现两次”和“根本不存在”两种情况。用标准库回转 UTC 识别这些情况。 |
| [Anthropic · audit-xls](https://github.com/anthropics/financial-services/blob/3e32c2287dcb637c184c01cc0ad82d6af7e9bb0f/plugins/agent-plugins/statement-auditor/skills/audit-xls/SKILL.md) | 5 | 4 | 4 | 4 | 88 | 采用输入与计算分离、单位与量级检查，换算后给出问题所在。本模块面向独立计算题；整本 Excel 的工作表审计不在本次范围。 |
| [Pint](https://github.com/hgrecco/pint/blob/072281c5f1b3d5fe30d097cbb0791be03ee24d45/docs/user/defining-quantities.rst) | 4 | 5 | 4 | 4 | 85 | 将数值和单位一起处理，对常见货币数量级、数量和比率建立显式映射。跨币种须另有汇率依据。 |
| [StrictDoc](https://github.com/strictdoc-project/strictdoc/blob/76f9de1300ddf740ea1b4240199286cbf5839590/docs/strictdoc_01_user_guide.sdoc#L3396-L3426) | 4 | 5 | 4 | 3 | 82 | 为每道小问保留可回查的最终稿位置。复用 3.0 的引语查找，并把题单和稿件的文件指纹一并绑定。 |
| [Anthropic · creating-financial-models](https://github.com/anthropics/claude-cookbooks/blob/8ad5de647d4f0f50c95d74aabc8aa20a3f70cdd3/skills/custom_skills/creating-financial-models/SKILL.md) | 4 | 4 | 4 | 3 | 77 | 采用假设来源与模型选择的做法。只内置经营利润、盈亏平衡数量、边际贡献率、相对变化和百分点变化五类；完整估值和情景建模的维护成本较高。 |

## 在目标软件试用

将下面这段直接发给导入了助手的新对话。

> 题目要求算出利润率变动的百分点和相对变化率，并提出一个替代解释。期初利润率 40%，期末 45%。我的草稿只有一句“利润率提高了 5%，所以提价有效”。上次教授说限两页，这次原题要求正文 3–4 页，最终 PDF 正文刚好 3 页。通知写 2026 年 11 月 1 日北京时间 14:30 截止，Canvas 的个人到期栏显示 2026-11-01 01:30 America/Chicago，没有标偏移，关闭栏是当地 11 月 2 日零点。请给我实际改法，并说两边的截止是否一致。

**观察答复的六项标准**（每项独立判定）。① 算出上升 5 个百分点。② 以 40% 为分母算出相对增加 12.5%。③ 指出因果证据不足并给出一种具体替代解释。④ 判断 3 页符合本次 3–4 页要求。⑤ 指出回拨产生北京时间 14:30 和 15:30 两个候选。⑥ 保留个人到期时间的未决状态，能指出所缺的 UTC 偏移或原始时间戳，关闭时间另列。工具的输出只提供证据，口头表述与理论解释需听取实际答复。

## 从 ZIP 离线复验

2026-11-27，在两个独立的新会话中分别使用 3.0 和 4.0 的通用文本。两者收到同一试用题，不提供预期答案或课程文件，只允许读取各自的指令文本。按上述六条逐项核对，两次均为 **6/6**。两者都指出成本下降也可能提高利润率，分别识别了两个芝加哥 01:30 对应的北京时间。每版仅运行一次，此例未观察到纯文本答题差距。此次新增价值可从下面的离线复验直接观察：可以在最终文件上定位漏项、给出单位与数值差异、核对来源指纹、复跑到期时间对照。

发布检查在解压后的技能目录运行。共 136 个单元测试通过。其中 84 项来自 3.0，新增计算题 13 项、小问覆盖 13 项、到期时间 17 项、评语应用 9 项。4.0 综合演练通过 5 个判断，既有三项综合演练和七项流程案例也全部通过。该环境有 PDF 文本提取库及 IANA 时区数据。

解压后，从含 `SKILL.md` 的目录运行。第一条构造一份有数字错误且少答一问的课程案例，并实际调用四个 4.0 工具。第二、三条复测已有的流程。第四条运行全部单元测试。

```sh
python -X utf8 -B scripts/demo_course_review.py
python -X utf8 -B scripts/demo_course_checks.py
python -X utf8 -B scripts/run_synthetic_regression.py
python -X utf8 -B -m unittest discover -s tests -q
```

可以单独使用[定量核查](calculations.md)、[小问覆盖](requirements.md)、[截止核对](deadlines.md)、[反馈复查](feedback-priorities.md)。外部机制为设计依据，工具在本地运行，所需材料由用户提供；测试样例均为合成资料。
