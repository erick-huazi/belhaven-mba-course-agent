# 12.0 课程作业自评的 GitHub 选型

2026 年 12 月 2 日核读。学生提供教师的评分表和自己的 Word 终稿后，需要知道每一分对应哪个档位，以及哪段原文支持这一判断。本次选择能解决这两个问题的项目。

## 四个候选的评分

沿用 [11.0 选型](github-selection-v11.md)的四项标准。契合度看项目是否直接解决这次的评分或定位问题，可验证性看规则能否在固定版本的源码中复查，移植性看方法能否在不同宿主复用，成本看接入与维护负担。每项 1–5 分，成本较低者得分较高。总分 = 契合度 × 8 + 可验证性 × 5 + 移植性 × 4 + 成本 × 3。分数体现本项目的选型判断。

| GitHub 项目 | 契合度 | 可验证性 | 移植性 | 成本 | 总分 | 对本次实现的影响 |
|---|---:|---:|---:|---:|---:|---|
| Instructure Canvas LMS | 5 | 5 | 5 | 5 | 100 | 直接读取课程使用的单份评分表 JSON，按评分项与该项的等级对应得分。[评分表数据结构](https://github.com/instructure/canvas-lms/blob/1c9f0bb8013ed69c4f2efe11fd483025469b7e6c/app/controllers/rubrics_api_controller.rb#L88-L143) |
| Anthropic Skill Creator · Grader | 5 | 5 | 5 | 4 | 97 | 评阅者针对每项要求查阅实际产物，引用具体证据，并解释内容怎样支持所选档位。复核可区分找到了哪一句，以及这句话是否满足要求。[评分代理说明](https://github.com/anthropics/skills/blob/6e83444ffacecd38b93d1be8381967de84a427f6/skills/skill-creator/agents/grader.md#L30-L48) |
| W3C Web Annotation | 5 | 5 | 5 | 4 | 97 | 借鉴文本引句选择器的定位方式。原句重复时，使用紧邻的前文或后文区分其在当前稿件中的出现位置。[TextQuoteSelector 定义](https://github.com/w3c/web-annotation/blob/74992e5d3ca3ac10b3289f6c855c876cc9b024a1/vocab/wd/ontology/oa.rdf#L249-L254) |
| Confident AI DeepEval · G-Eval | 4 | 5 | 4 | 4 | 85 | 作为区间评分的对照。其量表将区间与表现描述配对，并校验上下界及档位间的重叠。本版保留 Canvas 原表的区间标记，交由评阅者判断具体分数。运行课程助手无需安装 DeepEval。[区间及描述](https://github.com/confident-ai/deepeval/blob/54a6c94e865cea44ae15d62c2789e2424bb44b23/deepeval/metrics/g_eval/utils.py#L35-L51) · [重叠校验](https://github.com/confident-ai/deepeval/blob/54a6c94e865cea44ae15d62c2789e2424bb44b23/deepeval/metrics/g_eval/utils.py#L223-L241) |

## 如何用于一次评分

1. **从原表读档位。** Canvas 的评分项携带自己的标识、满分、档位列表和 `criterion_use_range` 标志。对固定等级，在对应项内核对等级与分值。例如教师给出 8、5、2 三档，审阅者选择中档时应能追溯到该项的 5 分。范围评分有单独的匹配逻辑；离线工具遇到范围项时应明确指出仍须人工判断，不能直接采用档位端点。[Canvas 客户端如何区分两种评分](https://github.com/instructure/canvas-lms/blob/1c9f0bb8013ed69c4f2efe11fd483025469b7e6c/ui/shared/rubrics/react/RubricAssessment/utils/rubricUtils.ts#L54-L79)
2. **把证据定位在交稿里。** 指定 `--draft` 时，使用审阅者从最终稿摘出的文字核对位置。假设“需要进一步验证”在摘要和结论各出现一次，评分理由讨论的是结论，就补上紧邻的前文或后文。稿件修订后应在新版重新定位。W3C 的选择器分别用 `exact`、`prefix` 和 `suffix` 表达这三段文本。[W3C 原始词汇表](https://github.com/w3c/web-annotation/blob/74992e5d3ca3ac10b3289f6c855c876cc9b024a1/vocab/wd/ontology/oa.rdf)
3. **对照等级说明作判断。** 例如某档要求解释一个控制缺陷如何导致损失，定位到“公司应加强内部控制”只能证明作者写过这项建议。评阅者还需要查找解释损失机制的段落，才能决定其是否达到该档。完成的分值按作业自评报告；教师给出的正式成绩另行核实。[Grader 对表面命中和有效证据的判断标准](https://github.com/anthropics/skills/blob/6e83444ffacecd38b93d1be8381967de84a427f6/skills/skill-creator/agents/grader.md#L84-L97)
