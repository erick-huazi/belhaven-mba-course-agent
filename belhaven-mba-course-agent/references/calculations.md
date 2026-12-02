# 用题目数据独立复算 MBA 计算题

适用于相对变化、百分点变化、线性成本下的营业利润、边际贡献率和盈亏平衡量。先从题目或教师更正中独立摘录原始数字、币种、数量单位、期限和所求指标。把作答中的最后一个数及单位另存一份。两份输入共用错误抄录时，任何复算都可能给出相同的错答。

## 可运行的练习

如果题给数字来自电子表格，请把表名、行列、金额是否按千或百万计列入 `source`，并从输入行读取数字。若现金流量表有小计，可独立相加作交叉检查。若提高了价格又改变了销量，须先决定比较的期间和变量，再核对结果。这一步借鉴财务模型审计 Skill 的输入、公式和量级检查。[audit-xls](https://github.com/anthropics/financial-services/blob/3e32c2287dcb637c184c01cc0ad82d6af7e9bb0f/plugins/agent-plugins/statement-auditor/skills/audit-xls/SKILL.md)

题目给出的利润率从 40% 升到 45%，要求报告相对增长百分比，保留一位小数。将题目数据保存为 `problem.json`。

```json
{
  "source": "Practice case, exhibit 2, old and new margins",
  "metric": "relative_change",
  "inputs": {
    "old": {"value": "40", "unit": "%"},
    "new": {"value": "45", "unit": "%"}
  },
  "report": {"unit": "%", "places": 1, "rounding": "half_up"}
}
```

将学生写的答案保存为 `answer.json`。

```json
{"value": "5", "unit": "%"}
```

从技能目录运行。

```sh
python -X utf8 scripts/check_calculation.py problem.json answer.json
```

输出 `numeric_mismatch`，`expected` 为 `12.5`。算法是 (45 − 40) ÷ 40 = 0.125，即增长 12.5%。如果原题实际问利润率提高了几个百分点，使用 `percentage_point_change` 和输入键 `old_rate`、`new_rate`，把目标单位改为 `pp`。同一组数据此时应答 5.0 个百分点（相当于 500 bp）。

## 选择模型和单位

| metric | inputs 的键 | 公式与适用范围 |
|---|---|---|
| relative_change | old, new | (新值 − 旧值) ÷ 旧值。新旧值单位应可比，基数为零或负时应结合教师指定定义另行处理。 |
| percentage_point_change | old_rate, new_rate | 新率减旧率。两个输入均用 `%` 或 `ratio`，结果用 `pp` 或 `bp`。 |
| contribution_margin_rate | unit_price, unit_variable_cost | (单价 − 单位变动成本) ÷ 单价。零售价时比率无定义。 |
| operating_profit | unit_price, unit_variable_cost, volume, fixed_cost | (单价 − 单位变动成本) × 销量 − 固定成本。检查单价、单位成本、品类和会计期间是否可比。 |
| break_even_units | unit_price, unit_variable_cost, fixed_cost | 固定成本 ÷ 单位边际贡献。题目若问至少卖出多少完整单位，目标设为 `unit`、`places: 0`、`rounding: "ceiling"`。在边际贡献为零时没有唯一量，边际贡献为负且固定成本为正时没有非负解。 |

计量支持 `USD`、`EUR`、`CNY`、`GBP` 及对应的每件单位（如 `USD/unit`）。金额前缀 `k` 和 `M` 分别表示千、百万。销量可用 `unit` 或 `kunit`。百分比与比例可换算（20% 等于 0.2 ratio）；在本工具的输入约定中，`pp` 与 `bp` 表示利率或比率之间的绝对差异。多个币种须依据题目给定的汇率另作转换，先复核换算后的数据。用户要求其他模型或时期单位时，列出题给公式和所需假设并单独复算。

录入十进制数时可填字符串或 JSON 普通数字，计算保留精确有理数。最后在要求的报告单位上统一舍入，`half_up` 在恰好一半时向远离零方向取值，`half_even` 取偶数，`floor`、`ceiling` 分别向下和向上。默认误差限为零；教师给定允许的绝对差时，在 `report` 中指定 `absolute_tolerance`，单位与目标单位一致。等于误差限可通过。小数尾零、货币符号在文件中的实际排版仍需查看定稿。

敏感性复查可以只改一个题目允许变化的假设。例如 EUR 10 固定成本、每件 EUR 10 售价、每件 EUR 7 变动成本，至少需售出 4 件才能覆盖成本。只把固定成本改为 EUR 13，最低销量应升到 5 件。写出变化原因与经济含义，保存原题及两次输入，才有依据比较。

## 看懂报告

`match`（退出码 0）表示数值在允许误差内且报告单位一致。`numeric_mismatch` 展示差额，`unit_mismatch` 指示不同量纲，`format_mismatch` 表示数值换算正确但应改用题目指定单位，`undefined` 会给出无法按所选模型求解的原因。这四种结果退出码为 1。退出码 2 表示输入或规则有缺陷，应先核对题意、字段和单位。报告中的 `exact_in_report_unit` 是该报告单位中的精确值，`expected` 是最终舍入值。两者都以手工录入的资料和选定模型为前提。

纯聊天助手也可照此复算。给学生的反馈可直接指出所用分母、原答案和复算值，并说明单位或经济解释需要哪里修改。自评分仍按教师对推导、假设和解释的要求评阅。

## 项目依据

借鉴 Anthropic 金融建模 Skill 的假设记录、模型验证与单变量敏感性分析，Pint 的数量与单位分开表示及同量纲换算，以及 CPython 的十进制与舍入定义。本地 Python 实现仅用标准库。[Anthropic creating-financial-models](https://github.com/anthropics/claude-cookbooks/blob/8ad5de647d4f0f50c95d74aabc8aa20a3f70cdd3/skills/custom_skills/creating-financial-models/SKILL.md) · [Pint quantities](https://github.com/hgrecco/pint/blob/072281c5f1b3d5fe30d097cbb0791be03ee24d45/docs/user/defining-quantities.rst) · [CPython decimal](https://github.com/python/cpython/blob/070a348bc88659485374e934ad07fee40d625589/Doc/library/decimal.rst)
