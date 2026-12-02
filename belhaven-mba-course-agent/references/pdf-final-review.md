# 核对实际上传的 PDF

两页案例可在同一份计划中用 `page_budget` 定位超页文字，并用 `condensation` 复查关键论据。[完整计划与三个例稿](length-review.md)

要核对 PDF 中的 APA 作者年份和文末条目，在当前计划中加入 `"apa": {}`。[按 PDF 物理页查看修改清单](apa-audit.md)

案例论证也能在同一份 PDF 快照上逐句审阅。将 `"case": {"plan": "case-plan.json"}` 并入现有计划；证据清单中的定稿指纹须对应拟交 PDF。[案例计划与示例](case-review.md)

可以直接对助手说：“请按两页上限核对这份拟交 PDF。附件还有已审 Word、原始数据和已确认的排版样本。请列出页码、原值、稿中值，以及我该怎样改。”只有最终文件时，先查能从它看到的内容。有独立材料时再做相应对照。

从含 `SKILL.md` 的目录运行。正式检查只读取文件。默认查找结构化批注、附件和表单控件，列出物理页数和文件 SHA-256。[PDF 标记和表单检查](pdf-review.md)

```sh
python -X utf8 -B scripts/review_final.py "拟交.pdf"
```

## 把原稿、表和排版依据交给同一次检查

把以下示例保存为 `plan.json`，按实际情况调整。计划里的文件相对于计划所在目录解析。例中教师明确要求正文从物理第 1 页一直计到最后一页，最多 2 页；第 2 页的第一张有线框的数据表来自独立 CSV。没有的资料可以省略整项，并在报告中说明核到了哪些部分。

```json
{
  "export": {"source": "已审正文.docx"},
  "appearance": {"reference": "已审排版.pdf"},
  "tables": [{"page": 2, "table": 1, "source": "原始案例.csv", "rules": "列规则.json"}],
  "page_limit": {"first_body_page": 1, "to_end": true, "max_pages": 2}
}
```

```json
{"key":"Market","columns":[{"name":"Revenue (USD)","type":"number","unit":"USD"}]}
```

第二段为 `列规则.json` 的示例，表头和单位应与案例吻合。需要锁定定稿时，可在计划顶层加入 `expected_sha256`，在 `appearance` 中加入 `reference_sha256`，两者分别填写对应文件的完整 64 位 SHA-256。可以用包内 `scripts/fingerprint_artifact.py` 取得指纹。若版式参考另存自此次可疑文件，两者有相同错误的可能；请选择此前真正打开并逐页确认的参考版本。

```sh
python -X utf8 -B scripts/review_final.py "拟交.pdf" --plan plan.json
python -X utf8 -B scripts/compare_pdf_pages.py "已审排版.pdf" "拟交.pdf" --diff-dir "逐页差异"
```

第二条命令将有差别的页面左右并排保存到新目录，左为参考，右为拟交版。比较使用同一 PDFium 以每 PDF point 1.5 像素取样，另查两边页的尺寸。页数变化会列出具体多出或缺少的物理页。报告中的像素范围是全部差异的外接矩形，框内也可能有相同文字。不同字号、断行或无害的位置变化也会被标出，须查看页面决定是否影响作业。两份文件画面相同仍需检查参考版的内容、链接和表单是否满足作业要求。

## 读结果并改稿

| 核查项 | 怎样用结果 |
|---|---|
| `pdf` | 查便签、附件、表单和批注，按题目判断是否保留。普通导航链接单独计数。[结构检查](pdf-review.md) |
| `export` | 对照 Word 段落与 PDF 物理页，找被删、被换和新增的字词。在多栏、图表、扫描页或抓取顺序不明确时打开相应页核实。[正文对照](export-text.md) |
| `appearance` | 比较已审排版与拟交版的实际画面。没有独立参考版时直接目视最终文件，特别查看裁切、遮挡、换页及空白处。 |
| `page-N-table-M` | 按行键和标题核查数值与单位。看到“漏行”就按独立原表补行；遇到扫描表、跨页或复杂边框时对照截图人工逐格检查。[表格判定范围](pdf-tables.md) |
| `page_limit` | 按教师给的正文起止和计数规则。带封面和书目的作业应写实际起始物理页并用 `end_heading`，或提供逐页目视确认的 `page_map`。任选其一。正文与书目共页时该页计入正文。[页数判定](page-limit.md) |

综合入口退出 0 表示本次选中的检查通过，退出 1 表示有差异或待核项，退出 2 表示未完成或版本不符。逐项查看 `checks` 中保留的证据，能及早区分“看到错值”和“缺少一份原表”。改完重新导出时，应在重新确认文件后更新指纹并复查。视觉截图来自本地文件检查。提交回执另在真实的课程页面核对。

## 复现被遮住的一句话

下面的合成实例有三份真实 PDF。第一份缺一句话、一处金额错误且带便签；第二份的文字仍能被提取，但白色矩形盖住了读者需要看到的一句；第三份修正这些问题。只想看结果可省略 `--examples`。保留样本时，选一个尚不存在、父目录可写的目录。

```sh
python -X utf8 -B scripts/demo_pdf_review.py --examples pdf-example
python -X utf8 -B scripts/compare_pdf_pages.py pdf-example/layout-reference.pdf pdf-example/covered.pdf --diff-dir pdf-example/changed-pages
```

![左侧排版参考有第二句，右侧拟交版的同一位置是空白。红框是实际像素差异的位置。](export-difference-example.png)

本地 Python 3.10+ 可以运行入口。PDF 结构检查需要 `pypdf`，有框表需要 `pdfplumber`，画面对照需要 `pypdfium2` 和 `Pillow`，生成上述演练另需 `reportlab`。在自己选用的 Python 环境中可用 `python -m pip install pypdf pdfplumber pypdfium2 Pillow reportlab` 安装。只支持聊天的宿主可粘贴通用指令，提供参考页与拟交页截图、原始数值和教师的页数要求，按同样方法人工核对。
