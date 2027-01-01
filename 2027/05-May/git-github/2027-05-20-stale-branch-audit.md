---
title: "远端分支都删了本地还留着：解析 git for-each-ref 清理过期分支"
date: 2027-05-20
category: git-github
tags: [git-github, git, branch-cleanup, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 远端分支都删了本地还留着：解析 git for-each-ref 清理过期分支

## 真实痛点

团队里 PR 合并后习惯在 GitHub 上点「Delete branch」，可本地 `git branch` 一看，`feature/*` 还是密密麻麻。想清理又不敢下手：哪些分支的远端已经没了？哪些分支还有没推送的提交？哪些只是最近才合并、留着也无妨？`git for-each-ref` 的 `%(upstream:track)` 字段正好记录了本地分支和远端上游的关系——`[gone]` 表示上游已删除，`[ahead 2]` 表示本地还有 2 个提交没推。本文解析这个输出，生成一份「只看不删」的过期分支审计和清理计划。

## 核心原理

- **`git for-each-ref --format='%(refname:short)%09%(committerdate:unix)%09%(upstream:track)%09%(authorname)' refs/heads`**：每个本地分支一行，制表符分隔分支名、最后提交时间戳、上游跟踪状态、作者。
- **`parse_upstream_track(text)`**：把 `[up to date]`、`[ahead N]`、`[behind N]`、`[ahead 2, behind 1]`、`[gone]` 和空字符串解析成 `ahead`/`behind`/`gone`/`state`（`up_to_date`、`ahead`、`behind`、`diverged`、`gone`、`no_upstream`），未知格式抛 `BranchAuditError`。
- **`parse_for_each_ref(output)`**：按行拆 4 列（作者列可缺省），时间戳必须是整数，列数不足或时间非法抛 `BranchAuditError`；空行跳过。
- **`find_stale_branches(entries, now_ts, max_age_days=90, require_gone=True)`**：默认只挑 `[gone]` 且最后提交距今超过 `max_age_days` 天的分支；`require_gone=False` 时把 `[up to date]`（已与上游同步，通常已合并）的旧分支也算进来。`[ahead]`/`[diverged]` 永远不算过期——本地还有没推送的提交。结果按最后提交时间升序，附 `age_days`。
- **`plan_cleanup(...)`**：返回 `{"stale": [...], "commands": ["git branch -d <name>", ...]}`，只生成 `-d`（安全删除，未合并会拒绝）命令供人工确认，不自动执行。

## 完整可运行代码

保存为 `stale_branch_audit.py`，要求 Python 3.11+，只使用标准库。测试覆盖上游跟踪状态的各种格式（同步、ahead、behind、双向、gone、无上游）、非法格式与非法时间戳报错、多行解析、作者名含空格、空行跳过、gone 且超龄算过期、gone 但太新不算、无上游忽略、`require_gone=False` 才包含同步分支、ahead 永不过期、结果按最旧优先排序、未来时间戳不算过期、清理命令顺序与空计划，以及负 `max_age_days` 报错，共 22 个用例。

~~~bash
python -m unittest -v stale_branch_audit
~~~

完整代码如下：

~~~python
"""Audit `git for-each-ref` output to find stale local branches."""

from __future__ import annotations

import re

TRACK_RE = re.compile(r"^\[(?P<body>.*)\]$")
PART_RE = re.compile(r"^(ahead|behind)\s+(\d+)$")


class BranchAuditError(ValueError):
    pass


def parse_upstream_track(text: str) -> dict:
    text = text.strip()
    if not text:
        return {"track_raw": "", "ahead": None, "behind": None, "gone": False, "state": "no_upstream"}
    if text == "[gone]":
        return {"track_raw": text, "ahead": None, "behind": None, "gone": True, "state": "gone"}
    match = TRACK_RE.match(text)
    if not match:
        raise BranchAuditError(f"invalid upstream track: {text!r}")
    body = match.group("body")
    if body == "up to date":
        return {"track_raw": text, "ahead": 0, "behind": 0, "gone": False, "state": "up_to_date"}
    ahead = 0
    behind = 0
    for part in body.split(","):
        part = part.strip()
        part_match = PART_RE.match(part)
        if not part_match:
            raise BranchAuditError(f"invalid upstream track part: {part!r}")
        if part_match.group(1) == "ahead":
            ahead = int(part_match.group(2))
        else:
            behind = int(part_match.group(2))
    if ahead and behind:
        state = "diverged"
    elif ahead:
        state = "ahead"
    else:
        state = "behind"
    return {"track_raw": text, "ahead": ahead, "behind": behind, "gone": False, "state": state}


def parse_for_each_ref(output: str) -> list[dict]:
    entries: list[dict] = []
    for lineno, raw in enumerate(output.splitlines(), 1):
        line = raw.rstrip("\n")
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) < 3:
            raise BranchAuditError(f"line {lineno}: expected at least 3 tab-separated fields")
        name = parts[0].strip()
        ts_text = parts[1].strip()
        track_text = parts[2].strip()
        author = parts[3].strip() if len(parts) > 3 else ""
        try:
            ts = int(ts_text)
        except ValueError as exc:
            raise BranchAuditError(f"line {lineno}: invalid timestamp {ts_text!r}") from exc
        track = parse_upstream_track(track_text)
        entries.append({"name": name, "last_commit_ts": ts, "author": author, **track})
    return entries


