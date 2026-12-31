---
title: "CODEOWNERS 写错了谁来审：语法校验与归属匹配"
date: 2027-03-01
category: open-source
tags: [open-source, codeowners, review, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# CODEOWNERS 写错了谁来审：语法校验与归属匹配

## 真实痛点

CODEOWNERS 用来指定「哪些文件由谁审查」，但它的语法容错很差：`*.py alice` 里少了 `@`，GitHub 不会提示，只是这一行不生效；写了 `!secret/**` 这种否定模式（CODEOWNERS 不支持），规则被忽略；同一模式写两遍，只有最后一行生效；`/docs/` 末尾少个斜杠就变成只匹配名为 `docs` 的文件，整个目录的审查请求都不会发出。结果就是 PR 改了敏感代码，却没有通知到负责的人。写一个检查器提前验证语法，再用匹配函数回答「这个文件最终归谁审」。

## 核心原理

- **`parse_codeowners(text)`**：逐行解析，跳过空行与 `#` 注释；每行按空白拆分，第一个字段是模式，其余是所有者；少于两个字段（只有模式没有所有者）抛带行号的 `CodeownersError`；返回 `[{"pattern", "owners", "line"}]`。
- **`validate_codeowners(text)`** 返回问题列表：
  - 模式以 `!` 开头 → CODEOWNERS 不支持否定模式；
  - 模式含 `..` → 不允许父目录段；
  - 所有者必须匹配 `@user`、`@org/team` 或邮箱格式（`user@example.com`），否则报 `invalid owner`；
  - 同一模式（大小写不敏感）重复出现 → 报 `duplicate pattern` 并指出首次出现的行号。
- **`_matches(pattern, path)`**：去掉前导 `/` 后，以 `/` 结尾的模式按目录前缀匹配（`/docs/` 匹配 `docs/guide.md` 但不匹配 `docs2/guide.md`）；其他模式用 `PurePosixPath(path).match(pattern)`——不带 `/` 的模式（`*.py`）匹配任意层级，带 `/` 的模式（`src/*.py`）里 `*` 不跨目录。
- **`owners_for(path, rules)`**：按 GitHub 的规则「最后一个匹配的模式生效」，遍历规则取最后一个匹配项的 owners；没有匹配返回空列表。

## 完整可运行代码

保存为 `codeowners_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖规则解析、缺所有者报错、合法文件零问题、非法所有者（含 `@org/team` 与邮箱反例）、否定模式、父目录段、重复模式、最后匹配生效、目录前缀不误匹配 `docs2`、无斜杠模式匹配任意层级、带斜杠模式不跨目录，以及未匹配返回空。

~~~bash
python -m unittest -v codeowners_check
~~~

完整代码如下：

~~~python
"""检查 CODEOWNERS 的语法与匹配规则：模式、所有者格式、重复模式与最终归属。"""

import re
from pathlib import PurePosixPath

_OWNER_RE = re.compile(r"^@[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class CodeownersError(ValueError):
    """CODEOWNERS 行格式不合法。"""


def parse_codeowners(text):
    rules = []
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        if len(parts) < 2:
            raise CodeownersError(f"line {number}: pattern needs at least one owner: {line!r}")
        rules.append({"pattern": parts[0], "owners": parts[1:], "line": number})
    return rules


def validate_codeowners(text):
    try:
        rules = parse_codeowners(text)
    except CodeownersError as error:
        return [str(error)]
    issues = []
    seen = {}
    for rule in rules:
        pattern = rule["pattern"]
        if pattern.startswith("!"):
            issues.append(f"line {rule['line']}: negation patterns are not supported: {pattern!r}")
        if ".." in pattern:
            issues.append(f"line {rule['line']}: parent directory segment in pattern: {pattern!r}")
        for owner in rule["owners"]:
            if not (_OWNER_RE.match(owner) or _EMAIL_RE.match(owner)):
                issues.append(f"line {rule['line']}: invalid owner {owner!r}")
        key = pattern.lower()
        if key in seen:
            issues.append(f"line {rule['line']}: duplicate pattern {pattern!r} (first at line {seen[key]})")
        seen[key] = rule["line"]
    return issues


def _matches(pattern, path):
    path = path.lstrip("/")
    pattern = pattern.lstrip("/")
    if pattern.endswith("/"):
        prefix = pattern.rstrip("/")
        return path == prefix or path.startswith(prefix + "/")
    return PurePosixPath(path).match(pattern)


def owners_for(path, rules):
    owners = []
    for rule in rules:
        if _matches(rule["pattern"], path):
            owners = rule["owners"]
    return owners


if __name__ == "__main__":
    import unittest

    VALID = """# Owners
* @default-owner
*.py @python-team
/docs/ @docs-team @alice
/src/api/ @org/api-reviewers
"""

    class CodeownersCheckTest(unittest.TestCase):
        def test_parse_rules(self):
            rules = parse_codeowners(VALID)
            self.assertEqual(len(rules), 4)
            self.assertEqual(rules[1], {"pattern": "*.py", "owners": ["@python-team"], "line": 3})

        def test_parse_rejects_missing_owner(self):
            with self.assertRaises(CodeownersError):
                parse_codeowners("*.py\n")

        def test_validate_valid_file(self):
            self.assertEqual(validate_codeowners(VALID), [])

        def test_invalid_owner_reported(self):
            issues = validate_codeowners("*.py alice @valid-user user@example.com\n")
            self.assertEqual(issues, ["line 1: invalid owner 'alice'"])
            self.assertEqual(validate_codeowners("*.py @org/team user@example.com @user\n"), [])

        def test_negation_pattern_reported(self):
            issues = validate_codeowners("!secret/** @security\n")
            self.assertTrue(any("negation" in issue for issue in issues))

        def test_parent_segment_reported(self):
            issues = validate_codeowners("../*.py @owner\n")
            self.assertTrue(any("parent directory" in issue for issue in issues))

        def test_duplicate_pattern_reported(self):
            issues = validate_codeowners("*.py @a\n*.py @b\n")
            self.assertEqual(issues, ["line 2: duplicate pattern '*.py' (first at line 1)"])

        def test_owners_for_last_match_wins(self):
            rules = parse_codeowners(VALID)
            self.assertEqual(owners_for("app.py", rules), ["@python-team"])
            self.assertEqual(owners_for("README.md", rules), ["@default-owner"])

        def test_owners_for_directory_pattern(self):
            rules = parse_codeowners(VALID)
            self.assertEqual(owners_for("docs/guide.md", rules), ["@docs-team", "@alice"])
            self.assertEqual(owners_for("docs2/guide.md", rules), ["@default-owner"])

        def test_owners_for_no_slash_matches_any_level(self):
            rules = parse_codeowners("*.md @docs\n")
            self.assertEqual(owners_for("docs/a.md", rules), ["@docs"])
            self.assertEqual(owners_for("a.md", rules), ["@docs"])

        def test_owners_for_path_with_slash(self):
            rules = parse_codeowners(VALID)
            self.assertEqual(owners_for("src/api/handler.py", rules), ["@org/api-reviewers"])
            self.assertEqual(owners_for("src/api2/handler.py", rules), ["@python-team"])
            self.assertEqual(owners_for("src/other/handler.py", rules), ["@python-team"])

        def test_owners_for_unmatched_returns_empty(self):
            rules = parse_codeowners("/docs/ @docs-team\n")
            self.assertEqual(owners_for("src/app.py", rules), [])

    unittest.main()
~~~

## 工程思考

GitHub 会从 `.github/CODEOWNERS`、根目录 `CODEOWNERS`、`docs/CODEOWNERS` 三处读取 CODEOWNERS，**第一个找到的文件生效**，所以只在 `.github/CODEOWNERS` 维护一份即可。规则顺序很重要：`* @default-owner` 放最前面当兜底，更具体的模式放后面覆盖它——`owners_for` 的「最后匹配生效」就是模拟这个行为。

这个校验器只覆盖语法与简化匹配，不检查 `@user` 是否存在、是否有仓库权限（那需要调 GitHub API）。CI 里可以在 CODEOWNERS 变更时运行 `validate_codeowners`；另外可以定期用 `owners_for` 对 `git ls-files` 的每个路径算一遍归属，列出「没有任何 owner 的文件」——通常是没人负责的目录，适合补上规则或清理。注意 `@org/team` 要求团队有写权限才会被请求审查。

## 升级方向

可以加调用 GitHub API 校验用户/团队是否存在、扫描 `git ls-files` 找出无归属文件、检查模式是否匹配了任何文件（死规则），以及支持 `@org/team` 权限检查。

## 参考资料

- [GitHub Docs: About code owners](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners)
- [Python pathlib — Pure paths](https://docs.python.org/3/library/pathlib.html#pure-paths)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
- [gitignore(5) Manual Page](https://git-scm.com/docs/gitignore)
