# 6.0 GitHub 选型与融合验证

本轮选题来自真实交付格式。课程项目以 Word 写作，但有多项作业实际上传 PDF。对同一份带遮挡的样本，5.0 发布包的综合入口要求选择 DOCX，6.0 能核对实际 PDF 并定位第一页的遮挡。此前已有的单项 PDF 页数工具继续使用。

比较了两个可读的 Agent Skill 和八个工具项目。按本课程助手的用途打分，权重沿用[上次选型](github-selection-v5.md)：任务契合度 40%、证据可核性 25%、跨宿主移植性 20%、落地成本 15%（成本越低得分越高）。每项 1–5 分，总分为四栏依次乘 8、5、4、3 后相加。不同宿主的原生应用和解析库可用性影响落地成本。分数是本项目的工程判断。链接指向核对过的固定提交。

| 候选 | 契合 | 可核 | 移植 | 成本 | 总分 | 采用方法或取舍 |
|---|---:|---:|---:|---:|---:|---|
| [OpenAI · PDF Skill](https://github.com/openai/skills/blob/49f948faa9258a0c61caceaf225e179651397431/skills/.curated/pdf/SKILL.md) | 5 | 5 | 5 | 4 | 97 | 吸收逐页渲染再查看的工作方法。纯聊天版也提示检查拟交页面；本地工具另可对照已审排版并生成差异图。 |
| [Anthropic · PDF Skill](https://github.com/anthropics/skills/blob/e4bb5d960d87126ff3b3a8af1a104b7db67560ba/skills/pdf/SKILL.md) | 5 | 5 | 5 | 4 | 97 | 把逐页读取、表格提取和表单识别接到同一份实际文件。学生可直接从页号与表序号找到待核项目。 |
| [pdfplumber](https://github.com/jsvine/pdfplumber/blob/af4c1b149d736e876197c345a6b0378d17b3d189/pdfplumber/table.py) | 5 | 5 | 4 | 4 | 93 | 实际使用线框、交点和单元格坐标识表。复用 5.0 行键比较，补充遮挡、歧义及单位处理。 |
| [pypdf](https://github.com/py-pdf/pypdf/blob/966627c0534de8c684bfd98d97b6bb7e862dd266/docs/user/reading-pdf-annotations.md) | 5 | 5 | 4 | 4 | 93 | 实际读取各页注释、链接、表单字段及附件目录。按对象类型报告，保留页码与字段值状态。 |
| [pypdfium2](https://github.com/pypdfium2-team/pypdfium2/blob/ee2be5c705e2cf86c51ffd8b884e6fd99906a931/README.md) | 5 | 5 | 4 | 3 | 90 | 实际在同一 PDFium 引擎渲染候选和参考，记录引擎版本、页尺寸和像素差异位置。新环境需有可用的二进制轮子。 |
| [JoshData · pdf-diff](https://github.com/JoshData/pdf-diff/blob/cca00dba3704d414cd5e41c34277a77271d70ff8/README.md) | 4 | 5 | 4 | 4 | 85 | 借鉴文字差异回到原页定位的方法。课程版用已审 Word 与拟交 PDF 两种来源，比对保留数字、大小写和标点的词元。 |
| [diff-pdf](https://github.com/vslavik/diff-pdf/blob/092e6e31968cf28984c201a8c300f76f0020fbe4/README.md) | 5 | 5 | 3 | 2 | 83 | 借鉴将差异呈现在页面上的做法。在现有 Python 工具链独立实现左右对照图，省去单独配置桌面比较程序。 |
| [Camelot · Lattice](https://github.com/camelot-dev/camelot/blob/de07faedfecd55937ec88532d8aeb940fd025f24/camelot/parsers/lattice.py) | 4 | 5 | 3 | 2 | 75 | 对照线框提表方法。现有依赖已能处理本次样表，边框歧义时交给人看原页。 |
| [qpdf](https://github.com/qpdf/qpdf/blob/47c4d79f0e02587c25d00c852b395336334d59e4/manual/cli.rst) | 3 | 5 | 3 | 3 | 70 | 附件列表与 JSON 输出适合独立技术核对。课程版用现有 Python 读取器满足此项需要。 |
| [OCRmyPDF](https://github.com/ocrmypdf/OCRmyPDF/blob/cbcf5adcf7fa3d3ba354b0cebd5727ffa32232c3/README.md) | 3 | 4 | 3 | 2 | 62 | 适合为扫描件生成可搜索文字层。本轮保留拟交 PDF 原件，扫描表里的小数、负号和单位直接回到页图确认。 |

## 如何核实融合效果

- 所有子检查都对综合入口固定下来的同一份拟交文件运行，报告带 SHA-256。正文对照按 Word 段和 PDF 物理页定位；案例表对照要求独立数据来源。阅读结果时可区分“看到的文字不同”“页面画面不同”和“缺证据”。
- 三份合成稿接受相同的五项检查。带错稿的缺句、错值和便签使四项需处理，正文页数在限额内。白块稿的文字、表、页数和审阅标记均通过，独立排版对照定位到第 1 页。修正版在五项检查中均通过。样稿、计划和对照图都可从发布包本地复现。[示例与命令](pdf-final-review.md)
- 上游工作方法进入了跨软件指令，具体 PDF 工具按环境选用。此次发布包只分发课程助手自有代码、说明和合成示例图。GitHub 项目的适配分用于选择实现途径，教师的 rubric 与正式成绩继续分别记录。

## 独立试用

另给第一次接触此技能的试用者一组未用于开发的两页合成资料，只提供正常核查入口、原始 Word、独立 CSV、已审排版以及拟交 PDF。它打开了左右对照图，准确指出第 1 页第二句虽然能复制，读者却看不到；第 2 页 Inland 的 270.30 USD 应改成 207.30 USD，还缺 North 的 64.80 USD。它同时确认 Coast 的 513.25 USD 正确，行序变化单独说明，并正确按本题口径计为两页。试用在本机的文件和 Python 环境完成。

另外只读试跑了两份既有的七页 Word/PDF 交稿。第一份逐页识别出 7 个自动页码，正文对照一致；第二份遇到复杂页眉，保留具体差异供目视核验。随包分发的示例均为合成数据。

## 发布验证

从发布 ZIP 解压到带中文和空格的新目录后，Skill 格式校验通过。241 项单元测试全部通过，无跳过，其中 58 项为本轮新增。另从同一解压目录实际运行三份 PDF 演练稿、两份 Word 演练稿、4.0 和 3.0 的既有演练、七项课程流程回归。重新生成的遮挡对照图与随包图逐像素一致。完整测试可从技能目录运行。

```sh
python -X utf8 -B -m unittest discover -s tests -q
```
