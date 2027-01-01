---
title: "diff 里的空白错误：行尾空格、tab 前空格与 CRLF 混入"
date: 2027-03-20
category: git-github
tags: [git, diff, whitespace, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# diff 里的空白错误：行尾空格、tab 前空格与 CRLF 混入

## 真实痛点

`git diff --check` 能在提交前发现行尾空格，但 CI 里拿到的往往是一段 unified diff 文本（PR 的 patch、`git format-patch` 的输出），想在没有仓库的机器上做同样的检查就得自己解析。行尾空格会让后续 diff 噪声变大，tab 前混入空格在不同编辑器里显示错位，CRLF 混入 LF 文件会让整文件变成「全量修改」。写一个解析 unified diff 的检查器：只取新增行，按文件和行号报告这三类空白问题。

## 核心原理

- **`added_lines(diff_text)`**：按 `\n` 切行（保留行尾 `\r` 以便检测 CRLF）。状态机跟踪当前文件与新增行号：
  - `diff --git` 重置状态；`+++ b/path` 设置当前文件（`b/` 前缀去掉，`/dev/null` 表示删除文件跳过）；`--- ` 行忽略；
  - `@@ -a,b +c,d @@` 解析 `+c` 作为新增行起始行号（用正则 `\+(\d+)`）；
  - `+` 开头且不是 `+++ ` → 记录 `(文件, 行号, 内容)` 并把行号加 1；
  - ` ` 开头的上下文行把行号加 1；`-` 开头的删除行不推进新增行号；`\ No newline at end of file` 忽略。
- **`find_whitespace_errors(diff_text)`**：对每条新增行检查：
  - 内容以 `\r` 结尾 → `CRLF line ending`，然后去掉 `\r` 继续检查；
  - 内容与 `rstrip(" \t")` 不同 → `trailing whitespace`；
  - 以空格开头且去掉前导空格后以 `\t` 开头 → `space before tab`。
  - 错误格式为 `path:line: message`，可直接对照代码定位。

## 完整可运行代码

保存为 `whitespace_diff_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖单文件与多文件解析、删除行跳过与上下文推进行号、`/dev/null` 跳过、行尾空格与行尾 tab、CRLF、tab 前空格、行首 tab 合法、干净 diff、正常缩进、空新增行、第二个 hunk 的行号，以及 `\ No newline at end of file` 忽略。

~~~bash
python -m unittest -v whitespace_diff_check
~~~

完整代码如下：

~~~python
"""检查 unified diff 新增行里的空白问题：行尾空格、tab 前空格、CRLF 混入。"""

import re

_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@")


def added_lines(diff_text):
    current_file = None
    new_line = None
    results = []
    for raw in diff_text.split("\n"):
        if raw.startswith("diff --git "):
            current_file = None
            new_line = None
        elif raw.startswith("+++ "):
            path = raw[4:].strip()
            current_file = None if path == "/dev/null" else (path[2:] if path.startswith("b/") else path)
        elif raw.startswith("--- "):
            continue
        elif _HUNK_RE.match(raw):
            match = re.search(r"\+(\d+)", raw)
            new_line = int(match.group(1))
        elif raw.startswith("+") and current_file is not None and new_line is not None:
            results.append((current_file, new_line, raw[1:]))
            new_line += 1
        elif raw.startswith(" ") and current_file is not None and new_line is not None:
            new_line += 1
    return results


def find_whitespace_errors(diff_text):
    errors = []
    for path, line_number, content in added_lines(diff_text):
        if content.endswith("\r"):
            errors.append(f"{path}:{line_number}: CRLF line ending")
            content = content[:-1]
        if content != content.rstrip(" \t"):
            errors.append(f"{path}:{line_number}: trailing whitespace")
        if content.startswith(" ") and content.lstrip(" ").startswith("\t"):
            errors.append(f"{path}:{line_number}: space before tab")
    return errors


if __name__ == "__main__":
    import unittest

    CLEAN_DIFF = """diff --git a/app.py b/app.py
index 1111111..2222222 100644
--- a/app.py
+++ b/app.py
@@ -1,3 +1,4 @@
 def hello():
+    print("hi")
     return 1
"""

    class WhitespaceDiffCheckTest(unittest.TestCase):
        def test_added_lines_single_file(self):
            self.assertEqual(added_lines(CLEAN_DIFF), [("app.py", 2, '    print("hi")')])

        def test_added_lines_multiple_files(self):
            diff = (
                "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -0,0 +1 @@\n+x = 1\n"
                "diff --git a/b.py b/b.py\n--- a/b.py\n+++ b/b.py\n@@ -0,0 +1 @@\n+y = 2\n"
            )
            self.assertEqual(added_lines(diff), [("a.py", 1, "x = 1"), ("b.py", 1, "y = 2")])

        def test_deleted_lines_skipped_and_context_advances(self):
            diff = (
                "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1,3 +1,2 @@\n"
                " keep\n-old\n+new\n"
            )
            self.assertEqual(added_lines(diff), [("a.py", 2, "new")])

        def test_dev_null_target_skipped(self):
            diff = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-x = 1\n"
            self.assertEqual(added_lines(diff), [])

        def test_trailing_space_reported(self):
            diff = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n+x = 1 \n"
            self.assertEqual(find_whitespace_errors(diff), ["a.py:1: trailing whitespace"])

        def test_trailing_tab_reported(self):
            diff = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n+x = 1\t\n"
            self.assertEqual(find_whitespace_errors(diff), ["a.py:1: trailing whitespace"])

        def test_crlf_reported(self):
            diff = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n+x = 1\r\n"
            self.assertEqual(find_whitespace_errors(diff), ["a.py:1: CRLF line ending"])

        def test_space_before_tab_reported(self):
            diff = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n+  \tfoo\n"
            self.assertEqual(find_whitespace_errors(diff), ["a.py:1: space before tab"])

        def test_leading_tab_ok(self):
            diff = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n+\tfoo\n"
            self.assertEqual(find_whitespace_errors(diff), [])

        def test_clean_diff_has_no_errors(self):
            self.assertEqual(find_whitespace_errors(CLEAN_DIFF), [])

        def test_regular_indentation_ok(self):
            diff = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n+    return 1\n"
            self.assertEqual(find_whitespace_errors(diff), [])

        def test_empty_added_line_ok(self):
            diff = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1,2 @@\n+\n+x = 1\n"
            self.assertEqual(find_whitespace_errors(diff), [])

        def test_line_numbers_in_second_hunk(self):
            diff = (
                "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n"
                "@@ -1,2 +1,2 @@\n a\n-b\n+c\n"
                "@@ -10,2 +20,2 @@\n d\n-e\n+f \n"
            )
            self.assertEqual(find_whitespace_errors(diff), ["a.py:21: trailing whitespace"])

        def test_no_newline_marker_ignored(self):
            diff = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n+x = 1\n\\ No newline at end of file\n"
            self.assertEqual(find_whitespace_errors(diff), [])

    unittest.main()
~~~

## 工程思考

`git diff --check` 的规则来自 `core.whitespace` 配置，默认包括 `trailing-space` 与 `space-before-tab`；`git apply --whitespace=error` 可以在打补丁时直接拒绝。自己解析 diff 的好处是可以接 PR API 返回的 patch 文本做检查，或者在代码评审机器人里把错误行号转成评论。注意 diff 里的二进制文件（`Binary files ... differ`）没有 hunk，解析器会自然跳过。

几个边界：文件重命名（`rename from/to`）时 `+++` 行给出新路径；删除文件时 `+++ /dev/null` 要跳过；合并 diff（`--cc`）格式不同，这个解析器只支持普通 unified diff。CRLF 检查只针对新增行——仓库里已有 CRLF 的文件不会因为没改动的行被报出来，这正是增量检查想要的。

## 升级方向

可以加 `git diff --check` 结果对照测试、支持 `--cc` 合并 diff、检查文件末尾缺少换行、把错误输出成 GitHub Actions 注解（`::error file=...,line=...::`），以及读取 `core.whitespace` 配置决定检查项。

## 参考资料

- [git-diff(1) Manual Page](https://git-scm.com/docs/git-diff)
- [git-config: core.whitespace](https://git-scm.com/docs/git-config#Documentation/git-config.txt-corewhitespace)
- [git-apply(1) Manual Page](https://git-scm.com/docs/git-apply)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
