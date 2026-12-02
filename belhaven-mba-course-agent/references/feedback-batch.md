# 核对多条教授评语与回复草稿

学生要两段回复时，按每张截图里选中的作业和同一反馈面板的正文分别起草。仅看到分数或评论数量时，先取得所指评论的文字。如果两张截图是同一条评语的上下半段，合并成一条处理。已经有回复草稿、需要检查是否贴错作业时，可在技能目录运行本地核对。只要撰写一段回复即可完成任务时，可直接给文案。

```sh
python -X utf8 -B scripts/check_feedback_batch.py comments.json drafts.json
```

## 两份材料怎样准备

`comments.json` 取自截图或已核实的反馈页。给同一批内每条评语保留课程、作业、评论的标识与所见文字。仅有截图也可使用明确的本地标签，例如 `image-1`；需要跨会话续办时保存标签与原截图的对应关系。签名清晰时可记录原样姓名。以下为合成示例。

```json
{
  "comments": [
    {"course":"Demo MBA","assignment":"Case A","comment_id":"image-1",
     "instructor":"Avery Stone","text":"Good work. Explain how spare parts affect repair lead times."},
    {"course":"Demo MBA","assignment":"Case B","comment_id":"image-2",
     "instructor":"Drew Chen","text":"Good work. Consider how the shared network could reach more retailers."}
  ]
}
```

`drafts.json` 放待检查的回复。按对应来源填写三项标识。从教授的话里挑出能区分案例的真实短语，放在 `quote.exact`。这个摘录仅供核对，学生给教授的话可以自然地换一种说法。一张截图里两次出现同一短语，或两条评语措辞相同时，可在 `quote.prefix`、`quote.suffix` 填上原文紧邻的前后文。来源里标识相同的两行会报重复，然后回到截图核实。

```json
{
  "drafts": [
    {"course":"Demo MBA","assignment":"Case A","comment_id":"image-1",
     "quote":{"exact":"repair lead times"},
     "reply":"Thank you, Professor Stone. An operator waiting for a replacement part might weigh that delay when choosing its next aircraft."},
    {"course":"Demo MBA","assignment":"Case B","comment_id":"image-2",
     "quote":{"exact":"shared network"},
     "reply":"Thank you, Professor Chen. The partners could start by finding which retailers each already serves and where the other could extend that reach."}
  ]
}
```

## 阅读报告

- `matched`（退出 0）表示这批标识各自对应一条来源和一篇草稿，摘录在这批评语中唯一定位，且此次字面检查通过。检查者仍需读每段回复，确认它答的是这条评语、例子有依据、语气适合教授。另一题的观点若全部换词表达，自动核对可能看不出来。
- `needs_review`（退出 1）时，按 `items` 中的课程、作业和评论标识查看 `issues`。`anchor_in_other_comment` 给出摘录实际出现的目标；`ambiguous_anchor` 列出相同摘录的可选位置；`anchor_not_found` 表示原文没有匹配。摘录允许普通空格、换行、不换行空格及 Unicode 等价字形的差异，保留大小写和标点。位置是 NFC 正规化后原文的行、列，从 1 开始、含末字符。
- `duplicate_source`、`duplicate_draft`、`missing_draft`、`extra_draft` 分别指出一项有多条来源、多篇草稿、漏稿或缺少来源。`same_reply_other_target` 标出跨评语复用的整段回复，比较时折叠大小写及空白。`reply_contains_other_anchor` 表示稿中出现了另一题选出的原句，而对应评语中没有这段话；可检查是否串题或确实需要交叉讨论。
- 常见英文称呼若明确用了本批另一位教授的姓名，会报告 `greeting_names_other_instructor`；所用姓名缺签名依据或与签名无法直接对应时，报告 `unverified_greeting`。复姓、简称或其他写法可人工核实。中性称呼与不写称呼均可。
- 输入文件损坏、字段格式错误或文件在检查期间发生变化会退出 2。两份文件的完整 SHA-256 可用于确认本次实际读了哪个版本。正式评论状态另查对应课程的实际线程。

```sh
python -X utf8 -B -m unittest discover -s tests -p test_feedback_batch.py -v
```

这里借鉴了 W3C 用精确摘录及紧邻上下文标记一段原文的做法，复用课程包的原文行列定位器，再检查同一批其他目标中是否也存在匹配。[W3C Web Annotation · Text Quote Selector](https://github.com/w3c/web-annotation/blob/74992e5d3ca3ac10b3289f6c855c876cc9b024a1/model/wd2/index.html#text-quote-selector)
