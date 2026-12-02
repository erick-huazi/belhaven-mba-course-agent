# 把一项作业移交到另一个软件

在技能目录运行以下命令，替换成已有 JSON 账本的路径、课程 ID 和作业 ID。示例中的 ID 均为虚构值。

```sh
python -X utf8 scripts/export_handoff.py demo-project/outputs/demo-term/unit1/agent_state.json --course-id 42 --assignment-id 23
```

将输出交给新软件，按需要附上相应的文件或真实回执。输出只选取一项任务，带课程与作业标识、已核验文件的指纹、回执文件名、原始页面时间及下一项只读检查。文件、会话和审批须由新软件从相应来源取得。分享给第三方前，查看任务名、文件名是否含个人信息。

若点击提交时网络中断，可在任务行记录 `submission_outcome_unknown: true`；只有学生口头确认时可记录 `user_reported_submitted: true`。这两种记录都会要求先对账。只选好附件的状态为 `uploaded: true, submitted: false`。核对到真实回执后按[本地工具说明](tools.md)录入。最新结果应替换过时的临时状态。

没有 Python、账本格式不同或任务为在线测验时，直接交接以下几项：**学期及课程／作业或测验入口／已观察到的事实及其时间／文件或回执所在位置／尚待核对的一步**。例如，上传区出现文件名、点击提交后断线，下一步就是查该入口的尝试记录。
