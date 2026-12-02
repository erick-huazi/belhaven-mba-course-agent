# 核对通知与 Canvas 的时间

分别从通知和当前学生的 Canvas 作业页抄录同一项作业。保留原始显示、时区依据、截图或页面位置。页面的“Due”对应截止，“Available from”对应开放，“Until”对应锁定。一个入口开放到周日，仍可能要求在周六前交。若有个人延期，采集学生账户实际生效的时间；只有全班默认日期时标明来源范围。

## 两份可直接试跑的输入

将下列第一个对象存为 `notice.json`，第二个存为 `canvas.json`，均用 UTF-8。这是虚构案例。两侧独立填入课程与作业标识；可以把原始截图及原始显示文字所在位置记在可选的 `source` 中。

```json
{"course_id":"42","assignment_id":"23","source":"课程通知中注明北京时间","due_at":"2026-11-21T23:59+08:00"}
```

```json
{"course_id":"42","assignment_id":"23","scope":"student_effective","source":"当前学生的作业详情","unlock_at":"2026-11-14T00:00:00+08:00","due_at":"2026-11-21T15:59:00Z","lock_at":"2026-11-22T15:59:00Z"}
```

```sh
python -X utf8 scripts/check_deadlines.py notice.json canvas.json
```

预期为 `match`。通知和 Canvas 的截止时间均对应北京时间 11 月 21 日 23:59。开放和锁定时间分别列为 `canvas_only`。报告保留原值、UTC、显示时区及比较精度。默认显示 `+08:00`；需要同时显示美国当地时间时可用 `--display-zone America/Chicago`。

## 如何保留证据的范围和精度

- `scope` 在 Canvas 侧填 `student_effective`（已确认对该学生生效）、`course_default`（只看到全班默认值）或 `unknown`。后两种即使数值相同，个人结论仍为 `unknown`。如果班级、组别、个人各有不同的延期，从当前学生页面核对最终生效值。工具无法从通用课表推导个人调整。
- 讨论首帖和跟帖的截止时间应分开检查。两侧均使用同一 `stage`，例如 `initial` 或 `replies`。若 Canvas 作业页只显示整个讨论的结束时间，不能把它抄成首帖截止。缺少字段表示尚未取得；只有页面明确表示没有截止或限制时才填 JSON `null`。
- 只有来源明确给了时区，才给无偏移记录加顶层 `zone`，例如 `America/Chicago` 或 `+08:00`。不要根据学校、电脑位置或 `CST` 缩写推定账号的显示时区。带 `Z` 或数值偏移的单条时间戳直接采用自带偏移；同一来源的 `zone` 只解释没有偏移的条目。
- 时间戳写出完整日期和时、分，例如 `2026-11-21T23:59`，并按来源保留秒与小数秒。双方取共同可见的精度。通知只给 23:59，平台显示 23:59:59，则报告“在分钟精度相符”；双方都写了秒时，一秒差异也会报告。只有日期、尚缺时分或缺时区时，保留 `unknown`。
- 夏令时回拨时，`America/Chicago` 的 `2026-11-01T01:30` 可对应北京时间 14:30 或 15:30。工具列出两个可能的 UTC 时间。应找出页面或原始记录的明确偏移再复核。春季拨快时，当地 02:30 可能根本不存在，此时核对原文或询问出题人。
- Python 3.10+ 标准库支持 `zoneinfo`。Windows 宿主可能缺少 IANA 数据，在该宿主可用的 Python 环境中提供系统时区数据库或第一方 `tzdata` 包，或直接使用能核实的数值偏移。仅使用带偏移的时间和默认显示方式无需安装时区数据。

报告中的 `dates` 逐项展示比较结论；如发现通知与实际截止有差异，从 `earlier_source` 可定位较早的一方。核对时应保留双方原文，再按教师更新和当前学生页面确定后续安排。若同一来源的开放时间晚于截止或锁定，`window_conflicts` 指明应回看的字段。顶层 `match`（退出 0）表示通知中已给的各项在共同精度上吻合，`conflict` 或 `unknown`（退出 1）表示存在差异或待核证据，退出 2 表示文件、标识、阶段或输入格式有误。比较结果只描述已转录的时间；模块先修、延期申请、尝试次数和实际提交状态需从各自页面查看。

## 个人通知的收件人

若通知写明只适用于某位学生，在两侧填同一 `student_id`（可用一致的化名）。两边明确写了不同学生时会拒绝比较；个人通知有收件人但 Canvas 记录未识别账号时，仍显示字段换算，整体保留待核。普通全班通知可以省略学生标识。

## 官方参考

- Instructure 在 Canvas 作业数据中分别定义开放、截止和锁定。在对当前用户应用覆盖规则时，返回值反映该用户的实际时间。这是同时保留时间类型和个人范围的依据。[三个日期字段](https://github.com/instructure/canvas-lms/blob/1c9f0bb8013ed69c4f2efe11fd483025469b7e6c/app/controllers/assignments_api_controller.rb#L160-L185) · [当前用户范围](https://github.com/instructure/canvas-lms/blob/1c9f0bb8013ed69c4f2efe11fd483025469b7e6c/app/controllers/assignments_api_controller.rb#L313-L330)
- dateutil 分别检查本地时刻能否经 UTC 往返、夏令时两种解释是否产生不同偏移。本包用标准库枚举两个候选并验证往返，遇到缺口或重叠时保留未知。[dateutil 时区逻辑](https://github.com/dateutil/dateutil/blob/261e2913961865300032cf30df1d59f4f0ff6f1a/src/dateutil/tz/tz.py#L1261-L1340)
- CPython 的 `zoneinfo` 文档说明 `fold`、系统时区数据及 Windows 下的替代数据源。[CPython zoneinfo](https://github.com/python/cpython/blob/cf31c2454b81145ba25a15b19e739424dd0869c2/Doc/library/zoneinfo.rst#L63-L99)
