# 对照审定 Word 正文与实际交付 PDF

准备原先审过的 DOCX 和本次实际选中的 PDF。在解压后的技能目录运行下面的命令。文件可以在不同目录，示例路径可替换为实际路径。

```sh
python -X utf8 -B scripts/check_export_text.py "定稿.docx" "准备上传.pdf"
```

两侧都在本地读取。报告保存两个 SHA-256 和 PDF 读取器名称。若刚修改 Word，请重新核对 PDF；二者的指纹各自识别一个文件，同一论文的两种格式本来就有不同指纹。PDF 文本提取需要本地的 pypdf 或 pdfplumber。两者均不可用时，工具保留待目视核验状态。

## 怎样阅读差异

- `text_matches`（退出 0）表示所读范围内的词、数字和标点顺序相符。分页和普通换行可以不同。仍须查看最终页面上的表格位置、字体、遮挡、裁切和文字可见性。
- `differences`（退出 1）表示可提取正文存在差异。每次变更给出 `operation`、Word 段落序号、PDF 物理页，以及两边实际的 `tokens`。如果从原稿中找不到对应新增内容，或在 PDF 中找不到被删内容，空的一侧用 `after` 和 `before` 标注邻近位置。比如 Word “Revenue was 105.” 与 PDF “Revenue was 150.” 会得到一项数值替换。
- `needs_visual_review`（退出 1）表示有证据缺口。`visual_review_reasons` 说明原因，`uncertain_pdf_pages` 标出空白、含图或异常文本页。可提取文字产生的差异仍列出。多处相同句子可有多种对齐方式，结合相邻段落确认。
- 输入无效或检查期间文件被替换会退出 2。先确认拿到的是所需的 Word 版本和上传用 PDF，再运行检查。

Word 段号按正文和表格单元格内段落的文档顺序从 1 起算，含空段落。PDF 页号从文件第一页起算。表格按读出的文字顺序比较；数值归属哪一行哪一列，还需看原表与渲染版式。每个差异片段最多展示 30 个词元，最多显示 30 个片段，`difference_count` 给出实际差异片段数。

普通空白与跨页排版不会增加词元。中文字可逐字跨行，英文单词之间的边界、大小写、标点及数值符号保留。断行连字符、提取时改变的阅读顺序或连字可能产生差异，请回到列出的物理页查看。

只有 DOCX 实际引用的单行固定页眉或页脚与 PDF 当前页首或末行相符时，才略去对应行。单节 Word 的普通自动页码也可识别，前提是没有自定义编号，页眉或页脚仅含一个 PAGE 域，PDF 对应边缘始终按实际物理页逐页核对。若正文中有同值的独立数字段落，会在 `ambiguous_page_numbers` 列出待核页。所有略去的文字及其物理页号保存在 `excluded_running_lines`。其他复杂页眉页脚、多栏、合并表格、正文域、图形或隐藏内容需要人工检查。

只有聊天功能时，可给助手 Word 关键段落、PDF 对应页截图及两边的文件名，让它列出可核对的金额、结论与缺失部分。文件材料不全时，保留实际核到的范围。

## 设计与复验

本流程参考 JoshData/pdf-diff 先对齐文本、保留变化位置再回到原页查看的做法，并复用课程包原有的 Word 正文和 PDF 提取器。pypdf 的文档说明了页眉页脚、定位坐标和 OCR 等差异来源。[pdf-diff](https://github.com/JoshData/pdf-diff/blob/cca00dba3704d414cd5e41c34277a77271d70ff8/README.md) · [pypdf 文本提取](https://github.com/py-pdf/pypdf/blob/966627c0534de8c684bfd98d97b6bb7e862dd266/docs/user/extract-text.md)

```sh
python -X utf8 -B -m unittest discover -s tests -p test_export_text.py -v
```
