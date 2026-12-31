---
title: "合并前先预演冲突：用 git merge-tree 在 CI 里检查合并结果"
date: 2026-11-08
category: git-github
tags: [git, github-actions, merge, conflict-check, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "开源项目维护工具箱"
---

# 合并前先预演冲突：用 git merge-tree 在 CI 里检查合并结果

> 补档说明：本文归档日期为 2026-11-08；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

分支放久了，合并前最怕两件事：一是以为没冲突，点下合并按钮后才发现冲突，或者合并后 CI 才红；二是为了确认有没有冲突，在本地或 CI 里跑一次 `git merge`，结果工作区被改动、需要 `git merge --abort` 收尾，遇到未提交改动还会直接拒绝执行。

GitHub 的“可合并”状态也不等于合并后一定没有冲突：目标分支在检查之后又有新提交，或者仓库开启了严格的分支保护，都会让结果变化。我们需要一种“只预演、不动工作区”的合并检查，最好能在 CI 里几秒钟跑完。

## 核心原理

Git 2.38 给 `git merge-tree` 增加了 `--write-tree`：它在对象库里执行一次真正的三方合并并写出合并后的 tree 对象，但不修改工作区、索引或 HEAD。用法是：

~~~bash
git merge-tree --write-tree --name-only <base> <head>
~~~

- 退出码 `0`：可以干净合并；标准输出第一行是合并后的 tree OID。
- 退出码 `1`：存在冲突；第一行仍是 tree OID，接着是冲突文件名（`--name-only`，每行一个），空行之后是 `Auto-merging`、`CONFLICT` 等信息消息。
- 其他退出码：命令本身失败，例如仓库路径不对。

有一个容易踩的坑：分支名不存在时，`git merge-tree` 也返回退出码 `1`，但标准输出为空、错误在标准错误里。所以脚本不能只看退出码，必须确认第一行是 40 位十六进制 tree OID，否则按错误处理（退出码 `2`）。

`--name-only` 需要 Git 2.39 或更高版本；只有 Git 2.38 时可以用 `--write-tree`，冲突信息是 `<mode> <object> <stage>\t<filename>` 格式。下面的示例按 Git 2.39+ 编写，并在测试里真实创建临时仓库验证冲突与干净两种场景。

## 完整可运行代码

保存为 `merge_preview.py`，要求 Python 3.11+ 与 Git 2.39+，只使用标准库。它会先预演 `base` 与 `head` 的合并，再返回结果：干净返回 `0`，有冲突返回 `1` 并列出冲突文件，出错返回 `2`。

~~~bash
python merge_preview.py --repo . --base origin/main --head HEAD
python merge_preview.py --repo . --base main --head feature --quiet
python -m unittest -v merge_preview
~~~

在 GitHub Actions 里，可以放在检出代码之后（需要能访问 `origin/main` 的提交对象，浅克隆时先 `git fetch origin main`）：

~~~yaml
- uses: actions/checkout@v4
  with:
    fetch-depth: 0
- run: git fetch origin main
- run: python merge_preview.py --base origin/main --head HEAD
~~~

完整代码如下：

~~~python
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

TREE_OID_RE = re.compile(r"^[0-9a-f]{40}$")


@dataclass(frozen=True)
class MergePreview:
    clean: bool
    tree: str
    conflicts: list[str]
    messages: str


def preview(repo: Path, base: str, head: str, git: str = "git") -> MergePreview:
    result = subprocess.run(
        [git, "-C", str(repo), "merge-tree", "--write-tree", "--name-only", base, head],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    lines = result.stdout.splitlines()
    if result.returncode not in (0, 1) or not lines or not TREE_OID_RE.match(lines[0]):
        detail = (result.stderr or result.stdout).strip() or f"git exited with {result.returncode}"
        raise RuntimeError(detail)
    tree = lines[0]
    conflicts: list[str] = []
    rest = lines[1:]
    if result.returncode == 1:
        for index, line in enumerate(rest):
            if line == "":
                rest = rest[index + 1:]
                break
            conflicts.append(line)
        else:
            rest = []
    elif rest and rest[0] == "":
        rest = rest[1:]
    return MergePreview(
        clean=result.returncode == 0,
        tree=tree,
        conflicts=conflicts,
        messages="\n".join(rest).strip(),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Preview a merge with git merge-tree without touching the worktree.")
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = preview(args.repo, args.base, args.head)
    except (OSError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if result.clean:
        if not args.quiet:
            print(f"clean merge: {args.base} + {args.head} -> {result.tree}")
        return 0
    print(f"conflicts: {args.base} + {args.head}")
    for name in result.conflicts:
        print(f"  {name}")
    if not args.quiet and result.messages:
        print(result.messages)
    return 1


class MergePreviewTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test User")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "commit.gpgsign", "false")
        self.write("app.txt", "line1\nline2\nline3\n")
        self.git("add", "app.txt")
        self.git("commit", "-q", "-m", "base")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(self.repo), *args],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        ).stdout

    def write(self, name: str, content: str) -> None:
        (self.repo / name).write_text(content, encoding="utf-8", newline="\n")

    def commit_on(self, branch: str, files: dict[str, str]) -> None:
        self.git("checkout", "-q", "-b", branch)
        for name, content in files.items():
            self.write(name, content)
        self.git("add", *files)
        self.git("commit", "-q", "-m", branch)

    def test_clean_merge(self) -> None:
        self.commit_on("feature", {"other.txt": "feature\n"})
        self.git("checkout", "-q", "main")
        result = preview(self.repo, "main", "feature")
        self.assertTrue(result.clean)
        self.assertEqual(result.conflicts, [])
        self.assertRegex(result.tree, TREE_OID_RE)
        self.assertEqual(main(["--repo", str(self.repo), "--base", "main", "--head", "feature"]), 0)

    def test_conflict_lists_files_and_keeps_worktree_clean(self) -> None:
        self.commit_on("feature", {"app.txt": "line1\nfeature change\nline3\n"})
        self.git("checkout", "-q", "main")
        self.write("app.txt", "line1\nmain change\nline3\n")
        self.git("add", "app.txt")
        self.git("commit", "-q", "-m", "main change")
        before = self.git("status", "--porcelain")
        result = preview(self.repo, "main", "feature")
        self.assertFalse(result.clean)
        self.assertEqual(result.conflicts, ["app.txt"])
        self.assertIn("CONFLICT", result.messages)
        self.assertEqual(main(["--repo", str(self.repo), "--base", "main", "--head", "feature"]), 1)
        self.assertEqual(self.git("status", "--porcelain"), before)
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), self.git("rev-parse", "main").strip())

    def test_unknown_ref_is_an_error(self) -> None:
        self.assertEqual(main(["--repo", str(self.repo), "--base", "main", "--head", "no-such-branch"]), 2)

    def test_missing_repository_is_an_error(self) -> None:
        missing = self.repo / "not-a-repo"
        self.assertEqual(main(["--repo", str(missing), "--base", "main", "--head", "HEAD"]), 2)


