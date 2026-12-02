# 在拟交文件中找出需要改的 APA 引用

先选学生真正要交的那份 Word 或 PDF。给学生的清单应当回答三个问题：正文在哪里、读者能沿这处引文找到哪部作品、目前有足够依据改哪几个字。只需要文案时，直接给出局部改句。[有英文改句的示例](apa-revision.md)

## 从一份文件开始

在解压后的 Skill 目录运行。Word、TXT 和 Markdown 使用 Python 3.10+ 标准库，PDF 文本提取可用 pypdf 或 pdfplumber。扫描图、页序或文字可见性存疑时，查实际页面。[PDF 核查](pdf-final-review.md)

```sh
python -X utf8 scripts/review_apa.py "论文.pdf" --summary
python -X utf8 scripts/review_apa.py "论文.docx" --catalog "已核书目.json" --output "引用核对.json"
```

第一条直接给出中文修改清单。第二条保存完整的 UTF-8 报告，路径可含空格和中文。正文记录保留作者、年份、参考条目位置、找到的候选及可识别的页码提示。程序逐处列出遇到的冲突，一篇作品的多次引用可对应同一条参考文献；清单的处数与来源总数可以不同。

若可识别的正文引注全部属于私人通信，且没有其他材料读取缺口，无须为此单独建一页参考文献。同一稿中只要还出现需要书目条目的出版物，就继续核对文末。

- **年份不同。** 同一作者或作者组只有其他年份的条目时，同时查看正文和文末，再从版权页或独立出版记录确定实际读过的版本。仅凭两处不一致，无法判断该改哪一边。
- **名称写短。** 已明确建立的机构别名可以继续配对。遇到没有定义的缩写或截短机构名，查看候选全称、所在位置和首次提及。姓名首字母、同年后缀及其他作者常常有助于区分同姓作品。
- **正文未找到对应条目。** 可辨识的私人通信通常只在正文标注；二次引文应追到实际查阅的来源。可能匹配到的候选保留为待确认。若学生另列了教师要求的延伸阅读，先看教师是否要求这部分也在正文引用。
- **扫描页或特殊格式。** 工具主要识别英文作者年份式引文，报告以可读取的范围为准。参考标题不清、附录、脚注、无法可靠拆开的条目和带图页面可需要人工检查。斜体、悬挂缩进、书中页码是否正确以及原文是否支持论点，要结合版面和原始来源核验。[检查引语](citations.md) · [审阅论证](case-review.md)

## 可选的独立书目

Zotero 可以导出 CSL JSON；也可以将从教师指定版、出版社或 DOI 登记记录核实的项目整理为 CSL-JSON。输入支持单条对象或多条记录的数组。保留 `title`、`author`、`issued.date-parts`，以及确有依据的 `DOI`、`edition`。常用 Zotero 导出有 `id`；缺少内置 ID 的登记记录可用完整 DOI 区分。书库可以多于论文使用的资料。只有另一份引用软件导出、由同一草稿自动生成的清单时，须说明来源的局限。

工具用书目条目中的可见题名或 DOI 寻找候选，再对照作者顺序（姓氏或机构全称）、出版年份和可识别的数字版次。题名与 DOI 指向不同记录时保留两个候选。目录中无候选、版本有多种解释、字段缺失时，报告要说明还需哪项证据。DOI 能否在线解析、期刊是否撤稿、研究是否支持学生的论点，需要分别查核。若需核对作者名、期刊与出版者的更多字段，使用[两份书目记录比较](metadata.md)。

## 用三版虚构原稿试跑

```sh
python -X utf8 scripts/demo_apa_review.py --examples apa-example
python -X utf8 scripts/review_apa.py apa-example/initial.docx --catalog apa-example/library.json --summary
python -X utf8 scripts/review_final.py apa-example/paired.docx --plan apa-example/paired-plan.json
python -X utf8 scripts/review_final.py apa-example/revised.docx --plan apa-example/revised-plan.json
```

| 版本 | 正文与书目 | 独立目录核查 | 应做的修改 |
|---|---|---|---|
| initial | 正文 Chen 2021 与书目 2020 不同，Rivera 没有条目 | Chen 的 DOI 指向 Rivera 的作品 | 核实原作，统一年份、补实际读过的作品并改正 DOI |
| paired | 两处作者年份已配对 | Chen 的 DOI 仍指错作品 | 按独立记录修正 DOI |
| revised | 两处均配对 | 所查字段一致 | 已核范围无待改项 |

如只想试用，可省去 `--examples`，演练会在临时目录运行。要在已有交稿计划中使用，加 `"apa": {}` 或 `"apa": {"catalog": "library.json"}`。目录相对计划文件解析；APA 与页数、表格和案例核查可在同一份快照上运行。可用 `--expected-sha256` 指定已确认版本。独立工具退出码 0 表示限定范围内相符，1 表示有发现或与指定版本不符，2 表示输入、文件变动或读取问题使检查无法完成。输入文件保持原样。
