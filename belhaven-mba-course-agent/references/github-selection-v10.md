# 10.0 篇幅控制的 GitHub 选型与实测

2026-11-29。9.0 能判断最终 PDF 哪些物理页计入正文。10.0 解决后续编辑问题：哪些正文溢出、从哪里删合适，以及删完后原来的限定条件是否仍约束着同一项管理建议。这一轮选取三份写作 Skill 和四个与定位、导出相关的开源项目。下表链接固定到所读文件的版本。

| 候选 | 契合 | 可核 | 移植 | 成本 | 总分 | 在课程助手中的取舍 |
|---|---:|---:|---:|---:|---:|---|
| [Academic Writing Skills · Prose and Citation Editing](https://github.com/WenyuChiou/academic-writing-skills/blob/354ae82fe90a5f6a785564288308262ef0b398b3/skills/academic-writing-skills/references/prose-and-citation-editing.md) | 5 | 5 | 5 | 4 | 97 | 按段落各自承担的任务找重复。合并解释时复查证据、引文归属及例外，用同一段的真实改前改后词数展示效果。 |
| [Anbeeld · Writing](https://github.com/Anbeeld/WRITING.md/blob/e59d477d78b04176e3e8abb9d15aa238a132d51a/skills/writing/SKILL.md) | 5 | 4 | 5 | 5 | 95 | 将量词、条件、否定和因果强度列入改稿核对。可指定某个数字或条件必须仍在该判断的摘录中，再阅读前后文。 |
| [LibreOffice · Start Parameters](https://github.com/LibreOffice/help/blob/7076b3f10fdfca1b9b4ecf01601dfb7c24588495/source/text/shared/guide/start_parameters.xhp) | 5 | 5 | 4 | 4 | 93 | 用 Writer 实际导出 PDF。保留输入和输出指纹，用新文件名交付，按导出件确认分页。 |
| [Hypothesis · PDF Anchoring](https://github.com/hypothesis/client/blob/7fc7028a04e6a91f51a70cd8c180d2059c504e87/src/annotator/anchoring/pdf.ts#L425-L525) | 4 | 5 | 5 | 5 | 92 | 按摘录及前后文区分同文。缩稿后可以换位置，书目同页时显式截断搜索范围，遇到多处匹配留给审阅者。 |
| [pdfplumber · Text Extraction](https://github.com/jsvine/pdfplumber/blob/91b2b6cbca6efd8b94cc44f942385b1047f00661/pdfplumber/utils/text.py#L723-L770) | 5 | 5 | 4 | 3 | 90 | 延用可选 PDF 阅读器，输出物理页、提取行和正文摘录。词数描述当前排版下的溢出，重新排版后复算。 |
| [Brandon030722 · Academic Writing](https://github.com/Brandon030722/academic-writing-skill/blob/531fde1aff669eb6c8cd7ede0d2fe044ef24d339/academic-writing/SKILL.md) | 4 | 4 | 5 | 5 | 87 | 沿用学生的体裁、决策对象和篇幅要求，交付可粘贴的英文改稿。把需要核实的事实留在编辑说明。 |
| [unoserver · Local Conversion](https://github.com/unoconv/unoserver/blob/9f199eefb03a9b963beb9fc5b9857afb0feba2da/README.rst) | 4 | 5 | 4 | 4 | 85 | 借鉴独立用户配置和转换超时。单次课程交稿用临时目录运行本机 Writer，不部署服务。 |

评分沿用上一版的任务契合度 40%、可验证性 25%、跨软件移植性 20%、落地成本 15%。每项 1–5 分，成本越低得分越高。总分按四栏分别乘 8、5、4、3 后相加。分数是对本次课程工作流的工程判断；评分表可以按公式复算。发布包分发本项目编写的程序、教学指引和虚构例稿。历史版本与 APA 实测见 [9.0 选型报告](github-selection-v9.md)。

## 同一份案例给出了三个不同结果

用本机 LibreOffice 导出同一样式的三份 Word。初稿在第 3 物理页有 145 个可识别的正文词，全文参考文献另起一页。试删稿的正文缩到 2 页，却丢了“取消订单没有进入统计”的范围说明。修订稿也占 2 页，事先选定的五项内容都能在正文定位。旧版页数检查对后两份给出相同的两页结果；新增的保留项核对把中间稿标出。该例仅证明这五项可复核，完整论证仍应阅读两版原句。[打开三份例稿与复跑命令](length-review.md)

另有一段新编的英文董事会建议，按空白分词由 149 词改到 73 词。改稿保留已结、未结两种数据、统计范围、理论解释和下一步行动。新增两道行为题检查能否在明确词数内保留反证，以及更改 Word 后会否把旧 PDF 当成新稿的页数依据。[英文改稿示例](two-page-editing.md) · [行为评测](behavior-evals.md)

## 一次独立试用发现了什么

另一会话用未进题库的冷链案例生成了新的 PDF。原稿超出的正文只有 4 个词，后面紧接 References，诊断正确排除了书目。短稿将限制语只保留在同页的文献标题中，早期实现按物理页搜索，错误地判定措辞仍在正文。修正后可给两份稿分别指定独占一行的书目标题。同一失败样本重跑后返回 `needs_review`，忠实改写的对照稿仍可定位。重复或读不清的结束标题会要求复核。另一个版本把同样的词放在“委员会拒绝以下规则”之后，文本匹配依然成立。判断立场是否逆转，必须读包括否定词在内的完整句子。[限定正文范围及核验方法](condensed-draft.md)

在本地只读核查了一份真实的 MBA624 归档 PDF。物理第 1 页是封面，第 2、3 页是正文，第 4 页是书目。假设封面和书目均排除，则正文是两页。教师的“写到第三页”评语也一并保留。目前的归档和评语不足以确定教师当时采用的计页方式或所见版式；该次复核不改动学生文件、评语或成绩。
