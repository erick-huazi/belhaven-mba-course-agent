# 讨论首帖与同学跟帖

用已获准查看的讨论记录判断帖子是否满足本题的数量、对象、时间和篇幅要求。运行前先核对课程、讨论主题与自己的账户，再从题目提取两个阶段各自的规则。讨论质量、论据和引用仍按原题另行审阅。

## 运行示例

在技能目录运行以下命令。两个示例文件使用虚构账号。示例首帖要求周三前至少 3 个英文词，跟帖要求周六前回复至少两位不同同学。

```sh
python -X utf8 scripts/check_discussion.py references/discussion-rules.json references/discussion-observation.json
```

预期总结果为 `met`，首帖为 3 词，两位同学分别为 `peer-A` 和 `peer-B`。替换输入文件即可检查当前任务。脚本仅在本机读取 JSON 并打印核查结果。

## 从题目与页面整理输入

1. **规则文件**填写 `course_id`、`topic_id`、`student_id`。只需要首帖时可省略 `replies`，只需要跟帖时可省略 `initial`。只有题目规定开放时间时才加 `opens_at`。跟帖的 `distinct_peers` 按不同同学计数。
2. **截止时间**分别放入 `initial.due_at`、`replies.due_at`。将“本周三”等换算成课程指定时区的确切日历日期，所有时间写成带 `Z` 或 `+08:00` 等偏移量的 ISO 时间。核对 Canvas 所显示的账户时区和截止精度，边界取含等号。题目有截止但时区或日期未知时，应先标为证据不全，等核实后再运行。省略某个截止表示本次没有该项时间规则。
3. **观察文件**填写独立核实的课程和主题 ID、`captured_at`、`coverage`、`posts`。所有 ID 用非空字符串。仅当页面已展开、已看完相关分页、可核实该学生的顶层与嵌套跟帖时，才可用 `complete`；局部截图、截断的回复列表和缺页使用 `partial`。保留所用原始证据在课程本地账本，输入可使用前后一致的化名。
4. **每个帖子**保留 `id`、`author_id`、`parent_id`、`status`、`created_at`。可确认顶层帖时填 `parent_id: null`，不知道则省略该字段。已发布填 `posted`，草稿或删除填 `draft` 或 `deleted`。作者和发帖时间无法核实可省略。单条记录如能核实课程或主题，也可填其 `course_id` 或 `topic_id` 交叉核对。缺证据时保留未知信息。
5. **跟帖对象**在 `roles` 用 `student` 标识确认的同学，教师等填 `other`，不确定可省略或填 `unknown`。从跟帖的直接父帖追溯作者。嵌套中回复另一位同学，算该直接收件人。重复回复同一人仅算一位，自回和回复教师不计入。正文中的 @ 提及不证明发给谁。
6. **篇幅**有门槛才填写 `minimum`、`count_mode`，并附本人帖子的可见纯文本 `text`。若跟帖另设门槛，填在 `replies` 内，每条单独衡量。保留截至截止时适用的已发布版本，`body_as_of` 填有证据证明该版本适用的时间，例如最新编辑时间或当时留存的截止版本。只有截止后的当前文本且无历史版本时，省略 `body_as_of`。脚本按抓取时间处理，无法证明截止前的篇幅时返回 `unknown`。同学正文可以省略。

英文 `english_words` 按 ASCII 字母和数字组成的词计数，词内连字符或撇号连写算一个，含其他语言字母时交由人工确认。`han_characters` 按汉字计数，略过标点和空格。中文分词、复杂混排、学校另有规则或按平台显示字数时选 `manual`，然后按教师口径人工核实。在常见“250 字以上”的作业中，先确认原题的单位究竟是 words 还是汉字。若老师要求 strictly more than 250 words，则应填写最低 251。

## 阅读结果

如果页面或导出记录明确标注被核查的学生，在观察文件中也填 `student_id`。两份输入标明的学生不一致时，工具会提示重新选取记录。

| 状态 | 如何使用 |
|---|---|
| `met` | 已确认满足所录入的全部条件。足量、身份明确的跟帖能单独成立，即使其余记录未展开。 |
| `not_met` | 截至所录入的观察时间，完整记录足以确认某个要求未达到。 |
| `pending` | 截止尚未到，目前完整记录显示仍有要求待完成。 |
| `unknown` | 缺少可能改变判断的记录、父帖、角色、词数或历史版本。逐项检查 `checks`。 |

对有最低篇幅的首帖，按发布时间选最早的合格时间范围内的本人顶层帖。更晚发表的长帖不能替代此前的短帖。若同一时刻有多个候选又无法确定先后，结果为 `unknown`。总结果优先报告已证实的缺项，随后是证据不足或截止前待办。退出码为 0 表示全部满足、1 表示其他有效结果、2 表示输入矛盾或格式错误。不同课程或主题、父子时间矛盾、同帖 ID 的冲突版本会给出错误，先修正输入再判定。

## 上游依据

- Canvas 的讨论模型标明作者、父帖及子回复。官方端点说明默认逆序，嵌套的 `recent_replies` 最多十条，并提供 `has_more_replies`。这对应本工具的直接父帖匹配和观察完整性设置。上游文件许可为 AGPL-3.0-only。[Canvas 讨论树字段](https://github.com/instructure/canvas-lms/blob/1c9f0bb8013ed69c4f2efe11fd483025469b7e6c/app/controllers/discussion_topics_api_controller.rb#L499-L503) · [Canvas 排序与回复截断](https://github.com/instructure/canvas-lms/blob/1c9f0bb8013ed69c4f2efe11fd483025469b7e6c/app/controllers/discussion_topics_api_controller.rb#L693-L730)
- Moodle 论坛按用户身份、父帖字段区分发起主题、跟帖和总发帖数。这里借鉴分类思路，再按任务另行核算不同同学与阶段截止。上游文件许可为 GPL-3.0-or-later。脚本采用本地独立实现。[Moodle 论坛完成条件](https://github.com/moodle/moodle/blob/7e0fe783245b41a8c3f6b0a81f210bce7975e581/public/mod/forum/classes/completion/custom_completion.php#L53-L67)
