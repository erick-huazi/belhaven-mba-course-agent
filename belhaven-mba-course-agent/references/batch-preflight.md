# 同周作业文件核对

同一门课连续提交两个案例时，两个文件都可能是有效的 DOCX，两个作业地址也都可能正确。本地预检把每个作业的独立定稿记录与当前候选逐项对照。只有文件内容和目标之间的对应关系事先核实过，才能发现两个合法文件互换。

## 准备两份输入

1. **定稿时保存预期清单。** 按用户通知与经核实的作业入口写下课程 ID、作业 ID 和完整作业名。打开各份定稿，核对案例与内容，再用 `python scripts/fingerprint_artifact.py "最终文件.docx"` 取得该份文件的 SHA-256。将审定文件的实际 basename 和 64 位摘要写进该目标的记录。清单可另存来源说明；请保存供后续比较的版本。
2. **选件时使用候选账本。** 使用本批次实际选择的附件和目标形成任务列表，格式见[本地工具说明](tools.md)。候选记录包括 `course_id`、`assignment_id`、`name`、`url`、相对文件路径、SHA-256 和布尔型 `submitted`。若总账跨批次，请按本次选件范围导出工作副本，保留附件和回执相对账本的位置。输入两侧同时照抄同一张映射表会掩盖早先选错的文件。
3. **比较并处理差异。** 脚本核对整批目标和逐项目标上的文件名与摘要，并复用现有本地审计检查文件字节、目标网址及历史回执。补改正文后，请对新版本重新复核，再有依据地更新预期清单。只更新候选账本的摘要会产生版本差异。

预期清单示例使用演示摘要。实际运行时填写已审定文件的真实摘要。

```json
{
  "tasks": [
    {
      "course_id": "100",
      "assignment_id": "201",
      "name": "Unit 4: Integrative Case 2.3",
      "filename": "Case-2.3.docx",
      "sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    },
    {
      "course_id": "100",
      "assignment_id": "202",
      "name": "Unit 4: Integrative Case 2.6",
      "filename": "Case-2.6.docx",
      "sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    }
  ]
}
```

若两项作业确实要求同一文件，请在每个对应的**预期记录**里写相同、非空的 `shared_file_reason`，说明共用这份已审文件的依据。相同文件名可用于内容不同的两个案例；候选账本可指向不同文件夹，分别核对字节。课程与作业 ID 的组合必须唯一。

## 运行和解读

```sh
python -X utf8 scripts/check_submission_batch.py approved-batch.json candidate-ledger.json
```

默认以候选账本所在目录作为可读取证据的范围。若已有账本使用上级证据目录，可添加 `--evidence-root <目录>`，候选账本及其引用的文件都要落在该目录内。输出包含两份输入的 SHA-256、逐项本地历史和逐项核对结果。

| 输出 | 下一步 |
| --- | --- |
| `local_match` | 所有被核对的本地记录匹配。实际提交状态、页面要求、用户授权仍须从当前任务和页面确认。 |
| `artifact_for_other_target` | 看 `candidate_hash_expected_for` 找到这份文件原本对应的目标，重新选择附件。 |
| `reviewed_version_mismatch` / `local_evidence_error` | 前者表示账本指向了未经该清单确认的摘要，后者可包含磁盘字节改变、文件缺失、网址错误或回执矛盾。查看该行的 `local_errors`。 |
| `missing_target` / `unexpected_target` / `duplicate_candidate_target` / `duplicate_expected_target` | 按本批通知核对少项、额外项和重复项。其他匹配的行保留自己的状态。 |
| `skip_recorded_submission` / `reconcile_submission` | 账本已有提交记录，或存在用户口头确认、网络中断后结果未知等情况。先核对已有尝试和回执。即便附件也有差异，`local_history` 仍保留原记录。 |

退出码 `0` 表示全部本地匹配，`1` 表示有差异、已提交记录或待对账记录，`2` 表示输入无效或核对中被改动。工具在本地读取文件，逐行结果的有效时间为核对时。脚本无法判定清单的来源是否可靠，也无法从摘要推断正文质量。

## 工程来源

- **Library of Congress BagIt Python** 区分清单内缺失、意外增加和摘要不符，避免把被改动的文件直接重写进可信清单。本工具采用上述诊断思路，用独立定稿清单固定对应关系。上游标明 CC0 1.0。[固定版本的验证说明](https://github.com/LibraryOfCongress/bagit-python/blob/4bd2713cedbe1f8e634567c20ef0dded9622011d/README.rst#validation) · [许可](https://github.com/LibraryOfCongress/bagit-python/blob/4bd2713cedbe1f8e634567c20ef0dded9622011d/README.rst#license)
- **Frictionless Data Package** 的 Data Resource 以包内唯一名称、位置和可校验摘要描述资源。本工具将唯一身份具体化为课程 ID 与作业 ID 的组合，并固定使用 SHA-256。独立实现沿用现有课程账本字段，上游仓库采用 Unlicense。[固定版本的 Data Resource 规范](https://github.com/frictionlessdata/datapackage/blob/da3526c4ed19563620d6a5e33ea55db6234cc411/content/docs/standard/data-resource.mdx) · [许可](https://github.com/frictionlessdata/datapackage/blob/da3526c4ed19563620d6a5e33ea55db6234cc411/LICENSE.md)
