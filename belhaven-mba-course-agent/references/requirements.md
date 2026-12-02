# 核对一道作业的每个小问

适用于案例有多个编号小问，或一个小问同时要求解释、举例和提出建议的作业。先只看当期题目，将可独立漏答的要求逐一编号，保留教师原句和出处。完成后回读原题，数一遍小问。原题清单同时遗漏的要求，程序也无法发现。

然后打开拟提交的最终稿，逐题选一段能说明“在此回应了什么”的原句。对于“解释原因并提出建议”，可以使用 `Q2-reason` 和 `Q2-action` 两项；是否给分取决于教师标准和对实际答复的审阅。同段确实能回答两题时，可以分别圈出各自的证据句，也可把重合交给审阅者说明。

## 在自己的作业上使用

在含 `SKILL.md` 的技能目录运行命令。假设题目从课程作业页抄入 `questions.json`，内容为：

```json
{"source":"Practice case, questions 1–2","requirements":[{"id":"Q1","question":"Identify the responsible party."},{"id":"Q2","question":"Recommend a corrective action."}]}
```

运行以下命令生成空白对照表。把控制台的完整 JSON 存为 UTF-8 的 `mapping.json`，原有的题单和定稿指纹都保留。

```sh
python -X utf8 -B scripts/check_requirement_coverage.py questions.json --template-for final.docx
```

在 `responses` 数组填入实际摘录。比如在 Q1 填 `{"id":"Q1","quote":"The audit committee reviewed the report."}`，Q2 暂留空。如果该句在定稿中只出现一次，Q1 将显示 `located` 并给出位置，Q2 将显示 `unmapped`。先回到正文检查 Q2 是否已有建议，再决定补录定位还是修改正文。

```sh
python -X utf8 -B scripts/check_requirement_coverage.py questions.json mapping.json final.docx
```

- 可以使用 UTF-8 TXT、Markdown、DOCX 或已渲染的 PDF。DOCX 读取正文及表格的段落文本，行号对应提取的段落。遇到图形、公式、扫描页或不可读 PDF，结果会要求目视核查。PDF 使用本地可选引擎，输出物理页。关键文字落在脚注、页眉或文本框时，用最终渲染版核实。
- 如已核实 PDF 第 2 至 3 物理页是正文，在映射文件顶层加 `"body_range":{"pages":[2,3]}`。文本文件可用 `"body_range":{"lines":[4,12]}`。报告列出实际搜索范围。省略范围会搜全部提取文字，须核实命中位置属于作答正文。
- 一句话出现多处时，可在该条 `response` 加上紧邻的 `prefix`、`suffix`，或在 PDF 中加整数物理页 `page`。工具采用 3.0 的引语定位算法，折叠空白并保留大小写、标点及原始行列。跨 PDF 页的证据请选取单页内能定位的摘录，两页论证由审阅者一起阅读。
- `shared_passage` 会列出与本题摘录重合的其他 ID。`prompt_text_only` 表示摘录只找到了题干里的字句。`ambiguous`、`not_found`、`visual_review` 分别表示多处命中、在可读范围内找不到、内容有待人工核实。`unexpected_ids` 列出对照表中不在本次题单内的编号。
- 命令退出码 0 表示题单中各项都有已定位、互不重合的摘录，1 表示需要复核，2 表示输入无效。换了定稿或改过题单，报告会列出 `stale_bindings`；根据实际变更重新核对后再生成对应版本的映射。只要题目有独立评分表，再按[教师评分表](rubric-alignment.md)评估内容质量。

## 可复跑的合成例子

从技能目录运行下面这条命令。它在临时目录生成题单、定稿和映射，调用真实命令行核对漏项、换稿、同一证据被两题复用和完整定位等情况，另有一例专门检查“引文只能在正文范围以外找到”。

```sh
python -X utf8 -B tests/test_requirement_coverage.py -v
```

## 隐藏文字

Word 段落中显式设置为隐藏的文字需要回到最终渲染页确认。使用脚本时，这类文字会进入视觉复核，避免把隐藏的答题文字算成可读的正文。

## 上游机制

GitHub Spec Kit 的 `speckit.analyze` 建立独立的要求与任务清单，逐项核对覆盖，汇报遗漏和位置冲突。本工具将要求对应到学生最终稿中能复核的摘录。StrictDoc 的文件追踪将要求编号联系到具体文件或源码范围，这里据此保留题号、文件指纹及起止位置。这两套项目均作为设计依据，本包采用本地独立实现。[Spec Kit 分析命令](https://github.com/github/spec-kit/blob/f2010547121b3351e4923fe467205079e4593a32/templates/commands/analyze.md#L108-L155) · [MIT 许可](https://github.com/github/spec-kit/blob/f2010547121b3351e4923fe467205079e4593a32/LICENSE) · [StrictDoc 用户指南](https://github.com/strictdoc-project/strictdoc/blob/76f9de1300ddf740ea1b4240199286cbf5839590/docs/strictdoc_01_user_guide.sdoc#L3396-L3426) · [Apache-2.0 许可](https://github.com/strictdoc-project/strictdoc/blob/76f9de1300ddf740ea1b4240199286cbf5839590/LICENSE)
