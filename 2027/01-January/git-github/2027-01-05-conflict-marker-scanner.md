---
title: "合并冲突别把标记提交进去：写一个残留冲突标记扫描器"
date: 2027-01-05
category: git-github
tags: [git-github, git, 冲突标记, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 合并冲突别把标记提交进去：写一个残留冲突标记扫描器

## 真实痛点

解决合并冲突时最常见的事故：手动编辑完文件，漏删了几行 `<<<<<<<`、`=======`、`>>>>>>>`，`git add` 后直接提交。代码可能还能跑（标记行在注释里），也可能让整个文件语法错误，直到 CI 或线上才炸。冲突标记不是语法错误，编译器不一定报，靠人眼复查又容易漏。

在提交前扫描工作区里残留的冲突标记，把文件名、行号和标记类型列出来，就能挡住这类低级事故。

## 核心原理

- **状态机扫描**：`scan_text(text)` 逐行检查，遇到行首（允许缩进）的 `<<<<<<<` 进入冲突块并记录；进入冲突块之后，`|||||||`（diff3 的 base 标记）、整行 `=======`、`>>>>>>>` 才计入，遇到 `>>>>>>>` 退出冲突块。这样 Markdown 的 setext 标题分隔线 `=======`、正文里行内提到的标记都不会误报。
- **整行匹配 `=======`**：用 `line.strip() == "======="`，`======= extra` 不算；`<<<<<<<`、`>>>>>>>`、`|||||||` 后通常跟分支名或提交号，所以用 `startswith`。
- **跳过二进制**：`is_binary()` 检查前 8192 字节是否含 NUL 字节，二进制文件直接跳过，避免把图片、压缩包当文本解码。
- **容错解码**：`scan_file()` 用 `data.decode("utf-8", errors="replace")`，遇到非 UTF-8 的文本文件也不会崩溃，仍能找出其中的冲突标记。
- **目录扫描**：`scan_tree(root)` 递归遍历，跳过 `.git`、`node_modules`、`__pycache__`、`.venv`、`venv`、`dist`、`build`，返回 `{相对路径: [(行号, 标记), ...]}`，只包含有命中的文件。

## 完整可运行代码

保存为 `conflict_markers.py`，要求 Python 3.11+，只使用标准库。测试覆盖完整冲突块、diff3 base 标记、Markdown 分隔线不误报、行内标记不误报、缩进标记、二进制跳过、嵌套目录与跳过目录、空目录、非法 UTF-8 容错，以及冲突块结束后的 `=======` 不再计数。

~~~bash
python -m unittest -v conflict_markers
~~~

完整代码如下：

~~~python
"""扫描工作区文件里残留的合并冲突标记。"""

from pathlib import Path

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}


def is_binary(data: bytes) -> bool:
    return b"\x00" in data[:8192]


def scan_text(text: str):
    hits = []
    in_block = False
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("<<<<<<<"):
            in_block = True
            hits.append((number, "<<<<<<<"))
        elif in_block and stripped.startswith("|||||||"):
            hits.append((number, "|||||||"))
        elif in_block and stripped == "=======":
            hits.append((number, "======="))
        elif in_block and stripped.startswith(">>>>>>>"):
            hits.append((number, ">>>>>>>"))
            in_block = False
    return hits


def scan_file(path: Path):
    data = Path(path).read_bytes()
    if is_binary(data):
        return []
    text = data.decode("utf-8", errors="replace")
    return scan_text(text)


def scan_tree(root):
    root = Path(root)
    findings = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        hits = scan_file(path)
        if hits:
            findings[rel.as_posix()] = hits
    return findings


