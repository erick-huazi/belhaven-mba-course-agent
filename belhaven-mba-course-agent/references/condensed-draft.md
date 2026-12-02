# 压缩后还能找到哪些关键判断

篇幅紧时，先从评分标准和初稿里挑出会改变结论的细节，例如谁有权复核、统计范围、分母、限制条件和来源。最好在删字前写下这些保护项，改稿时保留其原始清单。学生只要改稿，就直接给精简后的段落。需要核对两版文件时，再使用下面的工具。

例如，原稿写 “In the two pilot stores, returns fell from 8 of 40 sales to 5 of 40.” 精简稿若写 “Returns fell from 8 of 40 sales to 5 of 40.”，数量还在，范围却扩大了。可以改成 “At both pilot stores combined, returns fell from 8/40 to 5/40.” 此处要回查两店是否合并统计，以及两期分母的单位。不能仅凭几个数字依然出现就接受改写。

## 选定两个版本和一份清单

在解压的 Skill 目录中运行。旧稿和新稿可分别为 Word、PDF、UTF-8 TXT 或 Markdown。保存 TXT 和 Word 的正文文字位置，PDF 使用物理页。检查中可调整段落顺序。

```sh
python -X utf8 scripts/fingerprint_artifact.py "原稿.docx"
python -X utf8 scripts/fingerprint_artifact.py "精简稿.pdf"
python -X utf8 scripts/check_condensed_draft.py "原稿.docx" "精简稿.pdf" "保留项.json" --output "核查结果.json"
```

将下面两个指纹占位符换成对应文件的完整 SHA-256，摘录替换成实际两版中的原句。若新稿已丢失限定语，仍将它保留在 `keep_with_claim`，这样缺失就会出现在报告里。不要从删过的版本重新挑选所有保护项，否则被整段删除的判断很容易漏查。

```json
{
  "before_sha256": "填写原稿的完整SHA-256",
  "after_sha256": "填写精简稿的完整SHA-256",
  "items": [
    {
      "id": "sample",
      "label": "退货率的样本范围和两期计数",
      "before": "In the two pilot stores, returns fell from 8 of 40 sales to 5 of 40.",
      "after": "At both pilot stores combined, returns fell from 8/40 to 5/40.",
      "keep_with_claim": [
        {"before": "the two pilot stores", "after": "both pilot stores combined"},
        {"before": "8 of 40 sales", "after": "8/40"},
        {"before": "5 of 40", "after": "5/40"}
      ]
    }
  ]
}
```

- `before` 与 `after` 各选一段能够唯一定位的正文。两版文字不同时分别填写。若原话多次出现，改用 `{"quote": "原话", "prefix": "紧邻前文", "suffix": "紧邻后文"}`；PDF 还可指定正整数物理页 `page`。普通换行和空格按连续空白处理；大小写、连字符和标点会影响匹配。
- `keep_with_claim` 可省略。原样保留的限定语可以直接用字符串；精简时确需换词则分别给出两版写法。工具要求这些细节实际落在各自选定的整段引文内。同样的词若只出现在另一条管理建议或附录中，该项仍会提示核查。把对应的数值、单位或准则与决策一起选入同段，有利于查明它们指向谁。
- 若要求只核对正文，可在计划顶层加 `"after_range": {"pages": [2, 3]}`，也可限定 `before_range`。Word、文本使用 `{"lines":[3,9]}`，从 1 起并含首尾。正文与参考文献共用一页时，再加 `"after_end_heading": "References"`。同理可用 `before_end_heading` 指定旧稿的标题。工具先在每份完整稿中寻找独占一行的唯一标题（忽略大小写和连续空白），然后只在指定范围与标题前正文的交集内定位。同页参考条目、书名及之后的附录都排除。报告保留原物理页与行号。找不到标题、有多个相同标题或页面文字不完整时会标为待核，此时直接查看原页。

**怎样读结果。** `wording_located` 表示清单中的两版摘录和所列细节都能唯一定位。打开 `context` 阅读前后句，再判断删改是否改变否定词、责任对象、因果关系或建议。 `not_found` 表示所搜范围内没有这段文字；`ambiguous` 表示存在不止一个位置；`missing_from_passage` 表示选定段落找到了，但要求保留的细节没有出现在段内。扫描图片、隐藏文字或不可用的文本层需要回看原页。稿件有意换版后，先确认对应关系，再更新指纹。相同文件或字节完全相同的副本会标为 `same_artifact`。工具默认向终端输出 JSON，`--output` 可保存 UTF-8 文件。退出码 0 表示所选文字定位成功，1 表示有待核项或同版，2 表示输入或读取问题。

局部文字核查借鉴 Hypothesis 的 PDF 引文定位。上游在页间搜索原句，并利用邻近文字判断出现位置。本工具沿用现有项目的精确文本选择器，对有歧义的重复句保留候选。对手工选择的替代表述和两段含义是否等价，审阅者仍需读原文。[Hypothesis PDF 定位](https://github.com/hypothesis/client/blob/7fc7028a04e6a91f51a70cd8c180d2059c504e87/src/annotator/anchoring/pdf.ts#L425-L525)
