# 在其他软件中使用

**WorkBuddy 11.0** 打开“专家·技能·连接器 → 技能 → 添加技能 → 上传技能”，选择发布文件 `workbuddy/belhaven-mba-course-agent.zip`。在“已安装”中找到“MBA 课程作业助手”或 `belhaven-mba-course-agent`，确认已启用后开一个新任务。把本次通知、作业原题、案例材料和已有评分表添入同一工作空间。[WorkBuddy 官方操作说明](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market)

可以直接发这句：“用 MBA 课程作业助手完成附件里的作业。按原题逐问作答，按评分表复核，每份作业分别保存为可编辑的 Word，把文件给我。”想先试用时，只附包中的 [虚构案例题](../examples/workbuddy/brief.md) 即可。程序的独立示例见[Word 交付说明](assignment-delivery.md)。

已安装旧版的其他软件可更新原 Skill，只支持文本的软件用 `AGENT.txt` 替换助手指令即可。要修改现有稿，可附作业要求、Word 和拟交 PDF，写“请压到两页正文，保留样本范围、反例和管理建议，把修改稿和实际页码给我”。随包提供[三份例稿](length-review.md)、[APA 引用核查](apa-audit.md)和[教授评语回复](feedback-workflow.md)。

**GitHub Copilot 项目 Agent** 可从发布文件或包内的 `integrations/copilot/` 取得 `belhaven-mba-course-agent.agent.md`，复制到自己项目的 `.github/agents/`。在支持项目自定义 Agent 的 Copilot 客户端选择 `belhaven-mba-course-agent`；Copilot CLI 已经打开时，重启该会话以加载新文件。单个 Agent 文件已包含核心课程指令。要用本地核查脚本，可另外解压完整 Skill。[GitHub 官方文档](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/create-custom-agents-for-cli)

**Claude 用户**可以在 Customize → Skills → ＋ → Create skill → Upload a skill 选择整个 ZIP 并启用。若组织管理了 Skills，请使用该账号开放的导入方式。[Claude 官方使用说明](https://support.claude.com/en/articles/12512180-use-skills-in-claude)

**从目录加载 Agent Skills 的软件**可以解压 ZIP，将包含 `SKILL.md` 的 `belhaven-mba-course-agent` 整个目录放进软件指定的技能目录。Claude Code 项目可以使用 `.claude/skills/`。[Claude Code 技能文档](https://code.claude.com/docs/en/skills)

**仅支持对话或自定义助手的软件**可以打开压缩包内的 `AGENT.txt`，将全文粘贴到助手的系统指令栏并保存。只有普通聊天框时，可作为新对话的第一条消息发送。此模式可以直接起草和审阅，在线读取或发布需要软件提供已连接的 Canvas 工具或浏览器。

试用时，可以粘贴一条教授评语并写“给我一段可直接发给教授的英文回复”。要接续已有课程，可以附上当前任务通知或交接摘要。安装包中只有工作方法和本地工具，登录和个人课程资料由你在目标软件中按需提供。
