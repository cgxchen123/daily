---
title: "rebase 后别只看最终 diff：用 git range-diff 审查提交序列"
date: 2026-10-29
category: git-github
tags: [git, rebase, range-diff, code-review]
difficulty: intermediate
reading_time: 8
python_version: "3.10+"
dependencies: []
series: "Git 变更审查"
---

# rebase 后别只看最终 diff：用 git range-diff 审查提交序列

## 真实痛点

功能分支经过交互式 rebase、拆分提交或解决冲突后，最终文件看起来可能仍然正确，但提交序列已经发生变化：某个修复被漏掉、一个提交意外合并，或冲突解决时改错了代码。只比较 `git diff main...topic`，看到的是最终树的差异，不能直接回答“重写前的每个提交，重写后还在不在、内容有没有变”。

## 核心原理

`git range-diff` 比较两组提交范围，并按补丁相似度匹配提交。常见标记中，`=` 表示匹配的补丁没有变化，`!` 表示匹配到的补丁发生变化，`<` 表示旧范围中没有对应项，`>` 表示新范围中新增了提交。它适合审查 rebase、改写提交消息或调整提交顺序后的变化；它不是自动判定器，`!` 需要人工检查，新增或缺失提交也要回到需求逐项确认。

下面的脚本把四个单独的提交引用组成两组范围，先验证它们都能解析为提交，再调用 Git。参数使用列表传给 `subprocess`，不经过 Shell；默认只读取仓库，不切分支、不改文件。要求 Python 3.10+ 和已安装 Git，保存为 `range_diff.py`。

## 完整可运行代码

```python
#!/usr/bin/env python3
"""Compare two versions of a Git commit series with git range-diff."""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


class GitCommandError(RuntimeError):
    """Raised when a Git command cannot be completed."""


def run_git(args: list[str], cwd: Path) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=cwd,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        detail = completed.stderr.strip() or f"git exited with status {completed.returncode}"
        raise GitCommandError(detail)
    return completed.stdout


def find_repository_root(start: Path) -> Path:
    output = run_git(["rev-parse", "--show-toplevel"], start)
    return Path(output.strip()).resolve()


def resolve_commit(ref: str, cwd: Path) -> str:
    if not ref or ref.startswith("-") or ".." in ref:
        raise ValueError(f"无效的提交引用：{ref!r}")
    try:
        return run_git(["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], cwd).strip()
    except GitCommandError as exc:
        raise ValueError(f"无法解析提交引用：{ref}") from exc


def compare_ranges(old_base: str, old_tip: str, new_base: str, new_tip: str, cwd: Path) -> str:
    refs = (old_base, old_tip, new_base, new_tip)
    for ref in refs:
        resolve_commit(ref, cwd)
    old_range = f"{old_base}..{old_tip}"
    new_range = f"{new_base}..{new_tip}"
    return run_git(["range-diff", "--no-color", old_range, new_range], cwd)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="比较 rebase 或修改前后的两组 Git 提交序列。"
    )
    parser.add_argument("old_base", help="旧提交序列的基点")
    parser.add_argument("old_tip", help="旧提交序列的末端提交")
    parser.add_argument("new_base", help="新提交序列的基点")
    parser.add_argument("new_tip", help="新提交序列的末端提交")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if shutil.which("git") is None:
        print("错误：未找到 git，请先安装 Git 并加入 PATH。", file=sys.stderr)
        return 2
    try:
        root = find_repository_root(Path.cwd())
        output = compare_ranges(
            args.old_base, args.old_tip, args.new_base, args.new_tip, root
        )
    except (GitCommandError, ValueError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    if output:
        sys.stdout.write(output)
    else:
        print("两个提交范围没有可显示的提交差异。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

先在 rebase 前保存旧分支和旧基点，再执行 rebase。假设旧基点叫 `backup/base-before`，旧分支叫 `backup/topic-before`，新基点是 `origin/main`，新分支是 `topic`：

旧基点和旧分支都要在改写前固定下来。只备份 topic 而不备份基点，若远端主分支随后前进，就可能拿新基点去解释旧提交范围，比较结果会混入基线变化。可以用 `git branch backup/base-before origin/main` 和 `git branch backup/topic-before topic` 保存两个引用；确认备份指向正确提交后再 rebase。备份分支是本地引用，不会自动推送到远端，也不应把它当作长期备份策略。比较完成并确认不再需要时，再由操作者决定是否清理。

```bash
python range_diff.py backup/base-before backup/topic-before origin/main topic
```

## 工程思考

`range-diff` 比较的是提交补丁序列，不是完整的语义证明。它默认忽略合并提交；输出面向人工阅读，官方文档明确说明它不是稳定的机器可解析格式。不要编写程序依赖 `=`、`!` 等文本标记自动批准合并。若补丁被拆分、合并或大幅重写，匹配算法也可能无法按人的预期配对。
看到 `!` 时，先看差异是否来自预期的冲突解决，再检查是否意外删掉边界条件；看到 `<` 或 `>` 时，回到任务清单确认提交是有意删除、合并还是遗漏。即使全部显示 `=`，也只说明补丁匹配结果没有显示变化，仍要运行测试并审查最终文件。不要把这条命令当成替代代码审查的绿灯。

## 升级方向

可以把命令放进 rebase 后的本地检查清单，并保存旧基点与旧分支引用，确保比较对象不会随着分支移动而丢失。审查时先处理 `>` 和 `<`，再逐个检查 `!` 的补丁差异，最后运行项目测试。Git 官方说明见 [git-range-diff 文档](https://git-scm.com/docs/git-range-diff)。

## 回归测试

将下面文件保存为 `test_range_diff.py`，与 `range_diff.py` 放在同一目录。测试会创建临时 Git 仓库，验证正常 rebase 后的补丁匹配、无效引用、选项样式引用和非仓库目录；测试数据只写入临时目录。

```python
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from range_diff import GitCommandError, compare_ranges, find_repository_root


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=repo, text=True, capture_output=True, check=True)
    return result.stdout.strip()


class RangeDiffTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name)
        git(self.repo, "init", "-q")
        git(self.repo, "config", "user.name", "Test User")
        git(self.repo, "config", "user.email", "test@example.invalid")
        (self.repo / "base.txt").write_text("base\n", encoding="utf-8")
        git(self.repo, "add", "base.txt")
        git(self.repo, "commit", "-m", "base", "-q")
        git(self.repo, "branch", "-M", "main")
        self.old_base = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "switch", "-c", "topic", "-q")
        (self.repo / "feature.txt").write_text("feature v1\n", encoding="utf-8")
        git(self.repo, "add", "feature.txt")
        git(self.repo, "commit", "-m", "add feature", "-q")
        self.old_tip = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "switch", "main", "-q")
        (self.repo / "base.txt").write_text("base\nmain update\n", encoding="utf-8")
        git(self.repo, "commit", "-am", "update base", "-q")
        self.new_base = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "switch", "topic", "-q")
        git(self.repo, "rebase", "main", "-q")
        self.new_tip = git(self.repo, "rev-parse", "HEAD")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_same_patch_after_rebase_is_matched(self) -> None:
        root = find_repository_root(self.repo)
        output = compare_ranges(self.old_base, self.old_tip, self.new_base, self.new_tip, root)
        self.assertIn("=", output)
        self.assertIn("add feature", output)

    def test_invalid_ref_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            compare_ranges("missing-ref", self.old_tip, self.new_base, self.new_tip, self.repo)

    def test_option_like_ref_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            compare_ranges("--help", self.old_tip, self.new_base, self.new_tip, self.repo)

    def test_not_a_repository_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(GitCommandError):
                find_repository_root(Path(folder))

    def test_cli_prints_the_comparison(self) -> None:
        script = Path(__file__).with_name("range_diff.py")
        result = subprocess.run(
            [sys.executable, str(script), self.old_base, self.old_tip, self.new_base, self.new_tip],
            cwd=self.repo,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("add feature", result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
```

运行测试：

```bash
python -m unittest discover -s . -p "test_range_diff.py" -v
```
