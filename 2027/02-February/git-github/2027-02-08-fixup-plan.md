---
title: "审查意见别单独堆提交：fixup! 与 autosquash 计划"
date: 2027-02-08
category: git-github
tags: [git-github, git, rebase, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 审查意见别单独堆提交：fixup! 与 autosquash 计划

## 真实痛点

PR 收到审查意见后，很多人习惯再提交一个 `fix review comments`，来来回回堆了五六个提交。合并前想整理成干净的历史，只能手工 `git rebase -i` 一个个挪、一个个改成 `fixup`，提交一多就容易挪错。Git 提供了 `git commit --fixup=<sha>` 与 `git rebase --autosquash`：前者生成 `fixup! <目标提交标题>` 的提交，后者在交互式 rebase 时自动把它排到目标后面并标成 `fixup`。但如果目标标题写错、或者目标在更后面，autosquash 会悄悄不生效——提前把计划渲染出来检查一遍就能发现。

## 核心原理

- **`parse_commits(lines)`**：解析 `git log --reverse --oneline` 的输出，每行 `sha subject`，sha 为 4–40 位十六进制；格式不对抛 `FixupError`，空行跳过。
- **`parse_fixup_subject(subject)`**：匹配 `^(fixup|squash)! (.+)$`，返回 `("fixup", 目标标题)` 或 `("squash", 目标标题)`，普通提交返回 `None`。
- **`find_target(commits, index, target)`**：只在 `index` 之前（更旧的提交）里找：优先找标题完全相同的，找不到再找以 `target` 为前缀的，同类取最近的（索引最大的）；都找不到返回 `None`。
- **`plan_fixups(commits)`**：返回 `{"actions": [...], "orphans": [...]}`，每个 action 记录 `sha`、`kind`（fixup/squash）、`target_sha`、`target_subject`；匹配不到目标的进入 `orphans`。
- **`render_plan(commits)`**：按顺序输出 `pick <sha> <subject>`、`fixup <sha> <subject>`、`squash <sha> <subject>`，孤立 fixup 输出为 `# orphan ...` 注释，一眼看出哪些提交会合并、哪些不会。

## 完整可运行代码

保存为 `fixup_plan.py`，要求 Python 3.11+，只使用标准库。测试覆盖提交行解析与非法行报错、fixup/squash 标题解析、精确匹配、前缀匹配、同名取最近、精确优先于前缀、孤立 fixup、fixup 不能指向更晚的提交，以及计划渲染输出。

~~~bash
python -m unittest -v fixup_plan
~~~

完整代码如下：

~~~python
"""整理提交历史：解析 fixup!/squash! 提交并匹配目标，生成 autosquash 计划。"""

import re

_SHA_RE = re.compile(r"^[0-9a-f]{4,40}$")
_FIXUP_RE = re.compile(r"^(fixup|squash)! (.+)$")


class FixupError(ValueError):
    """提交行格式不合法。"""


def parse_commits(lines):
    commits = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        sha, sep, subject = line.partition(" ")
        if not sep or not _SHA_RE.match(sha) or not subject.strip():
            raise FixupError(f"unexpected commit line: {line!r}")
        commits.append({"sha": sha, "subject": subject.strip()})
    return commits


def parse_fixup_subject(subject):
    match = _FIXUP_RE.match(subject)
    if not match:
        return None
    return match.group(1), match.group(2).strip()


def find_target(commits, index, target):
    exact = None
    prefix = None
    for position in range(index - 1, -1, -1):
        subject = commits[position]["subject"]
        if subject == target:
            exact = position
            break
        if prefix is None and subject.startswith(target):
            prefix = position
    return exact if exact is not None else prefix


def plan_fixups(commits):
    actions = []
    orphans = []
    for index, commit in enumerate(commits):
        parsed = parse_fixup_subject(commit["subject"])
        if parsed is None:
            continue
        kind, target = parsed
        position = find_target(commits, index, target)
        if position is None:
            orphans.append({"sha": commit["sha"], "subject": commit["subject"]})
            continue
        actions.append(
            {
                "sha": commit["sha"],
                "kind": kind,
                "target_sha": commits[position]["sha"],
                "target_subject": commits[position]["subject"],
            }
        )
    return {"actions": actions, "orphans": orphans}


def render_plan(commits):
    plan = plan_fixups(commits)
    actions = {item["sha"]: item for item in plan["actions"]}
    orphan_shas = {item["sha"] for item in plan["orphans"]}
    lines = []
    for commit in commits:
        action = actions.get(commit["sha"])
        if action is not None:
            lines.append(f"{action['kind']} {commit['sha']} {commit['subject']}")
        elif commit["sha"] in orphan_shas:
            lines.append(f"# orphan {commit['sha']} {commit['subject']}")
        else:
            lines.append(f"pick {commit['sha']} {commit['subject']}")
    return lines


if __name__ == "__main__":
    import unittest

    class FixupPlanTest(unittest.TestCase):
        def test_parse_commits(self):
            commits = parse_commits(["a1b2c3 add login\n", "\n", "d4e5f6 fixup! add login\n"])
            self.assertEqual(
                commits,
                [
                    {"sha": "a1b2c3", "subject": "add login"},
                    {"sha": "d4e5f6", "subject": "fixup! add login"},
                ],
            )

        def test_parse_commits_rejects_bad_line(self):
            with self.assertRaises(FixupError):
                parse_commits(["not-a-sha add login"])
            with self.assertRaises(FixupError):
                parse_commits(["a1b2c3"])
            with self.assertRaises(FixupError):
                parse_commits(["a1b2c3   "])

        def test_parse_fixup_subject(self):
            self.assertEqual(parse_fixup_subject("fixup! add login"), ("fixup", "add login"))
            self.assertEqual(parse_fixup_subject("squash! fix typo"), ("squash", "fix typo"))
            self.assertIsNone(parse_fixup_subject("add login"))
            self.assertIsNone(parse_fixup_subject("fixup: not a fixup"))

        def test_plan_matches_exact_subject(self):
            commits = parse_commits(["a1b2c3 add login", "d4e5f6 fixup! add login"])
            plan = plan_fixups(commits)
            self.assertEqual(len(plan["actions"]), 1)
            self.assertEqual(plan["actions"][0]["target_sha"], "a1b2c3")
            self.assertEqual(plan["actions"][0]["kind"], "fixup")
            self.assertEqual(plan["orphans"], [])

        def test_plan_matches_prefix_subject(self):
            commits = parse_commits(["a1b2c3 add login page", "d4e5f6 squash! add login"])
            plan = plan_fixups(commits)
            self.assertEqual(plan["actions"][0]["target_sha"], "a1b2c3")
            self.assertEqual(plan["actions"][0]["kind"], "squash")

        def test_plan_prefers_most_recent_target(self):
            commits = parse_commits(
                ["a1b2c3 add login", "b2c3d4 add login", "c3d4e5 fixup! add login"]
            )
            plan = plan_fixups(commits)
            self.assertEqual(plan["actions"][0]["target_sha"], "b2c3d4")

        def test_plan_exact_beats_prefix(self):
            commits = parse_commits(
                [
                    "a1b2c3 add login page",
                    "b2c3d4 add login",
                    "c3d4e5 fixup! add login",
                ]
            )
            plan = plan_fixups(commits)
            self.assertEqual(plan["actions"][0]["target_sha"], "b2c3d4")

        def test_plan_orphan_fixup(self):
            commits = parse_commits(["a1b2c3 add login", "d4e5f6 fixup! remove logout"])
            plan = plan_fixups(commits)
            self.assertEqual(plan["actions"], [])
            self.assertEqual(plan["orphans"], [{"sha": "d4e5f6", "subject": "fixup! remove logout"}])

        def test_fixup_cannot_target_later_commit(self):
            commits = parse_commits(["a1b2c3 fixup! add login", "d4e5f6 add login"])
            plan = plan_fixups(commits)
            self.assertEqual(plan["actions"], [])
            self.assertEqual([item["sha"] for item in plan["orphans"]], ["a1b2c3"])

        def test_render_plan_lines(self):
            commits = parse_commits(
                [
                    "a1b2c3 add login",
                    "b2c3d4 fixup! add login",
                    "c3d4e5 update docs",
                    "d4e5f6 squash! update docs",
                    "e5f6a7 fixup! missing target",
                ]
            )
            self.assertEqual(
                render_plan(commits),
                [
                    "pick a1b2c3 add login",
                    "fixup b2c3d4 fixup! add login",
                    "pick c3d4e5 update docs",
                    "squash d4e5f6 squash! update docs",
                    "# orphan e5f6a7 fixup! missing target",
                ],
            )

    unittest.main()
~~~

## 工程思考

真实工作流是：`git log --oneline -n 10` 找到目标提交的短 sha，`git commit --fixup=<sha>` 提交修改，然后 `git rebase -i --autosquash main` 整理，最后 `git push --force-with-lease` 更新 PR。`render_plan` 适合在 rebase 前预览：把 `git log --reverse --oneline main..HEAD` 的输出喂给它，看到 `# orphan` 就说明标题没对上，先 `git commit --amend` 改标题再 rebase，比 rebase 完才发现没合并回去要省事。

注意 `--autosquash` 只处理提交标题，目标标题被改过（比如 rebase 时顺手改了措辞）就会失配；本实现只向前找目标，也符合「fixup 必须晚于目标」的约束。已经推送到共享分支的历史不要随意 rebase，只在自己的 PR 分支上整理。

## 升级方向

可以加从 `git log` 直接读取提交、支持 `fixup! fixup!` 嵌套提示、检查目标是否在同一个分支、生成 `git rebase --autosquash` 的交互式 todo 文件，以及按目标分组输出。

## 参考资料

- [git-commit(1): --fixup](https://git-scm.com/docs/git-commit)
- [git-rebase(1): --autosquash](https://git-scm.com/docs/git-rebase)
- [Pro Git: Rewriting History](https://git-scm.com/book/en/v2/Git-Tools-Rewriting-History)
- [git-log(1) Manual Page](https://git-scm.com/docs/git-log)
