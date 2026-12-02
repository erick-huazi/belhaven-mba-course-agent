# 9.0 GitHub 候选评分与 APA 引用实测

截至 2026-11-27，[8.0](github-selection-v8.md) 已有引文定位、显式引用键对照和单条结构化书目比较。教授对 MBA624 提出的 APA 一致性建议仍需要做一件费时的事：从最终 Word 或 PDF 整理出有哪些引用、分别指向哪条书目。9.0 直接在交付文件上做这一步，并允许用独立目录检验已经配对的书目。教学反馈在此用于选择功能；稿件和个人信息留在原项目。

## 八个候选怎样取舍

按任务契合度 40%、证据可核性 25%、跨软件移植性 20%、落地成本 15% 评分（成本越低分越高）。各栏 1–5 分分别乘 8、5、4、3 后求和，满分 100。校准对象是本课程助手里的引用核查。这些是工程取舍分，每个源码链接固定到已阅版本。

| 候选与源码 | 契合 | 可核 | 移植 | 成本 | 总分 | 纳入范围和理由 |
|---|---:|---:|---:|---:|---:|---|
| [Open Science Skills · Citation Check](https://github.com/scdenney/open-science-skills/blob/3e1eabe022fb6fe4bc897fa0d3c401b78740cd3d/plugin/skills/citation-check/SKILL.md) | 5 | 5 | 5 | 4 | 97 | 逐项双向核对正文与文末。已配对、明确字段冲突、存在可能候选及资料未核分别报告；可保留已完成的部分。 |
| [CSL · APA 7 样式](https://github.com/citation-style-language/styles/blob/3c6698d791a83016d699f50cbbea857f6ee3d2f8/apa.csl#L2214-L2272) | 5 | 5 | 5 | 4 | 97 | 从输出样式反查可见作者、同年后缀、缩写作者列表及姓名首字母的消歧作用。在最终稿中核对已经出现的标法。 |
| [Zotero · CSL JSON 导出器](https://github.com/zotero/translators/blob/6538b03fa30878ee48840ffc237e3c39c57bc1cc/CSL%20JSON.js) | 5 | 5 | 4 | 5 | 96 | 直接接受 Zotero 导出的本地 CSL-JSON 数组，保留作者顺序、机构名与书目 ID。数条相似出版物可同时作候选。 |
| [Crossref · REST API](https://github.com/CrossRef/rest-api-doc/blob/00b1cc2c90e62d49c82f5381710590a6d9ca53ff/README.md) | 4 | 5 | 5 | 4 | 89 | 用两条真实 DOI 的登记数据检验题名与标识符的独立对照，支持没有内置 ID 的登记记录。使用学生的稿件核查时，网络查询按具体任务进行。 |
| [UCL-ERL · Citation Integrity Auditor](https://github.com/UCL-ERL/skills/blob/60cd9f2abb66335f9e189f50a85e8c0be7334b09/skills/writing/citation-integrity-auditor/SKILL.md) | 4 | 4 | 5 | 5 | 87 | 它还考虑引文是否真正支持论断。沿用 8.0 的原文上下文审阅，避免对同一主张重复打分。 |
| [GROBID · Bibliographical References](https://github.com/grobidOrg/grobid/blob/e82a1fae9de6774e0f6ea66418b9d616c8143d96/doc/training/Bibliographical-references.md) | 5 | 5 | 3 | 2 | 83 | 借鉴先切分条目再解析作者与日期的做法，利用已有 Word/PDF 阅读器保留位置。上游面向大批量论文的模型服务不随包安装。 |
| [K-Dense · Citation Management](https://github.com/K-Dense-AI/claude-scientific-writer/blob/529b9f73ab4b48925027145800d7b49e96ccfd3c/.claude/skills/citation-management/SKILL.md) | 4 | 5 | 4 | 4 | 85 | 采用独立书目数据对照 DOI、作者、日期、题名的做法，将此前逐条手录结构化记录扩展至直接检查普通参考文献。 |
| [Agents4Academia · Verify Citations](https://github.com/Agents4Academia-AI/citation_verification/blob/67647a470c854cc5b021664cefd77230a2cdc650/.claude/skills/verify-citations/SKILL.md) | 4 | 5 | 4 | 4 | 85 | 在改稿环节区分出版版本和指向另一部作品的 DOI。若现有证据只表明写法不同，先查学生实际阅读的版本。 |

标准字段另依据 [CSL-JSON schema](https://github.com/citation-style-language/schema/blob/40b3ce0bbbda517ad14b98c93a2c65ab4cde56a9/schemas/input/csl-data.json)。课程包使用独立编写的读稿和核对程序，外部数据库与模型均非运行时必需。只有 PDF 读取沿用原有的可选 PDF 引擎。

## 三种验证

**两份真实出版记录。** 从 Crossref 下载 Kahneman 与 Tversky 的 1979 年论文及 Tversky 与 Kahneman 的 1974 年论文登记记录。测试稿引用前者，故意把后者的 DOI 接到第一条参考文献末尾。文内作者与年份能正常配对，独立目录核查仍标出题名与 DOI 指向不同记录。换回第一篇的 DOI 后，所查字段全部一致。这也发现了一个互操作问题：这两份登记记录带完整 DOI，却都没有 Zotero 式条目 ID。现已可直接以 DOI 为记录标识。[1979 年登记记录](https://api.crossref.org/works/10.2307/1914185) · [1974 年登记记录](https://api.crossref.org/works/10.1126/science.185.4157.1124)

**同一份课程作业的两种实际版本。** 对本项目 MBA624 Unit 6 的可编辑 Word 稿和拟交 PDF 进行本地只读核查。两份各识别出六处作者年份记录和四条书目。Word 中三处能直接配对，另外三处使用机构简称，给出两个机构全称供核实。PDF 已在首次出现时引入相应全称和简称，六处均能与书目对应。这个差异来自两份文件的可见文字。审阅者应优先看实际交付版本，再决定哪条建议仍然适用。两份文件核查前后哈希一致，原稿和任何私人记录均未打入发布包。

**独立试用及误报修正。** 另一会话自写样稿与独立目录，以二手资料引用旧研究，并把另一本书的年份由 2023 写成 2024。程序保留原作者信息，只要求配对实际阅读的来源；同时定位到另一条错年。改回 2023 后两条均通过。加入调查时段“January 2020 to December 2022”曾误报待核。现已限定识别完全由起止年月构成的区间，重跑相同稿件时只识别出两条真正的引文。另设回归检查，保留姓氏为 May 的正常引注。此试用评估特定规则和工具行为，尚未对不同宿主模型的改稿质量做整体对照。[虚构三稿演练](apa-audit.md) · [英文改稿练习](apa-revision.md)
