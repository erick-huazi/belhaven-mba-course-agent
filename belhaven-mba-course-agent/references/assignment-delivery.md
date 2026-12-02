# 从作业题目生成可编辑的 Word

先在当前对话取得通知、题目和必要的案例资料，起草完整答案。有专用 Word 模板时，在副本上填写并保留指定版式。要新建普通案例分析或计算作业时，可以直接调用宿主的文档工具，或用本技能自带的 Python 程序。两种方式都应把实际文件交到学生工作空间。

## 使用随包程序

在学生当前工作空间为本份作业准备一个 UTF-8 JSON 文件。使用独立的作业名和文件名。有多份作业时对每份分别运行。最小内容需要标题 `title` 和非空的 `sections`。每节含一个 `heading` 和答案段落 `paragraphs`。可选的表格 `tables` 放在所属小节，包括 `caption`、列名 `headers` 和按同样列数填写的 `rows`。顶部可填 `student`、`course`、`instructor`、`date`、`references` 和 `ai_disclosure`。这些自由文本均应来自本次材料和实际工作。见 [完整虚构输入](../examples/workbuddy/assignment.json)。

先从已加载的 SKILL.md 确定它的实际目录。在工作空间运行以下命令，替换为实际路径，保留引号。写稿时由助手执行，学生只需提供题目和材料。

```text
python -X utf8 "<技能目录>/scripts/build_assignment.py" "<工作空间>/case-draft.json" "<工作空间>/Case-Analysis.docx"
```

Windows 也可以用 `py -3` 代替 `python`，macOS 可用 `python3`。程序使用 Python 标准库。已存在的目标文件会受到保护；修订时另取文件名。若宿主没有运行 Python 的能力，使用其可用的 Word 写入工具保存实际 DOCX。两者均不可用时在对话交付完整正文，讲清当前可取得的格式。

## 交稿核对

重新打开成品，对照原题检查每问是否有回答，例子和引用是否来自指定材料，表格各行与单位是否正确，AI 说明是否符合本次要求。生成器的普通版式为 12 磅正文、1 英寸页边距和 1.5 倍行距。可用顶层字段 `line_spacing` 选择 1、1.5 或 2，双倍行距填数字 2。教师指定封面、页眉或其他排版时，在最终的 Word 中逐项应用这些要求并复核。篇幅有限时导出 PDF 或用实际打印布局核对，另见[页数核对](page-limit.md)。学生只要求完成作业时交付本地稿。若要求提交，再按[作业与入口核对流程](batch-preflight.md)检查。
