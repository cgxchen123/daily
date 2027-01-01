---
title: "重命名别当成删了又加：解析 git diff --name-status -M"
date: 2027-06-13
category: git-github
tags: [git-github, git, diff, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 重命名别当成删了又加：解析 git diff --name-status -M

## 真实痛点

改了一个文件名，`git diff --name-status` 不加 `-M` 时会显示两行：`D old.py` 和 `A new.py`——看起来像删了一个文件又加了一个，code review 时特别容易误判「删除逻辑」。加上 `-M`（重命名检测）后变成一行 `R100\told.py\tnew.py`，相似度百分比一并给出。CI 脚本要统计「这次改动删了几个文件、重命名了几个」时，需要解析这个制表符分隔的输出。本文实现 `parse_name_status` 和 `summarize`，处理简单状态（A/D/M/T/U/X）、重命名/复制（R/C 带相似度分数与新旧两个路径）以及各种坏格式报错。

## 核心原理

- **输出格式**：每行制表符分隔。
  - 简单状态：`<code>\t<path>`，`code` 是单个字母（`A` 新增、`D` 删除、`M` 修改、`T` 类型变化、`U` 未合并、`X` 未知）；
  - 重命名/复制：`<code><score>\t<old>\t<new>`，`code` 是 `R` 或 `C`，`score` 是相似度整数（如 `R100`、`R075`、`C090`），后面两个路径。
- **`parse_name_status(output)`**：逐行解析成 `{"status", "score", "old_path", "new_path"}`——简单状态的 `old_path == new_path`、`score` 为 `None`；空行跳过。
- **校验**：空状态码、未知状态字母、`R`/`C` 缺少新路径或多于两列、相似度不是整数、简单状态多出列，全部抛带行号的 `DiffParseError`。
- **`summarize(changes)`**：按状态计数 `added`、`modified`、`deleted`、`renamed`、`copied`、`type_changed`、`other`，未映射的状态进 `other`。
- 路径用 `\t` 分隔，所以路径里有空格也不影响解析。

## 完整可运行代码

保存为 `name_status_parse.py`，要求 Python 3.11+，只使用标准库。测试覆盖 M/A/D 解析、`R100` 完整重命名、`R075` 部分相似度、`C090` 复制、`T` 类型变化、`U` 未合并、未知状态报错、重命名缺新路径报错、非法相似度报错、简单状态多列报错、空行跳过、多行顺序、`summarize` 计数与空输入、含空格路径、错误信息带行号，共 18 个用例。

~~~bash
python -m unittest -v name_status_parse
~~~

完整代码如下：

~~~python
"""Parse `git diff --name-status -M` output including rename and copy entries."""

from __future__ import annotations

SIMPLE_STATUSES = {"A", "D", "M", "T", "U", "X"}
PAIR_STATUSES = {"R", "C"}


class DiffParseError(ValueError):
    pass


def parse_name_status(output: str) -> list[dict]:
    changes: list[dict] = []
    for lineno, raw in enumerate(output.splitlines(), 1):
        if not raw.strip():
            continue
        parts = raw.split("\t")
        code = parts[0].strip()
        if not code:
            raise DiffParseError(f"line {lineno}: empty status code")
        status = code[0]
        if status in PAIR_STATUSES:
            score = None
            if len(code) > 1:
                try:
                    score = int(code[1:])
                except ValueError as exc:
                    raise DiffParseError(f"line {lineno}: invalid similarity score {code!r}") from exc
            if len(parts) != 3:
                raise DiffParseError(f"line {lineno}: {status} entry needs old and new path")
            changes.append({"status": status, "score": score, "old_path": parts[1], "new_path": parts[2]})
        elif status in SIMPLE_STATUSES:
            if len(parts) != 2:
                raise DiffParseError(f"line {lineno}: {status} entry needs exactly one path")
            changes.append({"status": status, "score": None, "old_path": parts[1], "new_path": parts[1]})
        else:
            raise DiffParseError(f"line {lineno}: unknown status {code!r}")
    return changes


def summarize(changes: list[dict]) -> dict:
    counts = {"added": 0, "modified": 0, "deleted": 0, "renamed": 0, "copied": 0, "type_changed": 0, "other": 0}
    mapping = {"A": "added", "M": "modified", "D": "deleted", "R": "renamed", "C": "copied", "T": "type_changed"}
    for change in changes:
        counts[mapping.get(change["status"], "other")] += 1
    return counts


if __name__ == "__main__":
    import unittest

    class NameStatusParseTests(unittest.TestCase):
        def test_parse_modified(self):
            changes = parse_name_status("M\tREADME.md\n")
            self.assertEqual(changes[0], {"status": "M", "score": None, "old_path": "README.md", "new_path": "README.md"})

        def test_parse_added(self):
            self.assertEqual(parse_name_status("A\tsrc/new.py\n")[0]["status"], "A")

        def test_parse_deleted(self):
            self.assertEqual(parse_name_status("D\told.txt\n")[0]["status"], "D")

        def test_parse_rename_with_score(self):
            changes = parse_name_status("R100\told.py\tnew.py\n")
            self.assertEqual(changes[0], {"status": "R", "score": 100, "old_path": "old.py", "new_path": "new.py"})

        def test_parse_rename_partial_score(self):
            self.assertEqual(parse_name_status("R075\told.py\tnew.py\n")[0]["score"], 75)

        def test_parse_copy(self):
            changes = parse_name_status("C090\ta.py\tb.py\n")
            self.assertEqual(changes[0]["status"], "C")
            self.assertEqual(changes[0]["score"], 90)

        def test_parse_type_changed(self):
            self.assertEqual(parse_name_status("T\tlink\n")[0]["status"], "T")

        def test_parse_unmerged(self):
            self.assertEqual(parse_name_status("U\tconflict.txt\n")[0]["status"], "U")

        def test_unknown_status_raises(self):
            with self.assertRaises(DiffParseError):
                parse_name_status("Z\tfile.txt\n")

        def test_rename_missing_new_path_raises(self):
            with self.assertRaises(DiffParseError):
                parse_name_status("R100\told.py\n")

        def test_rename_invalid_score_raises(self):
            with self.assertRaises(DiffParseError):
                parse_name_status("Rxx\told.py\tnew.py\n")

        def test_modified_with_extra_column_raises(self):
            with self.assertRaises(DiffParseError):
                parse_name_status("M\ta\tb\n")

        def test_blank_lines_skipped(self):
            self.assertEqual(len(parse_name_status("\nM\ta\n\n")), 1)

        def test_multiple_entries_in_order(self):
            output = "M\ta.py\nA\tb.py\nR100\tc.py\td.py\n"
            changes = parse_name_status(output)
            self.assertEqual([change["status"] for change in changes], ["M", "A", "R"])

        def test_summarize_counts(self):
            output = "M\ta.py\nM\tb.py\nA\tc.py\nD\td.py\nR100\te.py\tf.py\nC080\tg.py\th.py\nT\ti\n"
            summary = summarize(parse_name_status(output))
            self.assertEqual(
                summary,
                {"added": 1, "modified": 2, "deleted": 1, "renamed": 1, "copied": 1, "type_changed": 1, "other": 0},
            )

        def test_summarize_empty(self):
            summary = summarize([])
            self.assertTrue(all(value == 0 for value in summary.values()))

        def test_paths_with_spaces(self):
            changes = parse_name_status("R100\told name.py\tnew name.py\n")
            self.assertEqual(changes[0]["old_path"], "old name.py")
            self.assertEqual(changes[0]["new_path"], "new name.py")

        def test_error_message_has_line_number(self):
            with self.assertRaises(DiffParseError) as ctx:
                parse_name_status("M\ta\nZ\tb\n")
            self.assertIn("line 2", str(ctx.exception))

    unittest.main()
~~~

## 工程思考

为什么要在 `git diff` 里加 `-M`？Git 的重命名检测默认在 `git diff` 的某些子命令里是关闭的（`git diff --name-status` 不加参数不会做重命名检测），结果就是「删一个加一个」。`-M` 打开检测，Git 会比较删除文件和新增文件的相似度，超过阈值（默认 50%）就判定为重命名并给出分数。`-M90%` 可以调高阈值——相似度太低的重命名可能是巧合。

为什么 `score` 是可选的？`R` 后面可以不带数字（`git diff --name-status -M` 不带百分比时输出 `R100`，但某些配置或旧版本可能只输出 `R`）。解析时允许 `score` 为 `None`，但格式非法（比如 `Rxx`）仍然报错。

为什么简单状态的 `old_path` 和 `new_path` 设成相同？调用方想遍历「受影响路径」时不用分支判断状态，直接取 `new_path` 就行；需要区分重命名时看 `status` 和 `old_path != new_path`。统一结构让下游代码更简单。

`U`（unmerged）出现在冲突未解决的文件上——CI 脚本遇到它应该直接失败，而不是继续统计。把它归类到 `other` 是一个保守的选择，调用方可以按需单独处理。

## 升级方向

可以支持 `-z`（NUL 分隔）输出来处理路径含换行的极端情况、结合 `--numstat` 统计每个文件的增删行数，或者输出按状态分组的 Markdown 清单贴进 PR 评论。

## 参考资料

- [git-diff — Show changes between commits, commit and working tree, etc](https://git-scm.com/docs/git-diff)
- [git diff — --name-status](https://git-scm.com/docs/git-diff#Documentation/git-diff.txt---name-status)
- [git diff — -M (rename detection)](https://git-scm.com/docs/git-diff#Documentation/git-diff.txt--M90E28lt22E29)
