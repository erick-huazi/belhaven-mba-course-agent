# 按物理页检查最终 PDF 中的案例表

学生最后上传 PDF 时，核对准备用于上传的那份文件。先找到案例的独立原始表和 PDF 中的对应表。用眼睛确认 PDF 物理页、表题、金额单位及报告期间。没有文字层或没有完整线框时，可以对照渲染页面逐行审阅。

## 文件及调用

将教师原始数据或已独立核对的案例数据保存为 UTF-8 CSV。例如 `source.csv` 的内容为：

```csv
Market,Revenue (USD)
East,120
West,105
```

在 `rules.json` 中指定唯一行键、字段和明确的单位。格式与 [Word/CSV 表格检查](case-tables.md)相同。

```json
{"key":"Market","columns":[{"name":"Revenue (USD)","type":"number","unit":"USD"}]}
```

```sh
python -X utf8 scripts/check_pdf_table.py source.csv final.pdf rules.json --page 2 --table 1
```

`--page` 从 1 开始数实际页面，包括封面。`--table` 表示这页检测出的第几张规则线框表，从页面顶部向下、同高度从左向右编号。若页面上还有像表格的装饰框，请根据报告坐标确认所选区域；PDF 印有“表 2”时，也可能是本页第一张可检测表。一个调用覆盖一个页面和一张表。跨页续表应先为每个有独立完整表头的分段确定真实的来源行，再逐段核对。

输出沿用 `changed_cells`、`missing_rows`、`extra_rows`、`row_order_changed` 等字段。变更单元格可按行键、字段名、原始行/定稿行和双方值复核，表头计为第 1 行。完整文件指纹保存在 `source_sha256` 和 `final_sha256`。`pdf_location` 包含物理页、表序号、表格边界及逐行上下界；坐标单位为 PDF point，从页面左侧和顶部起算。

## 适用范围

- 支持带边框的简单矩形表，首行是列名，每个单元格只需读取一行文字。数值列表头应有能与规则精确核对的单位，如 `Revenue (USD)`。若原本是千美元，将规则和抄录核回千美元；不根据数值大小猜测币种和量级。
- 调整行序后，按唯一行键核对数值。如原表 West 为 105，PDF 在不同的行显示 150，仍会指出 West 对应单元格。题目指定必须保留行序时，在规则中加 `"row_order":"require"`。
- 合并单元格、跨线文字、换行单元格、无法判定的数字、重键、缺单位、扫描页和没有可靠网格时，报告待核及原因。与表格重叠的图像、填充图形或批注，以及可识别的不可见文字模式、页面透明设置或嵌套绘制也会提示视觉复核。某些带底纹的正常表会走这条路径。
- `match`（退出 0）表示所选区域可提取的行键和指定列在规则下相符。 `different` 或 `needs_review`（退出 1）表示有差异或证据不完整。若已确定有差异，同时还有待核单元格，两者都会列出。退出 2 表示调用或输入格式有误。缺少可选的 pdfplumber 时输出待核。文本匹配无法证明最终页面上每个字形、裁剪、印刷效果或论证都正确，重要数据还可回到渲染页检查。

## 复验与源码

```sh
python -X utf8 -B tests/test_pdf_table.py -v
```

测试用 ReportLab 在独立临时目录生成双页、多表、缺边框、合并格、隐藏数字和图像覆盖等实际 PDF，并经命令行执行。测试生成样本需要额外的 ReportLab，核对已有文件时只需 pdfplumber 及其依赖。若环境缺少测试所需库，涉及相应库的用例会显示跳过。

采用 Anthropic PDF Skill 中的逐页提取思路，并使用 pdfplumber 的矩形单元格位置，使行键和数值能定位到实际页。课程版进一步校验网格、字形跨界和可能遮挡数据的内容。Camelot 的 Lattice 提供另一条基于表线的解析途径；本版沿用已用于读取课件的 pdfplumber 环境。[Anthropic PDF Skill](https://github.com/anthropics/skills/blob/e4bb5d960d87126ff3b3a8af1a104b7db67560ba/skills/pdf/SKILL.md) · [pdfplumber 单元格与表格实现](https://github.com/jsvine/pdfplumber/blob/af4c1b149d736e876197c345a6b0378d17b3d189/pdfplumber/table.py) · [Camelot Lattice](https://github.com/camelot-dev/camelot/blob/de07faedfecd55937ec88532d8aeb940fd025f24/camelot/parsers/lattice.py)
