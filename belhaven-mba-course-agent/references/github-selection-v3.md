# 3.0 选型记录与复验

2026-11-26 针对三类课程问题重评 GitHub 候选。给十一个候选逐项打分，其中两个是可直接阅读的学术写作 Skill，其余为引用工具、数据格式或学习平台。沿用 [2.0 的计分口径](github-selection.md)，四项各 1–5 分。下表从左到右为任务契合度（40%）、证据可核性（25%）、跨软件可移植性（20%）、落地成本（15%，易实施得高分）。总分等于四项分别乘 8、5、4、3 后相加。这些分数是对本课程助手的工程判断。行为测试结果另列。

| 项目与核查出处 | 契合 | 可核 | 移植 | 成本 | 总分 | 采用的具体做法及取舍 |
|---|---:|---:|---:|---:|---:|---|
| [UCL-ERL · citation-integrity-auditor](https://github.com/UCL-ERL/skills/blob/9d50603850b661a1da175ef3e330ba0b52e3efe9/skills/writing/citation-integrity-auditor/SKILL.md) | 5 | 5 | 5 | 4 | 97 | 将论文主张与来源上下文逐条对照，并标出证据能支持的范围。聊天指令直接包含此步骤，语义判断交给读过原文的审阅者。 |
| [Library of Congress · BagIt](https://github.com/LibraryOfCongress/bagit-python/blob/4bd2713cedbe1f8e634567c20ef0dded9622011d/README.rst#validation) | 5 | 5 | 5 | 4 | 97 | 从定稿生成独立预期清单，再验当前候选文件的 SHA-256。课程版另加课程、作业和定稿名称。 |
| [K-Dense · citation-management](https://github.com/K-Dense-AI/claude-scientific-writer/blob/9820740d252800ecf0b8fc066ffb5bf9659f4a51/.claude/skills/citation-management/SKILL.md) | 5 | 5 | 4 | 4 | 93 | 取独立书目数据核对题名、作者、年份、版次与 DOI，以字段呈现差异。需要下载全文或定位书目时按宿主实际能力处理。 |
| [Hypothesis client](https://github.com/hypothesis/client/blob/1c9d82c8beed244d42cb2f685ae17fdf4824ad70/src/annotator/anchoring/pdf.ts) | 5 | 5 | 4 | 4 | 93 | 用引文本身与两侧上下文消除重复匹配，另存原文件摘要与位置。扫描页保留视觉核查。 |
| [Manubot](https://github.com/manubot/manubot/blob/859dd15850d7e89184e75c3a63e9d9e3f9ab9873/README.md#cite) | 5 | 4 | 5 | 4 | 92 | 用显式来源键连接正文与文末引用，可在合并文献时列出漏项、重复和未使用条目。 |
| [Instructure · Canvas LMS](https://github.com/instructure/canvas-lms/blob/1c9f0bb8013ed69c4f2efe11fd483025469b7e6c/app/controllers/discussion_topics_api_controller.rb#L693-L730) | 5 | 5 | 4 | 3 | 90 | 按父帖、作者和发帖时间还原讨论。只取得部分回帖时记录覆盖范围，账号与浏览器保持在用户的宿主中。 |
| [CSL-JSON schema](https://github.com/citation-style-language/schema/blob/e3ce254a72c4470a5ed3b9d23b428017d25674e9/schemas/input/csl-data.json) | 4 | 5 | 5 | 4 | 89 | 沿用通用书目字段，允许双方使用不同的本地记录 ID，作者顺序和团体作者有独立比较。 |
| [Frictionless · Data Package](https://github.com/frictionlessdata/datapackage/blob/da3526c4ed19563620d6a5e33ea55db6234cc411/content/docs/standard/data-resource.mdx) | 4 | 4 | 5 | 4 | 84 | 用结构化资源清单列明每份定稿及其绑定的目标。兼容项目原有任务账本。 |
| [Moodle · forum completion](https://github.com/moodle/moodle/blob/7e0fe783245b41a8c3f6b0a81f210bce7975e581/public/mod/forum/classes/completion/custom_completion.php#L53-L67) | 4 | 4 | 5 | 4 | 84 | 分别检查独立首帖和跟帖完成条件，再应用教师要求的“不同同学”人数与各自期限。 |
| [Pandoc Types](https://github.com/jgm/pandoc-types/blob/b0d1379a4141a2008236318ae35ce533dda43dd0/src/Text/Pandoc/Definition.hs) | 4 | 5 | 4 | 3 | 82 | 可读取现成的 Pandoc JSON 正文 Cite 节点。普通 Word 导出的纯文本可由审阅者提取来源键。 |
| [Zotero translation-server](https://github.com/zotero/translation-server/blob/35d54072bf14a5be674640696a20e4e4095b590a/README.md) | 3 | 4 | 2 | 2 | 58 | 能从出版网页提取元数据，运行方式涉及 Node 服务或容器。本版接受用户已有的 CSL-JSON，延后部署这一服务。 |

## 如何复验

从解压后含 `SKILL.md` 的目录运行。未配置 Python 的聊天软件可直接使用[三个试用场景](quickstart-v3.md)。

```sh
python -X utf8 -B scripts/demo_course_checks.py
python -X utf8 -B -m unittest discover -s tests -v
python -X utf8 -B scripts/run_synthetic_regression.py
```

每个上游链接固定到核查时的提交。包内按课程任务独立实现所选机制；运行这些检查无需克隆候选项目、安装学术 Agent 或配置云端账户。讨论记录、书目信息、定稿清单的完整性仍取决于输入质量。实际课程的分数与提交结果以教师和平台记录为准。

## 本次验证结果

- 完整测试套件通过 84 项。原有工具占 37 项，新增书目元数据 10 项、引语与来源键 10 项、讨论核查 16 项、批次核对 11 项。测试环境提供 pypdf 和 pdfplumber，包含实际生成的多页 PDF。
- 一键演练从四个命令行工具的实际输出核验三类任务。它检测到版次差异、引语新增内容、文末漏项、重复回复同一人以及两份案例文件互换；原先的七个离线流程案例也通过。
- 纯文本试用使用独立新会话，只提供通用指令及一个未附答案的模拟请求。回复识别出同名教材须用手头第四版、原文只支持“修改预测”，正确指出给 Q 回两次只计一人且尚有未展开楼层。两份定稿都叫 `final.pdf` 时，回复要求核对完整摘要、保留待提交状态。这是一次内容试用；第三方产品的安装、授权和 Canvas 连接由各自宿主提供。
