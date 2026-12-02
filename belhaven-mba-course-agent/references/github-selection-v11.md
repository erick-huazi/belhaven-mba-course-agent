# WorkBuddy 导入与课程作业交付的 GitHub 选型

2026 年 11 月 30 日核读。选型围绕三个问题展开。WorkBuddy 如何找到技能？学生用中文提出要求时应读取哪份说明？生成的作业怎样验收？此前已实现的 APA 引文和正文页数检查继续用于验收，本轮评分聚焦从导入到产出文件的过程。

## 四个候选及取舍

契合指与本次导入、起草或验收的直接关系，可核指能否找到具体规则并独立检查，移植指能否在其他宿主复用方法，成本分越高表示所需安装和维护越少。各项 1–5 分，总分等于契合 × 8 + 可核 × 5 + 移植 × 4 + 成本 × 3，对应 40%、25%、20%、15%。这些分数衡量本项目的工程选择。

| 候选和所读版本 | 契合 | 可核 | 移植 | 成本 | 总分 | 采用或保留的做法 |
|---|---:|---:|---:|---:|---:|---|
| [Agent Skills · 技能规范](https://github.com/agentskills/agentskills/blob/217be548739f21d6008915c29aefe320ea1a90af/docs/specification.mdx) | 5 | 5 | 5 | 5 | 100 | 技能目录与 YAML 名称一致，描述里写入学生的常用请求。入口先确定任务，再按相对路径读取写作、审阅或提交说明。换一台电脑仍能找到资源。 |
| [Tencent · WorkBuddy Bench 报告技能](https://github.com/Tencent/workbuddy-bench/blob/625b2233093ae4f23e76be28c1f341d41cc70373/.agents/skills/wbbench-report-skills/SKILL.md) | 5 | 5 | 5 | 4 | 97 | 借鉴其 Office 任务直接检查交付文件的方法。生成后重新打开 DOCX，检查题目、正文结构和要求的项目，单独记录已运行的版式检查。腾讯评测平台面向基准测试，本技能用本地课程样例运行同类检查。 |
| [Anthropic · Word 文档技能](https://github.com/anthropics/skills/blob/e4bb5d960d87126ff3b3a8af1a104b7db67560ba/skills/docx/SKILL.md#L10-L49) | 5 | 5 | 4 | 4 | 93 | 区分编写可编辑 Word 文档和检视实际渲染页。包内以 Python 标准库生成 DOCX，有渲染工具时再检查导出 PDF 的物理页。页数限制以作业要求规定计入的页面为准。 |
| [Vercel Labs · Skills 安装器的宿主注册表](https://github.com/vercel-labs/skills/blob/cad8cda44e8944316354d115eaac8b4485a5b211/src/agents.ts#L208-L215) | 3 | 5 | 4 | 4 | 77 | GitHub 分发可指定仓库版本、技能和目标宿主。该条目注册的是 CodeBuddy，路径为 `.codebuddy/skills`。WorkBuddy 学生包采用桌面端官方的本地上传入口，保留 GitHub 安装器作为其已支持宿主的备选。 |

## 如何对应到课程作业

1. **导入与调用。** 在 WorkBuddy 的“专家·技能·连接器”中打开“技能”，从“添加技能”选择“上传技能”。导入后在“已安装”中确认已启用，在新对话给出一项具体的 MBA 作业。官网区分技能市场的对话安装和自有包的上传方式。GitHub 安装器支持的目录可从它的宿主映射逐项确认。[WorkBuddy 官方技能说明](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market) · [GitHub 安装器参数](https://github.com/vercel-labs/skills/blob/cad8cda44e8944316354d115eaac8b4485a5b211/docs/commands.md#L16-L78)
2. **从要求到成品。** 学生提供的任务通知、原始题目、案例材料与评分要求决定稿件内容。技能按当前请求起草分析、整理参考文献，生成可打开的 DOCX。内置路径由技能自己解析，生成文件放入当前作业的输出目录。附件解析、来源或渲染能力不足时，说明具体缺项并交付已完成部分。[按需读取和相对路径规范](https://github.com/agentskills/agentskills/blob/217be548739f21d6008915c29aefe320ea1a90af/docs/specification.mdx#L216-L238) · [本地 DOCX 生成器](../scripts/build_assignment.py)
3. **从成品到提交证据。** 对准备交付的同一份文件核查可读内容与题目要求。有硬性页限时再检查实际排版；需要在 Canvas 提交时另行核对入口及真实回执。将作业样例通过、本机客户端调用成功、线上提交成功分别记录，每项写明证据来源。上游 Office 评测也将直接检查成品与按评分表评阅成品证据分开记录。[腾讯 Office 评测工作流](https://github.com/Tencent/workbuddy-bench/blob/625b2233093ae4f23e76be28c1f341d41cc70373/.agents/skills/wbbench-report-skills/references/wb-bench-office.md#L28-L37) · [包内 Word 终审](final-review.md) · [包内 PDF 终审](pdf-final-review.md)

本次核读了上述提交下的源码或技能正文。表中记录借鉴的方法及包内对应实现。WorkBuddy 特定版本的加载结果由实际客户端试用记录确认，Canvas 提交状态由该作业的服务器回执确认。
