# 13.0 区间评分与升档建议的 GitHub 选型

教师给出多个分数段时，学生需要同时知道三件事：自己给出的分数落在哪一档，原稿哪句支持它，下一档还要求什么。12.0 已支持固定分值；本轮对照 Canvas 的区间算法和两个教育、评测技能，把相邻档位的原文也用于改稿。

## 候选与取舍

沿用[上一版评分标准](github-selection-v12.md)。四栏分别衡量与任务的契合度、能否依据上游源码复核、跨宿主移植性及落地成本。各项 1–5 分，成本低者得分高。总分按四栏分别乘以 8、5、4、3 后相加，对应 40%、25%、20%、15%。这些分数表达本次工程选型判断。

| 上游项目 | 契合 | 可核 | 可移植 | 成本 | 总分 | 本轮采用范围 |
|---|---:|---:|---:|---:|---:|---|
| Instructure · Canvas LMS | 5 | 5 | 5 | 5 | 100 | 用实际评分组件的数值匹配函数确定边界归属，另外核对单独用于显示的刻度舍入。[档位匹配与显示](https://github.com/instructure/canvas-lms/blob/1c9f0bb8013ed69c4f2efe11fd483025469b7e6c/ui/shared/rubrics/react/RubricAssessment/utils/rubricUtils.ts#L38-L75) |
| SkillMedev · Educators Toolkit | 5 | 5 | 5 | 4 | 97 | Rubric Builder 用作品中可观察到的差别区分相邻等级；Student Feedback Writer 要求先定位稿中特定内容，再给出学生可以执行的一步。课程助手把当前档、下一档的教师描述和稿中证据一起交给审阅者。[相邻档描述](https://github.com/SkillMedev/educators-toolkit/blob/82b4a73c6b4347cc1ce71dc6a6a050a9a6c37504/skills/rubric-builder/SKILL.md#L34-L46) · [从证据到修改动作](https://github.com/SkillMedev/educators-toolkit/blob/82b4a73c6b4347cc1ce71dc6a6a050a9a6c37504/skills/student-feedback-writer/SKILL.md#L22-L34) |
| Microsoft · Eval Guide 的 Eval FAQ | 4 | 5 | 5 | 5 | 92 | 采用分工：程序复核区间边界、档位和引句位置；审阅者读原稿判断论证是否足以支持自评分，并说明理由。[确定性检查与语义评阅](https://github.com/microsoft/eval-guide/blob/7a22a8957ced79a35fd7b4634fd5b5eac56c308e/skills/eval-faq/SKILL.md#L193-L199) |
| Promptfoo · LLM Rubric | 3 | 5 | 4 | 4 | 77 | 用作比较。它的阈值表达一项评测是否通过，可与模型评分或显式判定配合。教师分数表需要表达多个有顺序的档位及各自的描述，因此此处采用 Canvas 原始数据，未接入模型评分服务。[阈值与判定约定](https://github.com/promptfoo/promptfoo/blob/7f3ed47c5243434d8c5b0fdcdb8a1f97a1f9bd91/site/docs/configuration/expected-outputs/model-graded/llm-rubric.md#L316-L337) |

## 如何核对一个边界分

以一项非负、满分 10 分的虚构指标为例。假设其档位上限按教师原表依次为 10、7.5、3、0。Canvas 根据数值寻找档位时，在原始序列中选取最后一个仍覆盖给定分数的上限。由此得到以下结果。[实际评分组件的调用位置](https://github.com/instructure/canvas-lms/blob/1c9f0bb8013ed69c4f2efe11fd483025469b7e6c/ui/shared/rubrics/react/RubricAssessment/RubricAssessmentContainer.tsx#L267-L285)

| 输入分数 | 与之匹配的上限 | 该档得分范围 |
|---:|---:|---|
| 7.51 | 10 | 大于 7.5，且不超过 10 |
| 7.50 | 7.5 | 大于 3，且不超过 7.5 |
| 3 | 3 | 大于 0，且不超过 3 |
| 0 | 0 | 仅 0 |

Canvas 自身的评分页面测试还覆盖了手动输入小数的情形：在其测试评分表输入 2.5 分后，页面保留 2.5 分，并选中第二档。[Canvas 评分页面测试](https://github.com/instructure/canvas-lms/blob/1c9f0bb8013ed69c4f2efe11fd483025469b7e6c/ui/shared/rubrics/react/RubricAssessment/__tests__/RubricAssessmentTray.traditional.test.tsx#L143-L152)

如果教师原表最低一档的上限为 3，非负评分中的 0 到 3 都归最低档。只有一个正上限时，同一档覆盖 0 到该上限。页面显示分段端点时存在独立的两位小数处理；匹配分数使用原始锚点。教师给出重复上限或顺序异常时，重新核对原表及档名。学校实际保存的教师成绩仍以课程系统为准。[匹配和显示函数](https://github.com/instructure/canvas-lms/blob/1c9f0bb8013ed69c4f2efe11fd483025469b7e6c/ui/shared/rubrics/react/RubricAssessment/utils/rubricUtils.ts#L38-L75)

## 如何给出一条升档建议

假设当前档要求“报告履约率变化”，下一档要求“报告变化并检验一种替代解释”。稿件写道：“两周履约率分别为 75% 和 90%。”评阅者可以指出这句满足了当前档的哪项要求，再建议学生按周整理缺货记录，检查补货变化能否解释部分上升。缺少供货数据时，把这一点写成需要验证的解释。档位描述提供修订目标，新增证据及其解释仍需由评阅者重新判断。[可观察的等级差别](https://github.com/SkillMedev/educators-toolkit/blob/82b4a73c6b4347cc1ce71dc6a6a050a9a6c37504/skills/rubric-builder/SKILL.md#L34-L46)
