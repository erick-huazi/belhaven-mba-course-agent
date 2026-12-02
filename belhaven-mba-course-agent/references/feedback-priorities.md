# 用以往评语确定新稿先检查什么

当学生要根据历次反馈修订新稿时，从同一学期、课程的教授原评语提取主题。每条笔记保留原句；同一作业同一主题计一次。新稿的复查要求直接取自本次作业通知或评分表。上次限两页，这次要求四到六页时，重点仍是篇幅，核查口径采用四到六页。正面与改进反馈分别呈现。

## 运行一个合成示例

以下命令均在含 `SKILL.md` 的目录运行。先用下面一段 Python 在空的工作目录创建四个 UTF-8 文件。也可直接按该结构转录当前作业资料。示例中的 `course` 由学期与课程共同标识，`assignment` 在课程内唯一。

```python
import hashlib
import json
from pathlib import Path

def source(name, quote):
    data = quote.encode("utf-8")
    Path(name).write_bytes(data)
    return {"file": name, "sha256": hashlib.sha256(data).hexdigest(), "quote": quote}

old = source("old-comment.txt", "Stay within two pages.")
new = source("new-assignment.txt", "Submit four to six pages of analysis.")
course = "demo-term/ETH"
past = {"notes": [{"course": course, "assignment": "case-one", "theme": "length",
                   "kind": "improve", **old}]}
current = {"course": course, "assignment": "case-two", "checks": [{"theme": "length", **new}]}
for name, data in [("history.json", past), ("current.json", current)]:
    Path(name).write_text(json.dumps(data), encoding="utf-8")
```

```sh
python -X utf8 scripts/feedback_priorities.py history.json current.json
```

文件位置相对于各自的 JSON 所在目录。若演练在其他目录创建文件，在命令中填写两个 JSON 的实际路径。真实课程中从已保存的教授反馈和新作业原件记录指纹。每份历史原件只归属一项作业；多份作业合在一个导出文件时，可分别保留带作业标识的逐项摘录和原始导出。支持 UTF-8 TXT、Markdown、可读取文本的 PDF，以及可选 `prefix`、`suffix` 或 PDF 物理页 `page`。
 
示例应得到 `review_first[0].check` 为 “Submit four to six pages of analysis.”。填 `strength` 记录表扬，填 `improve` 记录改进建议。按同主题发生改进反馈的不同作业数排序；这只表示历史频次。当前作业没有可核要求的主题保留在 `history_only`，变更的文件、无法唯一定位的评语和重复归属的材料进入 `unverified`。脚本不计算成绩，审阅者负责确认主题与原句的语义确实相符。退出码为 0（所给证据可定位）、1（有待核证据）或 2（输入无效）。

跨软件仅使用文本时可直接提供教师原话和新题要求，请助手列出“过去的具体观察、本次适用条款、新稿需要检查的位置”。若只要求一段感谢教授的英文回复，直接起草即可。

按主题整理并保留来源的设计参考了 Anthropic 的研究综合 Skill。课程版本以不同作业作为计数单位，并保留当前要求的确切出处。[synthesize-research](https://github.com/anthropics/knowledge-work-plugins/blob/5e504ae11498f2b8daa30d86b7dab97b2ecd8092/product-management/skills/synthesize-research/SKILL.md)
