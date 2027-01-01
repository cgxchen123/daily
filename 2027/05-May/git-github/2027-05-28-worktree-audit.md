---
title: "worktree 目录早删了 git 还记着：解析 git worktree list 清理孤儿工作区"
date: 2027-05-28
category: git-github
tags: [git-github, git, worktree, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# worktree 目录早删了 git 还记着：解析 git worktree list 清理孤儿工作区

## 真实痛点

用 `git worktree add` 开了几个临时工作区做并行开发或跑 CI，用完直接 `rm -rf` 删掉目录——结果 `git worktree list` 里这些条目还在，分支显示被占用，再想 checkout 同一个分支会被拒绝，`git worktree remove` 又提示目录不存在。git 其实记录了每个 worktree 的路径、HEAD、分支，并标记出「可修剪（prunable）」的条目。本文解析 `git worktree list --porcelain` 的稳定格式，结合路径是否存在，找出孤儿工作区并生成清理命令。

## 核心原理

- **porcelain 输出格式**：每个 worktree 一块，以 `worktree <路径>` 开头，随后是 `HEAD <sha>`、`branch <ref>` 或 `detached`，可选 `locked [原因]`、`prunable [原因]`，块之间用空行分隔；路径含空格也能完整解析（取 `worktree ` 前缀后的全部内容）。
- **`parse_worktree_list(output)`**：逐行解析成 `{"path", "head", "branch", "detached", "locked", "prunable", "extra"}`；遇到 `worktree ` 行开始新条目，其余行用 `partition(" ")` 拆 key/value；`locked`/`prunable` 的原因存进 `extra`，未知 key（如 `bare`）也保留在 `extra`。
- **校验**：第一个 `worktree` 行之前出现内容、条目缺 `HEAD`、既没有 `branch` 也不是 `detached`，都抛带行号的 `WorktreeError`。
- **`find_orphans(entries, exists_fn)`**：路径传给 `exists_fn`（默认可以是 `os.path.exists`，测试里传假函数），返回目录已不存在的条目。
- **`plan_prune(entries, exists_fn)`**：返回 `{"orphans": [...], "commands": ["git worktree prune"]}`，没有孤儿时 `commands` 为空列表——只出计划，执行留给人工。

## 完整可运行代码

保存为 `worktree_audit.py`，要求 Python 3.11+，只使用标准库。测试覆盖单个 worktree、多个 worktree、detached、带原因的 locked 与 prunable、未知 key 保留、空输出、空行忽略、缺 HEAD 报错、缺 branch 且非 detached 报错、首行非 worktree 报错、路径含空格、`find_orphans` 过滤、无孤儿、有孤儿与无孤儿的清理计划，共 16 个用例。

~~~bash
python -m unittest -v worktree_audit
~~~

完整代码如下：

~~~python
"""Parse `git worktree list --porcelain` and find orphaned worktrees."""

from __future__ import annotations


class WorktreeError(ValueError):
    pass


def _finalize(entry: dict, lineno: int) -> dict:
    if entry["head"] is None:
        raise WorktreeError(f"worktree {entry['path']!r} (line {lineno}): missing HEAD")
    if entry["branch"] is None and not entry["detached"]:
        raise WorktreeError(f"worktree {entry['path']!r} (line {lineno}): missing branch or detached marker")
    return entry


def parse_worktree_list(output: str) -> list[dict]:
    entries: list[dict] = []
    current: dict | None = None
    start_line = 0
    for lineno, raw in enumerate(output.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("worktree "):
            if current is not None:
                entries.append(_finalize(current, start_line))
            current = {
                "path": line[len("worktree ") :],
                "head": None,
                "branch": None,
                "detached": False,
                "locked": False,
                "prunable": False,
                "extra": {},
            }
            start_line = lineno
            continue
        if current is None:
            raise WorktreeError(f"line {lineno}: expected 'worktree' line first")
        key, _, value = line.partition(" ")
        if key == "HEAD":
            current["head"] = value
        elif key == "branch":
            current["branch"] = value
        elif key == "detached":
            current["detached"] = True
        elif key == "locked":
            current["locked"] = True
            if value:
                current["extra"]["locked_reason"] = value
        elif key == "prunable":
            current["prunable"] = True
            if value:
                current["extra"]["prunable_reason"] = value
        else:
            current["extra"][key] = value
    if current is not None:
        entries.append(_finalize(current, start_line))
    return entries


def find_orphans(entries: list[dict], exists_fn) -> list[dict]:
    return [entry for entry in entries if not exists_fn(entry["path"])]


def plan_prune(entries: list[dict], exists_fn) -> dict:
    orphans = find_orphans(entries, exists_fn)
    commands = ["git worktree prune"] if orphans else []
    return {"orphans": orphans, "commands": commands}


if __name__ == "__main__":
    import unittest

    SAMPLE = (
        "worktree /repo/main\n"
        "HEAD 1111111111111111111111111111111111111111\n"
        "branch refs/heads/main\n"
        "\n"
        "worktree /repo/feature\n"
        "HEAD 2222222222222222222222222222222222222222\n"
        "branch refs/heads/feature/login\n"
    )

    class WorktreeAuditTests(unittest.TestCase):
        def test_parse_single_worktree(self):
            entries = parse_worktree_list("worktree /repo\nHEAD abc\nbranch refs/heads/main\n")
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["path"], "/repo")
            self.assertEqual(entries[0]["head"], "abc")
            self.assertEqual(entries[0]["branch"], "refs/heads/main")

        def test_parse_multiple_worktrees(self):
            entries = parse_worktree_list(SAMPLE)
            self.assertEqual([entry["path"] for entry in entries], ["/repo/main", "/repo/feature"])
            self.assertEqual(entries[1]["branch"], "refs/heads/feature/login")

        def test_detached_worktree(self):
            entries = parse_worktree_list("worktree /repo\nHEAD abc\ndetached\n")
            self.assertTrue(entries[0]["detached"])
            self.assertIsNone(entries[0]["branch"])

        def test_locked_worktree_with_reason(self):
            text = "worktree /repo\nHEAD abc\nbranch refs/heads/main\nlocked on removable drive\n"
            entry = parse_worktree_list(text)[0]
            self.assertTrue(entry["locked"])
            self.assertEqual(entry["extra"]["locked_reason"], "on removable drive")

        def test_prunable_worktree_with_reason(self):
            text = "worktree /repo\nHEAD abc\nbranch refs/heads/main\nprunable gitdir file points to non-existent location\n"
            entry = parse_worktree_list(text)[0]
            self.assertTrue(entry["prunable"])
            self.assertIn("non-existent", entry["extra"]["prunable_reason"])

        def test_unknown_keys_kept_in_extra(self):
            text = "worktree /repo\nHEAD abc\nbranch refs/heads/main\nbare\n"
            entry = parse_worktree_list(text)[0]
            self.assertIn("bare", entry["extra"])

        def test_empty_output(self):
            self.assertEqual(parse_worktree_list(""), [])

        def test_blank_lines_ignored(self):
            text = "\nworktree /repo\nHEAD abc\nbranch refs/heads/main\n\n"
            self.assertEqual(len(parse_worktree_list(text)), 1)

        def test_missing_head_raises(self):
            with self.assertRaises(WorktreeError):
                parse_worktree_list("worktree /repo\nbranch refs/heads/main\n")

        def test_missing_branch_and_detached_raises(self):
            with self.assertRaises(WorktreeError):
                parse_worktree_list("worktree /repo\nHEAD abc\n")

        def test_content_before_worktree_line_raises(self):
            with self.assertRaises(WorktreeError):
                parse_worktree_list("HEAD abc\nbranch refs/heads/main\n")

        def test_path_with_spaces(self):
            text = "worktree /repo/my feature\nHEAD abc\nbranch refs/heads/main\n"
            self.assertEqual(parse_worktree_list(text)[0]["path"], "/repo/my feature")

        def test_find_orphans_uses_exists_fn(self):
            entries = parse_worktree_list(SAMPLE)
            existing = {"/repo/main"}
            orphans = find_orphans(entries, lambda path: path in existing)
            self.assertEqual([entry["path"] for entry in orphans], ["/repo/feature"])

        def test_no_orphans(self):
            entries = parse_worktree_list(SAMPLE)
            self.assertEqual(find_orphans(entries, lambda path: True), [])

        def test_plan_prune_with_orphans(self):
            entries = parse_worktree_list(SAMPLE)
            plan = plan_prune(entries, lambda path: path == "/repo/main")
            self.assertEqual(len(plan["orphans"]), 1)
            self.assertEqual(plan["commands"], ["git worktree prune"])

        def test_plan_prune_without_orphans(self):
            entries = parse_worktree_list(SAMPLE)
            plan = plan_prune(entries, lambda path: True)
            self.assertEqual(plan, {"orphans": [], "commands": []})

    unittest.main()
~~~

## 工程思考

为什么用 `--porcelain` 而不是默认的表格输出？默认输出是给人看的，列宽会变、路径截断、分支名可能带省略号，解析起来脆弱；porcelain 格式是 git 承诺给脚本用的稳定格式，一行一个字段，路径含空格也不会有歧义。

为什么 `git worktree prune` 一次清理所有孤儿，而不是逐个 `git worktree remove <path>`？`remove` 要求目录还在且能校验；目录已经被 `rm -rf` 时 `remove` 会失败，`prune` 正是为「元数据还在、目录没了」的场景设计的。如果有 `locked` 的条目，`prune` 默认会跳过它们（`--expire` 或先 `unlock` 才会清），这层保护也合理。

注意 `find_orphans` 只看路径是否存在：如果路径被别的目录复用（比如临时目录名字一样），`exists_fn` 会返回真，这个孤儿就漏掉了。更稳妥的做法是结合 `prunable` 标记一起判断——git 自己在 `gitdir` 文件失效时就会标 `prunable`，两者取并集更准。

## 升级方向

可以合并 `prunable` 标记作为孤儿判据、检测 `locked` 条目并提示先 `unlock`、解析每个 worktree 的当前分支是否还存在于分支列表，以及把结果渲染成表格接入日常巡检脚本。

## 参考资料

- [git-worktree — Manage multiple working trees](https://git-scm.com/docs/git-worktree)
- [Python str.partition — Split the string at the first occurrence of sep](https://docs.python.org/3/library/stdtypes.html#str.partition)
