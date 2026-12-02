# 按教师评分档核对定稿

例如，老师把“解释试点结果”分为 6、3、0 三档。一篇备忘录写出了履约率从 75% 到 90%，没有讨论其他可能原因。若“只说明变化”对应 3 分，先给出这一档及原句，再建议学生检查同期缺货记录，判断供货变化能否解释提升。别把推测补写成已发生的事实。另一个行动建议项若符合 4 分档，两项自评合计 7/10。

从含有 `SKILL.md` 的目录运行以下离线练习，可看到同一份稿的三种结果。练习提供虚构的[Canvas 评分表](../examples/rubric/canvas.json)、[备忘录](../examples/rubric/memo.txt)和事先写好的审阅判断。程序依次测试正常、错填分数和引句缺失。

```sh
python -X utf8 scripts/demo_rated_review.py
```

使用 11.0 发布标签和 12.0 的命令行，对同一份虚构输入进行对照。分数均为试验中的自评。

| 审阅输入 | 11.0 | 12.0 |
|---|---|---|
| 按档位给 3/6 和 4/4，引用两句真实正文 | 7/10 | 7/10，并给出两处原句的位置 |
| 选 3 分档，同时填写相当于 5 分的比例 | 9/10 | 指出矛盾，保留另一项的 4/4，暂缓总分 |
| 3 分项的理由引用了稿中没有的缺货解释 | 7/10 | 返回评分项 ID 和未找到的引句，暂缓总分 |

## 使用自己的材料

1. 阅读作业页上的评分表和定稿。若已有单个 Canvas Rubric API 对象的本地 JSON（含 `title`、`data` 和 `ratings`），可直接从文件导入。该命令读取本地文件。学生手中只有截图或 Word 表格时，用[独立原表格式](rubric-alignment.md)转录可辨认的项目、固定档位、说明和分值，保存原图供比对。
2. 将 JSON 原件和本次定稿放在一个工作目录下。以下命令示意从该目录调用已安装技能，把 `<脚本目录>` 换为安装后实际位置。导入文件与审阅证据共用同一证据根。

保留导入表中的 `source.format` 和文件绑定。生成模板、计算自评时，程序重新读取该绑定的原件，将计分行、等级和分值与导入表核对。教师变更评分要求时，以新版原件另行导入，再审阅受影响的项目。

```text
python -X utf8 "<脚本目录>/import_canvas_rubric.py" canvas.json teacher.json --evidence-root .
python -X utf8 "<脚本目录>/grade_rubric.py" --template --against teacher.json --evidence-root .
```

3. 将模板输出保存为 UTF-8 的 `review.json`。逐项填入实际判断、教师档位 ID、理由和证据。每条引用提供 `quote` 和 `binding`，重复文本可加紧邻的 `prefix` 或 `suffix` 消除歧义。PDF 可用 `page` 指定物理页；Word 返回提取正文的行号。用 `fingerprint_artifact.py memo.docx` 取得 SHA-256，填入证据绑定，并可把同一个值放入审阅文件顶层的 `final_sha256`。材料不全时，该项保留待评。

```json
{
  "status": "assessed",
  "rating_id": "partial",
  "reviewer": "Practice reviewer",
  "reason": "The memo reports the change but gives no alternative cause.",
  "evidence": [{
    "location": "memo.docx, results paragraph",
    "detail": "The results paragraph states both rates.",
    "quote": "The fill rate increased from 75% to 90%.",
    "binding": {"path": "memo.docx", "sha256": "<填写实际文件的64位摘要>"}
  }]
}
```

4. 对同一份定稿运行复核。结果包含实际匹配的位置和具体问题。固定档位决定该项分数，若同时填写的比例与档位冲突，须回到教师原表确认。原句缺失、出现多次且无法定位或绑定的稿件已变化时，先处理该项，再给总分。

```text
python -X utf8 "<脚本目录>/grade_rubric.py" review.json --against teacher.json --evidence-root . --draft memo.docx
```

## 解读结果

若老师只评正文，可在审阅文件顶层设置 `"body_range": {"lines": [2, 9]}` 限定 TXT、Markdown 或 Word 提取文本的行，或用 `"body_range": {"pages": [1, 2]}` 限定 PDF 物理页。两个端点都计入。默认检索整个文档；参考文献与分析同页时，结合前后文核对该句是否真属于学生的论证。

引句定位支持 TXT、Markdown、Word 正文及可读 PDF。扫描或图像内容需要目视核对。读定位句的前后文，确认文章在哪些条件下支持该评分理由。匹配同一句话仅能确认其出现在稿中。区间档按[区间评分与学生反馈](range-review.md)核对范围及证据。仅写评语或隐藏分数的表按教师规则做文字审阅。模拟自评分供修改定稿使用，教师发布的成绩以课程系统为准。
