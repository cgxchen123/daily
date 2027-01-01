---
title: "文件权限位别悄悄丢：解析 git diff --raw 检测可执行位与类型变化"
date: 2027-04-18
category: git-github
tags: [git-github, git, file-mode, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 文件权限位别悄悄丢：解析 git diff --raw 检测可执行位与类型变化

## 真实痛点

在 Windows 上编辑过脚本再提交，`deploy.sh` 的可执行位常常悄悄从 `100755` 变成 `100644`，CI 里一跑就 `Permission denied`；有时符号链接被替换成普通文件，或者子模块被误删。普通 `git diff` 里这些变化只显示成一行 `old mode 100755` / `new mode 100644`，混在几百行改动里很容易被评审漏掉。`git diff --raw` 把每个变更的旧模式、新模式、对象哈希、状态和路径用固定格式列出来，适合写脚本统一检查。

## 核心原理

`git diff --raw` 每行格式为 `:<旧模式> <新模式> <旧对象> <新对象> <状态>\t<路径>`；重命名和复制（`R`/`C`）的状态后跟相似度分数（如 `R100`），路径列变成 `旧路径\t新路径`。

- **`parse_raw_diff(text)`**：逐行解析，跳过空行；每行必须以 `:` 开头、含制表符分隔路径；元数据必须正好 5 段；模式必须是 6 位八进制数字；状态首字母必须在 `AMDRCTUXB` 里；`R`/`C` 必须带数字分数且路径列必须正好两段。任何不符合都抛 `RawDiffError`（带行号）。返回字典含 `old_mode`、`new_mode`、`old_blob`、`new_blob`、`status`、`score`、`path`、`new_path`。
- **`is_executable(mode)`**：仅 `100755` 视为可执行。
- **`classify_mode_change(old_mode, new_mode)`**：模式相同返回 `None`；否则识别 `executable_added`（100644→100755）、`executable_removed`（100755→100644）、`symlink_to_file`（120000→100644）、`file_to_symlink`（100644→120000）、`submodule_added`（000000→160000）、`submodule_removed`（160000→000000），其余返回 `other`。
- **`mode_change_warnings(entries)`**：只对模式发生变化的条目生成 `路径: 类型 (旧模式 -> 新模式)` 警告行，普通内容修改不产生噪音。

## 完整可运行代码

保存为 `raw_diff_mode_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖修改/新增/删除行解析、可执行位增删、重命名与部分相似度、复制、多行与空行跳过、缺冒号/缺路径/元数据不足/非法模式/未知状态/重命名缺新路径的报错、符号链接与子模块变化、无变化与未知模式分类、类型变更状态 `T`，以及警告只针对模式变化生成。

~~~bash
python -m unittest -v raw_diff_mode_check
~~~

完整代码如下：

~~~python
"""Parse `git diff --raw` output and flag file mode changes."""

from __future__ import annotations

VALID_STATUS = frozenset("AMDRCTUXB")
EXECUTABLE_MODE = "100755"
REGULAR_MODE = "100644"
SYMLINK_MODE = "120000"
GITLINK_MODE = "160000"
ABSENT_MODE = "000000"


class RawDiffError(ValueError):
    pass


def parse_raw_diff(text: str) -> list[dict]:
    entries: list[dict] = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip("\r")
        if not line.strip():
            continue
        if not line.startswith(":"):
            raise RawDiffError(f"line {lineno}: missing ':' prefix")
        if "\t" not in line:
            raise RawDiffError(f"line {lineno}: missing path")
        meta, paths = line.split("\t", 1)
        parts = meta[1:].split()
        if len(parts) != 5:
            raise RawDiffError(f"line {lineno}: expected 5 metadata fields, got {len(parts)}")
        old_mode, new_mode, old_blob, new_blob, status_field = parts
        for mode in (old_mode, new_mode):
            if len(mode) != 6 or any(ch not in "01234567" for ch in mode):
                raise RawDiffError(f"line {lineno}: invalid mode {mode!r}")
        status = status_field[:1]
        if status not in VALID_STATUS:
            raise RawDiffError(f"line {lineno}: unknown status {status_field!r}")
        score = None
        new_path = None
        if status in ("R", "C"):
            if not status_field[1:].isdigit():
                raise RawDiffError(f"line {lineno}: rename/copy needs a numeric score")
            score = int(status_field[1:])
            path_parts = paths.split("\t")
            if len(path_parts) != 2:
                raise RawDiffError(f"line {lineno}: rename/copy needs old and new path")
            path, new_path = path_parts
        else:
            path = paths
        entries.append(
            {
                "old_mode": old_mode,
                "new_mode": new_mode,
                "old_blob": old_blob,
                "new_blob": new_blob,
                "status": status,
                "score": score,
                "path": path,
                "new_path": new_path,
            }
        )
    return entries


def is_executable(mode: str) -> bool:
    return mode == EXECUTABLE_MODE


def classify_mode_change(old_mode: str, new_mode: str) -> str | None:
    if old_mode == new_mode:
        return None
    if old_mode == REGULAR_MODE and new_mode == EXECUTABLE_MODE:
        return "executable_added"
    if old_mode == EXECUTABLE_MODE and new_mode == REGULAR_MODE:
        return "executable_removed"
    if old_mode == SYMLINK_MODE and new_mode == REGULAR_MODE:
        return "symlink_to_file"
    if old_mode == REGULAR_MODE and new_mode == SYMLINK_MODE:
        return "file_to_symlink"
    if old_mode == ABSENT_MODE and new_mode == GITLINK_MODE:
        return "submodule_added"
    if old_mode == GITLINK_MODE and new_mode == ABSENT_MODE:
        return "submodule_removed"
    return "other"


def mode_change_warnings(entries: list[dict]) -> list[str]:
    warnings: list[str] = []
    for entry in entries:
        kind = classify_mode_change(entry["old_mode"], entry["new_mode"])
        if kind is None:
            continue
        warnings.append(
            f"{entry['path']}: {kind} ({entry['old_mode']} -> {entry['new_mode']})"
        )
    return warnings


if __name__ == "__main__":
    import unittest

    OLD = "1111111111111111111111111111111111111111"
    NEW = "2222222222222222222222222222222222222222"
    ZERO = "0" * 40

    class RawDiffModeCheckTests(unittest.TestCase):
        def test_parse_modified_file(self):
            entries = parse_raw_diff(f":100644 100644 {OLD} {NEW} M\tREADME.md\n")
            self.assertEqual(len(entries), 1)
            entry = entries[0]
            self.assertEqual(entry["status"], "M")
            self.assertEqual(entry["path"], "README.md")
            self.assertIsNone(entry["new_path"])
            self.assertIsNone(entry["score"])

        def test_parse_added_and_deleted(self):
            text = (
                f":000000 100644 {ZERO} {NEW} A\tnew.py\n"
                f":100644 000000 {OLD} {ZERO} D\told.py\n"
            )
            entries = parse_raw_diff(text)
            self.assertEqual([e["status"] for e in entries], ["A", "D"])
            self.assertEqual([e["path"] for e in entries], ["new.py", "old.py"])

        def test_executable_removed(self):
            text = f":100755 100644 {OLD} {NEW} M\tscripts/deploy.sh\n"
            entry = parse_raw_diff(text)[0]
            self.assertEqual(classify_mode_change(entry["old_mode"], entry["new_mode"]), "executable_removed")
            self.assertFalse(is_executable(entry["new_mode"]))

        def test_executable_added(self):
            text = f":100644 100755 {OLD} {NEW} M\tscripts/run.sh\n"
            entry = parse_raw_diff(text)[0]
            self.assertEqual(classify_mode_change(entry["old_mode"], entry["new_mode"]), "executable_added")
            self.assertTrue(is_executable(entry["new_mode"]))

        def test_parse_rename_with_score(self):
            text = f":100644 100644 {OLD} {NEW} R100\told/name.py\tnew/name.py\n"
            entry = parse_raw_diff(text)[0]
            self.assertEqual(entry["status"], "R")
            self.assertEqual(entry["score"], 100)
            self.assertEqual(entry["path"], "old/name.py")
            self.assertEqual(entry["new_path"], "new/name.py")

        def test_parse_rename_partial_score(self):
            text = f":100644 100644 {OLD} {NEW} R087\ta.py\tb.py\n"
            entry = parse_raw_diff(text)[0]
            self.assertEqual(entry["score"], 87)

        def test_parse_copy(self):
            text = f":100644 100644 {OLD} {NEW} C100\tsrc.py\tcopy.py\n"
            entry = parse_raw_diff(text)[0]
            self.assertEqual(entry["status"], "C")
            self.assertEqual(entry["new_path"], "copy.py")

        def test_parse_multiple_and_skip_blank_lines(self):
            text = (
                "\n"
                f":100644 100644 {OLD} {NEW} M\ta.py\n"
                "\n"
                f":100755 100644 {OLD} {NEW} M\tb.sh\n"
            )
            entries = parse_raw_diff(text)
            self.assertEqual([e["path"] for e in entries], ["a.py", "b.sh"])

        def test_reject_line_without_colon(self):
            with self.assertRaises(RawDiffError):
                parse_raw_diff("100644 100644 a b M\tfile\n")

        def test_reject_line_without_path(self):
            with self.assertRaises(RawDiffError):
                parse_raw_diff(f":100644 100644 {OLD} {NEW} M\n")

        def test_reject_bad_metadata(self):
            with self.assertRaises(RawDiffError):
                parse_raw_diff(f":100644 100644 {OLD} M\tfile\n")

        def test_reject_invalid_mode(self):
            with self.assertRaises(RawDiffError):
                parse_raw_diff(f":10064 100644 {OLD} {NEW} M\tfile\n")

        def test_reject_unknown_status(self):
            with self.assertRaises(RawDiffError):
                parse_raw_diff(f":100644 100644 {OLD} {NEW} Z\tfile\n")

        def test_reject_rename_without_new_path(self):
            with self.assertRaises(RawDiffError):
                parse_raw_diff(f":100644 100644 {OLD} {NEW} R100\told.py\n")

        def test_symlink_changes(self):
            self.assertEqual(classify_mode_change(SYMLINK_MODE, REGULAR_MODE), "symlink_to_file")
            self.assertEqual(classify_mode_change(REGULAR_MODE, SYMLINK_MODE), "file_to_symlink")

        def test_submodule_changes(self):
            self.assertEqual(classify_mode_change(ABSENT_MODE, GITLINK_MODE), "submodule_added")
            self.assertEqual(classify_mode_change(GITLINK_MODE, ABSENT_MODE), "submodule_removed")

        def test_no_change_and_other(self):
            self.assertIsNone(classify_mode_change(REGULAR_MODE, REGULAR_MODE))
            self.assertEqual(classify_mode_change("100640", REGULAR_MODE), "other")

        def test_type_change_status(self):
            text = f":100644 120000 {OLD} {NEW} T\tlink\n"
            entry = parse_raw_diff(text)[0]
            self.assertEqual(entry["status"], "T")
            self.assertEqual(classify_mode_change(entry["old_mode"], entry["new_mode"]), "file_to_symlink")

        def test_warnings_only_for_mode_changes(self):
            text = (
                f":100644 100644 {OLD} {NEW} M\tdocs.md\n"
                f":100755 100644 {OLD} {NEW} M\tscripts/deploy.sh\n"
                f":100644 100755 {OLD} {NEW} M\tscripts/run.sh\n"
            )
            warnings = mode_change_warnings(parse_raw_diff(text))
            self.assertEqual(
                warnings,
                [
                    "scripts/deploy.sh: executable_removed (100755 -> 100644)",
                    "scripts/run.sh: executable_added (100644 -> 100755)",
                ],
            )

        def test_no_warnings_for_plain_edits(self):
            text = f":100644 100644 {OLD} {NEW} M\tdocs.md\n"
            self.assertEqual(mode_change_warnings(parse_raw_diff(text)), [])

    unittest.main()
~~~

## 工程思考

在 CI 里可以直接跑 `git diff --raw "$BASE"...HEAD` 再交给 `mode_change_warnings`：如果出现 `executable_removed` 就失败并提示用 `git update-index --chmod=+x 路径` 恢复（或在 Linux/macOS 上 `chmod +x` 后重新提交）。注意 `core.fileMode` 为 `false` 时 Git 会忽略工作区的权限位变化，Windows 默认就是关的——要么在仓库里显式设置，要么提交前在能识别权限的环境里检查。

重命名检测默认开启，相似度阈值可用 `-M` 调整；`--raw` 与 `-z` 一起用时路径以 NUL 分隔，能安全处理含换行或制表符的文件名，本实现按行解析适用于绝大多数仓库，遇到特殊文件名可改用 `-z` 版本。

## 升级方向

可以支持 `-z` 输出的 NUL 分隔解析、检测可执行位丢失时直接输出修复命令、按路径白名单忽略、结合 `--numstat` 同时报告文件大小变化，以及把结果接入 pre-commit 钩子或 GitHub Actions 步骤摘要。

## 参考资料

- [git-diff — Raw output format](https://git-scm.com/docs/git-diff)
- [git-config — core.fileMode](https://git-scm.com/docs/git-config#Documentation/git-config.txt-corefileMode)
- [git-update-index — --chmod](https://git-scm.com/docs/git-update-index)
- [Python unittest — Unit testing framework](https://docs.python.org/3/library/unittest.html)
