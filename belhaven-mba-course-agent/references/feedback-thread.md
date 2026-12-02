# 看清一条教授评语是否已经得到回复

只要两段英文文案时，直接写两段即可。需要去 Canvas 发送、断线后续办、或想核对先前发送的结果时，先在对应作业的评语区查看当前登录账号、提交记录、教授评语和已有学生留言。这个可选的标准库工具能整理已经观察到的证据。它离线运行，只读取两份 JSON，不访问 Canvas。

## 输入与运行

以下为虚构样本。把两段分别保存为 UTF-8 文件 `intent.json` 与 `history.json`，从含 `SKILL.md` 的技能目录运行。

```json
{
  "course_id": "demo-business",
  "assignment_id": "case-34",
  "submission_id": "submission-18",
  "student_id": "student-27",
  "instructor_id": "instructor-9",
  "feedback_id": "comment-10",
  "reply_text": "Thank you for pointing out how spare parts affect the operator.",
  "action": "clicked_unknown"
}
```

```json
{
  "course_id": "demo-business",
  "assignment_id": "case-34",
  "submission_id": "submission-18",
  "viewer_id": "student-27",
  "source": "练习记录 A，已刷新对应提交的评语区",
  "coverage": "complete",
  "order": "oldest_first",
  "observed_at": "2026-11-25T13:07:00+08:00",
  "messages": [
    {"id":"comment-10","author_id":"instructor-9","text":"Consider whether spare parts are available locally.","state":"published"},
    {"id":"comment-11","author_id":"student-27","text":"Thank you for pointing out how spare parts affect the operator.","state":"published"}
  ]
}
```

```sh
python -X utf8 -B scripts/reconcile_feedback_thread.py intent.json history.json
```

上例会得到 `same_reply_present`。可向学生说明“在此项作业中，已看到你账号发布的这段话，位于教授评语之后”。`relation: flat_sequence` 表示依据完整的可见时间顺序建立联系；只有宿主确实提供父评语标识时才填写 `parent_id`，此时可能得到 `explicit_parent`。Canvas 普通作业评语可按提交或尝试显示为列表。屏幕上的相邻位置、气泡数和未读圆点本身都不能证明两条留言有父子关系。

- `source` 填观察来源，如一张查看过的截图的相对路径或进入过的提交记录位置，便于回看。工具评估录入的一次观察，不验证来源真实性。身份用可核的稳定标识；若只有同名显示名或当前截图看不到学生本人身份，保留不确定性。能确认来源但暂未知某条留言作者时填 `author_id: null`。
- `coverage: complete` 仅表示该账号在这个提交及所选范围内能看到的历史已完整查阅。截取部分页面填写 `partial`。只有能确认时间顺序才使用 `oldest_first`，可按明确的先后关系将界面重排录入；其余情况填 `unknown`。使用时间是快照的采集时间，带时区，不要用教授的评论时间替代。
- 如果查看的是某一次提交的专属评论，在两份 JSON 的顶层都加相同的正整数 `attempt`。单条留言也可记录可见的提交次数。账号、课程、作业或提交不符，工具会指出具体缺口。作业和留言标识用字符串。只有实际公开出现在学生可见记录中的留言才填 `published`，编辑框中的草稿填 `draft`，其余填 `unknown`。附件或媒体留言可用空字符串记录无正文。
- `action` 填 `not_sent` 或 `clicked_unknown`。后者表示上一次已触发发送，结果未明确。若需确认是同一个版本的教授评语，可在意图中加 `feedback_text` 并提供原文。回复文字核对保留币值、大小写和标点，允许折行和常规空白差异。

## 读报告

| 状态 | 从当前记录能确认的事实 |
|---|---|
| `same_reply_present` | 同一账号的这段文字已在对应范围内出现。查看 `relation` 区分明确父项与时间顺序关联，无需再次发送。 |
| `new_reply_observed` | 对应记录在两次可比观察之间新出现，保留新消息 ID。这项证据无法区分是本人手动发布还是某次自动点击发布。 |
| `other_reply_present` | 已有该学生的另一段留言，应打开阅读，判断是否已经回应了这条意见。 |
| `not_observed` | 本次完整可见范围内没有与目标相符的留言。任何实际发送仍取决于用户原请求和当前平台上下文。 |
| `outcome_unknown` | 触发发送后，尚无可归属的已发布同文记录。回到当前账号的对应提交，查看已有留言。 |
| `needs_review` | 记录不全、多个目标可能混淆、作者未证实，或看到不一致的先后记录。用 `reason` 和已观察的消息 ID 找到待核部分。 |

`matching` 列出能和这条评语建立联系的同文留言。`visible_same_wording` 单独记录该学生已发布的相同文字及其在评语之前、之后或顺序未知。即使两条教授评语交错，仍能告诉学生“同文已经可见，具体回复哪一条尚需核对”。若 `matching` 有多个不同 ID，报告会要求核查重复留言。已发布的其他措辞保存在 `other_student_messages`；不同表达也可能已充分回应教授。

如有发送前保存的快照，可加 `--before before.json`。两次观察须来自同一范围且采集时刻可排序，旧记录须完整，才能用它证明新的匹配记录出现。在汇总了多次提交的时间线上，还要比对教授评语标出的尝试次数。前后两张图若分别属于第 1 次和第 2 次，当前图可证明学生留言可见，但无法据此确定它刚刚出现。

退出 0 表示看到与本项关联的已发布同文，退出 1 表示其他观察结果，退出 2 表示输入无效。退出码不触发发布或重试。一般文本宿主也可以用截图按上述证据区分状态，无须运行程序。

## 依据与复测

Canvas 源码把评语关联到提交及作者，区分可见状态和草稿状态，其界面数据另记录消息 ID、作者身份、文本和可选的尝试次数。本工具据此核对当前学生所见的提交范围，在本地归并已有观察。[Canvas 评语模型](https://github.com/instructure/canvas-lms/blob/44bfdc264d5fe6a942ebdb5f10a0eb63ee04df3a/app/models/submission_comment.rb#L43-L89) · [Canvas 评语数据类型](https://github.com/instructure/canvas-lms/blob/44bfdc264d5fe6a942ebdb5f10a0eb63ee04df3a/ui/api.d.ts#L511-L532)

```sh
python -X utf8 -B -m unittest discover -s tests -p test_feedback_thread.py -v
```
