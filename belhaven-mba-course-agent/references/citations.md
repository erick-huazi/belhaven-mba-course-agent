# 引语定位与正文、书目键核对

引用核查可从两类独立证据开始。直接引语使用原始来源文件定位，正文与文末的一致性用两份独立清单比对。以下示例在解压后的技能根目录运行，全部在本地读取数据。

## 1. 定位直接引语

假设 source.txt 第一行是 “The board requested an independent audit.”，下面的命令在原文中定位三个词。

```console
python scripts/verify_citations.py quote source.txt --text "an independent audit"
python scripts/verify_citations.py quote source.txt --text "an independent audit" --prefix "The board requested" --suffix "."
python scripts/verify_citations.py quote source.pdf --text "an independent audit" --page 7
```

从已核验的原文件清单取得 SHA-256，再用 `--sha256` 指定该值。报告中的 `source_binding` 为 `matched` 表示所读字节吻合，为 `observed_only` 表示本次首次记录指纹。触发 `source_changed` 时，先核对版本，再决定是否重做定位。指纹能识别相同字节，来源权威性须另查。

脚本读取 UTF-8（含 BOM）的 TXT/Markdown 原文。PDF 若有可提取文字，使用本机已安装的 pypdf 或 pdfplumber，按物理页读取。有扫描图、空白或异常替换字符的页会列入 `pages_for_visual_review`。使用 `--page` 会把核查限定在这一物理页。需要 APA 页码时应另核印刷页码。跨页引语请逐页定位两个片段并检查相邻页图。版面顺序、行末断词、文字层或 OCR 有疑点时回看原页。

| status | 如何处理 |
| --- | --- |
| unique | 记录来源指纹、定位范围和起止位置。行列从 1 开始，并含首尾字符。 |
| ambiguous | 有多个匹配。补入直接相邻的原文前缀或后缀，或缩小至正确物理页。 |
| not_found | 当前可读范围内无匹配。核查引号中的原词、标点、页码和版本。 |
| partial_text | 至少有一页需目视确认。即使找到一处，也应复查标记页。 |
| unreadable | PDF 无法读取。检查文件、加密状况与可选 PDF 读取器。 |
| source_changed | 先确认来源文件和版本再使用结果。 |

检索折叠连续空白和换行，保留大小写与标点，排除英文单词内部的片段。附加前后文应紧邻引语。报告使用 `anchor_sha256` 绑定查询字句、前后文和限定页，便于复跑同一定位请求。结果最多展示 20 个位置，同时报告实际命中总数。阅读上下文后，再判断作者观点、否定或限定条件，以及改写与引文的含义是否一致。

## 2. 双向核对引用键

直接读取普通 APA 定稿可使用[按作者与年份核对正文、书目和可选出版记录](apa-audit.md)。下面的入口用于学生已提供引用键或已有 Pandoc 文档树的情形。

先从正文独立整理 `body.json`，例如 `["case-brief","ethics-study","case-brief"]`。从实际文末书目另行整理 `references.json`，例如 `[{"id":"case-brief"},{"id":"ethics-study"}]`。键是稳定的大小写敏感字符串。多次引用同一来源仍可对应一个书目条目。从单份清单复制第二份会掩盖漏引。

```console
python scripts/verify_citations.py keys body.json references.json
```

若草稿使用 Pandoc 标记（例如 `[@case-brief]`），可先用 `pandoc draft.md -t json -o body.json` 生成保留 Cite 节点的文档树。工具从正文、脚注等嵌套块读取这些节点，跳过文末 references 分区与元数据。若选择手工整理两组键，核查范围限于所提供清单。文末支持 CSL JSON 数组或字符串键数组。作者、年份及版次独立比对见 [书目元数据核查脚本](../scripts/compare_reference_metadata.py)。

`missing_reference_keys` 表示正文有键而文末缺条目，`uncited_reference_keys` 表示文末有条目而正文无键，`duplicate_reference_keys` 表示多条书目误用同一 ID。正文无键也返回 `needs_review`。人工检查教师要求的延伸阅读、同姓同年及 APA 标点。退出码 0 表示找到唯一引语或两组键一致，1 表示有待核查的结果，2 表示输入数据或参数无效。

## GitHub 依据

- Hypothesis Client 使用原文与前后文锚定 PDF 注释。本工具采纳原文、前缀与后缀的组合以区分重复短语，另行记录物理页与本地文件指纹；上游的模糊再定位策略用于注释阅读，这里保留人工复核。主许可 BSD-2-Clause，部分上游组件另有声明。 [PDF 锚定实现](https://github.com/hypothesis/client/blob/1c9d82c8beed244d42cb2f685ae17fdf4824ad70/src/annotator/anchoring/pdf.ts) · [许可](https://github.com/hypothesis/client/blob/1c9d82c8beed244d42cb2f685ae17fdf4824ad70/LICENSE)
- Manubot 为引用生成稳定键，并支持独立指定 CSL JSON 参考文献。本工具使用明确的键比对正文与独立书目清单，保留本地运行方式。上游许可 BSD-2-Clause-Patent。 [引用及人工维护书目](https://github.com/manubot/manubot/blob/859dd15850d7e89184e75c3a63e9d9e3f9ab9873/README.md#cite) · [许可](https://github.com/manubot/manubot/blob/859dd15850d7e89184e75c3a63e9d9e3f9ab9873/LICENSE.md)
