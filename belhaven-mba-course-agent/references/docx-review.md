# 交稿前翻查 Word 批注、修订和模板文字

适用于已经选定、即将提交的 DOCX。先看教师要的是清稿、带修订稿还是带批注草稿，记录文件名与版本，然后检查实际交付的那一份。运行工具时只打开本地文件，输出 JSON，原件保持只读。哈希可用于同[定稿清单](batch-preflight.md)对照。

```sh
python -X utf8 scripts/check_docx_review.py "Final paper.docx"
python -X utf8 scripts/check_docx_review.py "Final paper.docx" --marker "请替换为你的案例" --marker "Replace this example"
```

| 字段或发现 | 怎样复核 |
|---|---|
| `tracked_revision` | 打开“审阅 → 所有标记”，按报告的文档部分和段落检查插入、删除、移动或格式修订。一个替换可能同时有删除和插入，计数对应 XML 标记。 |
| `tracking_enabled` | 这是保存时的“跟踪修订”开关。只有开关开启、未发现修订元素时也可得到 `clear`。普通正文无法证明此前的修改是接受、拒绝还是从未修订。 |
| `comment` | 按批注 ID 及锚点段落定位。`marked_resolved` 说明线程虽标记解决，批注仍保存在文件中；`marked_open` 表明显式标为未解决；`not_recorded` 表明没有读到明确状态。多段锚点可对应同一条批注，也可能只留下锚点或批注本身。 |
| `placeholder` | 包括显示默认文字的内容控件、形如 `{{NAME}}`、`[insert date]`、`[citation needed]`、`[待填写]` 以及单独的 TODO/TBD。相邻格式片段会合并查找。请判断文字是否为教师要求保留的原文。可用重复的 `--marker` 参数指定其他已知模板原话。 |
| `external_content_review` | 检出导入片段或子文档引用时，需要在 Word 核实。工具不会打开外部目标。 |

`status=clear` 和退出码 0 表示本轮所覆盖的部位未匹配上述标记；`needs_review` 和退出码 1 表示有项目要复核；退出码 2 表示所给文件无法检查。若已授权制作清稿，另存一份，逐条决定如何处理批注或修订，重新运行并检查最终渲染。段落号从各 XML 部件的 1 开始，含表格中的段落；它用于回查位置，物理页码请在最终 PDF 或 Word 中确定。

默认覆盖 Word 常规主文档、页眉页脚、脚注尾注、批注和相关设置。重复标记只在同一段内计一次。正文搜索跳过被删除或移出的文字，保留相应修订标记。图片、图表内部文字、嵌入文件、他方扩展和题意审阅可由人在实际文档中继续核实。批注记录按当前包内保存的内容报告，未运用外部服务判断原始作者意图。只有聊天能力时，在 Word 中打开审阅窗格，让用户提供可见的标记或相关段落，再按本次作业要求判断。

## 可复现实测

```sh
python -X utf8 -B tests/test_docx_review.py -v
```

使用任意支持批注的 Word 软件也可以试验。先给一句定稿文字加批注，在页眉添加 `{{COURSE}}`，保存并运行第一条命令。结果应列出批注和页眉占位符。另存副本，移除这两项再复查。包内自动化测试也使用 python-docx 1.2 的公共接口创建真实 DOCX 文件；其他核心测试使用标准库构造 Word 包。

## GitHub 依据

Anthropic 的 DOCX Skill 把批注定位到包内部件，并区分跟踪插入与删除。python-docx 的批注设计记录描述了正文引用、批注部件和扩展状态的关联。此处独立实现只读的课程预检，标准库即可运行。[Anthropic DOCX Skill](https://github.com/anthropics/skills/blob/e4bb5d960d87126ff3b3a8af1a104b7db67560ba/skills/docx/SKILL.md) · [python-docx 批注设计](https://github.com/python-openxml/python-docx/blob/e45454602b53e8e572b179ccf1c91093ec9f4ed7/docs/dev/analysis/features/comments.rst)