def find_stale_branches(entries, now_ts: int, max_age_days: int = 90, require_gone: bool = True) -> list[dict]:
    if max_age_days < 0:
        raise BranchAuditError("max_age_days must be non-negative")
    stale: list[dict] = []
    for entry in entries:
        age_seconds = now_ts - entry["last_commit_ts"]
        if age_seconds < max_age_days * 86400:
            continue
        if entry["state"] == "gone":
            eligible = True
        elif entry["state"] == "up_to_date" and not require_gone:
            eligible = True
        else:
            eligible = False
        if eligible:
            stale.append({**entry, "age_days": age_seconds // 86400})
    stale.sort(key=lambda item: item["last_commit_ts"])
    return stale


def plan_cleanup(entries, now_ts: int, max_age_days: int = 90, require_gone: bool = True) -> dict:
    stale = find_stale_branches(entries, now_ts, max_age_days, require_gone)
    commands = [f"git branch -d {entry['name']}" for entry in stale]
    return {"stale": stale, "commands": commands}


if __name__ == "__main__":
    import unittest

    NOW = 1_800_000_000
    DAY = 86400

    class StaleBranchAuditTests(unittest.TestCase):
        def test_parse_up_to_date(self):
            track = parse_upstream_track("[up to date]")
            self.assertEqual(track["state"], "up_to_date")
            self.assertEqual(track["ahead"], 0)
            self.assertEqual(track["behind"], 0)
            self.assertFalse(track["gone"])

        def test_parse_ahead(self):
            track = parse_upstream_track("[ahead 2]")
            self.assertEqual(track["ahead"], 2)
            self.assertEqual(track["behind"], 0)
            self.assertEqual(track["state"], "ahead")

        def test_parse_behind(self):
            track = parse_upstream_track("[behind 3]")
            self.assertEqual(track["ahead"], 0)
            self.assertEqual(track["behind"], 3)
            self.assertEqual(track["state"], "behind")

        def test_parse_ahead_and_behind(self):
            track = parse_upstream_track("[ahead 2, behind 1]")
            self.assertEqual(track["ahead"], 2)
            self.assertEqual(track["behind"], 1)
            self.assertEqual(track["state"], "diverged")

        def test_parse_gone(self):
            track = parse_upstream_track("[gone]")
            self.assertTrue(track["gone"])
            self.assertEqual(track["state"], "gone")

        def test_parse_no_upstream(self):
            track = parse_upstream_track("")
            self.assertEqual(track["state"], "no_upstream")
            self.assertIsNone(track["ahead"])

        def test_invalid_track_raises(self):
            with self.assertRaises(BranchAuditError):
                parse_upstream_track("ahead 2")

        def test_invalid_track_part_raises(self):
            with self.assertRaises(BranchAuditError):
                parse_upstream_track("[ahead two]")

        def test_parse_for_each_ref_multiple_lines(self):
            output = (
                f"main\t{NOW}\t[up to date]\tAlice\n"
                f"feature/old\t{NOW - 100 * DAY}\t[gone]\tBob Smith\n"
            )
            entries = parse_for_each_ref(output)
            self.assertEqual(len(entries), 2)
            self.assertEqual(entries[0]["name"], "main")
            self.assertEqual(entries[1]["author"], "Bob Smith")
            self.assertTrue(entries[1]["gone"])

        def test_missing_fields_raises(self):
            with self.assertRaises(BranchAuditError):
                parse_for_each_ref("main\t123\n")

        def test_invalid_timestamp_raises(self):
            with self.assertRaises(BranchAuditError):
                parse_for_each_ref("main\tabc\t[up to date]\tAlice\n")

        def test_blank_lines_skipped(self):
            output = f"\nmain\t{NOW}\t[up to date]\tAlice\n\n"
            self.assertEqual(len(parse_for_each_ref(output)), 1)

        def test_gone_and_old_is_stale(self):
            entries = parse_for_each_ref(f"feature/x\t{NOW - 100 * DAY}\t[gone]\tBob\n")
            stale = find_stale_branches(entries, NOW, max_age_days=90)
            self.assertEqual(len(stale), 1)
            self.assertEqual(stale[0]["name"], "feature/x")
            self.assertEqual(stale[0]["age_days"], 100)

        def test_gone_but_recent_is_not_stale(self):
            entries = parse_for_each_ref(f"feature/x\t{NOW - 10 * DAY}\t[gone]\tBob\n")
            self.assertEqual(find_stale_branches(entries, NOW, max_age_days=90), [])

        def test_no_upstream_is_ignored(self):
            entries = parse_for_each_ref(f"local-only\t{NOW - 400 * DAY}\t\tBob\n")
            self.assertEqual(find_stale_branches(entries, NOW), [])

        def test_up_to_date_requires_flag(self):
            entries = parse_for_each_ref(f"merged\t{NOW - 100 * DAY}\t[up to date]\tBob\n")
            self.assertEqual(find_stale_branches(entries, NOW, require_gone=True), [])
            stale = find_stale_branches(entries, NOW, require_gone=False)
            self.assertEqual(len(stale), 1)

        def test_ahead_branch_is_never_stale(self):
            entries = parse_for_each_ref(f"work\t{NOW - 400 * DAY}\t[ahead 1]\tBob\n")
            self.assertEqual(find_stale_branches(entries, NOW, require_gone=False), [])

        def test_results_sorted_oldest_first(self):
            output = (
                f"a\t{NOW - 100 * DAY}\t[gone]\tX\n"
                f"b\t{NOW - 200 * DAY}\t[gone]\tX\n"
                f"c\t{NOW - 150 * DAY}\t[gone]\tX\n"
            )
            stale = find_stale_branches(parse_for_each_ref(output), NOW)
            self.assertEqual([entry["name"] for entry in stale], ["b", "c", "a"])

        def test_future_timestamp_not_stale(self):
            entries = parse_for_each_ref(f"weird\t{NOW + 10 * DAY}\t[gone]\tX\n")
            self.assertEqual(find_stale_branches(entries, NOW), [])

        def test_plan_cleanup_commands(self):
            output = (
                f"main\t{NOW - 5 * DAY}\t[up to date]\tX\n"
                f"old-a\t{NOW - 100 * DAY}\t[gone]\tX\n"
                f"old-b\t{NOW - 200 * DAY}\t[gone]\tX\n"
            )
            plan = plan_cleanup(parse_for_each_ref(output), NOW)
            self.assertEqual(len(plan["stale"]), 2)
            self.assertEqual(plan["commands"], ["git branch -d old-b", "git branch -d old-a"])

        def test_plan_cleanup_empty(self):
            entries = parse_for_each_ref(f"main\t{NOW}\t[up to date]\tX\n")
            self.assertEqual(plan_cleanup(entries, NOW), {"stale": [], "commands": []})

        def test_negative_max_age_raises(self):
            with self.assertRaises(BranchAuditError):
                find_stale_branches([], NOW, max_age_days=-1)

    unittest.main()
~~~

## 工程思考

为什么要解析 `for-each-ref` 而不是直接 `git branch --merged`？`--merged` 只告诉你「已合并进当前分支」，但分支可能合到别的基线；`%(upstream:track)` 直接反映 GitHub 删除远端分支后 git 本地记录的 `[gone]`，更贴近「远端已删、本地残留」这个真实场景。两者可以结合，但 `[gone]` 是最直接的信号。

为什么默认只算 `[gone]`？`[up to date]` 的分支可能只是刚建好还没开始干活，也可能还没合并到主分支只是恰好和上游同步；把它算进去需要人工确认，所以做成 `require_gone=False` 的可选项。删除命令用 `-d` 而不是 `-D`：如果分支真的还有未合并提交，`git branch -d` 会拒绝并提示，这层保护比脚本自己判断更可靠。审计脚本永远只输出计划，执行留给人工——`git branch` 输出每行一个命令，粘贴前扫一眼即可。

## 升级方向

可以把结果输出成 Markdown 表格贴进周报，或加一个 `--json` 模式；支持按作者过滤、把 `[behind N]` 且已合并的分支也纳入候选；接入 `git fetch --prune` 后自动更新 `[gone]` 状态；还可以在清理前用 `git branch --merged main` 再交叉验证一遍。

## 参考资料

- [git-for-each-ref — Format a ref for display](https://git-scm.com/docs/git-for-each-ref)
- [git-branch — List, create, or delete branches](https://git-scm.com/docs/git-branch)
- [git-remote — Manage set of tracked repositories](https://git-scm.com/docs/git-remote)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
