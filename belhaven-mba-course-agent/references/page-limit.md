# 检查最终 PDF 的正文页数

如需定位超出上限的具体句子、压缩正文并核实改稿，见[两页作业实测流程](length-review.md)。

先从当次作业确定页数上限、可选的最低页数和计入口径。打开本次导出的 PDF，确认正文开始的**物理页**，从封面起编号 1。若封面和独立的参考文献页均获排除，第 2、3 物理页有正文，恰好占两页。若第 4 页开头还有正文结句，该页下方才是 References，则正文占三页。涉及半页、整页写满、字数或排版效果时，按教师的口径单独检查。

## 本地文本预检

从技能目录运行下列命令。第一个示例仅在正文起点实为物理第 2 页、参考文献标题确实为独占一行的 References 时适用。

```sh
python -X utf8 scripts/check_page_limit.py final.pdf --max-pages 2 --first-body-page 2 --end-heading References
python -X utf8 scripts/check_page_limit.py essay-without-references.pdf --max-pages 2 --first-body-page 1 --to-end
python -X utf8 scripts/check_page_limit.py term-paper.pdf --min-pages 6 --max-pages 8 --first-body-page 3 --end-heading References
```

工具优先使用当前 Python 环境已有的 pypdf，缺少时尝试 pdfplumber；可以用 `--engine pdfplumber` 明确选择。均不具备时，可直接使用下文的视觉页表。需要启用文本提取时，可在自己的 Python 环境安装 pypdf。文件、提取文本和判定都在本地处理。

每个出现正文的物理页计一页。标题匹配忽略大小写和多余空格，要求在起点后仅出现一次。程序忽略独占一行的阿拉伯页码。某正文页到了 References 位置，若其前方有可辨识的结句，会计作混合页。页首反复出现的句子、独占一行的专名缩写（例如 “WorldCom, Inc.”）、无明确结句的片段、图片和提取空白均可能需要视觉复核。如已确认特定行属于页眉，可加 `--ignore-line "准确的页眉文字"`。稿件有目录、多栏、图表、脚注、正文后的附录，或正文中还要排除某些页时，使用视觉页表更可靠。

JSON 的 `body_pages` 和 `unknown_pages` 是物理页号。出现 `first_over_limit_page` 时打开那一页核对。`within_limit` 的退出码为 0；页数超出上限 `over_limit` 或低于下限 `under_limit` 为 1；证据不足 `needs_review` 为 2。最低页数仅在传入 `--min-pages` 时参与判断。文本结果标记为 `text_preflight`。计入页等于上限时，尤其要看最后一个计入页和紧接的页。提取器只能报告读出的内容，行序、不可见文字或同页图文可能与渲染不同。[pypdf 文本提取说明](https://pypdf.readthedocs.io/en/stable/user/extract-text.html)

## 视觉判读，适用于只有普通 Python 的环境

在 PDF 阅读器中逐页查看最终文件，记下总页数及每页角色。先运行 `python -X utf8 scripts/fingerprint_artifact.py final.pdf` 获取同一文件的 SHA-256，再将下列示例按实情填写为 UTF-8 的 `page-map.json`。页表必须覆盖所有物理页；混合页 `mixed` 也计一页，`unknown` 表示尚待查看。

```json
{
  "pdf_sha256": "用刚刚计算出的64位哈希替换",
  "reviewed_by": "填写实际核对者",
  "total_pdf_pages": 4,
  "pages": ["excluded", "body", "body", "mixed"]
}
```

```sh
python -X utf8 scripts/check_page_limit.py final.pdf --max-pages 2 --page-map page-map.json
```

此模式标为 `visual_page_map`，按判读记录计算；已有 PDF 引擎时还会比对物理总页数。没有引擎时，页数同样来自判读记录。PDF 文件的哈希变化后，需要对新版重新判读。只有聊天功能时，向用户提供逐页计数、可能超限的页码，以及仍缺的版式证据。

## 引擎比较与验证

两个引擎均通过公开 API 调用，压缩包不分发它们的实现。pypdf 的纯 Python 页对象接口足以处理常见的单栏稿，作为优先引擎；pdfplumber 提供另一种按页提取文本和检查图像对象的方式，宿主已有该库时可直接使用。两者的文本提取都无法确定教师对“引言”的计数口径。[pypdf 源码](https://github.com/py-pdf/pypdf/blob/7b6722efae9aac10d6e34c42e53eb3dafb11e8b4/pypdf/_page.py#L2215) · [pypdf BSD-3-Clause 许可](https://github.com/py-pdf/pypdf/blob/7b6722efae9aac10d6e34c42e53eb3dafb11e8b4/LICENSE) · [pdfplumber 源码](https://github.com/jsvine/pdfplumber/blob/af4c1b149d736e876197c345a6b0378d17b3d189/pdfplumber/page.py#L529) · [pdfplumber MIT 许可](https://github.com/jsvine/pdfplumber/blob/af4c1b149d736e876197c345a6b0378d17b3d189/LICENSE.txt)

运行 `python -X utf8 tests/test_page_limit.py -v` 可复测封面口径、混合末页、页眉、相邻页的短文本、重复标题、证据哈希以及无引擎的人工模式。测试会临时生成一份真实 PDF，并调用本机已安装的每个受支持引擎。
