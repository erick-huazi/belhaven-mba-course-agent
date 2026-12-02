# 案例原表与最终稿的数据核对

在案例要求引用分市场销售额、利润率、年度数据时，先从指定版本的原资料取出对照表。保存原资料的页码或表号，独立导出或转录为 UTF-8 CSV，并抽查转录结果。对照表可来自出版社、课程资料或教师提供的附件。若暂时只有草稿本身，原始数据仍待核。已核表可用 `scripts/fingerprint_artifact.py` 保存指纹，再填入规则中的可选 `source_sha256` 固定版本。

## 可复跑的小例子

把两段 CSV 分别存为 `source.csv` 与 `final.csv`，再保存 `rules.json`。三个文件可放在任意工作目录。以下相对命令假定当前目录同时能访问 `scripts/`。

```csv
Market,Revenue (USD),Margin (%)
East,120,20
West,175,25
South,90,10
```

```csv
Market,Revenue (USD),Margin (%)
West,157,25
East,120.0,20%
```

```json
{"key":"Market","columns":[{"name":"Revenue (USD)","type":"number","unit":"USD"},{"name":"Margin (%)","type":"number","unit":"%"}]}
```

```sh
python -X utf8 scripts/check_case_table.py source.csv final.csv rules.json
python -X utf8 scripts/check_case_table.py source.csv report.docx rules.json --table 2
```

第一条会报告 `missing_rows` 含 South，West 的收入由 175 变成 157（原表第 3 行、稿件表第 2 行，表头算第 1 行）。East 的 120 与 120.0 数值相同。两表共有行的顺序变了，`row_order_changed` 为真。若题目要求按给定顺序列出，可在 JSON 顶层加 `"row_order":"require"`，这时单独调序也会标为差异。第二条命令适用于将最终稿内容放在 Word 正文第 2 张原生表格的情形；省略 `--table` 时选择第 1 张。

## 如何选择列与单位

- 选择能唯一确定实体的字符串键，如地区、产品编号或已核实的地区与年份组合标识。输入表须事先提供该列。行键保留大小写与前导零。键为空、重复或表宽不一致会留下待核说明。
- `columns` 指定本次应检查的全部数据列。文本列使用 `{"name":"Strategy","type":"text"}`。数值列同时给出 `type:"number"` 和 `unit`。数值单位须由双方表头末尾的同名括注确认，如 `Revenue (USD)`、`Volume (件)`、`Rate (%)`。当实际原表只在脚注标单位，或两边分别以 USD 与千 USD 报告，先人工查明口径。报告列出双方表头；未核清的列进入 `unresolved`。多出的展示列保留在表头报告中。
- 数值按精确十进制比较。支持普通小数和正负号。百分数列的 20 与 20% 相符；0.20 与 20 是两个数值。空白、破折号、公式、千位分隔、本地化小数写法或混合货币需要回看原资料。文本比较会折叠连续空白。
- Word 序号仅统计正文的直接子表格。合并单元格、嵌套表格、修订、表单字段、绘图或不确定内容返回逐项复核提示。若表位于文本框、页眉、图片或内容控件中，请查看原稿或提供独立转录。行号指逻辑表行，含表头。金额的计算过程可继续用[独立复算](calculations.md)核查。

`match`（退出码 0）表示所选行和列均可比且一致。经核实的差异为 `different`（退出码 1），仍有无法核对的单元格时也会一并列出。只有证据缺口时为 `needs_review`（退出码 1）。错误参数或输入格式返回 2。报告附原表、最终稿两个 SHA-256。另一个人可用同一版数据复核这些差异；资料本身的权威性以及案例结论的含义需按原题判断。

机制分别参考 csv-diff 的主键行差异和 daff 的有序、无序比较，工具在本地独立实现。[csv-diff 的 --key 与逐格差异](https://github.com/simonw/csv-diff/blob/26903b74eefcd65be761810f51b0e55c033bde66/README.md) · [daff 的 --id、--ordered、--unordered](https://github.com/paulfitz/daff/blob/ad5a02efd58ea7a2a70bb888f65ab610d136db28/README.md)
