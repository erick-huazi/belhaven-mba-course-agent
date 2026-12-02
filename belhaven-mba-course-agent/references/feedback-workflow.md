# 从两条教授评语到两段可用的回复

把截图发给助手，说明“文案分别给我”，就可以直接拿到以作业名区分的两段英文。如果其中一条只看得见分数，可先写另一条，再补教授原话。[怎样写回信](feedback-reply-quality.md)

多条留言容易串题，或要核对发出后究竟出现在哪份作业时，可以用下面的本地工具。Python 3.10 或以上即可。它从原评语核对到具体草稿，随后可以将同一段文字与已观察到的学生留言对照，过程只读。

## 三种情况可以自己试

从含有 `SKILL.md` 的目录运行。以下命令在新目录里生成虚构的教师评语、草稿和两个作业的观察记录。

```sh
python -X utf8 -B scripts/demo_feedback_review.py --examples reply-example
python -X utf8 -B scripts/review_feedback.py reply-example/comments.json reply-example/swapped.json
python -X utf8 -B scripts/review_feedback.py reply-example/comments.json reply-example/drafts.json --copy-text
python -X utf8 -B scripts/review_feedback.py reply-example/comments.json reply-example/drafts.json --threads reply-example/threads.json
```

- **两条评语的摘录互换。** 第一条原本讲冷库备件，第二条讲合作商共设退货柜台。报告用 `anchor_in_other_comment` 指出摘录实际属于哪个作业。两条都需要更正。
- **给学生文案。** 正确配对后，使用 `--copy-text` 输出每份作业自己的回复。只有一条时直接输出正文。有些条目缺草稿或摘录有问题时，检查信息写入标准错误，已配对条目的正文可照常取用。还要通读英文，检查它是否回答了教授的问题，特别注意换词后把两题答案写反的情况。
- **“我点过发送，请帮我核对。”** 第一份作业的完整时间线比发送前快照多出一条，作者和英文都匹配，报告 `new_reply_observed`。第二份只有部分历史，同样的文字出自另一位学生，报告 `outcome_unknown`。可以只核实第二份，第一份的结论也保存在同一份报告里。

## 接入实际材料

`comments.json` 保留教师原话和目标，`drafts.json` 保存生成的正文及用于内部核查的原话摘录。完整字段、重复语句的前后文、换行处理与限制见[批量文案核对](feedback-batch.md)。只起草时，两份材料可以用本地作业标签。学生无需为聊天手动制作 JSON；需要批量检查时，由具备文件能力的助手依据实际材料整理。

已经获得对应提交的留言记录时，才需要 `--threads`。原评语、草稿、核查计划用同一组 `course/assignment/comment_id` 标识。连接可观察的历史时，要在课程平台核实这些标识和提交、学生、教师标识，再放入计划。以下为虚构示例，对应文件相对于计划所在目录查找。

```json
{
  "threads": [
    {"course":"demo-14","assignment":"case-b","comment_id":"teacher-comment-18",
     "submission_id":"work-32","student_id":"user-5","instructor_id":"user-8",
     "attempt":1,"action":"clicked_unknown","history":"after.json","before":"before.json"}
  ]
}
```

只需要核对其中一项时，可只列这一项。`before` 可省略；页面确实显示所选提交次数时才写 `attempt`。工具直接从已配对的记录取教授原话和待核的学生回复，无需再次抄写。若教授更新了评语，它会指出文字已变。一次截图不够证明谁发过哪句话时，保留可见证据和待核范围。[记录格式和状态解释](feedback-thread.md)

综合报告的 `items` 保留每个目标的摘录证据和历史核查结果，`sha256` 标识本轮原评语、草稿和可选计划。只核对草稿时 `histories_selected` 为 0。退出 0 表示所选核对通过；退出 1 表示有串题、缺项或发送结果待核；退出 2 表示输入或所选证据无法读取。某项历史缺失时仍返回其余项目的结果。
