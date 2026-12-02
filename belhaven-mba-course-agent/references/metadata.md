# 核对书目中的作者、年份与版本

在作业使用了指定版教材、文内年份与参考文献冲突，或引用检查发现可疑 DOI 时使用。先从论文参考文献抄取草稿字段，再从所用教材的版权页、出版社或期刊的对应记录独立取证。保留来源网址或“书名、版次、版权页”定位；本工具接受两份本地 CSL-JSON。引用管理器支持导出时可直接使用其记录。手工录入时只填看得到的字段。

例如把以下两行分别存为 `draft.json` 和 `publisher.json`。这是合成教材示例。

```json
{"id":"in-paper","type":"book","title":"Ethics in Practice","author":[{"family":"Yu","given":"Li"}],"issued":{"date-parts":[[2020]]},"edition":"2"}
```

```json
{"id":"catalog-42","type":"book","title":"Ethics in Practice","author":[{"family":"Yu","given":"Li"}],"issued":{"date-parts":[[2020]]},"edition":"3"}
```

```sh
python scripts/compare_reference_metadata.py draft.json publisher.json
```

示例返回 `conflict`，具体字段是 `edition`。下一步翻到实际使用的那一版，核对版次和所引章节后再改稿。若文件包含多个条目，分别传 `--draft-id in-paper --source-id catalog-42`。ID 只是各自文件中的选择键。

结果列出两个文件的本地 SHA-256，以及每个被比较字段的值。题名、类型、作者顺序、年份是基本检查项。双方均未列 DOI 的书籍仍可获得 `fields_match`。一边缺 DOI、版次或出版字段，来源只给作者首字母、年份无法解析，分别记为 `unknown`。缩写、人名译法和出版机构别名需要人判断。两份文件字节相同，即使字段相同也返回 `needs_review`。不同哈希同样可能来自同一份抄本，请保留外部出处。

命令的退出码为 0（所比字段相符）、1（发现差异或待核）和 2（输入错误）。只有聊天界面时，按同样的字段逐项比对。要核对原话或来源键，见[原文定位](citations.md)。判断论点则需阅读上下文，写出原文具体支持哪一部分，有何限制，见[案例证据](case-evidence.md)。

这一流程结合了书目元数据核验、对论点逐条审阅和 CSL 的字段格式。[citation-management](https://github.com/K-Dense-AI/claude-scientific-writer/blob/9820740d252800ecf0b8fc066ffb5bf9659f4a51/.claude/skills/citation-management/SKILL.md) · [citation-integrity-auditor](https://github.com/UCL-ERL/skills/blob/9d50603850b661a1da175ef3e330ba0b52e3efe9/skills/writing/citation-integrity-auditor/SKILL.md) · [CSL-JSON schema](https://github.com/citation-style-language/schema/blob/e3ce254a72c4470a5ed3b9d23b428017d25674e9/schemas/input/csl-data.json)
