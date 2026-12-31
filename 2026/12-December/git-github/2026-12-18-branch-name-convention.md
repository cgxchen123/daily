---
title: "分支名别随手起：用脚本校验 type/slug 并自动从标题生成"
date: 2026-12-18
category: git-github
tags: [git-github, branch-naming, convention, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 分支名别随手起：用脚本校验 type/slug 并自动从标题生成

> 补档说明：本文归档日期为 2026-12-18；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

仓库里的分支名往往五花八门：`test`、`fix`、`新功能`、`feature/Add_Search`、`release-v1`。后果是：CI 没法按前缀触发不同流水线；PR 列表里一眼看不出哪些是功能、哪些是修复；`release/` 分支的版本号格式不统一，发布脚本解析不了；手写分支名还经常带上空格、下划线和连续斜杠，被 Git 或托管平台拒绝。

约定 `type/slug` 格式（`feature/add-search`、`fix/empty-avatar`、`release/1.2.0`），再用一个函数校验、一个函数从标题自动生成，就能把分支名变成可检查、可自动化的规范。

## 核心原理

- **`validate_branch(name, max_length=60)`** 返回问题列表（空列表表示合法），一次收集所有问题：
  - 不能为空，不能有首尾空白；
  - 长度不超过 `max_length`；
  - 不能以 `/` 或 `.` 开头或结尾；
  - 不能包含 `..` 或 `//`；
  - 全部小写、不能含空格；
  - 必须是 `type/slug` 形式，`type` 在白名单 `feature`、`fix`、`hotfix`、`release`、`chore`、`docs`、`refactor`、`test` 里；
  - `release` 分支必须匹配 `release/1.2` 或 `release/1.2.0`；
  - 其他分支的 `slug` 必须匹配 `[a-z0-9]+(-[a-z0-9]+)*`，不能有下划线、连续连字符或首尾连字符。
- **`make_branch(kind, title, max_slug=40)`**：标题转小写，非 ASCII 字母数字的字符替换为 `-`，去掉首尾 `-`，按 `max_slug` 截断后再去掉尾部 `-`，拼成 `kind/slug`；`kind` 非法或标题里没有可用字符（如纯中文、纯标点）抛 `ValueError`。
- **组合使用**：`make_branch` 生成的名称一定能通过 `validate_branch`。

## 完整可运行代码

保存为 `branch_name.py`，要求 Python 3.11+，只使用标准库。测试覆盖合法名称、未知类型、大小写与空格、slug 连字符规则、点与斜杠规则、release 格式、长度边界、空名称、从标题生成、截断、非法输入和生成结果校验。

~~~bash
python -m unittest -v branch_name
~~~

完整代码如下：

~~~python
from __future__ import annotations

import re
import unittest

ALLOWED_TYPES = ("feature", "fix", "hotfix", "release", "chore", "docs", "refactor", "test")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
RELEASE_RE = re.compile(r"^release/\d+\.\d+(?:\.\d+)?$")


def validate_branch(name: str, *, max_length: int = 60) -> list[str]:
    problems: list[str] = []
    if not name or name != name.strip():
        return ["branch name must be non-empty without surrounding whitespace"]
    if len(name) > max_length:
        problems.append(f"branch name is longer than {max_length} characters")
    if name.startswith(("/", ".")) or name.endswith(("/", ".")):
        problems.append("branch name must not start or end with '/' or '.'")
    if ".." in name or "//" in name:
        problems.append("branch name must not contain '..' or '//'")
    if any(ch.isupper() for ch in name):
        problems.append("branch name must be lowercase")
    if " " in name:
        problems.append("branch name must not contain spaces")
    if "/" not in name:
        problems.append("branch name must be 'type/slug'")
        return problems
    kind, slug = name.split("/", 1)
    if kind not in ALLOWED_TYPES:
        problems.append(f"unknown branch type '{kind}' (allowed: {', '.join(ALLOWED_TYPES)})")
    if kind == "release":
        if RELEASE_RE.fullmatch(name) is None:
            problems.append("release branch must look like 'release/1.2' or 'release/1.2.0'")
    elif SLUG_RE.fullmatch(slug) is None:
        problems.append(f"slug '{slug}' must use lowercase letters, digits and single hyphens")
    return problems


def make_branch(kind: str, title: str, *, max_slug: int = 40) -> str:
    if kind not in ALLOWED_TYPES:
        raise ValueError(f"unknown branch type: {kind}")
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    if not slug:
        raise ValueError("title must contain ASCII letters or digits")
    slug = slug[:max_slug].rstrip("-")
    return f"{kind}/{slug}"


class BranchNameTests(unittest.TestCase):
    def test_valid_branch_names(self) -> None:
        for name in (
            "feature/add-search",
            "fix/empty-avatar",
            "hotfix/urgent",
            "release/1.2",
            "release/1.2.0",
            "chore/bump-deps",
            "docs/update-readme",
            "refactor/api-client",
            "test/add-cases",
        ):
            with self.subTest(name=name):
                self.assertEqual(validate_branch(name), [])

    def test_unknown_type_is_rejected(self) -> None:
        problems = validate_branch("feat/add-search")
        self.assertEqual(
            problems,
            ["unknown branch type 'feat' (allowed: feature, fix, hotfix, release, chore, docs, refactor, test)"],
        )

    def test_uppercase_and_spaces_are_rejected(self) -> None:
        problems = validate_branch("feature/Add-Search")
        self.assertIn("branch name must be lowercase", problems)
        self.assertIn("slug 'Add-Search' must use lowercase letters, digits and single hyphens", problems)
        problems = validate_branch("feature/add search")
        self.assertIn("branch name must not contain spaces", problems)
        self.assertIn("slug 'add search' must use lowercase letters, digits and single hyphens", problems)

    def test_slug_hyphen_rules(self) -> None:
        for name in ("feature/add--search", "feature/-add", "feature/add-", "feature/", "feature/a/b"):
            with self.subTest(name=name):
                problems = validate_branch(name)
                self.assertTrue(any(problem.startswith("slug '") for problem in problems), problems)

    def test_dot_and_slash_rules(self) -> None:
        self.assertIn("branch name must not contain '..' or '//'", validate_branch("feature/.."))
        self.assertIn("branch name must not contain '..' or '//'", validate_branch("feature//add"))
        self.assertIn("branch name must not start or end with '/' or '.'", validate_branch("feature/add."))
        self.assertEqual(validate_branch("main"), ["branch name must be 'type/slug'"])

    def test_release_format(self) -> None:
        self.assertIn(
            "release branch must look like 'release/1.2' or 'release/1.2.0'",
            validate_branch("release/1.2.3.4"),
        )
        self.assertIn(
            "release branch must look like 'release/1.2' or 'release/1.2.0'",
            validate_branch("release/latest"),
        )

    def test_length_limit(self) -> None:
        self.assertEqual(validate_branch("feature/" + "a" * 52), [])
        self.assertEqual(validate_branch("feature/" + "a" * 53), ["branch name is longer than 60 characters"])

    def test_empty_and_padded_names_are_rejected(self) -> None:
        self.assertEqual(validate_branch(""), ["branch name must be non-empty without surrounding whitespace"])
        self.assertEqual(validate_branch(" feature/add"), ["branch name must be non-empty without surrounding whitespace"])

    def test_make_branch_from_title(self) -> None:
        self.assertEqual(make_branch("feature", "Add Search"), "feature/add-search")
        self.assertEqual(make_branch("fix", "Fix: login crash!!"), "fix/fix-login-crash")
        self.assertEqual(make_branch("docs", "Update README"), "docs/update-readme")

    def test_make_branch_truncates_slug(self) -> None:
        branch = make_branch("feature", "a very long title that keeps going and going", max_slug=12)
        self.assertEqual(branch, "feature/a-very-long")
        self.assertEqual(validate_branch(branch), [])

    def test_make_branch_rejects_bad_input(self) -> None:
        with self.assertRaises(ValueError):
            make_branch("feat", "add search")
        with self.assertRaises(ValueError):
            make_branch("feature", "!!!")
        with self.assertRaises(ValueError):
            make_branch("feature", "添加搜索")

    def test_generated_branches_validate(self) -> None:
        for kind, title in (("feature", "Add Search"), ("fix", "Empty Avatar"), ("chore", "Bump Deps")):
            branch = make_branch(kind, title)
            with self.subTest(branch=branch):
                self.assertEqual(validate_branch(branch), [])


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

CI 里可以在 PR 或 push 时取分支名（GitHub Actions 用 `GITHUB_HEAD_REF`），调用 `validate_branch` 校验，不合法就失败并打印全部问题。本地也可以在 `pre-push` 钩子里跑一遍，提前发现问题。`make_branch` 适合放在“从 issue 或 PR 标题创建分支”的小脚本里，统一团队的分支命名。

`release/` 分支用单独的数字版本规则，因为发布流程通常要解析版本号、打 tag、生成 CHANGELOG；其他分支的 slug 允许数字与连字符，比如 `feature/issue-123-search`。长度限制 60 个字符留出了路径余量：Windows 的路径长度限制、一些工具生成 ref 文件时的文件名长度都要求分支名不能太长。

中文标题没法直接转成 ASCII slug，`make_branch` 会明确报错而不是生成一串连字符；使用时可先让用户提供英文摘要，或结合翻译工具生成候选。校验函数返回问题列表而不是抛异常，方便一次性告诉用户“哪里不对”。

## 升级方向

可以支持按团队配置 `ALLOWED_TYPES`、从分支名反推类型给 PR 自动打标签、支持 `issue-123-` 数字前缀、把校验结果输出为 JSON 给 CI 注释，或者做一个 `git checkout -b` 的包装命令自动生成并校验分支名。

## 参考资料

- [Git: git-check-ref-format](https://git-scm.com/docs/git-check-ref-format)
- [GitHub Docs: Managing branches in your repository](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-branches-in-your-repository)
- [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/)
- [Python re](https://docs.python.org/3/library/re.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