if __name__ == "__main__":
    raise SystemExit(main())
~~~

## 工程思考

`git merge --no-commit` 也能预演，但它会改动索引与工作区，还要 `git merge --abort` 清理，遇到未提交修改会直接失败；`merge-tree --write-tree` 只在对象库写一个 tree 对象，不碰工作区，测试里也能验证调用前后 `git status --porcelain` 与 HEAD 都没变。

解析输出时把“退出码 1”拆成两种情况很关键：只有第一行是合法 tree OID 时才是冲突，否则就是引用不存在之类的错误。否则 CI 会把“分支名写错”误报成“合并冲突”，排查方向完全跑偏。`--quiet` 只关心成功或失败时仍然要检查标准错误，不能把错误当冲突。

CI 中使用时，要确保 `base` 引用可解析：`actions/checkout` 默认浅克隆只拉当前提交，需要 `fetch-depth: 0` 或先 `git fetch origin main`；`pull_request` 事件里 `origin/main` 在 fork 场景可能不存在，可改用 `github.event.pull_request.base.sha`。另外，预演只能说明“此刻能否干净合并”，不能代替真实合并后的完整测试；两者职责不同，预检负责尽早暴露冲突，测试负责验证合并结果。

## 升级方向

需要更严格时，可以在预演后把 `tree` 传给 `git diff --stat <tree>` 查看合并结果摘要；也可以用 `--stdin` 一次预演多个分支。如果团队使用合并队列或自动合并，建议把预演结果作为必需检查，而不是让合并按钮先跑一遍真实合并。对 Git 2.38 环境，可增加一个分支解析默认输出格式（`<mode> <object> <stage>\t<filename>`）以兼容旧版本。

## 参考资料

- [git merge-tree 文档](https://git-scm.com/docs/git-merge-tree)
- [Git 2.38 发布说明](https://github.com/git/git/blob/master/Documentation/RelNotes/2.38.0.adoc)
- [GitHub Actions checkout](https://github.com/actions/checkout)
