---
title: "解析 git status --porcelain：暂存、未暂存与冲突分类"
date: 2027-04-05
category: git-github
tags: [git, status, porcelain, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 解析 git status --porcelain：暂存、未暂存与冲突分类

## 真实痛点

写脚本检查工作区状态时，`git status` 的人类可读输出会随语言、颜色、终端宽度变化，不能解析。`git status --porcelain` 是给机器看的稳定格式：每行两列状态字符 + 空格 + 路径，例如 ` M app.py`（未暂存修改）、`M  app.py`（已暂存修改）、`MM app.py`（两者都有）、`?? notes.txt`（未跟踪）、`R  old.py -> new.py`（重命名）、`UU merge.py`（冲突）。写个解析器把它分成 staged / unstaged / untracked / conflicted 四类，脚本里就能回答「有没有未提交的改动」「有没有冲突」。

## 核心原理

- **`parse_status(text)`**：逐行解析，空行跳过；每行至少 4 个字符（两列状态 + 空格 + 路径），否则抛 `ValueError`：
  - `line[0]` 是暂存区状态（index），`line[1]` 是工作区状态（worktree），`line[3:]` 是路径（保留路径里的空格）；
  - 路径含 ` -> ` 时拆成 `old_path` 与 `path`（重命名/复制），否则 `old_path` 为 `None`。
  - 返回 `{"index", "worktree", "path", "old_path"}` 列表。
- **`summarize(text)`** 分四类：
  - `??` → `untracked`；
  - 冲突：任一列是 `U`，或 `AA`（双方都新增）、`DD`（双方都删除）→ `conflicted`；
  - index 不是空格或 `?` → `staged`；
  - worktree 不是空格或 `?` → `unstaged`；
  - `MM` 这种两列都有状态的文件会同时出现在 staged 与 unstaged。

## 完整可运行代码

保存为 `status_parse.py`，要求 Python 3.11+，只使用标准库。测试覆盖空输出、未暂存修改、已暂存修改、`MM` 双状态、未跟踪、`A` 新增、已暂存与未暂存删除、重命名解析、三种冲突、非法行抛错、混合输出、含空格路径与含空格的重命名。

~~~bash
python -m unittest -v status_parse
~~~

完整代码如下：

~~~python
"""解析 git status --porcelain 输出：暂存、未暂存、未跟踪与冲突。"""


def parse_status(text):
    entries = []
    for line in text.splitlines():
        if not line.strip():
            continue
        if len(line) < 4:
            raise ValueError(f"invalid status line: {line!r}")
        index_status, worktree_status, path = line[0], line[1], line[3:]
        if " -> " in path:
            old_path, new_path = path.split(" -> ", 1)
        else:
            old_path, new_path = None, path
        entries.append(
            {
                "index": index_status,
                "worktree": worktree_status,
                "path": new_path,
                "old_path": old_path,
            }
        )
    return entries


def summarize(text):
    entries = parse_status(text)
    summary = {"staged": [], "unstaged": [], "untracked": [], "conflicted": []}
    for entry in entries:
        index_status = entry["index"]
        worktree_status = entry["worktree"]
        if index_status == "?" and worktree_status == "?":
            summary["untracked"].append(entry["path"])
            continue
        conflicted = (
            index_status == "U"
            or worktree_status == "U"
            or (index_status == "A" and worktree_status == "A")
            or (index_status == "D" and worktree_status == "D")
        )
        if conflicted:
            summary["conflicted"].append(entry["path"])
            continue
        if index_status not in (" ", "?"):
            summary["staged"].append(entry["path"])
        if worktree_status not in (" ", "?"):
            summary["unstaged"].append(entry["path"])
    return summary


if __name__ == "__main__":
    import unittest

    class StatusParseTest(unittest.TestCase):
        def test_empty_output(self):
            self.assertEqual(parse_status(""), [])
            self.assertEqual(summarize(""), {"staged": [], "unstaged": [], "untracked": [], "conflicted": []})

        def test_unstaged_modification(self):
            self.assertEqual(summarize(" M app.py\n")["unstaged"], ["app.py"])

        def test_staged_modification(self):
            self.assertEqual(summarize("M  app.py\n")["staged"], ["app.py"])

        def test_staged_and_unstaged(self):
            summary = summarize("MM app.py\n")
            self.assertEqual(summary["staged"], ["app.py"])
            self.assertEqual(summary["unstaged"], ["app.py"])

        def test_untracked_file(self):
            self.assertEqual(summarize("?? notes.txt\n")["untracked"], ["notes.txt"])

        def test_staged_new_file(self):
            self.assertEqual(summarize("A  new.py\n")["staged"], ["new.py"])

        def test_unstaged_deletion(self):
            self.assertEqual(summarize(" D old.py\n")["unstaged"], ["old.py"])

        def test_staged_deletion(self):
            self.assertEqual(summarize("D  old.py\n")["staged"], ["old.py"])

        def test_rename_parsed(self):
            entries = parse_status("R  old.py -> new.py\n")
            self.assertEqual(entries[0]["old_path"], "old.py")
            self.assertEqual(entries[0]["path"], "new.py")
            self.assertEqual(summarize("R  old.py -> new.py\n")["staged"], ["new.py"])

        def test_conflicts(self):
            summary = summarize("UU merge.py\nAA both.py\nDD gone.py\n")
            self.assertEqual(summary["conflicted"], ["merge.py", "both.py", "gone.py"])

        def test_invalid_line_raises(self):
            with self.assertRaises(ValueError):
                parse_status(" M\n")

        def test_mixed_output(self):
            text = " M a.py\nM  b.py\n?? c.txt\nUU d.py\nR  e.py -> f.py\n"
            summary = summarize(text)
            self.assertEqual(summary["staged"], ["b.py", "f.py"])
            self.assertEqual(summary["unstaged"], ["a.py"])
            self.assertEqual(summary["untracked"], ["c.txt"])
            self.assertEqual(summary["conflicted"], ["d.py"])

        def test_path_with_spaces(self):
            self.assertEqual(summarize(" M dir/my file.py\n")["unstaged"], ["dir/my file.py"])

        def test_rename_with_spaces(self):
            entries = parse_status("R  old name.py -> new name.py\n")
            self.assertEqual(entries[0]["old_path"], "old name.py")
            self.assertEqual(entries[0]["path"], "new name.py")

    unittest.main()
~~~

## 工程思考

`--porcelain` 默认是 v1 格式（也是兼容性最好的）；`--porcelain=v2` 用更结构化的字段表达重命名、子模块与冲突信息，解析起来更省事但兼容性略差。脚本里还要注意 **引号转义**：路径含特殊字符（换行、引号、非 ASCII）时 git 会输出带引号的 C 风格转义字符串，可以加 `-z` 让输出以 NUL 分隔且不做转义，或用 `core.quotePath=false`。本解析器处理的是普通路径（含空格没问题）。

CI 里常见的检查：`summarize` 的 `conflicted` 非空就失败；`staged` 非空说明有未提交的暂存改动（可以配合 `git diff --cached --quiet`）；`untracked` 里出现应该被 `.gitignore` 忽略的文件说明规则缺失。重命名的 `old_path` 可以用来确认没有把不该移动的文件移走。

## 升级方向

可以支持 `-z` NUL 分隔输出、`--porcelain=v2` 解析、C 风格引号转义解码、检查未跟踪文件是否命中 `.gitignore`、把子模块状态（`m`/`?`）单独分类，以及输出 JSON 给上层脚本。

## 参考资料

- [git-status(1) Manual Page](https://git-scm.com/docs/git-status)
- [Pro Git: Recording Changes to the Repository](https://git-scm.com/book/en/v2/Git-Basics-Recording-Changes-to-the-Repository)
- [Python str.splitlines()](https://docs.python.org/3/library/stdtypes.html#str.splitlines)
- [git-config: core.quotePath](https://git-scm.com/docs/git-config#Documentation/git-config.txt-corequotePath)
