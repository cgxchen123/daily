---
title: "发布说明别手写：从规范提交生成分组 CHANGELOG"
date: 2026-12-20
category: open-source
tags: [open-source, changelog, release, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 发布说明别手写：从规范提交生成分组 CHANGELOG

> 补档说明：本文归档日期为 2026-12-20；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

发版本时手写 CHANGELOG：翻提交记录、挑出用户可见的变化、按功能/修复分类、标注破坏性变更。忙起来就漏条目，格式每次不一样；直接 `git log` 复制又没法读——一堆 `chore: bump deps`、`test: add cases` 和真正的功能混在一起。

如果仓库的提交信息遵循 Conventional Commits（`feat(api): add pagination cursor`、`refactor(core)!: drop python 3.8`），发布说明就可以自动生成：按 type 分组、breaking 单独列一节、跳过不规范条目，版本号和日期由调用方传入。

## 核心原理

- **解析标题**：`parse_subject()` 用 `^(?P<type>[a-z]+)(?:\((?P<scope>[^()]+)\))?(?P<breaking>!)?: (?P<subject>.+)$` 拆出 type、scope、breaking、subject；不符合格式返回 `None`。
- **跳过无效条目**：解析失败或 type 不在支持列表（`feat`、`fix`、`perf`、`docs`、`refactor`、`test`、`build`、`ci`、`chore`、`revert`）的条目计入 `skipped`，最后在末尾提示 `_Skipped N non-conventional entries._`。
- **破坏性变更单独列出**：带 `!` 的条目放进 `### Breaking Changes` 一节，不再重复出现在原分组里。
- **固定分组顺序**：Features、Bug Fixes、Performance、Documentation、Refactoring、Tests、Build、CI、Chores、Reverts，与输入顺序无关；同组内保持输入顺序。
- **scope 展示**：有 scope 时条目写成 `- **api**: add pagination cursor`，没有则直接 `- handle empty avatar`。
- **空输入**：只输出 `## version - date` 标题行。

## 完整可运行代码

保存为 `changelog.py`，要求 Python 3.11+，只使用标准库。测试覆盖标题解析、基本分组渲染、分组顺序固定、breaking 单独列出、无 breaking 不出现该节、跳过未知与无效条目、同组保持输入顺序、空输入和所有支持类型都有对应小节。

~~~bash
python -m unittest -v changelog
~~~

完整代码如下：

~~~python
from __future__ import annotations

import re
import unittest
from collections import defaultdict

SECTION_TITLES = (
    ("feat", "Features"),
    ("fix", "Bug Fixes"),
    ("perf", "Performance"),
    ("docs", "Documentation"),
    ("refactor", "Refactoring"),
    ("test", "Tests"),
    ("build", "Build"),
    ("ci", "CI"),
    ("chore", "Chores"),
    ("revert", "Reverts"),
)
SECTION_BY_TYPE = dict(SECTION_TITLES)
HEADER_RE = re.compile(r"^(?P<type>[a-z]+)(?:\((?P<scope>[^()]+)\))?(?P<breaking>!)?: (?P<subject>.+)$")


def parse_subject(line: str) -> dict[str, str | bool | None] | None:
    match = HEADER_RE.match(line.strip())
    if match is None:
        return None
    return {
        "type": match["type"],
        "scope": match["scope"],
        "breaking": bool(match["breaking"]),
        "subject": match["subject"].strip(),
    }


def render_changelog(entries: list[str], *, version: str, date: str) -> str:
    grouped: dict[str, list[str]] = defaultdict(list)
    breaking: list[str] = []
    skipped = 0
    for entry in entries:
        parsed = parse_subject(entry)
        if parsed is None or parsed["type"] not in SECTION_BY_TYPE:
            skipped += 1
            continue
        scope = f"**{parsed['scope']}**: " if parsed["scope"] else ""
        line = f"- {scope}{parsed['subject']}"
        if parsed["breaking"]:
            breaking.append(line)
        else:
            grouped[str(parsed["type"])].append(line)
    lines = [f"## {version} - {date}", ""]
    if breaking:
        lines += ["### Breaking Changes", ""] + breaking + [""]
    for kind, title in SECTION_TITLES:
        items = grouped.get(kind)
        if items:
            lines += [f"### {title}", ""] + items + [""]
    if skipped:
        lines += [f"_Skipped {skipped} non-conventional entries._", ""]
    return "\n".join(lines).rstrip("\n") + "\n"


class ChangelogTests(unittest.TestCase):
    def test_parse_subject_variants(self) -> None:
        self.assertEqual(
            parse_subject("feat(api): add pagination cursor"),
            {"type": "feat", "scope": "api", "breaking": False, "subject": "add pagination cursor"},
        )
        self.assertEqual(
            parse_subject("fix!: drop legacy endpoint"),
            {"type": "fix", "scope": None, "breaking": True, "subject": "drop legacy endpoint"},
        )
        self.assertIsNone(parse_subject("update stuff"))

    def test_basic_render_groups_by_type(self) -> None:
        output = render_changelog(
            ["feat(api): add pagination cursor", "fix: handle empty avatar"],
            version="v1.2.0",
            date="2026-12-20",
        )
        self.assertEqual(
            output,
            "## v1.2.0 - 2026-12-20\n\n"
            "### Features\n\n- **api**: add pagination cursor\n\n"
            "### Bug Fixes\n\n- handle empty avatar\n",
        )

    def test_section_order_is_fixed(self) -> None:
        output = render_changelog(
            ["docs: explain env setup", "fix: crash on empty input", "feat: export button"],
            version="v1.0.0",
            date="2026-12-20",
        )
        positions = [output.index("### Features"), output.index("### Bug Fixes"), output.index("### Documentation")]
        self.assertEqual(positions, sorted(positions))

    def test_breaking_changes_are_listed_separately(self) -> None:
        output = render_changelog(
            ["refactor(core)!: drop python 3.8 support", "feat: add export button"],
            version="v2.0.0",
            date="2026-12-20",
        )
        self.assertIn("### Breaking Changes\n\n- **core**: drop python 3.8 support\n", output)
        self.assertNotIn("### Refactoring", output)
        self.assertIn("### Features\n\n- add export button\n", output)

    def test_no_breaking_section_when_not_needed(self) -> None:
        output = render_changelog(["feat: add export button"], version="v1.0.0", date="2026-12-20")
        self.assertNotIn("Breaking Changes", output)

    def test_unknown_and_invalid_entries_are_skipped(self) -> None:
        output = render_changelog(
            ["style: format code", "update stuff", "feat: add export button", "Merge branch 'main'"],
            version="v1.0.0",
            date="2026-12-20",
        )
        self.assertIn("### Features\n\n- add export button\n", output)
        self.assertIn("_Skipped 3 non-conventional entries._", output)
        self.assertNotIn("format code", output)
        self.assertNotIn("update stuff", output)

    def test_entries_with_same_type_keep_input_order(self) -> None:
        output = render_changelog(
            ["fix: first fix", "fix(ui): second fix", "fix: third fix"],
            version="v1.0.0",
            date="2026-12-20",
        )
        self.assertIn("- first fix\n- **ui**: second fix\n- third fix\n", output)

    def test_empty_entries_render_header_only(self) -> None:
        output = render_changelog([], version="v1.0.0", date="2026-12-20")
        self.assertEqual(output, "## v1.0.0 - 2026-12-20\n")

    def test_every_supported_type_has_a_section(self) -> None:
        entries = [
            "feat: a",
            "fix: b",
            "perf: c",
            "docs: d",
            "refactor: e",
            "test: f",
            "build: g",
            "ci: h",
            "chore: i",
            "revert: j",
        ]
        output = render_changelog(entries, version="v1.0.0", date="2026-12-20")
        for _, title in SECTION_TITLES:
            with self.subTest(title=title):
                self.assertIn(f"### {title}", output)
        self.assertNotIn("Skipped", output)


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

输入通常来自两个版本之间的标题行：

~~~bash
git log --no-merges --format=%s v1.0.0..v1.1.0
~~~

`--no-merges` 排除合并提交，`%s` 只取标题。生成结果应该插入到现有 `CHANGELOG.md` 的最前面（保留历史版本段落），版本号来自 tag、日期取发布当天。如果仓库里已经有 `commit_lint` 这样的提交信息校验，标题格式有保证，跳过计数通常会是 0；出现跳过说明有提交绕过了校验，值得看一眼。

面向用户的 CHANGELOG 不需要列出所有内部变更：`chore`、`test`、`ci` 可以按需隐藏，`docs`、`refactor` 视项目习惯决定。breaking 变更单独成节并写清迁移方式（可以人工补充），比混在 Features 里显眼得多。CI 里可以重新生成一遍与文件对比，防止 CHANGELOG 过期。

## 升级方向

可以直接调用 `git` 读取提交、支持按 scope 分组、过滤内部类型、为每个条目生成指向 PR 或 commit 的链接、支持保留历史段落与比较链接，以及输出 JSON 供发布页面使用。

## 参考资料

- [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
- [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/)
- [git log](https://git-scm.com/docs/git-log)
- [Python re](https://docs.python.org/3/library/re.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
