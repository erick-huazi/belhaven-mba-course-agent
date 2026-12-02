# 核对论点、出处和上下文

适合这样的请求：“我的结论有案例事实支撑吗？请指出哪句说得太满。” 先把段落拆成可以单独判断的主张。一个站点的准点率上升、试点导致上升、整个网络都改善，是三个不同的问题。先圈出原稿中表达这些意思的词，再找支持或限制它们的原始记录。一个出处可以供多个主张使用，一个主张也可以引用多份记录。

## 一个可以复跑的例子

以下素材均为虚构。为了得到和示例相同的字节，可在任意工作目录中创建一个新的 `claim-example` 文件夹及其中的两个样本文件。

```sh
python -c "from pathlib import Path; d=Path('claim-example'); d.mkdir(); (d/'draft.md').write_bytes(b'The pilot improved reliability across the network.'); (d/'pilot.txt').write_bytes(b'On-time stops rose from 86% to 91%. Only the pilot depot reported data. The comparison week included a storm.')"
```

把以下 JSON 保存到 `claim-example/plan.json`。每个 `draft.quote` 都是待审稿原话。`sources` 来自独立取得的源文件，`path` 相对于计划文件的目录。`sha256` 和 `final_sha256` 绑定具体文件。换成自己的材料时，用 `python scripts/fingerprint_artifact.py 文件名` 取得相应指纹。

```json
{
  "final_sha256": "7ad47d141c731ecc9ec8391b1108fbb4864f1d168146087b4cd55a7d1416e348",
  "sources": [
    {"id":"ops","path":"pilot.txt","sha256":"37f133104c00e431ccacd117c63d4aacfcd739c7f266b96f47ed603a47472ca2"}
  ],
  "claims": [
    {"id":"scope","draft":{"quote":"across the network"},
     "evidence":[{"source_id":"ops","role":"qualify","quote":"Only the pilot depot reported data."}]},
    {"id":"cause","draft":{"quote":"The pilot improved reliability"},
     "evidence":[{"source_id":"ops","role":"context","quote":"On-time stops rose from 86% to 91%."},
                 {"source_id":"ops","role":"qualify","quote":"The comparison week included a storm."}]}
  ]
}
```

从含 `SKILL.md` 的技能目录运行；如果样本保存在别处，参数改为实际路径。

```sh
python -X utf8 -B scripts/check_claim_sources.py claim-example/draft.md claim-example/plan.json --output claim-example/anchors.json
```

结果保存在 UTF-8 编码的 `claim-example/anchors.json` 中，状态为 `located`。省略 `--output` 可在终端直接查看。展开第一项的 `evidence[0].context` 能看到只有一家站点上报，而且比较周发生了风暴。就此样本，可把结论改成 “At the pilot depot, on-time stops rose from 86% to 91%. Weather differences between the two periods could also have affected the change.” 要保留全网或因果结论，需要补足其他站点或可比期间的证据。

## 怎样读和使用报告

- 只为要查的实际论点建条目，保留学生原话。不同主张在原稿中共用一句话时，用各自最有识别力的摘录。每个 `id` 唯一。自动工具不能发现从清单里整条漏掉的论点；审阅结论只覆盖列出的主张。
- `role` 填此次阅读中提出的候选关系。`support` 表示支持，`qualify` 表示限制适用范围，`contradict` 表示相反证据，`context` 表示背景，`insufficient` 表示虽有这段材料仍不足以判断。确实没有来源时用空 `evidence` 数组保留缺口。每个证据有当前主张内的顺序号，如 `E1`。核对给出的 `semantic_support` 为 `not_assessed`，需要读者判断因果、范围和规范性推论。
- TXT/MD 使用 UTF-8 文本行和列，Word 使用正文中的顺序段落（包括表格单元格内的段落），PDF 使用物理页及该页提取文本的行列，起止位置都从 1 算起。DOCX 的 `line` 为段落序号，正文以外的脚注、页眉和书目元数据等另查。折叠普通空白，保留标点、大小写和数字。遇到重句，在摘录上加紧邻的 `prefix`、`suffix`，或者指定正整数 `page` 缩小到某个 PDF 物理页。PDF 引文跨越页界时，分别选取页内片段。
- 每次定位保留摘录前后各至多 300 字符。页边可见的相邻页文本另外放在 `previous_page_end`、`next_page_start`。这是复核的起点；合同的例外条款、口径说明或图表脚注有时在更远处，必要时回到原始页。PDF 的阅读顺序、扫描、图像和 Word 隐藏内容可能需要目视确认。文本层能复制也可能被遮住，交稿版式另查[最终 PDF 核对](pdf-final-review.md)。
- `sources` 给出逐文件状态和观测指纹。原文换版会标出 `source_changed`，稿件换版会标出 `draft_changed`；先检查变更对推断的影响，再更新指纹。用稿件本身或它的逐字节副本当证据，会得到 `same_as_draft`。两个来源逐字节相同，会各自标出 `same_bytes_as`。不同文件也可能转述同一个通报，判断是否构成独立佐证要回看其来源关系。
- `visual_review`、`ambiguous`、`not_found`、`unknown_source` 等具体状态可定位缺口；报告保留其他成功的摘录。退出码 0 表示所有列入的主张和出处都找到唯一文本位置，退出码 1 表示有待查条目，退出码 2 表示计划无法解释，例如重复 ID 或无效指纹。程序读取本地文件，仅 PDF 需要本机已有的 pypdf 或 pdfplumber。只有聊天时可直接贴关键段落和来源上下文，按同样的问题逐条讨论。

## GitHub 依据

SciFact 的数据将一条主张对应到文献中的一组证据句，并区分支持与反驳；一篇被引用的资料可能没有提供直接证据。本工具将该方法用于课程案例的本地原稿与材料。FActScore 把长回答拆成可核实的事实单元，此处借用拆分粒度，给每条实际主张保留可人工判断的上下文。公开项目及其模型、数据无需安装。[SciFact 数据说明](https://github.com/allenai/scifact/blob/a0d6b7f559a24bd6e8890eaa9c0dafc79cfe2cc6/doc/data.md) · [FActScore](https://github.com/shmsw25/FActScore/blob/8a3a5c5b7f21ae6c11b8b4af8b5839980a58eac7/README.md)
