---
title: "审查记录别只留在 PR 评论里：git notes 状态汇总"
date: 2027-02-12
category: git-github
tags: [git-github, git-notes, review, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 审查记录别只留在 PR 评论里：git notes 状态汇总

## 真实痛点

代码审查结论通常散落在 PR 评论、聊天记录和某个人的记忆里；提交本身不知道有没有被审过。想查「这个提交谁审的、结论是什么」，得翻 PR 页面，合并之后更没人看。Git 的 `git notes` 可以在不改提交哈希的前提下给提交附加一段备注：`git notes --ref=review add -m "status: approved\nreviewer: alice" <sha>`，用 `git log --notes=review` 就能在日志里直接看到。但如果备注格式随意写，就没法自动汇总「哪些提交还没审、哪些被要求修改」。

## 核心原理

- **`parse_note(text)`**：解析审查备注文本，每行 `key: value`，忽略空行与 `#` 注释；只允许 `status`、`reviewer`、`date` 三个字段，未知字段、缺少冒号的行都抛 `NoteError`。`status` 必须是 `approved`、`changes_requested`、`pending` 之一；`reviewer` 必填；`date` 可选但必须是 `YYYY-MM-DD`。返回 `{"status", "reviewer", "date"}`。
- **`collect_reviews(commits, notes)`**：`commits` 是 `[{"sha", "subject"}]`，`notes` 是 `{sha: 备注文本}`；对每个提交解析出 `status`、`reviewer`、`date`，没有备注的标为 `status: "missing"`。
- **`summarize_reviews(rows)`**：统计 `approved`、`changes_requested`、`pending`、`missing` 数量。
- **`blocking_commits(rows)`**：返回所有还不能合并的提交——状态为 `changes_requested`、`pending` 或 `missing` 的行，顺序与输入一致。

## 完整可运行代码

保存为 `review_notes.py`，要求 Python 3.11+，只使用标准库。测试覆盖完整备注解析、空行与注释、缺少或非法状态、缺少审查人、未知字段与无冒号行、非法日期、无备注提交标为 missing、混合状态汇总，以及阻塞提交过滤。

~~~bash
python -m unittest -v review_notes
~~~

完整代码如下：

~~~python
"""解析 git notes 审查记录并汇总每个提交的审查状态。"""

import re

VALID_STATUSES = {"approved", "changes_requested", "pending"}
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class NoteError(ValueError):
    """note 内容格式不合法。"""


def parse_note(text):
    fields = {}
    for line in text.splitlines():
        raw = line.strip()
        if not raw or raw.startswith("#"):
            continue
        key, sep, value = raw.partition(":")
        if not sep:
            raise NoteError(f"expected 'key: value': {line!r}")
        key = key.strip().lower()
        if key not in ("status", "reviewer", "date"):
            raise NoteError(f"unknown note field: {key}")
        fields[key] = value.strip()
    status = fields.get("status")
    if status not in VALID_STATUSES:
        raise NoteError(f"invalid status: {status!r}")
    if not fields.get("reviewer"):
        raise NoteError("reviewer is required")
    date = fields.get("date")
    if date is not None and not _DATE_RE.match(date):
        raise NoteError(f"invalid date: {date!r}")
    return {"status": status, "reviewer": fields["reviewer"], "date": date}


def collect_reviews(commits, notes):
    rows = []
    for commit in commits:
        sha = commit["sha"]
        text = notes.get(sha)
        if text is None:
            rows.append(
                {
                    "sha": sha,
                    "subject": commit["subject"],
                    "status": "missing",
                    "reviewer": None,
                    "date": None,
                }
            )
            continue
        parsed = parse_note(text)
        rows.append(
            {
                "sha": sha,
                "subject": commit["subject"],
                "status": parsed["status"],
                "reviewer": parsed["reviewer"],
                "date": parsed["date"],
            }
        )
    return rows


def summarize_reviews(rows):
    counts = {"approved": 0, "changes_requested": 0, "pending": 0, "missing": 0}
    for row in rows:
        if row["status"] in counts:
            counts[row["status"]] += 1
    return counts


def blocking_commits(rows):
    return [row for row in rows if row["status"] in ("changes_requested", "pending", "missing")]


if __name__ == "__main__":
    import unittest

    COMMITS = [
        {"sha": "a1b2c3d", "subject": "add login page"},
        {"sha": "b2c3d4e", "subject": "fix session expiry"},
        {"sha": "c3d4e5f", "subject": "update docs"},
        {"sha": "d4e5f6a", "subject": "bump deps"},
    ]

    class ReviewNotesTest(unittest.TestCase):
        def test_parse_note_full(self):
            note = parse_note("status: approved\nreviewer: alice\ndate: 2027-02-12\n")
            self.assertEqual(note, {"status": "approved", "reviewer": "alice", "date": "2027-02-12"})

        def test_parse_note_ignores_blank_and_comments(self):
            note = parse_note("# review note\n\nstatus: pending\nreviewer: bob\n")
            self.assertEqual(note, {"status": "pending", "reviewer": "bob", "date": None})

        def test_parse_note_rejects_missing_or_invalid_status(self):
            with self.assertRaises(NoteError):
                parse_note("reviewer: alice\n")
            with self.assertRaises(NoteError):
                parse_note("status: ok\nreviewer: alice\n")

        def test_parse_note_requires_reviewer(self):
            with self.assertRaises(NoteError):
                parse_note("status: approved\n")
            with self.assertRaises(NoteError):
                parse_note("status: approved\nreviewer:   \n")

        def test_parse_note_rejects_unknown_field(self):
            with self.assertRaises(NoteError):
                parse_note("status: approved\nreviewer: alice\npriority: high\n")
            with self.assertRaises(NoteError):
                parse_note("status approved\nreviewer: alice\n")

        def test_parse_note_rejects_bad_date(self):
            with self.assertRaises(NoteError):
                parse_note("status: approved\nreviewer: alice\ndate: 2027/02/12\n")

        def test_collect_reviews_marks_missing(self):
            rows = collect_reviews(COMMITS[:1], {})
            self.assertEqual(
                rows,
                [
                    {
                        "sha": "a1b2c3d",
                        "subject": "add login page",
                        "status": "missing",
                        "reviewer": None,
                        "date": None,
                    }
                ],
            )

        def test_collect_reviews_parses_notes(self):
            notes = {
                "a1b2c3d": "status: approved\nreviewer: alice\ndate: 2027-02-12\n",
                "b2c3d4e": "status: changes_requested\nreviewer: bob\n",
            }
            rows = collect_reviews(COMMITS[:3], notes)
            self.assertEqual([row["status"] for row in rows], ["approved", "changes_requested", "missing"])
            self.assertEqual(rows[0]["reviewer"], "alice")
            self.assertIsNone(rows[1]["date"])

        def test_summarize_reviews(self):
            notes = {
                "a1b2c3d": "status: approved\nreviewer: alice\n",
                "b2c3d4e": "status: changes_requested\nreviewer: bob\n",
                "c3d4e5f": "status: pending\nreviewer: carol\n",
            }
            rows = collect_reviews(COMMITS, notes)
            self.assertEqual(
                summarize_reviews(rows),
                {"approved": 1, "changes_requested": 1, "pending": 1, "missing": 1},
            )

        def test_blocking_commits_filters_approved(self):
            notes = {
                "a1b2c3d": "status: approved\nreviewer: alice\n",
                "b2c3d4e": "status: changes_requested\nreviewer: bob\n",
                "c3d4e5f": "status: pending\nreviewer: carol\n",
            }
            rows = collect_reviews(COMMITS, notes)
            blocking = blocking_commits(rows)
            self.assertEqual([row["sha"] for row in blocking], ["b2c3d4e", "c3d4e5f", "d4e5f6a"])

    unittest.main()
~~~

## 工程思考

`git notes` 存在独立的引用空间里：默认是 `refs/notes/commits`，本例用 `--ref=review` 对应 `refs/notes/review`。它不会改变提交哈希，所以可以在合并之后补记；但要共享给团队，必须显式推送 notes 引用：`git push origin refs/notes/review`，克隆时也要 `git fetch origin refs/notes/review:refs/notes/review`，否则别人看不到。查看时用 `git log --notes=review` 或 `git notes --ref=review show <sha>`。

`reviewer` 记 GitHub 登录名或邮箱都可以，但要统一约定；`date` 记录审查日期方便追溯。合并前的门禁脚本可以读 `collect_reviews` 的结果，只要有 `blocking_commits` 非空就不允许合并。注意 notes 是普通文本、没有强制 schema，所以解析器对格式错误要严格报错，避免「写了备注但字段拼错」被当成已审查。

## 升级方向

可以加从 `git notes --ref=review list` 与 `git log` 直接读取数据、支持多行审查意见正文、校验审查人是否在维护者名单里，以及把阻塞提交输出为 CI 注释。

## 参考资料

- [git-notes(1) Manual Page](https://git-scm.com/docs/git-notes)
- [git-log(1) Manual Page](https://git-scm.com/docs/git-log)
- [git-push(1) Manual Page](https://git-scm.com/docs/git-push)
- [git-fetch(1) Manual Page](https://git-scm.com/docs/git-fetch)
