---
title: "别在冲突中途乱提交：检测仓库是否处于 merge/rebase 进行中"
date: 2027-04-26
category: git-github
tags: [git-github, git, automation, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 别在冲突中途乱提交：检测仓库是否处于 merge/rebase 进行中

## 真实痛点

自动化脚本在提交前如果不检查仓库状态，可能在 merge 冲突没解决时把带冲突标记的文件提交进去，或者在 rebase 进行中打乱提交序列，甚至把 `index.lock` 残留误判成「文件被占用」。其实 `.git` 目录里的几个文件就能说明一切：`MERGE_HEAD` 表示正在合并，`rebase-merge` / `rebase-apply` 表示正在变基，`CHERRY_PICK_HEAD`、`REVERT_HEAD`、`BISECT_LOG` 各自对应一种操作，`HEAD` 不是 `ref:` 开头就是 detached HEAD。写一个只读检测器，把这些状态一次读清楚。

## 核心原理

- **`detect_repository_state(git_dir)`**：
  - 如果传入的是文件且内容以 `gitdir:` 开头（git worktree 的 `.git` 指针文件），读取目标目录（相对路径相对于该文件所在目录）再检测；目标不存在抛 `GitStateError`；
  - `HEAD` 缺失 → `head="missing"`；内容以 `ref: refs/heads/` 开头 → `head="branch"` 并取出分支名；以 `ref: ` 开头取其余引用；否则视为 `detached`；
  - 按固定顺序检测操作：`MERGE_HEAD` → `merge`；`rebase-merge` 或 `rebase-apply` 目录 → `rebase`；`CHERRY_PICK_HEAD` → `cherry-pick`；`REVERT_HEAD` → `revert`；`BISECT_LOG` → `bisect`；
  - `index.lock` 存在 → `locked=True`；
  - `clean` 仅在「在分支上、无进行中操作、无锁」时为 `True`。
  - 返回 `{"head", "branch", "operations", "locked", "clean"}`。
- **`describe_state(state)`**：拼出可读描述，如 `on branch main, clean`、`on branch main, in progress: merge`、`detached HEAD, index.lock present`、`missing HEAD`。

## 完整可运行代码

保存为 `git_state_check.py`，要求 Python 3.11+，只使用标准库。测试用临时目录构造假 `.git` 结构，覆盖干净仓库、嵌套分支名、detached HEAD、缺 HEAD、merge/rebase-merge/rebase-apply/cherry-pick/revert/bisect 各自检测、多操作固定顺序、`index.lock`、四种 `describe_state` 描述、不存在的 git 目录报错、worktree 指针文件解析、指针目标缺失报错，以及非指针文件报错。

~~~bash
python -m unittest -v git_state_check
~~~

完整代码如下：

~~~python
"""Detect in-progress Git operations and HEAD state from the git directory."""

from __future__ import annotations

from pathlib import Path


class GitStateError(RuntimeError):
    pass


def _resolve_git_dir(path: Path) -> Path:
    if path.is_file():
        try:
            content = path.read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise GitStateError(f"cannot read {path}: {exc}") from exc
        if not content.startswith("gitdir:"):
            raise GitStateError(f"{path} is not a gitdir pointer file")
        target = content[len("gitdir:"):].strip()
        resolved = (path.parent / target).resolve()
        if not resolved.is_dir():
            raise GitStateError(f"gitdir target does not exist: {resolved}")
        return resolved
    if not path.is_dir():
        raise GitStateError(f"git directory does not exist: {path}")
    return path


def detect_repository_state(git_dir: str | Path) -> dict:
    root = _resolve_git_dir(Path(git_dir))
    head_file = root / "HEAD"
    if not head_file.is_file():
        head_kind, branch = "missing", None
    else:
        content = head_file.read_text(encoding="utf-8").strip()
        if content.startswith("ref: refs/heads/"):
            head_kind, branch = "branch", content[len("ref: refs/heads/"):]
        elif content.startswith("ref: "):
            head_kind, branch = "branch", content[len("ref: "):]
        else:
            head_kind, branch = "detached", None
    operations: list[str] = []
    if (root / "MERGE_HEAD").exists():
        operations.append("merge")
    if (root / "rebase-merge").exists() or (root / "rebase-apply").exists():
        operations.append("rebase")
    if (root / "CHERRY_PICK_HEAD").exists():
        operations.append("cherry-pick")
    if (root / "REVERT_HEAD").exists():
        operations.append("revert")
    if (root / "BISECT_LOG").exists():
        operations.append("bisect")
    locked = (root / "index.lock").exists()
    clean = head_kind == "branch" and not operations and not locked
    return {
        "head": head_kind,
        "branch": branch,
        "operations": operations,
        "locked": locked,
        "clean": clean,
    }


def describe_state(state: dict) -> str:
    parts: list[str] = []
    if state["head"] == "branch":
        parts.append(f"on branch {state['branch']}")
    elif state["head"] == "detached":
        parts.append("detached HEAD")
    else:
        parts.append("missing HEAD")
    if state["operations"]:
        parts.append("in progress: " + ", ".join(state["operations"]))
    if state["locked"]:
        parts.append("index.lock present")
    if state["clean"]:
        parts.append("clean")
    return ", ".join(parts)


if __name__ == "__main__":
    import tempfile
    import unittest

    class GitStateCheckTests(unittest.TestCase):
        def make_repo(self, branch="main", head_content=None):
            temp = tempfile.TemporaryDirectory()
            self.addCleanup(temp.cleanup)
            root = Path(temp.name) / ".git"
            root.mkdir()
            if head_content is None:
                head_content = f"ref: refs/heads/{branch}\n"
            if head_content != "":
                (root / "HEAD").write_text(head_content, encoding="utf-8")
            return root

        def test_clean_repository(self):
            root = self.make_repo()
            state = detect_repository_state(root)
            self.assertEqual(state["head"], "branch")
            self.assertEqual(state["branch"], "main")
            self.assertEqual(state["operations"], [])
            self.assertFalse(state["locked"])
            self.assertTrue(state["clean"])

        def test_nested_branch_name(self):
            root = self.make_repo(branch="feature/login-flow")
            state = detect_repository_state(root)
            self.assertEqual(state["branch"], "feature/login-flow")

        def test_detached_head(self):
            root = self.make_repo(head_content="0123456789abcdef0123456789abcdef01234567\n")
            state = detect_repository_state(root)
            self.assertEqual(state["head"], "detached")
            self.assertIsNone(state["branch"])
            self.assertFalse(state["clean"])

        def test_missing_head(self):
            root = self.make_repo(head_content="")
            state = detect_repository_state(root)
            self.assertEqual(state["head"], "missing")
            self.assertFalse(state["clean"])

        def test_merge_in_progress(self):
            root = self.make_repo()
            (root / "MERGE_HEAD").write_text("0" * 40 + "\n", encoding="utf-8")
            state = detect_repository_state(root)
            self.assertEqual(state["operations"], ["merge"])
            self.assertFalse(state["clean"])

        def test_rebase_merge_directory(self):
            root = self.make_repo()
            (root / "rebase-merge").mkdir()
            state = detect_repository_state(root)
            self.assertEqual(state["operations"], ["rebase"])

        def test_rebase_apply_directory(self):
            root = self.make_repo()
            (root / "rebase-apply").mkdir()
            state = detect_repository_state(root)
            self.assertEqual(state["operations"], ["rebase"])

        def test_cherry_pick_in_progress(self):
            root = self.make_repo()
            (root / "CHERRY_PICK_HEAD").write_text("0" * 40 + "\n", encoding="utf-8")
            self.assertEqual(detect_repository_state(root)["operations"], ["cherry-pick"])

        def test_revert_in_progress(self):
            root = self.make_repo()
            (root / "REVERT_HEAD").write_text("0" * 40 + "\n", encoding="utf-8")
            self.assertEqual(detect_repository_state(root)["operations"], ["revert"])

        def test_bisect_in_progress(self):
            root = self.make_repo()
            (root / "BISECT_LOG").write_text("git bisect start\n", encoding="utf-8")
            self.assertEqual(detect_repository_state(root)["operations"], ["bisect"])

        def test_multiple_operations_keep_fixed_order(self):
            root = self.make_repo()
            (root / "BISECT_LOG").write_text("x\n", encoding="utf-8")
            (root / "MERGE_HEAD").write_text("0" * 40 + "\n", encoding="utf-8")
            (root / "CHERRY_PICK_HEAD").write_text("0" * 40 + "\n", encoding="utf-8")
            self.assertEqual(detect_repository_state(root)["operations"], ["merge", "cherry-pick", "bisect"])

        def test_index_lock_marks_locked(self):
            root = self.make_repo()
            (root / "index.lock").write_text("", encoding="utf-8")
            state = detect_repository_state(root)
            self.assertTrue(state["locked"])
            self.assertFalse(state["clean"])

        def test_describe_clean_state(self):
            state = detect_repository_state(self.make_repo())
            self.assertEqual(describe_state(state), "on branch main, clean")

        def test_describe_merge_state(self):
            root = self.make_repo()
            (root / "MERGE_HEAD").write_text("0" * 40 + "\n", encoding="utf-8")
            self.assertEqual(describe_state(detect_repository_state(root)), "on branch main, in progress: merge")

        def test_describe_detached_with_lock(self):
            root = self.make_repo(head_content="a" * 40 + "\n")
            (root / "index.lock").write_text("", encoding="utf-8")
            state = detect_repository_state(root)
            self.assertEqual(describe_state(state), "detached HEAD, index.lock present")

        def test_describe_missing_head(self):
            state = detect_repository_state(self.make_repo(head_content=""))
            self.assertEqual(describe_state(state), "missing HEAD")

        def test_missing_git_directory_raises(self):
            with tempfile.TemporaryDirectory() as temp:
                with self.assertRaises(GitStateError):
                    detect_repository_state(Path(temp) / "no-such-git-dir")

        def test_worktree_pointer_file_is_resolved(self):
            with tempfile.TemporaryDirectory() as temp:
                base = Path(temp)
                real_git = base / "real-git"
                real_git.mkdir()
                (real_git / "HEAD").write_text("ref: refs/heads/wt-branch\n", encoding="utf-8")
                pointer = base / ".git"
                pointer.write_text("gitdir: real-git\n", encoding="utf-8")
                state = detect_repository_state(pointer)
                self.assertEqual(state["head"], "branch")
                self.assertEqual(state["branch"], "wt-branch")
                self.assertTrue(state["clean"])

        def test_pointer_to_missing_target_raises(self):
            with tempfile.TemporaryDirectory() as temp:
                pointer = Path(temp) / ".git"
                pointer.write_text("gitdir: missing-dir\n", encoding="utf-8")
                with self.assertRaises(GitStateError):
                    detect_repository_state(pointer)

        def test_non_pointer_file_raises(self):
            with tempfile.TemporaryDirectory() as temp:
                pointer = Path(temp) / ".git"
                pointer.write_text("not a pointer\n", encoding="utf-8")
                with self.assertRaises(GitStateError):
                    detect_repository_state(pointer)

    unittest.main()
~~~

## 工程思考

这个检测器适合放在自动化提交脚本、pre-commit 钩子或 CI 的「发布前检查」里：`clean` 为假时直接拒绝继续，把 `describe_state` 的结果打印出来，人一眼就知道仓库卡在哪一步。注意它**只读**，不会修改仓库，也不会判断冲突是否已经解决——`MERGE_HEAD` 存在只说明合并尚未完成，是否还有冲突标记要另查。

`index.lock` 存在可能只是另一个 git 进程正在运行，不要自动删除；确认没有进程占用后再人工处理。worktree 的 `.git` 是文件不是目录，很多脚本直接拼 `.git/HEAD` 会失败，本文的解析正好覆盖这个场景。`rebase-merge` 与 `rebase-apply` 分别对应交互式变基和 `git am` 系列，统一归为 `rebase` 即可。

## 升级方向

可以加解析 `rebase-merge/head-name` 得到变基中的分支、统计剩余提交数、结合 `git status --porcelain` 检测未解决冲突、在 CI 里输出 JSON 报告，以及把检测结果传给后续清理逻辑做安全决策。

## 参考资料

- [gitrepository-layout — Git repository layout](https://git-scm.com/docs/gitrepository-layout)
- [git-worktree — Manage multiple working trees](https://git-scm.com/docs/git-worktree)
- [git-status — Show the working tree status](https://git-scm.com/docs/git-status)
- [Python pathlib — Object-oriented filesystem paths](https://docs.python.org/3/library/pathlib.html)
