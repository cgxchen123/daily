---
title: "发布归档前检查 export-ignore：别把测试和 CI 配置打进源码包"
date: 2027-03-02
category: git-github
tags: [git, gitattributes, release, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 发布归档前检查 export-ignore：别把测试和 CI 配置打进源码包

## 真实痛点

`git archive` 打出的源码包默认包含仓库里的所有文件：`.github/workflows/`、`tests/`、截图、设计稿，全都会进发布包。要排除它们得在 `.gitattributes` 里写 `export-ignore`，但这类规则很容易写错：模式写成 `tests` 结果只排除了叫 `tests` 的文件；`tests/**` 写成了 `tests/*` 只排除一层；后面一行 `*.md -export-ignore` 悄悄把前面排除的 README 又放回来了。发布前用脚本按 `.gitattributes` 模拟一遍归档结果，就能看出哪些文件会被排除、哪些禁带路径仍然漏进了包里。

## 核心原理

- **`parse_gitattributes(text)`**：逐行解析 `.gitattributes`，跳过空行与 `#` 注释；每行第一个字段是模式，后面是属性；只有模式没有属性抛带行号的 `GitattributesError`。只关心 `export-ignore` 相关属性：`export-ignore` 记为排除，`-export-ignore` 或 `!export-ignore` 记为不排除，其他属性（如 `binary`、`linguist-generated`）忽略。
- **`_match(pattern, path)`**：模拟 gitattributes 的模式规则——`foo/**` 与 `foo/` 匹配目录前缀；不含 `/` 的模式（`*.md`）匹配任意层级；以 `/` 开头或中间含 `/` 的模式（`/Makefile`、`src/*.py`）锚定到仓库根目录，用 `PurePosixPath("/" + path).match("/" + pattern)` 保证 `*` 不跨目录。
- **`should_export(path, rules)`**：按顺序遍历规则，最后一条匹配的规则生效，默认导出；`-export-ignore` 可以覆盖前面的排除。
- **`archive_plan(paths, rules)`**：把文件列表分成 `included` 与 `excluded`，即 `git archive` 之后的源码包内容。
- **`audit_export(paths, rules, forbidden)`**：传入禁带模式（如 `.github/**`、`tests/**`、`*.map`），返回仍会被导出的路径——这些就是漏写 `export-ignore` 的文件。

## 完整可运行代码

保存为 `export_ignore_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖规则解析、跳过无关属性、缺属性报错、默认导出、`tests/**` 排除整棵树且不误伤 `src/tests/`、`.github/` 排除、后面的 `-export-ignore` 覆盖前面的 `*.md`、无斜杠模式匹配任意层级、`docs/` 目录前缀不误伤 `docs2/`、`/Makefile` 锚定根目录、`archive_plan` 拆分，以及 `audit_export` 找出漏网的禁带文件。

~~~bash
python -m unittest -v export_ignore_check
~~~

完整代码如下：

~~~python
"""检查 .gitattributes 的 export-ignore：发布归档前确认哪些文件会被排除。"""

from pathlib import PurePosixPath


class GitattributesError(ValueError):
    """gitattributes 行不合法。"""


def parse_gitattributes(text):
    rules = []
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        pattern, attrs = parts[0], parts[1:]
        if not attrs:
            raise GitattributesError(f"line {number}: pattern has no attributes: {line!r}")
        export_ignore = None
        for attr in attrs:
            name = attr.split("=", 1)[0]
            if name == "export-ignore":
                export_ignore = True
            elif name in ("-export-ignore", "!export-ignore"):
                export_ignore = False
        if export_ignore is None:
            continue
        rules.append({"pattern": pattern, "export_ignore": export_ignore, "line": number})
    return rules


def _match(pattern, path):
    path = path.lstrip("/")
    if pattern.endswith("/**"):
        prefix = pattern.lstrip("/")[:-3].rstrip("/")
        return path == prefix or path.startswith(prefix + "/")
    if pattern.endswith("/"):
        prefix = pattern.lstrip("/").rstrip("/")
        return path == prefix or path.startswith(prefix + "/")
    anchored = pattern.startswith("/") or "/" in pattern
    pattern = pattern.lstrip("/")
    if anchored:
        return PurePosixPath("/" + path).match("/" + pattern)
    return PurePosixPath(path).match(pattern)


def should_export(path, rules):
    export = True
    for rule in rules:
        if _match(rule["pattern"], path):
            export = not rule["export_ignore"]
    return export


def archive_plan(paths, rules):
    included, excluded = [], []
    for path in paths:
        (included if should_export(path, rules) else excluded).append(path)
    return {"included": included, "excluded": excluded}


def audit_export(paths, rules, forbidden):
    """列出仍会被导出的禁带路径（forbidden 是模式列表，如 '.github/**'、'tests/**'）。"""
    kept = []
    for path in paths:
        if not should_export(path, rules):
            continue
        if any(_match(pattern, path) for pattern in forbidden):
            kept.append(path)
    return kept


if __name__ == "__main__":
    import unittest

    ATTRS = """# 发布包不包含测试与 CI 配置
tests/** export-ignore
.github/** export-ignore
*.md export-ignore
CHANGELOG.md -export-ignore
docs/ export-ignore
"""

    class ExportIgnoreCheckTest(unittest.TestCase):
        def test_parse_rules(self):
            rules = parse_gitattributes(ATTRS)
            self.assertEqual(len(rules), 5)
            self.assertEqual(rules[0], {"pattern": "tests/**", "export_ignore": True, "line": 2})

        def test_parse_skips_unrelated_attributes(self):
            self.assertEqual(parse_gitattributes("*.png binary\n"), [])
            rules = parse_gitattributes("*.map export-ignore linguist-generated\n")
            self.assertEqual(rules[0]["export_ignore"], True)

        def test_parse_rejects_pattern_without_attributes(self):
            with self.assertRaises(GitattributesError):
                parse_gitattributes("tests/**\n")

        def test_should_export_defaults_to_true(self):
            self.assertTrue(should_export("src/app.py", []))

        def test_directory_star_star_excludes_tree(self):
            rules = parse_gitattributes(ATTRS)
            self.assertFalse(should_export("tests/test_a.py", rules))
            self.assertFalse(should_export("tests/fixtures/data.json", rules))
            self.assertTrue(should_export("src/tests/test_a.py", rules))

        def test_github_directory_excluded(self):
            rules = parse_gitattributes(ATTRS)
            self.assertFalse(should_export(".github/workflows/ci.yml", rules))
            self.assertTrue(should_export("src/app.py", rules))

        def test_later_rule_overrides_earlier(self):
            rules = parse_gitattributes(ATTRS)
            self.assertFalse(should_export("README.md", rules))
            self.assertTrue(should_export("CHANGELOG.md", rules))

        def test_no_slash_pattern_matches_any_level(self):
            rules = parse_gitattributes(ATTRS)
            self.assertFalse(should_export("docs/guide.md", rules))
            self.assertFalse(should_export("guide.md", rules))
            self.assertTrue(should_export("src/app.py", rules))

        def test_trailing_slash_pattern_matches_directory_prefix(self):
            rules = parse_gitattributes("docs/ export-ignore\n")
            self.assertFalse(should_export("docs/guide.md", rules))
            self.assertTrue(should_export("src/docs/guide.md", rules))
            self.assertTrue(should_export("docs2/guide.md", rules))

        def test_leading_slash_anchors_to_root(self):
            rules = parse_gitattributes("/Makefile export-ignore\n")
            self.assertFalse(should_export("Makefile", rules))
            self.assertTrue(should_export("sub/Makefile", rules))

        def test_archive_plan_splits_paths(self):
            rules = parse_gitattributes(ATTRS)
            paths = ["src/app.py", "tests/test_a.py", "README.md", ".github/workflows/ci.yml", "CHANGELOG.md"]
            plan = archive_plan(paths, rules)
            self.assertEqual(plan["included"], ["src/app.py", "CHANGELOG.md"])
            self.assertEqual(plan["excluded"], ["tests/test_a.py", "README.md", ".github/workflows/ci.yml"])

        def test_audit_export_reports_forbidden_paths(self):
            forbidden = [".github/**", "tests/**", "*.map"]
            paths = ["src/app.py", "tests/test_a.py", ".github/workflows/ci.yml", "dist/app.js.map"]
            self.assertEqual(
                audit_export(paths, [], forbidden),
                ["tests/test_a.py", ".github/workflows/ci.yml", "dist/app.js.map"],
            )
            rules = parse_gitattributes(ATTRS)
            self.assertEqual(audit_export(paths, rules, forbidden), ["dist/app.js.map"])

    unittest.main()
~~~

## 工程思考

实际使用时在 CI 里跑一次 `git archive --worktree-attributes --format=tar HEAD | tar -t` 拿到归档清单，再交给 `audit_export` 检查；或者在发布脚本里直接对 `git ls-files` 的输出跑 `archive_plan`，提前发现漏网文件。注意 `.gitattributes` 默认只在提交进仓库后生效，本地未提交的规则要用 `--worktree-attributes` 才会被 `git archive` 读取；另外 `export-ignore` 只影响 `git archive`，不影响 `git clone`，所以真正的秘密还是不能进仓库。

`git archive` 还有 `export-subst` 属性，可以把 `$Format:%H$` 占位符替换成提交信息，适合生成版本头文件；但注意它和 `export-ignore` 一样都只在归档时生效，测试里不能依赖未归档的文件。

## 升级方向

可以接入真实 `git archive -t` 输出做集成测试、检查 `export-subst` 占位符、按 GitHub Linguist 的 `linguist-vendored` 统计发布包语言占比，以及把禁带清单做成团队规范文件。

## 参考资料

- [gitattributes(5) Manual Page](https://git-scm.com/docs/gitattributes)
- [git-archive(1) Manual Page](https://git-scm.com/docs/git-archive)
- [Python pathlib — Pure paths](https://docs.python.org/3/library/pathlib.html#pure-paths)
- [github-linguist/linguist](https://github.com/github-linguist/linguist)
