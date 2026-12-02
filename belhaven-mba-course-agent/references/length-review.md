# 把案例改到两页并确认仍然回答了原题

把通知或评分表、可编辑稿和实际交付 PDF 放在一起。按教师说的口径区分纸面第几页与第几页正文。封面、摘要或参考文献是否计入取决于本次要求。若教授评语和归档文件看上去不一致，分别记录评语、核过的文件和计数口径，保留仍未知的原因。

## 先看一个实际导出的例子

一项虚构的配送试点只对已完成订单计算延误中位数。董事会要决定是否扩大试点。打开三份例稿，分别看纸面空间和关键事实。

| 版本 | PDF 中看到什么 | 审阅结果 |
|---|---|---|
| [初稿](../examples/length-review/original.pdf) | 正文延续到物理第 3 页，参考文献在第 4 页 | 本例只允许两页正文。可查出溢出页的文字 |
| [删漏了条件的稿子](../examples/length-review/missing.pdf) | 正文在两页内 | 取消订单未计入的事实消失，读者容易把统计范围理解得过广 |
| [修订稿](../examples/length-review/revised.pdf) | 正文在两页内，书目另占一页 | 五项选定事实和判断都可以回到正文核对 |

三份稿使用相同的纸张、字体、页边距、行距。可以从[可编辑原稿](../examples/length-review/original.docx)自行尝试，再打开[可编辑修订稿](../examples/length-review/revised.docx)对照。只支持聊天的软件可直接附两份文件，请助手按实际页码和原句作答。

## 在本机复跑

从含有 `SKILL.md` 的目录执行。完整演练需要 Python 3.10+、pypdf 或 pdfplumber。最后一条通过时仍应阅读两版的完整决策句，确认建议、限定与程度相符。

```sh
python -X utf8 scripts/review_final.py examples/length-review/original.pdf --plan examples/length-review/original-plan.json
python -X utf8 scripts/review_final.py examples/length-review/missing.pdf --plan examples/length-review/missing-plan.json
python -X utf8 scripts/review_final.py examples/length-review/revised.pdf --plan examples/length-review/revised-plan.json
```

第一条会标出超页，第二条会标出少了一项保留内容，第三条通过所选检查。报告中的 `overflow_word_count` 是当前版在超出页上识别到的正文词数。字体、换行、段前段后间距和图表位置都影响重新分页。要决定从哪里删，可从更早的重复背景入手。

## 换成这次的作业

1. 查原题，列出要保留的观察与出处、分母、例外、反证和建议。决定用于审阅的版本。将负责作判断的主体、否定词和条件一并收入需要保留的完整句。可以分别填写两版的不同说法。[保留清单格式与正文边界](condensed-draft.md)
2. 打开原来的交付 PDF。已确定正文第 2 物理页开始且以独行 References 结束时，运行 `python -X utf8 scripts/diagnose_page_budget.py "paper.pdf" --max-pages 2 --first-body-page 2 --end-heading References`。观察输出里的页号、提取行和片段。无法区分页眉、图像或混合页时，看原页再填写[视觉页表](page-limit.md)。
3. 合并做同一件事的句子。减去重复的定义或题干复述前，先确认这句没有包含唯一的样本限定、引用或评分要求。在给学生的交付中附上能直接使用的英文改稿。[149 词压到 73 词的示例](two-page-editing.md)
4. 从实际要提交的软件重新导出 PDF。也可用本机 LibreOffice：`python -X utf8 scripts/render_course_pdf.py "short.docx" "short-reviewed.pdf"`。可用 `--office` 指定可执行文件，Windows 便携安装可指向 `soffice.com`。输出使用新路径，报告给出两份文件的 SHA-256。Office 应用和本机字体可能影响分页，最终核实以拟上传的那份 PDF 为准。带外部链接图片或模板的 Word 稿宜在原应用导出。
5. 用新稿的真实指纹和原稿确定的项目填写计划。给正文末尾与文献同页的稿件加 `before_end_heading` 和 `after_end_heading`，避免把文末标题内碰巧出现的用语计作保留。在最终审阅计划组合 `page_budget` 与 `condensation`，再运行 `review_final.py`。可直接参考[修订稿计划](../examples/length-review/revised-plan.json)和[该稿的保留清单](../examples/length-review/revised-items.json)。有 APA 或 rubric 要求时可并入原有核查。
6. 对照原句与改句，读出由谁作决定、适用于谁、依据是什么。相同的句子可以出现在“委员会拒绝以下建议”之后。此时即使位置核对通过，实际立场也已改变。

要自行生成新的 Word 和实际导出件，可执行 `python -X utf8 scripts/demo_two_page_revision.py --examples new-length-example`，需要本机有 python-docx、可用的 PDF 阅读库和 LibreOffice。示例目录须使用新路径。包内已有打印件可以直接复跑页数及保留项检查。
