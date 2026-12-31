---
title: "stash 越攒越多：清理遗留的临时保存"
date: 2027-02-23
category: git-github
tags: [git-github, git, stash, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# stash 越攒越多：清理遗留的临时保存

## 真实痛点

`git stash` 是切分支时的好帮手，但很多人 stash 完就忘了：`git stash list` 攒了十几个 `WIP on main: ...`，最早的是半年前的。这些临时保存既占空间，又可能包含当时没提交完的调试代码或敏感配置；真要清理时又不敢全删，怕里面藏着有用的改动。给 stash 加个「保质期」检查：解析列表，把超过 14 天的标出来，先看清单再决定 `drop` 还是 `pop`。

## 核心原理

- **`parse_stash_list(text)`**：解析 `git stash list --format="%gd|%ci|%gs"` 的输出，每行 `ref|date|subject`：
  - `ref` 必须匹配 `^stash@\{\d+\}$`；
  - `date` 用 `datetime.strptime(value, "%Y-%m-%d %H:%M:%S %z")` 解析为带时区的时间（`%ci` 格式）；
  - `subject` 不能为空；空行跳过；字段数不对、ref 或日期非法、缺 subject 都抛 `StashParseError`。
- **`find_stale(stashes, now, max_age_days=14)`**：`now - date > timedelta(days=max_age_days)` 才算过期（正好 14 天不算），结果按日期从旧到新排序——最旧的先处理。
- **`summarize(stashes, now, max_age_days=14)`**：返回 `{"total", "stale", "fresh", "oldest"}`，`oldest` 是最旧条目的 ref（空列表为 `None`）。

## 完整可运行代码

保存为 `stash_audit.py`，要求 Python 3.11+，只使用标准库。测试覆盖正常解析、空行、非法 ref/日期、缺 subject、字段数不对、过期条目按旧到新、正好 14 天边界、自定义期限、汇总统计（含最旧 ref）与空列表。

~~~bash
python -m unittest -v stash_audit
~~~

完整代码如下：

~~~python
"""审计 git stash 列表：解析条目并找出超过保留期限的遗留临时保存。"""

import re
from datetime import datetime, timedelta

_REF_RE = re.compile(r"^stash@\{\d+\}$")


class StashParseError(ValueError):
    """stash 列表行格式不合法。"""


def parse_stash_list(text):
    stashes = []
    for line in text.splitlines():
        raw = line.strip()
        if not raw:
            continue
        parts = raw.split("|", 2)
        if len(parts) != 3:
            raise StashParseError(f"expected ref|date|subject: {line!r}")
        ref, date_text, subject = parts
        ref = ref.strip()
        if not _REF_RE.match(ref):
            raise StashParseError(f"invalid stash ref: {ref!r}")
        try:
            date = datetime.strptime(date_text.strip(), "%Y-%m-%d %H:%M:%S %z")
        except ValueError as error:
            raise StashParseError(f"invalid date {date_text!r}") from error
        subject = subject.strip()
        if not subject:
            raise StashParseError(f"missing subject for {ref}")
        stashes.append({"ref": ref, "date": date, "subject": subject})
    return stashes


def find_stale(stashes, now, max_age_days=14):
    limit = timedelta(days=max_age_days)
    stale = [item for item in stashes if now - item["date"] > limit]
    stale.sort(key=lambda item: item["date"])
    return stale


def summarize(stashes, now, max_age_days=14):
    stale = find_stale(stashes, now, max_age_days)
    oldest = min(stashes, key=lambda item: item["date"])["ref"] if stashes else None
    return {
        "total": len(stashes),
        "stale": len(stale),
        "fresh": len(stashes) - len(stale),
        "oldest": oldest,
    }


if __name__ == "__main__":
    import unittest
    from datetime import timezone

    NOW = datetime(2027, 2, 23, 12, 0, tzinfo=timezone(timedelta(hours=8)))

    SAMPLE = """stash@{0}|2027-02-20 09:30:00 +0800|WIP on main: abc1234 fix login
stash@{1}|2027-01-10 18:00:00 +0800|WIP on feature: def5678 add export
stash@{2}|2026-12-01 08:15:00 +0800|On main: temporary debug logging
"""

    class StashAuditTest(unittest.TestCase):
        def test_parse_stash_list(self):
            stashes = parse_stash_list(SAMPLE)
            self.assertEqual(len(stashes), 3)
            self.assertEqual(stashes[0]["ref"], "stash@{0}")
            self.assertEqual(stashes[0]["subject"], "WIP on main: abc1234 fix login")
            self.assertEqual(stashes[1]["date"], datetime(2027, 1, 10, 18, 0, tzinfo=timezone(timedelta(hours=8))))

        def test_parse_ignores_blank_lines(self):
            stashes = parse_stash_list("\n\nstash@{0}|2027-02-20 09:30:00 +0800|msg\n\n")
            self.assertEqual(len(stashes), 1)

        def test_parse_rejects_bad_ref(self):
            with self.assertRaises(StashParseError):
                parse_stash_list("stash{0}|2027-02-20 09:30:00 +0800|msg\n")

        def test_parse_rejects_bad_date(self):
            with self.assertRaises(StashParseError):
                parse_stash_list("stash@{0}|yesterday|msg\n")

        def test_parse_rejects_missing_subject(self):
            with self.assertRaises(StashParseError):
                parse_stash_list("stash@{0}|2027-02-20 09:30:00 +0800|\n")

        def test_parse_rejects_wrong_field_count(self):
            with self.assertRaises(StashParseError):
                parse_stash_list("stash@{0}|2027-02-20 09:30:00 +0800\n")

        def test_find_stale_returns_oldest_first(self):
            stale = find_stale(parse_stash_list(SAMPLE), NOW, max_age_days=14)
            self.assertEqual([item["ref"] for item in stale], ["stash@{2}", "stash@{1}"])

        def test_find_stale_boundary_exactly_max_age(self):
            exact = parse_stash_list("stash@{0}|2027-02-09 12:00:00 +0800|exactly 14 days\n")
            self.assertEqual(find_stale(exact, NOW, max_age_days=14), [])
            older = parse_stash_list("stash@{0}|2027-02-09 11:59:59 +0800|just over 14 days\n")
            self.assertEqual(len(find_stale(older, NOW, max_age_days=14)), 1)

        def test_find_stale_respects_max_age(self):
            stashes = parse_stash_list(SAMPLE)
            self.assertEqual([item["ref"] for item in find_stale(stashes, NOW, max_age_days=60)], ["stash@{2}"])
            self.assertEqual(find_stale(stashes, NOW, max_age_days=365), [])

        def test_summarize_counts_and_oldest(self):
            summary = summarize(parse_stash_list(SAMPLE), NOW, max_age_days=14)
            self.assertEqual(summary, {"total": 3, "stale": 2, "fresh": 1, "oldest": "stash@{2}"})

        def test_empty_list(self):
            self.assertEqual(summarize([], NOW), {"total": 0, "stale": 0, "fresh": 0, "oldest": None})
            self.assertEqual(find_stale([], NOW), [])

    unittest.main()
~~~

## 工程思考

实际用法是 `git stash list --format="%gd|%ci|%gs" | python stash_audit.py`，或者脚本里调用 `subprocess.run(["git", "stash", "list", "--format=%gd|%ci|%gs"], capture_output=True, text=True)` 拿输出。清理时先 `git stash show -p stash@{n}` 看内容，确认没用再 `git stash drop stash@{n}`；如果拿不准，`git stash apply` 出来看看再决定——**不要直接 `git stash clear`**，它一次清空全部且不会二次确认。

stash 条目其实也存在 reflog 里：即使 `drop` 了，只要没被垃圾回收，还能从 `git reflog` 的 `stash` 记录找回（`git fsck --unreachable` 也能列出悬空提交），但这不是常规操作，重要改动还是应该提交到临时分支而不是长期放 stash。团队约定里可以写一条：「stash 只用于几小时内的临时切换，超过一天就建 WIP 分支」。

## 升级方向

可以加调用 `git stash list` 的命令行入口、按分支名筛选（`WIP on feature`）、输出 `drop` 建议命令、检查 stash 是否包含敏感文件名，以及结合 `git stash show --stat` 显示改动文件数。

## 参考资料

- [git-stash(1) Manual Page](https://git-scm.com/docs/git-stash)
- [git-reflog(1) Manual Page](https://git-scm.com/docs/git-reflog)
- [git-log(1) Manual Page](https://git-scm.com/docs/git-log)
- [Python datetime.strptime](https://docs.python.org/3/library/datetime.html#datetime.datetime.strptime)
