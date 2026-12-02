# Belhaven MBA Course Agent

面向 WorkBuddy 的独立 MBA 课程作业助手。把作业原题、案例材料和评分表交给它，可以按题起草分析、复核计算并生成可编辑的 Word。这个项目由个人维护，与 Belhaven University 没有官方隶属关系。

## 在 WorkBuddy 中使用

1. 下载 [WorkBuddy 技能包](https://github.com/erick-huazi/belhaven-mba-course-agent/releases/latest/download/belhaven-mba-course-agent.zip)。这是可直接导入的发布附件。GitHub 页面上的 **Source code** 用于取得项目源码。
2. 在 WorkBuddy 打开 **专家·技能·连接器 → 技能 → 添加技能 → 上传技能**，选择下载的 ZIP。在“已安装”中确认已启用，再开一个新任务。[WorkBuddy 官方操作说明](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market)
3. 附上本次作业材料。想先试用，可以只附随包的[虚构门店案例](belhaven-mba-course-agent/examples/workbuddy/brief.md)。

> 请用 MBA 课程作业助手完成附件中的题目，按评分表复核计算和引用，每项作业分别生成一份可编辑的 Word，并把文件给我。

## 能做什么

- 案例分析将管理建议与案例事实相连，计算题列出公式、分母、单位及适用条件。
- 文件工具可检查 Word 残留批注、对照评分要求、核查 APA 引用、按最终 PDF 复核正文页数。
- 可读取本地 Canvas 固定档与区间档评分表，逐项核对等级、定稿引句及实际得分。只确定等级时，保留可取分值的上下界。可以直接问：“按这张表自评，把证据和上一档的要求给我，保存一份反馈单。”[区间示例与适用范围](belhaven-mba-course-agent/references/range-review.md)
- 可根据教授评语起草回复。涉及课程页面时，根据宿主实际能力和用户授权核对提交状态。

按各门课程的要求使用 AI 并注明辅助范围。试用数据为虚构教学案例。详细用法见[作业文件交付](belhaven-mba-course-agent/references/assignment-delivery.md)和[其他宿主安装方法](belhaven-mba-course-agent/references/getting-started.md)。

## 从源码构建

在仓库根目录运行，建议使用 Python 3.11 或以上版本。基础 Word 生成器使用 Python 标准库。PDF 导出与页面核对另需相应的本地渲染工具，详见[篇幅核验说明](belhaven-mba-course-agent/references/length-review.md)。

```sh
python -X utf8 build_portable.py
python -X utf8 -B -m unittest discover -s belhaven-mba-course-agent/tests
```

构建后，`workbuddy/belhaven-mba-course-agent.zip` 是 WorkBuddy 专版，仓库根目录中的同名 ZIP 是通用版。还会生成纯文本助手指令和 Copilot Agent 配置。

## 验证范围

13.0 的演练包括区间两端的归属、与固定分项相加、只定档时的总分区间，以及证据缺失时暂缓汇总。可运行 `python -X utf8 belhaven-mba-course-agent/scripts/demo_range_review.py --feedback-md pilot-feedback.md` 查看学生版反馈。[GitHub 项目评分与采用细节](belhaven-mba-course-agent/references/github-selection-v13.md)

12.0 的评分样例覆盖正常评分、档位与手填分数冲突，以及定稿缺少所引原句。复跑可用 `python -X utf8 belhaven-mba-course-agent/scripts/demo_rated_review.py`。评分方法及采用的上游源码见[12.0 GitHub 选型](belhaven-mba-course-agent/references/github-selection-v12.md)。

11.0 专版已通过 WorkBuddy 5.11.3 自带的技能格式校验器。在其内置 Python 3.13.14 下，随包练习可生成原生 Word 表格。另用两道全新虚构题验证了独立助手按技能起草、计算和交付两份单页 Word 的流程。WorkBuddy 桌面端导入后由其对话模型自动调用，仍待现场验收。具体选型依据见[四个 GitHub 项目比较](belhaven-mba-course-agent/references/github-selection-v11.md)。
