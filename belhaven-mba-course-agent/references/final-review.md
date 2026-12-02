# 一次核对一份 Word 定稿

要检查交付文件上的 APA 作者与年份，在计划中加入 `"apa": {}`，或附上独立 CSL-JSON 书目 `"apa": {"catalog": "library.json"}`。[APA 演练与修改清单](apa-audit.md)

论文还需检查“案例事实是否支持管理建议”时，可在计划中加 `"case": {"plan": "case-plan.json"}`。[可运行的案例与改稿对照](case-review.md)

如果实际上传的是 PDF，请使用[最终 PDF 核查](pdf-final-review.md)。它可将同一份拟交 PDF 与 Word 原稿、案例数据和已目视确认的参考 PDF 对照。

当学生问“这份稿子交前还有什么要改”，选中拟交的 DOCX。在技能目录运行以下命令。只提供文件时检查 Word 批注、修订及模板标记。输出保留文件名、完整 SHA-256、此次实际运行的项目和各自证据。

```sh
python -X utf8 scripts/review_final.py "期末论文.docx"
```

**有对照资料时加一份计划。** 每一项可单独使用，下例同时核对正文第 1 张表、教授的一条返修意见和原题的小问。相对路径以计划文件所在目录为起点。可以在计划顶层增加 `expected_sha256`，填写经确认定稿的完整指纹；若选错稿，程序会在启动检查前说明差异。每张表的多列在同一份规则中列出。

```json
{
  "tables": [{"table": 1, "source": "source.csv", "rules": "table-rules.json"}],
  "revision": {"feedback": "teacher.json", "mapping": "changes.json", "before": "before.docx"},
  "coverage": {"inventory": "questions.json", "mapping": "answers.json"}
}
```

```sh
python -X utf8 scripts/review_final.py "期末论文.docx" --plan review.json
```

程序对同一份临时只读用途的文件副本运行各项目，结束后确认原件指纹。每个项目都保留独立工具返回的完整证据。材料缺失或一路检查失败时，其他已选项目继续运行。第一次使用，可先生成完整示例，再按自己的资料替换 JSON 和文稿。独立命令分别见[Word 批注与修订](docx-review.md)、[表格规则](case-tables.md)、[返修映射](revision.md)、[题目覆盖](requirements.md)。

| 报告状态 | 如何使用 |
|---|---|
| `selected_checks_passed`（退出 0） | 所选项目满足各自的机器检查条件。定位到回答或发现文字替换后，仍需阅读内容判断回答质量。 |
| `needs_review`（退出 1） | 查看各项 `checks[].evidence`，按行键、段落或评语 ID 回到稿中处理。若教师要求交带标记稿，逐条判断这些标记是否应保留。 |
| `incomplete`（退出 2） | 有检查未能运行。查看对应错误，仍可利用同一报告中的其他发现。错误计划或无法打开输入也会返回 2，并在终端说明原因。 |
| `wrong_version`、`file_changed`、`file_unavailable`（退出 2） | 选件与预期不符，或检查期间原件发生变化或消失。报告中保留的结果只对应标出的文件指纹。 |

## 生成可以自己打开的样本

以下命令在一个全新的 `mba-example` 目录生成原始数据、教师意见、核对计划、旧稿和两份候选稿，并在两份候选稿上实际运行综合核查。省略 `--examples mba-example` 时演练只使用临时目录。

```sh
python -X utf8 -B scripts/demo_final_review.py --examples mba-example
python -X utf8 -B scripts/review_final.py mba-example/flagged.docx --plan mba-example/flagged-plan.json
python -X utf8 -B scripts/review_final.py mba-example/corrected.docx --plan mba-example/corrected-plan.json
```

有问题的稿件中，West 的原表金额为 105 USD，稿中是 150 USD；表格行顺序也有调整。报告指出金额对应的具体行，重排本身不会造成金额差异。旧稿已有的成本解释被标成“新增”，同时还有一条批注和一个占位符。改过的稿件保留行排序变化、恢复正确金额、增加一条新的验证办法，四项所选检查都能完成。

纯聊天环境也可逐项处理手头的材料。如果看不到 DOCX 内部批注，请学生提供 Word 审阅窗格；如果只给了新版，说明可以核实哪些内容已写入，旧稿补齐后再判断改了什么。Markdown、PDF 等其他交付形式按单项工具支持的格式选择入口。

这一流程借鉴了从当次验证结果得出结论的做法，并要求每项结论附上可回查的文件、行或语句。核对数据后，审阅者仍要判断数据是否支持论文的解释。[verification-before-completion](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/verification-before-completion/SKILL.md) · [validate-data](https://github.com/anthropics/knowledge-work-plugins/blob/5e504ae11498f2b8daa30d86b7dab97b2ecd8092/data/skills/validate-data/SKILL.md)
