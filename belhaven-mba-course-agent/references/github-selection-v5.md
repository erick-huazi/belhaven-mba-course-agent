# 5.0 GitHub 选型与复验

本次围绕“这份返修稿究竟改了什么、表里有没有抄错、我拿到的是不是检查过的那一版”比较九个候选。其中四个有可阅读的 Agent Skill 指令。其余候选用于核实文档结构、表格或文字比较方法。GitHub 链接固定到本次检查的提交。

沿用[前一版](github-selection-v4.md)的工程适配评分。任务契合度占 40%、证据可核性占 25%、跨软件移植性占 20%、落地成本占 15%（越易落地越高）。四栏各打 1–5 分，总分依次乘 8、5、4、3 后相加。分数用于说明为何采用某个机制，运行表现由下方独立记录衡量。

| 候选及核对材料 | 契合 | 可核 | 移植 | 成本 | 总分 | 决策及对应产物 |
|---|---:|---:|---:|---:|---:|---|
| [Superpowers · verification-before-completion](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/verification-before-completion/SKILL.md) | 5 | 5 | 5 | 4 | 97 | 吸收当次执行、核对输出后再下结论的做法。综合入口对同一快照运行所选检查，错稿和漏证据分别报告。 |
| [Paper Skills · responding-to-reviewers](https://github.com/akontadakis/paper-skills/blob/d6e6238e256353b92d290af70135fe74c1412138/responding-to-reviewers/references/change-ledger-file.md) | 5 | 5 | 5 | 4 | 97 | 用一条意见对应一项改动的记录连接旧稿、新稿和拟发回复。只有旧稿本无而新版确实出现时，才把指定摘录视为新增。 |
| [csv-diff](https://github.com/simonw/csv-diff/blob/26903b74eefcd65be761810f51b0e55c033bde66/README.md) | 5 | 5 | 4 | 4 | 93 | 以稳定行键对照源表和选定的 Word 表格，保留漏行、增行、错值和双方行号。课程版进一步检查列名及单位。 |
| [Anthropic · docx](https://github.com/anthropics/skills/blob/e4bb5d960d87126ff3b3a8af1a104b7db67560ba/skills/docx/SKILL.md) | 5 | 5 | 4 | 3 | 90 | 核实 Word 包内批注、内容和修订标记的关系。采用只读检查；解决批注和接受修订是学生或审阅者按作业要求作出的决定。 |
| [python-docx](https://github.com/python-openxml/python-docx/blob/e45454602b53e8e572b179ccf1c91093ec9f4ed7/docs/dev/analysis/features/comments.rst) | 4 | 5 | 5 | 4 | 89 | 用批注引用与部件的真实结构核对实现，另用公开 API 创建带批注、页眉和表格的 Word 测试稿。运行预检本身使用标准库。 |
| [CPython · difflib](https://github.com/python/cpython/blob/5dbe2ac850b7b180685ed6008d5b9d459fd4934f/Lib/difflib.py#L492-L545) | 4 | 5 | 5 | 4 | 89 | 对前后文提取的行级改动进行配对。旧句删在一处、新句添在另一处时保留人工复核。文字变更能否充分回应教授仍须读原文。 |
| [Anthropic · validate-data](https://github.com/anthropics/knowledge-work-plugins/blob/5e504ae11498f2b8daa30d86b7dab97b2ecd8092/data/skills/validate-data/SKILL.md) | 5 | 4 | 4 | 4 | 88 | 核对数据和解释依据。报告分别列数值差异、证据缺口与已定位文本，避免将机械检查直接换算成成绩。 |
| [daff](https://github.com/paulfitz/daff/blob/ad5a02efd58ea7a2a70bb888f65ab610d136db28/README.md) | 4 | 4 | 5 | 4 | 84 | 按任务处理行序是否有意义。案例表默认按键配对，另记顺序变化；若教师规定顺序，审阅者可据此判断。 |
| [Microsoft · MarkItDown](https://github.com/microsoft/markitdown/blob/ed178952a6672abdfd35b5f9e76a80b6cefc086e/README.md) | 3 | 3 | 4 | 3 | 64 | 对快速提取文章内容有用。审查 Word 里的批注和待处理修订需要其原始部件，本版直接读取 DOCX，省去中间转换。 |

## 运行和复验

如果手头只有最后一份 Word 稿，直接运行第一个命令即可得到其中的审阅标记。要做完整演练，请按[一次核对一份 Word 定稿](final-review.md)生成案例包；其中有可以打开的 Word 原件、CSV、教授意见和核对计划。所有样本均为虚构。本包没有随附上游指令全文，课程工具为独立实现。

```sh
python -X utf8 -B scripts/review_final.py final.docx
python -X utf8 -B scripts/demo_final_review.py
python -X utf8 -B -m unittest discover -s tests -q
```

朴素的正文搜索有一项可直接检验的局限。我们从存档的 4.0 发布包调用原有逐题覆盖命令，在一份独立的合成返修稿中准确找到了 Q 的回答，并报告 `answer_quality=not_assessed`。5.0 检查同一个文件时，仍保留这项定位，同时检查原表、旧稿和 Word 批注。这是对不同核查范围的实测；不能由此推算跨模型表现或教师评分。

## 发布验证

- 独立试用者只拿到拟交稿、旧稿、教师意见、源表和计划，实际运行了综合入口。它准确指出 West 应从 38.50 改回 83.50 USD、漏了 North 的 56 USD、解释句原稿已有，另有一条批注和未填写的来源。它给出了补充证据的具体办法，并将“已按意见修改”留到有相应证据后。此项试用使用本地文件能力。
- 可复跑的干净稿和带错稿共用同一套检查入口。带错稿四项中三项需处理，逐题定位通过；纠正金额、补充新的核实办法、处理标记后，四项所选检查均通过。另对既有课程 Word 论文只读试跑了标记检查，个人论文不随包分发。
- 独立代码抽查复现了一处字符提取问题：Word 可把数字前的不换行连字符单独存储，此前会将带该符号的数当成正数。现已保留原字符、把该单元格标为待核，并加入完整入口回归。显式隐藏的 Word 文字也会转入视觉复核。
- 解压版完整套件为 183 项单元测试，涵盖 4.0 原有的 136 项。另复跑 5.0 两份演练稿、4.0 的 5 项综合判断、3.0 的 3 个综合场景及 7 项既有流程案例。上游项目的适配评分、自动化测试与正式课程成绩分别记录。
