# 检查准备上传的 PDF

在含 `SKILL.md` 的技能目录运行，参数指向学生拟上传的最终 PDF。工具使用宿主当前 Python 环境的 `pypdf`。本次实测版本为 6.21.4。输出 JSON，输入始终只读。

```sh
python -X utf8 -B scripts/check_pdf_review.py "final paper.pdf"
```

报告标出文件名、完整 SHA-256、物理页数、链接数量及书签根目录是否存在。逐页查找 PDF 中保留的批注，位置用从 1 开始的物理页码和该页批注序号表示。PDF 内已有表单时，还会核对字段树及实际页面上的控件。

| 发现或状态 | 应怎样处理 |
|---|---|
| 边注、突出显示、弹窗、删除线等 `review_markup` | 按页打开查看。弹窗可附属于同一条意见；计数对应 PDF 对象。若原题要求提交带标记的材料，先对照该要求再决定是否保留。 |
| 普通网页或文档跳转、书签 | 正常导航链接和书签分别登记。没有明确导航目标的链接或其他作用的链接显示为 `other_link`，需回到原页确认。 |
| `file_attachment`、`embedded_file`、`associated_file` | 分别标出页面附件、目录名称树中的文件和目录/页/批注关联文件。检查目标文件名是否应随作业提交。预检只读取条目，不导出附件内容。 |
| `form_field`、`form_widget`、`xfa_form` | 表单字段和同一字段的页面控件会分别出现。值状态为 `present`、`absent`、`empty` 或 `off`。报告不列实际填写内容。在原 PDF 表单视图核对字段值及其显示。 |
| `other_annotation` | 工具记录了其他类型的标记，在阅读器中定位其用途。 |
| `clear`／退出 0 | 本次读取的结构范围内没有待核标记。页数、正文导出是否完整和最终版式仍需相应证据。 |
| `needs_review`／退出 1 | 查看 `findings`，在对应位置人工判断。 |
| `incomplete`／退出 2 | 密码保护、读取器缺失、结构不完整或文件变化等情况见 `reason` 和可用的错误信息。保留实际提交版本的证据，转到能打开该文件的阅读器复核。 |

普通文本聊天环境可让学生提供对应页、批注列表、附件列表或表单的截图，说明能从哪些材料确认哪些信息。Word 批注可能已烘焙成 PDF 页面的普通文字；PDF 预检只能识别仍存在的结构化标记。对扫描图、图上绘制的批注及已扁平化的表单，应查看渲染页。结构检查没有验证链接内容、表单答案或附件内容，也不评判教师成绩。

## 复验及设计来源

```sh
python -X utf8 -B -m unittest discover -s tests -p test_pdf_review.py -v
```

测试生成真实 PDF，涵盖普通链接和书签、物理第 2 页上的多类批注、名称树和页面附件、表单继承及值状态、未知标记、损坏和加密输入。测试同时检查 PDF 指纹与命令行退出码。只使用 Python 标准库的宿主能报告缺少 PDF 读取器。

- Anthropic PDF Skill 将可填写字段与其物理页、字段类型对应起来。课程版只读地报告字段名、页码和值状态。[表单步骤](https://github.com/anthropics/skills/blob/e4bb5d960d87126ff3b3a8af1a104b7db67560ba/skills/pdf/forms.md)
- pypdf 官方例子从页面 `/Annots` 区分链接、突出显示、弹窗及文件附件；交互表单还有独立于页面控件的字段树。课程版基于这些结构分别保留定位和目录证据。[注释与附件](https://github.com/py-pdf/pypdf/blob/966627c0534de8c684bfd98d97b6bb7e862dd266/docs/user/reading-pdf-annotations.md) · [表单字段](https://github.com/py-pdf/pypdf/blob/966627c0534de8c684bfd98d97b6bb7e862dd266/docs/user/forms.md)
- qpdf 的 `--list-attachments` 和 JSON 输出可用于外部核查附件目录。为保持现有 Python 工具链，这一版未捆绑其独立命令行程序。[qpdf CLI](https://github.com/qpdf/qpdf/blob/47c4d79f0e02587c25d00c852b395336334d59e4/manual/cli.rst)