if __name__ == "__main__":
    import tempfile
    import unittest

    class ConflictMarkersTest(unittest.TestCase):
        def test_scan_text_reports_full_block(self):
            text = "a\n<<<<<<< HEAD\nx\n=======\ny\n>>>>>>> feature\na\n"
            self.assertEqual(
                scan_text(text),
                [(2, "<<<<<<<"), (4, "======="), (6, ">>>>>>>")],
            )

        def test_scan_text_diff3_base_marker(self):
            text = "<<<<<<< HEAD\nx\n||||||| base\n=======\ny\n>>>>>>> feature\n"
            self.assertEqual(
                scan_text(text),
                [(1, "<<<<<<<"), (3, "|||||||"), (4, "======="), (6, ">>>>>>>")],
            )

        def test_markdown_separator_not_reported(self):
            self.assertEqual(scan_text("Title\n=======\nbody\n"), [])

        def test_inline_marker_not_reported(self):
            self.assertEqual(scan_text("value = '<<<<<<<'\n"), [])

        def test_indented_marker_reported(self):
            self.assertEqual(scan_text("  <<<<<<< HEAD\n"), [(1, "<<<<<<<")])

        def test_scan_file_skips_binary(self):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "data.bin"
                path.write_bytes(b"\x00\x01<<<<<<< HEAD\n")
                self.assertEqual(scan_file(path), [])

        def test_scan_tree_finds_nested_files(self):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "src").mkdir()
                (root / "src" / "a.py").write_text("<<<<<<< HEAD\nx\n=======\n", encoding="utf-8")
                (root / "docs").mkdir()
                (root / "docs" / "b.md").write_text("# clean\n", encoding="utf-8")
                (root / "node_modules").mkdir()
                (root / "node_modules" / "c.js").write_text("<<<<<<< HEAD\n", encoding="utf-8")
                (root / ".git").mkdir()
                (root / ".git" / "x").write_text("<<<<<<< HEAD\n", encoding="utf-8")
                self.assertEqual(
                    scan_tree(root),
                    {"src/a.py": [(1, "<<<<<<<"), (3, "=======")]},
                )

        def test_scan_tree_empty_dir(self):
            with tempfile.TemporaryDirectory() as tmp:
                self.assertEqual(scan_tree(tmp), {})

        def test_scan_file_invalid_utf8_does_not_crash(self):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "broken.txt"
                path.write_bytes(b"\xff\xfe\n<<<<<<< HEAD\n")
                self.assertEqual(scan_file(path), [(2, "<<<<<<<")])

        def test_marker_after_block_not_counted_as_separator(self):
            text = "<<<<<<< a\n=======\n>>>>>>> b\n=======\n"
            self.assertEqual(
                scan_text(text),
                [(1, "<<<<<<<"), (2, "======="), (3, ">>>>>>>")],
            )

    unittest.main()
~~~

## 工程思考

把扫描器接到 pre-commit 钩子或 CI 的 lint 步骤里：调用 `scan_tree(Path("."))`，有结果就按 `path:line marker` 打印并返回非零退出码。Git 自带的 `git diff --check` 也能报告冲突标记，但它只检查未暂存或指定提交的改动，不会扫全仓已跟踪文件；`git grep -n '^<<<<<<<'` 可以全仓搜，但会把 Markdown 分隔线也搜出来。这个小扫描器的价值在于“状态机区分真正的冲突块”，误报少，适合作为提交前兜底。

如果冲突标记已经提交进历史，可以用 `git log -S '<<<<<<<' --all --oneline` 找到引入它的提交，修复文件后正常提交即可；如果已经推送到远端，不要改写公开历史，追加修复提交更安全。另一个常见场景是 `.rej` 补丁残留文件和编辑器自动生成的备份文件，它们不会被这个扫描器覆盖，但同样不该提交，建议在 `.gitignore` 里忽略。

## 升级方向

可以改为扫描 `git ls-files` 列出的已跟踪文件、支持自定义冲突标记样式、输出 JSON 给 CI 汇总、检查冲突块是否包含完整的三段标记，以及在 `pre-commit` 配置里只扫描暂存区改动的文件以加快速度。

## 参考资料

- [Git: git-merge](https://git-scm.com/docs/git-merge)
- [Pro Git: Advanced Merging](https://git-scm.com/book/en/v2/Git-Tools-Advanced-Merging)
- [Git: git-diff](https://git-scm.com/docs/git-diff)
- [Python pathlib](https://docs.python.org/3/library/pathlib.html)
