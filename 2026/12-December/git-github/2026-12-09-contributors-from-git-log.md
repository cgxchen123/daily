---
title: "贡献者名单别手抄：解析 git log 并按邮箱合并作者"
date: 2026-12-09
category: git-github
tags: [git-github, contributors, git-log, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 贡献者名单别手抄：解析 git log 并按邮箱合并作者

> 补档说明：本文归档日期为 2026-12-09；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

README 或 CONTRIBUTORS.md 里的贡献者名单靠手抄，几个月后就过期。用 `git shortlog -sne` 生成看似省事，但同一个人的提交可能来自不同邮箱（公司邮箱、个人邮箱），同一个邮箱又有不同显示名（`Ada`、`Ada Lovelace`、大小写不同、前后多空格），结果名单里同一个人出现三四次，提交数还被拆散。

写一个几十行的脚本解析 `git log --format="%an <%ae>"` 的输出：按邮箱（转小写）合并作者，同一邮箱的多个显示名用多数投票决定，按提交数降序输出 Markdown 名单，就能得到稳定、可重复、能进 CI 检查过期的 CONTRIBUTORS 文件。

## 核心原理

- **输入格式**：每行一个作者，形如 `Ada Lovelace <ada@example.com>`，来自 `git log --format="%an <%ae>"`。
- **解析**：`AUTHOR_RE = r"^(?P<name>[^<>]+?)\s*<(?P<email>[^<>\s]+)>$"`；姓名内部的连续空白归一为单个空格，邮箱去掉空白并转小写；不符合格式的行抛 `ValueError`。
- **按邮箱合并**：`collections.Counter` 统计每个邮箱的提交数，同时用嵌套 `Counter` 统计每个邮箱下各个名字出现的次数。
- **名字多数投票**：取该邮箱出现次数最多的名字；平票时取字典序最小的，保证结果确定。
- **稳定排序**：按 `(-commits, name.lower(), email)` 排序，提交数相同的按名字、邮箱排，不依赖字典遍历顺序。
- **Markdown 输出**：`# Contributors` 标题加一行一个 `- Name <email> (N commits)`，1 次提交用单数 `commit`；空行忽略，空输入也能正常输出。

## 完整可运行代码

保存为 `contributors.py`，要求 Python 3.11+，只使用标准库。测试覆盖作者行解析与空白归一、非法行拒绝、邮箱大小写合并、名字多数投票、平票字典序、排序规则、空行忽略、Markdown 输出和空输入。

~~~bash
python -m unittest -v contributors
~~~

完整代码如下：

~~~python
from __future__ import annotations

import re
import unittest
from collections import Counter
from dataclasses import dataclass

AUTHOR_RE = re.compile(r"^(?P<name>[^<>]+?)\s*<(?P<email>[^<>\s]+)>$")


@dataclass(frozen=True)
class Contributor:
    name: str
    email: str
    commits: int


def parse_author_line(line: str) -> tuple[str, str]:
    match = AUTHOR_RE.match(line.strip())
    if match is None:
        raise ValueError(f"invalid author line: {line!r}")
    name = " ".join(match["name"].split())
    email = match["email"].strip().lower()
    if not name:
        raise ValueError(f"invalid author line: {line!r}")
    return name, email


def build_contributors(lines: list[str]) -> list[Contributor]:
    counts: Counter[str] = Counter()
    names: dict[str, Counter[str]] = {}
    for line in lines:
        if not line.strip():
            continue
        name, email = parse_author_line(line)
        counts[email] += 1
        names.setdefault(email, Counter())[name] += 1
    contributors: list[Contributor] = []
    for email, commits in counts.items():
        best_count = max(names[email].values())
        candidates = sorted(name for name, count in names[email].items() if count == best_count)
        contributors.append(Contributor(name=candidates[0], email=email, commits=commits))
    contributors.sort(key=lambda item: (-item.commits, item.name.lower(), item.email))
    return contributors


def render_markdown(contributors: list[Contributor]) -> str:
    lines = ["# Contributors", ""]
    for contributor in contributors:
        label = "commit" if contributor.commits == 1 else "commits"
        lines.append(f"- {contributor.name} <{contributor.email}> ({contributor.commits} {label})")
    return "\n".join(lines) + "\n"


class ContributorTests(unittest.TestCase):
    def test_parse_author_line_normalizes_whitespace_and_email(self) -> None:
        self.assertEqual(parse_author_line("Ada Lovelace <Ada@Example.com>"), ("Ada Lovelace", "ada@example.com"))
        self.assertEqual(parse_author_line("  Ada   Lovelace  <ada@example.com> "), ("Ada Lovelace", "ada@example.com"))

    def test_invalid_author_lines_are_rejected(self) -> None:
        for line in ("Ada Lovelace", "Ada <not-an-email", "<ada@example.com>", "Ada <>"):
            with self.subTest(line=line):
                with self.assertRaises(ValueError):
                    parse_author_line(line)

    def test_same_email_with_different_case_is_merged(self) -> None:
        contributors = build_contributors(["Ada <ada@example.com>", "Ada <ADA@example.com>"])
        self.assertEqual(contributors, [Contributor(name="Ada", email="ada@example.com", commits=2)])

    def test_most_common_name_wins_for_same_email(self) -> None:
        contributors = build_contributors(
            ["Ada <ada@example.com>", "Ada Lovelace <ada@example.com>", "Ada <ada@example.com>"]
        )
        self.assertEqual(contributors, [Contributor(name="Ada", email="ada@example.com", commits=3)])

    def test_ties_are_broken_alphabetically(self) -> None:
        contributors = build_contributors(["Bob <bob@example.com>", "Alice <bob@example.com>"])
        self.assertEqual(contributors[0].name, "Alice")

    def test_sorted_by_commits_then_name(self) -> None:
        lines = [
            "Grace <grace@example.com>",
            "Ada <ada@example.com>",
            "Ada <ada@example.com>",
            "Linus <linus@example.com>",
            "Grace <grace@example.com>",
        ]
        contributors = build_contributors(lines)
        self.assertEqual(
            [(item.name, item.commits) for item in contributors],
            [("Ada", 2), ("Grace", 2), ("Linus", 1)],
        )

    def test_blank_lines_are_ignored(self) -> None:
        contributors = build_contributors(["", "  ", "Ada <ada@example.com>", ""])
        self.assertEqual(len(contributors), 1)

    def test_render_markdown(self) -> None:
        contributors = [
            Contributor(name="Ada", email="ada@example.com", commits=3),
            Contributor(name="Linus", email="linus@example.com", commits=1),
        ]
        self.assertEqual(
            render_markdown(contributors),
            "# Contributors\n\n- Ada <ada@example.com> (3 commits)\n- Linus <linus@example.com> (1 commit)\n",
        )

    def test_empty_input(self) -> None:
        self.assertEqual(build_contributors([]), [])
        self.assertEqual(render_markdown([]), "# Contributors\n\n")


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

真实仓库里先把作者行导出来：

~~~bash
git log --no-merges --format="%an <%ae>" > authors.txt
python -c "from contributors import build_contributors, render_markdown; import pathlib; print(render_markdown(build_contributors(pathlib.Path('authors.txt').read_text(encoding='utf-8').splitlines())), end='')"
~~~

`--no-merges` 排除合并提交，避免同一次合并被重复计数；`%an <%ae>` 用原始作者名和邮箱。如果仓库维护了 `.mailmap`，可以用 `%aN <%aE>` 让 Git 先按 mailmap 统一身份，再交给脚本合并——这比在脚本里维护映射表更标准。

机器人账号（如 `dependabot[bot]`）如果不想出现在名单里，可以在解析后按邮箱后缀或名字过滤。生成的 CONTRIBUTORS.md 可以提交进仓库，并在 CI 里重新生成一次对比 `git diff --exit-code`，防止名单过期。

注意 `parse_author_line` 对不合法的行直接抛错而不是跳过：如果 `git log` 输出被截断或混入其他内容，应该立刻发现，而不是悄悄少算贡献者。

## 升级方向

可以支持 `--since` 按年份统计贡献、读取 `.mailmap`、过滤 bot 账号、输出 JSON 供网站使用，以及加一个 `--check` 模式：重新生成内容与现有 CONTRIBUTORS.md 比较，不一致时退出码非零。

## 参考资料

- [git log](https://git-scm.com/docs/git-log)
- [git shortlog](https://git-scm.com/docs/git-shortlog)
- [gitmailmap](https://git-scm.com/docs/gitmailmap)
- [Python re](https://docs.python.org/3/library/re.html)
- [Python collections.Counter](https://docs.python.org/3/library/collections.html#collections.Counter)
