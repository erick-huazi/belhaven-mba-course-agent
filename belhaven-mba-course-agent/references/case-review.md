# 交稿前审阅案例论证

当学生问“我的论文有证据，为什么教授还说批判性分析不足”，读实际结论和原文上下文，确定材料能支持的主语、时期及范围。给学生可替换的段落。只需写作时，用[短篇案例示例](case-analysis-writing.md)即可。若需要能在下一版定稿复验的记录，可按下例操作。从解压后的 Skill 根目录运行。

```sh
python -X utf8 scripts/demo_case_analysis.py --examples queue-example
python -X utf8 scripts/review_final.py queue-example/initial.docx --plan queue-example/initial-final.json
python -X utf8 scripts/review_final.py queue-example/revised.docx --plan queue-example/revised-final.json
```

演练使用虚构的运营周报和工单计数，目标目录须为新目录。第一份原稿断言两个队列都退步、系统导致退步。可以找到原稿的两句话及周报摘录。但实际计数与第一句相反；系统上线与分流规则同时变化，现有记录不足以把下降归因于系统。第一份命令的审阅结果为 `needs_review`。修订稿保留总体下降，说明各组改善及归因限制，第二份的案例项为 `assessed`。两份示例的评阅理由都在各自的 judgments 文件里，可与原文逐项对照。

## 换成自己的作业

1. 从定稿挑出会影响结论的句子，把可独立成立或被推翻的判断拆开。准备当期案例原文、指定教材及来源指纹。对正文和来源各取能唯一定位的摘录。只摘录必要文字，记录原资料和页码，来源自带的反例也要保留。[证据清单格式](claim-sources.md)
2. 运行以下两步生成定位报告和空白评阅表。打开报告阅读段落上下文，再填写评阅者、各来源的含义、结论及理由。若由助手评阅，填实际工具或模型身份；样本中的署名只用于演练。涉及伦理框架时说明具体准则约束哪一项管理决定。多份来源冲突时写出哪些材料适用于哪个范围。[评阅表与示例](case-reasoning.md)

```sh
python -X utf8 scripts/check_claim_sources.py queue-example/revised.docx queue-example/revised-claims.json --output queue-example/anchors.json
python -X utf8 scripts/review_case_reasoning.py queue-example/anchors.json --template --output queue-example/blank-review.json
```

3. 将新填写的评阅表放入案例计划的 `judgments` 字段。独立原表支持两期、分组的比例比较时，为正文中的相关主张写明要检验的方向。下面示范把“各组都改善”解释为 `all_up`。若只说总体改善，选择 `pooled_up`。前后期标签、组清单和字段名按实际案例填写。[分组复算与解释](case-rate-comparison.md)

```json
{
  "inventory": "revised-claims.json",
  "judgments": "revised-judgments.json",
  "rates": [{"claim_id": "queues", "table": "queues.csv",
             "groups": ["Routine", "Complex"], "before": "before", "after": "after", "expect": "all_up"}]
}
```

4. 可用 `python -X utf8 scripts/review_case.py queue-example/revised.docx queue-example/revised-plan.json` 单独查看。对交付用 Word 或 PDF，在已有定稿计划顶层增加 `"case": {"plan": "revised-plan.json"}`，再运行 `review_final.py`。所有相对路径均相对于各自的计划文件。案例项与原有页数、表格、返修检查共享一份定稿快照。[Word 核对](final-review.md) · [PDF 核对](pdf-final-review.md)

**读结果。** 只定位且各处均找到时为 `mapped_only`，能够核实引文的位置，论证仍待阅读。若评阅者判定反驳、部分支持或证据不足，或数量与所录主张方向冲突，总结果为 `needs_review`。完成的单项保留在输出中。错误入口或读取资料失败时查看 `incomplete` 的对应原因。换稿或换用来源版本后，先核实变化，再更新受影响的判断。运行成功只覆盖清单所列的主张；自评仍须按教师 rubric 另行对齐。
