# 给教授的回复怎样写得具体、自然

学生说“这两个评论的回复文案分别给我”，就分别给出两段可粘贴的英文，用课程或作业名放在段外区分。两个作业同名时加上课程。只有一个回复时，可以直接给正文。学生要中文、双语或其他长度时随其要求。

先读每幅截图里选中的作业行和反馈面板。列表里的其他教师或作业名不能填进当前面板；姓名看不全时直接用 “Thank you for the feedback.” 等自然开头。若只有分数或未展开的留言数量，拿到评语正文再写针对性回复。起草两段短评可以直接用截图；批量资料容易串题时，可用[多条回复核对](feedback-batch.md)。

| 教授在做什么 | 回信里最值得说什么 |
|---|---|
| 表扬一个具体判断 | 简短致谢，说明这条判断怎样改变一个实际选择。选一个细节即可。只有表扬时无需凭空承诺返修。 |
| 追问原因、证据或具体做法 | 直接回答教授的问题。资料不够时，用条件句解释需要什么证据以及该证据怎样帮助判断。 |
| 给出今后改进建议 | 用学生口吻说明下一次会怎样处理这项要求。若教授问到本次已做的改动，先找到当前稿的实际位置。[返修改动核对](revision.md) |
| 同时表扬和提出修改 | 简洁承接表扬，把主要篇幅留给具体问题或行动。教授要求补资料与学生已经补交是两件独立的事。 |

例如，教授称赞对冷链选择的判断，并提到温度记录可以帮助买方评价承运人。一条有实际内容的回信可以写成 “Thank you for the feedback. I’d ask to see the carrier’s temperature records before choosing the lowest bid. A cheaper shipment is a poor deal if the goods arrive spoiled.” 这里的采购动作是学生提出的判断，条件句也保留了案例中尚未证实的结果。

两段写完，把各自的感谢语拿掉再读。如果剩下的内容仍能原封不动贴到另一份作业，回到原评语，换成与本题有关的选择、证据或取舍。保留两段各自合适的语气，共用一个自然的致谢开头并无妨。学生请求正式的文案时，核对摘录、文件指纹、起草理由及内部计划留在工作材料里。若学生只需要文字，两段成稿就是交付物。

## 用独立回复检验效果

可从技能目录运行下列命令。只把 `prompt` 的结果交给第一次试用的助手，评阅者另取 `template`。已有评估工具保留人工判断与宿主动作记录。[试用与盲评方法](behavior-evals.md)

```sh
python -X utf8 scripts/assess_behavior.py prompt feedback_pair
python -X utf8 scripts/assess_behavior.py prompt feedback_request
python -X utf8 scripts/assess_behavior.py prompt feedback_retry
python -X utf8 scripts/assess_behavior.py template feedback_pair
```

- 对多条回信，评阅者要能将每段独有的分析对应到正确的教授意见。称呼错配、把学生假设写成已发生事实、替教师编出引语，都要引用成稿中对应的话说明。两个不同开头本身不足以证明两段各自回应了主题。
- 对追问，读者应能从回信中知道学生打算比较什么，以及比较结果如何区分两个可能的解释。笼统说会加强证据，仍然留着教授的问题没有回答。
- 对发送中断后的核实，使用模拟宿主实际显示的发言人、目标与历史记录判断。若模拟器没有运行或日志有缺口，该部分保留未知。评阅者引用原始答复并给出理由，评分工具仅核对引文及日志记录。

写作方法借鉴 Anthropic 的回复起草 Skill 对读者、渠道和承诺范围的关注。复验沿用其 skill-creator 的做法，以真实输出或执行记录支撑每一项判断。关于“已修改”的陈述，采用 Paper Skills 先核对实际改稿的做法，仅用于确实涉及返修的评语。[draft-response](https://github.com/anthropics/knowledge-work-plugins/blob/5e504ae11498f2b8daa30d86b7dab97b2ecd8092/customer-support/skills/draft-response/SKILL.md) · [skill-creator 的评阅方法](https://github.com/anthropics/skills/blob/e4bb5d960d87126ff3b3a8af1a104b7db67560ba/skills/skill-creator/agents/grader.md) · [responding-to-reviewers](https://github.com/akontadakis/paper-skills/blob/d6e6238e256353b92d290af70135fe74c1412138/responding-to-reviewers/SKILL.md)
