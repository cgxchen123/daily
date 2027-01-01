---
title: "reset 之后后悔了：解析 git reflog 找回丢失的提交"
date: 2027-06-05
category: git-github
tags: [git-github, git, reflog, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# reset 之后后悔了：解析 git reflog 找回丢失的提交

## 真实痛点

`git reset --hard HEAD~1` 之后发现那一版提交还有用，但 `git log` 里已经看不到了——很多人第一反应是「完了」。其实只要提交对象还在，`git reflog` 就记录着 HEAD 每一次移动：commit、reset、checkout、amend、pull……每条记录都有当时指向的 SHA。问题在于 reflog 是一大段文本，混着分支切换、pull 合并、amend 各种操作，想快速判断「哪些提交已经不在当前历史里了、该怎么恢复」并不直观。本文解析 `git reflog` 输出，和「当前可达的提交集合」做差集，列出丢失的提交并生成恢复命令。

## 核心原理

- **reflog 行格式**：`<sha> <selector>: <action>: <detail>`，例如：
  - `abc1234 HEAD@{0}: reset: moving to HEAD~1`
  - `def5678 HEAD@{1}: commit (amend): fix typo`
  - `aaa1111 HEAD@{2}: checkout: moving from main to feature`
  - `bbb2222 HEAD@{3}: pull: Fast-forward`
- **`parse_reflog(output)`**：先按空格拆出 SHA 并校验 7~40 位小写十六进制；剩余部分按第一个 `: ` 拆出 selector（必须是 `HEAD@{N}`）和动作部分，再按 `: ` 拆出 `action` 与 `detail`；没有 detail 时 `detail` 为空字符串；空行跳过，坏行抛带行号的 `ReflogError`。
- **`find_unreachable(entries, reachable)`**：`reachable` 是当前历史里可达的 SHA 集合（比如 `git rev-list HEAD` 的输出）。遍历 reflog，收集不在 `reachable` 里的 SHA，按 reflog 顺序去重返回。
- **`plan_recovery(entries, reachable)`**：对每个丢失的提交生成两条命令：`git show <sha>` 先看看内容，`git branch rescue/<短 sha> <sha>` 把它挂到新分支上保住——只出计划，执行留给人工。

## 完整可运行代码

保存为 `reflog_recovery.py`，要求 Python 3.11+，只使用标准库。测试覆盖 commit/reset/checkout/pull 行解析、`commit (amend)` 动作名、短 SHA 接受、非法 SHA 报错、非法 selector 报错、缺分隔符报错、空行跳过、多行顺序、行号记录、reset 后找出丢失提交、全部可达、去重、恢复命令生成、无丢失返回空命令，共 17 个用例。

~~~bash
python -m unittest -v reflog_recovery
~~~

完整代码如下：

~~~python
"""Parse `git reflog` output and find commits that are no longer reachable."""

from __future__ import annotations

import re

SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")
SELECTOR_RE = re.compile(r"^HEAD@\{\d+\}$")


class ReflogError(ValueError):
    pass


def parse_reflog(output: str) -> list[dict]:
    entries: list[dict] = []
    for lineno, raw in enumerate(output.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        sha, sep, rest = line.partition(" ")
        if not sep or not SHA_RE.match(sha):
            raise ReflogError(f"line {lineno}: invalid sha {sha!r}")
        selector_part, sep2, action_part = rest.partition(": ")
        if not sep2 or not SELECTOR_RE.match(selector_part):
            raise ReflogError(f"line {lineno}: invalid selector {selector_part!r}")
        action, sep3, detail = action_part.partition(": ")
        if not sep3:
            action, detail = action_part, ""
        entries.append(
            {
                "line": lineno,
                "sha": sha,
                "selector": selector_part,
                "action": action.strip(),
                "detail": detail.strip(),
            }
        )
    return entries


def find_unreachable(entries: list[dict], reachable: set[str]) -> list[dict]:
    seen: set[str] = set()
    lost: list[dict] = []
    for entry in entries:
        if entry["sha"] in reachable or entry["sha"] in seen:
            continue
        seen.add(entry["sha"])
        lost.append(entry)
    return lost


def plan_recovery(entries: list[dict], reachable: set[str]) -> dict:
    lost = find_unreachable(entries, reachable)
    commands: list[str] = []
    for entry in lost:
        short = entry["sha"][:7]
        commands.append(f"git show {entry['sha']}")
        commands.append(f"git branch rescue/{short} {entry['sha']}")
    return {"lost": lost, "commands": commands}


if __name__ == "__main__":
    import unittest

    A = "a" * 40
    B = "b" * 40
    C = "c" * 40

    SAMPLE = (
        f"{C} HEAD@{{0}}: reset: moving to HEAD~1\n"
        f"{B} HEAD@{{1}}: commit (amend): fix typo\n"
        f"{A} HEAD@{{2}}: checkout: moving from main to feature\n"
    )

    class ReflogRecoveryTests(unittest.TestCase):
        def test_parse_commit_line(self):
            entry = parse_reflog(f"{A} HEAD@{{0}}: commit: add feature\n")[0]
            self.assertEqual(entry["sha"], A)
            self.assertEqual(entry["selector"], "HEAD@{0}")
            self.assertEqual(entry["action"], "commit")
            self.assertEqual(entry["detail"], "add feature")

        def test_parse_reset_line(self):
            entry = parse_reflog(f"{A} HEAD@{{1}}: reset: moving to HEAD~1\n")[0]
            self.assertEqual(entry["action"], "reset")
            self.assertEqual(entry["detail"], "moving to HEAD~1")

        def test_parse_checkout_line(self):
            entry = parse_reflog(f"{A} HEAD@{{2}}: checkout: moving from main to feature\n")[0]
            self.assertEqual(entry["action"], "checkout")
            self.assertEqual(entry["detail"], "moving from main to feature")

        def test_parse_amend_action(self):
            entry = parse_reflog(f"{A} HEAD@{{3}}: commit (amend): fix typo\n")[0]
            self.assertEqual(entry["action"], "commit (amend)")

        def test_parse_pull_line(self):
            entry = parse_reflog(f"{A} HEAD@{{4}}: pull: Fast-forward\n")[0]
            self.assertEqual(entry["action"], "pull")

        def test_short_sha_accepted(self):
            entry = parse_reflog("abc1234 HEAD@{0}: commit: x\n")[0]
            self.assertEqual(entry["sha"], "abc1234")

        def test_invalid_sha_raises(self):
            with self.assertRaises(ReflogError):
                parse_reflog("zzzzzzz HEAD@{0}: commit: x\n")

        def test_invalid_selector_raises(self):
            with self.assertRaises(ReflogError):
                parse_reflog(f"{A} main@{{0}}: commit: x\n")

        def test_missing_separator_raises(self):
            with self.assertRaises(ReflogError):
                parse_reflog(f"{A} HEAD@{{0}} commit x\n")

        def test_blank_lines_skipped(self):
            text = f"\n{A} HEAD@{{0}}: commit: x\n\n"
            self.assertEqual(len(parse_reflog(text)), 1)

        def test_multiple_lines_in_order(self):
            entries = parse_reflog(SAMPLE)
            self.assertEqual([entry["selector"] for entry in entries], ["HEAD@{0}", "HEAD@{1}", "HEAD@{2}"])

        def test_line_numbers_recorded(self):
            entries = parse_reflog(f"\n{A} HEAD@{{0}}: commit: x\n")
            self.assertEqual(entries[0]["line"], 2)

        def test_find_unreachable_after_reset(self):
            entries = parse_reflog(SAMPLE)
            lost = find_unreachable(entries, {A})
            self.assertEqual([entry["sha"] for entry in lost], [C, B])

        def test_all_reachable(self):
            entries = parse_reflog(SAMPLE)
            self.assertEqual(find_unreachable(entries, {A, B, C}), [])

        def test_duplicates_removed(self):
            text = f"{B} HEAD@{{0}}: commit: x\n{B} HEAD@{{1}}: commit: y\n"
            lost = find_unreachable(parse_reflog(text), set())
            self.assertEqual(len(lost), 1)

        def test_plan_recovery_commands(self):
            entries = parse_reflog(SAMPLE)
            plan = plan_recovery(entries, {A})
            self.assertEqual(len(plan["lost"]), 2)
            self.assertEqual(
                plan["commands"],
                [
                    f"git show {C}",
                    f"git branch rescue/{C[:7]} {C}",
                    f"git show {B}",
                    f"git branch rescue/{B[:7]} {B}",
                ],
            )

        def test_plan_recovery_no_lost(self):
            entries = parse_reflog(SAMPLE)
            plan = plan_recovery(entries, {A, B, C})
            self.assertEqual(plan, {"lost": [], "commands": []})

    unittest.main()
~~~

## 工程思考

为什么 `find_unreachable` 要调用方传 `reachable` 集合？脚本本身不跑 git，只做纯文本解析——「当前可达的提交」可以用 `git rev-list HEAD` 或者「所有分支 + tag 的并集」来算，交给调用方更灵活：想找「所有分支都够不到的提交」就传全部 refs 的可达集，想找「当前 HEAD 历史里没有的」就传 `git rev-list HEAD`。

为什么恢复命令用 `git branch rescue/<sha>` 而不是 `git reset --hard`？reset 是破坏性操作，会把当前 HEAD 再挪一次；建一个新分支是纯增量操作，不影响现有历史，恢复错了删分支即可。先 `git show` 看一眼再决定，这个「先看后动」的顺序是恢复流程里最稳的习惯。

reflog 会过期吗？会。默认配置下，可达的 reflog 记录保留 90 天，不可达的保留 30 天（`gc.reflogExpire` / `gc.reflogExpireUnreachable`），之后 `git gc` 可能把对象清掉。所以发现误操作要尽快恢复，别拖过一个月。另外 reflog 是本地仓库的记录，`git clone` 不会带上——这也是为什么恢复要在出事的那个克隆里做。

## 升级方向

可以接上 `git rev-list` 自动算可达集、支持 `git reflog show <branch>` 的分支级 reflog（selector 变成 `refs/heads/main@{0}`），或者按时间过滤只看最近 N 天的记录。

## 参考资料

- [git-reflog — Manage reflog information](https://git-scm.com/docs/git-reflog)
- [git-rev-list — Lists commit objects in reverse chronological order](https://git-scm.com/docs/git-rev-list)
- [Pro Git — Git Internals: Maintenance and Data Recovery](https://git-scm.com/book/en/v2/Git-Internals-Maintenance-and-Data-Recovery)
