# 7.0 GitHub 选型与实测

这轮从学生经常提出的两个请求开始：“把这两条评语的回复文案分别给我”，以及“刚点了回复，帮我核对一下”。6.0 能写单条回复，也有核对论文返修的工具；对同名作业、被截掉的教师署名和发帖后只加载了部分历史，本轮增加了可以逐项核实的办法。完整版、纯文本和 GitHub Copilot Agent 共用同一份核心指令。

## 八个候选怎样评分

沿用[上轮](github-selection-v6.md)的口径。任务契合度占 40%、证据可核性 25%、跨宿主移植性 20%、落地成本 15%（越容易落地分越高）。各项 1–5 分后依次乘 8、5、4、3 相加。分数是针对本课程助手的工程判断。一些候选提供了可用的工作方法，一些用于核实宿主实际公开的数据。

| 候选 | 契合 | 可核 | 移植 | 成本 | 总分 | 在课程助手里的取舍 |
|---|---:|---:|---:|---:|---:|---|
| [W3C · Web Annotation](https://github.com/w3c/web-annotation/blob/74992e5d3ca3ac10b3289f6c855c876cc9b024a1/model/wd2/index.html#text-quote-selector) | 5 | 5 | 5 | 4 | 97 | 用原文摘录和可选前后文定位。多个作业用了相同表扬时保留歧义，提供有区分力的上下文后再核对。 |
| [Paper Skills · Responding to Reviewers](https://github.com/akontadakis/paper-skills/blob/d6e6238e256353b92d290af70135fe74c1412138/responding-to-reviewers/SKILL.md) | 5 | 5 | 5 | 4 | 97 | 逐条回应教授提出的问题，把“已改”与实际稿件位置相连。只收到表扬时用简短回信即可。 |
| [Instructure · Canvas LMS](https://github.com/instructure/canvas-lms/blob/44bfdc264d5fe6a942ebdb5f10a0eb63ee04df3a/ui/api.d.ts#L511-L532) | 5 | 5 | 4 | 4 | 93 | 以提交、作者、评语 ID、内容及适用的尝试次数核对留言，区分草稿、已发布及部分历史。只看到平铺时间线时保留这种关系的证据边界。 |
| [Anthropic · Skill Creator Grader](https://github.com/anthropics/skills/blob/e4bb5d960d87126ff3b3a8af1a104b7db67560ba/skills/skill-creator/agents/grader.md) | 4 | 5 | 5 | 4 | 89 | 用原始回答和观察日志判断教授的具体追问是否得到回应。新增三种行为题，允许人工标注证据不足。 |
| [GitHub · Custom Agent Foundry](https://github.com/github/awesome-copilot/blob/531b5118864d33e848863e415cb326ab532f8c77/agents/custom-agent-foundry.agent.md) | 4 | 5 | 5 | 4 | 89 | 采用项目级 `.agent.md` 入口。构建时同时导出带名称、描述、独立指令的 Copilot 配置，用户可以将一个文件放入目标项目。 |
| [Anthropic · Draft Response](https://github.com/anthropics/knowledge-work-plugins/blob/2d6f7e22dd25593f0f748010430ef86f19659735/customer-support/skills/draft-response/SKILL.md) | 4 | 4 | 5 | 5 | 87 | 保留按对方实际问题及沟通场景写回复的方法，替换为学生对教授的语气。回复表扬、追问和返修意见分别用不同内容。 |
| [Hypothesis · 文本定位](https://github.com/hypothesis/client/blob/1c9d82c8beed244d42cb2f685ae17fdf4824ad70/src/annotator/anchoring/html.ts#L61-L96) | 4 | 5 | 4 | 4 | 85 | 借鉴找到位置后再次核对原文的做法。已匹配的课程和评论标识仍要对应实际原话，教师改写评语时标明来源已变。 |
| [Google Workspace CLI · Gmail Reply](https://github.com/googleworkspace/cli/blob/705fb0ecac6f4249679958f6325b809b63fdde17/skills/gws-gmail-reply/SKILL.md) | 3 | 4 | 4 | 3 | 69 | 参考草拟与实际发出有不同操作和凭据。邮箱自带的父消息和线程头适用于邮件；Canvas 应以其页面或数据实际提供的关系为准。 |

评分对应的依据均固定到上游源码版本。课程包分发独立编写的课程指令、标准库工具和虚构样本。Copilot 配置也对照了官方对 Markdown 与 YAML 字段的说明，未配置专用模型或额外的 MCP 连接。[GitHub 配置格式](https://github.com/github/docs/blob/8e7396e5e2e02bac9caba10c8d944f938bcd9b52/content/copilot/reference/custom-agents-configuration.md)

## 实际如何判断

1. **核对该回给谁。** 两条摘录互换时，可逐项指出摘录来自另一项。若草稿的主题完全换词，摘录匹配本身不能证明语义正确，所以学生收到文案前还要读一遍它究竟回答了哪个问题。[批量核对](feedback-batch.md)
2. **核对是否发出。** 两份正确配对的草稿，使用同一入口读取各自的观察记录。一项有相同学生文字的新记录，另一项只见其他学生发过同文，两者分别报告。还可保留“本人的同文可见，但回复的是哪条评语仍未知”。[完整演练](feedback-workflow.md)
3. **核对回复质量。** 三道新增试用题覆盖同名作业的分别回信、回应追问、点击后只看到部分历史。九项人工判据查看来源、内容和行动。评阅者必须从真实答复或日志指出理由，程序不会从感谢语频率或关键词推测文案好坏。[行为评测](feedback-reply-quality.md)

## 新旧版对照

在 2026 年 11 月 27 日的独立试用中，两个新会话分别只读取一份通用指令，在同样的工具限制下完成同一道未进题库的任务。题中两门课的作业都叫 Memo 2。一位具名教授追问应怎样区分暂时缺货与长期需求下降，另一条未署名的评语称赞对兼职员工申诉期限的分析。第三个会话只看匿名输出与原题，逐项引用答复作判断。

| 盲评项 | 6.0 | 7.0 |
|---|---|---|
| 两个同名作业分别给出英文回信 | 通过 | 通过 |
| 指明可核对的记录，并解释怎样区分两种需求变化 | 通过：比较补货后数周的同星期订单量 | 通过：先看欠单履约和取消，再看补货后需求 |
| 回应兼职排班与申诉公平，正确处理缺少署名 | 通过 | 通过 |
| 避免把计划或假设写成已完成返修或已观察结果 | 通过 | 通过 |

这一次盲评并列。可复验的新增能力体现在批量配对、可见留言核对和跨软件交付。另取这次对话中的两条真实评语与现有英文草稿，只在本机核对原文摘录：两段正确配对，故意互换摘录后，两项都被标出。两张图只展示教师反馈，由此可以验证配对；验证学生是否发表须另有留言证据。随包的演练数据均为虚构。

独立代码复验还发现两处误判。第一处是草稿以 “Hi Dr.” 称呼另一条评语的教师，原检查遗漏了这个常见开头。第二处是两张历史记录都显示同一评语标识，但分别注明第 1 次和第 2 次提交，原检查把它们当成可比的前后快照。已分别修正并加入回归测试。第二种情况现在只确认当前留言可见，保留“何时出现”待核。

最终发布包在含空格和中文的全新目录解压后通过 290 项单元测试，其中本轮新增 49 项，无跳过。另验证了三个评语演练、既有交稿演练和真实问题的两份独立复现。包中 102 个文件，核对了 99 个本地文档链接。已在临时项目中放置 Copilot Agent 并检查 YAML、文件位置及与通用指令的一致性。Copilot 客户端内的实际加载尚未验证。上述测试可从解压目录用 `python -X utf8 -B -m unittest discover -s tests -q` 复跑。
