---
title: "提交信息别随手写：用 Conventional Commits 校验器守住提交历史"
date: 2026-11-28
category: git-github
tags: [git-github, conventional-commits, lint, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 提交信息别随手写：用 Conventional Commits 校验器守住提交历史

> 补档说明：本文归档日期为 2026-11-28；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

仓库里的提交历史经常长这样：`update`、`fix bug`、`修改`、`WIP`、`Add something.`。单看一条没什么，攒到几百条后就没法靠 `git log` 判断哪些提交改了接口、哪些是文档、哪些需要写进发布说明；自动生成 CHANGELOG 的工具也解析不了。

Conventional Commits 用 `type(scope): subject` 的固定格式解决这个问题：`feat(api): add pagination cursor`、`fix(auth)!: reject expired tokens`。但规范写在文档里没人执行，过两周又回到随手写。把校验做成一个几十行、零依赖的 Python 函数，就能挂在 `commit-msg` 钩子或 CI 里，在提交进入历史之前拦住不合格的消息。

## 核心原理

一条提交信息由三部分组成：标题行、一个空行、可选的正文与 trailer。校验器只做几件事：

- **解析标题**：用正则拆出 `type`、可选的 `(scope)`、可选的 `!` 和 `subject`，解析成功返回 `Header` 数据类，失败返回 `None`。
- **类型白名单**：只允许 `feat`、`fix`、`docs`、`style`、`refactor`、`perf`、`test`、`build`、`ci`、`chore`、`revert`。
- **scope 格式**：小写字母、数字与连字符，如 `user-profile`；大写或下划线都会报错。
- **subject 规则**：不能以大写字母开头、不能以句号结尾、不能有首尾空格。
- **长度限制**：标题不超过 72 个字符，正文每行不超过 100 个字符，超长时报告具体行号。
- **结构检查**：标题和正文之间必须有一个空行，否则 `git log --oneline` 之外的解析工具容易把正文第一行当成标题的一部分。
- **跳过自动生成的消息**：`Merge ...`、`Revert "..."`、`fixup!`、`squash!`、`amend!` 由 Git 或 rebase 自动生成，不参与校验。
- **一次收集全部问题**：`lint_message()` 返回问题列表而不是在第一个错误处返回，`lint_many()` 汇总一批提交中所有失败的索引。

## 完整可运行代码

保存为 `commit_lint.py`，要求 Python 3.11+，只使用标准库。测试覆盖标题解析、破坏性标记、未知类型、格式错误、scope 格式、长度边界、正文空行与行号、自动生成消息跳过、空消息和批量校验。

~~~bash
python -m unittest -v commit_lint
~~~

完整代码如下：

~~~python
from __future__ import annotations

import re
import unittest
from dataclasses import dataclass

TYPES = ("feat", "fix", "docs", "style", "refactor", "perf", "test", "build", "ci", "chore", "revert")
HEADER_RE = re.compile(r"^(?P<type>[a-z]+)(?:\((?P<scope>[^()]+)\))?(?P<breaking>!)?: (?P<subject>.+)$")
SCOPE_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SKIP_PREFIXES = ("Merge ", 'Revert "', "fixup!", "squash!", "amend!")


@dataclass(frozen=True)
class Header:
    type: str
    scope: str | None
    breaking: bool
    subject: str


def parse_header(line: str) -> Header | None:
    match = HEADER_RE.match(line)
    if match is None:
        return None
    return Header(
        type=match["type"],
        scope=match["scope"],
        breaking=bool(match["breaking"]),
        subject=match["subject"],
    )


def lint_message(message: str, *, max_header_length: int = 72, max_line_length: int = 100) -> list[str]:
    lines = message.rstrip("\n").split("\n")
    header_line = lines[0]
    if not header_line.strip():
        return ["header: commit message is empty"]
    if header_line.startswith(SKIP_PREFIXES):
        return []
    problems: list[str] = []
    header = parse_header(header_line)
    if header is None:
        problems.append("header: expected 'type(scope): subject'")
    else:
        if header.type not in TYPES:
            problems.append(f"header: unknown type '{header.type}' (allowed: {', '.join(TYPES)})")
        if header.scope is not None and SCOPE_RE.match(header.scope) is None:
            problems.append(f"header: invalid scope '{header.scope}' (use lowercase letters, digits and hyphens)")
        if not header.subject.strip():
            problems.append("header: subject must not be empty")
        else:
            if header.subject[0].isupper():
                problems.append("header: subject should not start with an uppercase letter")
            if header.subject.endswith("."):
                problems.append("header: subject must not end with a period")
            if header.subject != header.subject.strip():
                problems.append("header: subject must not have leading or trailing whitespace")
    if len(header_line) > max_header_length:
        problems.append(f"header: length {len(header_line)} exceeds {max_header_length}")
    if len(lines) > 1:
        if lines[1].strip() != "":
            problems.append("body: separate header and body with a blank line")
        for number, line in enumerate(lines[2:], start=3):
            if len(line) > max_line_length:
                problems.append(f"line {number}: length {len(line)} exceeds {max_line_length}")
    return problems


def lint_many(messages: list[str], **kwargs: int) -> dict[int, list[str]]:
    report: dict[int, list[str]] = {}
    for index, message in enumerate(messages):
        problems = lint_message(message, **kwargs)
        if problems:
            report[index] = problems
    return report


class CommitLintTests(unittest.TestCase):
    def test_valid_header_is_parsed(self) -> None:
        header = parse_header("feat(api): add pagination cursor")
        self.assertEqual(header, Header(type="feat", scope="api", breaking=False, subject="add pagination cursor"))
        self.assertEqual(lint_message("feat(api): add pagination cursor"), [])

    def test_breaking_change_marker_is_recognized(self) -> None:
        header = parse_header("refactor(core)!: drop python 3.8 support")
        self.assertIsNotNone(header)
        assert header is not None
        self.assertTrue(header.breaking)
        self.assertEqual(header.scope, "core")
        self.assertEqual(lint_message("refactor(core)!: drop python 3.8 support"), [])

    def test_unknown_type_is_rejected(self) -> None:
        problems = lint_message("feature: add export button")
        self.assertEqual(problems, ["header: unknown type 'feature' (allowed: feat, fix, docs, style, refactor, perf, test, build, ci, chore, revert)"])

    def test_format_problems_are_collected_together(self) -> None:
        problems = lint_message("feat add export button.")
        self.assertEqual(problems, ["header: expected 'type(scope): subject'"])
        problems = lint_message("feat: Add export button.")
        self.assertEqual(
            problems,
            [
                "header: subject should not start with an uppercase letter",
                "header: subject must not end with a period",
            ],
        )
        self.assertEqual(lint_message("feat: "), ["header: expected 'type(scope): subject'"])
        self.assertEqual(lint_message("fix:  two spaces"), ["header: subject must not have leading or trailing whitespace"])

    def test_scope_format_is_checked(self) -> None:
        self.assertEqual(lint_message("fix(user-profile): handle empty avatar"), [])
        self.assertEqual(
            lint_message("fix(API): handle empty avatar"),
            ["header: invalid scope 'API' (use lowercase letters, digits and hyphens)"],
        )
        self.assertEqual(
            lint_message("fix(user_profile): handle empty avatar"),
            ["header: invalid scope 'user_profile' (use lowercase letters, digits and hyphens)"],
        )

    def test_header_length_limit(self) -> None:
        subject = "a" * (72 - len("feat: "))
        self.assertEqual(lint_message(f"feat: {subject}"), [])
        self.assertEqual(lint_message(f"feat: {subject}x"), ["header: length 73 exceeds 72"])

    def test_body_must_be_separated_by_blank_line(self) -> None:
        self.assertEqual(
            lint_message("docs: explain env setup\nBody without a blank line"),
            ["body: separate header and body with a blank line"],
        )
        self.assertEqual(lint_message("docs: explain env setup\n\nBody starts after a blank line."), [])

    def test_long_body_lines_report_line_numbers(self) -> None:
        long_line = "x" * 101
        message = "docs: explain env setup\n\nshort line\n" + long_line + "\nRefs: #12"
        self.assertEqual(lint_message(message), ["line 4: length 101 exceeds 100"])
        self.assertEqual(lint_message("docs: explain env setup\n\n" + "x" * 100), [])

    def test_generated_messages_are_skipped(self) -> None:
        for message in (
            "Merge branch 'main' into feature",
            'Revert "feat: add export button"',
            "fixup! feat: add export button",
            "squash! docs: fix typo",
        ):
            with self.subTest(message=message):
                self.assertEqual(lint_message(message), [])

    def test_empty_message_is_reported(self) -> None:
        self.assertEqual(lint_message(""), ["header: commit message is empty"])
        self.assertEqual(lint_message("\n\n"), ["header: commit message is empty"])

    def test_lint_many_reports_only_failing_commits(self) -> None:
        report = lint_many(
            [
                "feat: add export button",
                "fix: Handle crash.",
                "Merge branch 'main'",
                "chore(deps): bump pytest",
            ]
        )
        self.assertEqual(
            report,
            {
                1: [
                    "header: subject should not start with an uppercase letter",
                    "header: subject must not end with a period",
                ]
            },
        )


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

把校验接到 Git 钩子上只需在 `.git/hooks/commit-msg` 里写几行：`python commit_lint.py "$1"`（文件参数模式可以自行加一个 `main`）。但钩子只对本地提交生效，团队成员可以绕过；更稳的做法是在 CI 里对 PR 的新增提交逐个运行 `git log --format=%B` 并调用 `lint_many()`，本地钩子负责快速反馈，CI 负责兜底。

`SKIP_PREFIXES` 里的规则很关键：rebase、merge 和 `git revert` 生成的消息往往不符合规范，不跳过会让整个历史校验失败。同理，仓库里已有的历史提交不必一次性全部修好，可以只校验新增提交，或在 `.commitlintrc` 里放宽 `max_header_length`。

`!` 与正文里的 `BREAKING CHANGE:` 是两种表达破坏性变更的方式，校验器只负责识别前者，生成发布说明时可以两者都检查。解析结果 `Header` 可以直接给 CHANGELOG 脚本用：按 `type` 分组，`breaking=True` 的条目单独列一节。

## 升级方向

可以增加从文件或标准输入读取提交信息、按 `type` 定制 subject 大小写规则、检查 trailer 格式（如 `Refs:`、`Co-authored-by:`）、以及在 `lint_many()` 里输出可点击的提交哈希。如果团队用 Node 生态，也可以直接采用 commitlint，但核心规则与本文一致，理解这些规则后配置和排错都会更轻松。

## 参考资料

- [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/)
- [Git: Customizing Git - Git Hooks](https://git-scm.com/book/en/v2/Customizing-Git-Git-Hooks)
- [Python re](https://docs.python.org/3/library/re.html)
- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [commitlint](https://commitlint.js.org/)
