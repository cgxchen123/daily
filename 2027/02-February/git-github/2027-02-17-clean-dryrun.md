---
title: "删未跟踪文件前先看清单：git clean 干跑审查"
date: 2027-02-17
category: git-github
tags: [git-github, git-clean, workspace, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 删未跟踪文件前先看清单：git clean 干跑审查

## 真实痛点

`git clean -fd` 会删掉所有未跟踪文件，是 Git 里最容易误伤的命令之一：它不管你有没有用 `--ignored`，都会把没被跟踪的东西（新写的脚本、本地配置、`.env`、密钥文件、下载的数据）直接删掉，而且不进回收站、无法用 `git restore` 找回。安全做法是先跑干跑 `git clean -nd` 看清单，再决定删什么。但清单可能有几十上百行，构建产物和 `.env` 混在一起，肉眼扫一遍很容易漏掉敏感文件。

## 核心原理

- **`parse_dry_run(text)`**：解析 `git clean -nd` 的输出，每行必须是 `Would remove <path>`（空行跳过），路径以 `/` 结尾表示目录；其他格式抛 `CleanParseError`，防止把不同版本的输出误当成干跑结果。
- **`classify_entry(entry)`** 按路径段分类：
  - **sensitive**：任一路径段（大小写不敏感）匹配敏感模式 `.env`、`.env.*`、`*.pem`、`*.key`、`id_rsa*`、`id_ed25519*`、`*.p12`、`*.pfx`、`credentials*`、`*.secret`——优先于其他分类，`build/.env` 也算敏感；
  - **build**：任一路径段是构建目录（`node_modules`、`dist`、`build`、`__pycache__`、`.pytest_cache`、`target`、`.venv`、`venv`、`.mypy_cache`、`.ruff_cache`、`coverage`）或匹配 `*.pyc`、`*.pyo`、`*.log`、`*.tmp`、`*.egg-info`；
  - **other**：其余（新代码、笔记、数据文件等）。
- **`summarize_clean(entries)`**：按三类返回路径列表。
- **`deletion_plan(entries)`**：`safe_to_delete` 只放 build；`review_first` 放 sensitive 与 other——这两类必须人工确认。

## 完整可运行代码

保存为 `clean_dryrun.py`，要求 Python 3.11+，只使用标准库。测试覆盖干跑行解析与目录标记、空行、非法行报错、敏感文件与构建产物分类、普通文件分类、敏感优先于构建、汇总、删除计划，以及大小写不敏感匹配。

~~~bash
python -m unittest -v clean_dryrun
~~~

完整代码如下：

~~~python
"""审查 git clean -nd 的干跑输出：区分构建产物、敏感文件与其他未跟踪文件。"""

import fnmatch

SENSITIVE_PATTERNS = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "id_rsa*",
    "id_ed25519*",
    "*.p12",
    "*.pfx",
    "credentials*",
    "*.secret",
)
BUILD_DIRS = {
    "node_modules",
    "dist",
    "build",
    "__pycache__",
    ".pytest_cache",
    "target",
    ".venv",
    "venv",
    ".mypy_cache",
    ".ruff_cache",
    "coverage",
}
BUILD_PATTERNS = ("*.pyc", "*.pyo", "*.log", "*.tmp", "*.egg-info")


class CleanParseError(ValueError):
    """干跑输出行不是 'Would remove ...' 格式。"""


def parse_dry_run(text):
    entries = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if not stripped.startswith("Would remove "):
            raise CleanParseError(f"unexpected line: {line!r}")
        path = stripped[len("Would remove ") :].strip()
        entries.append({"path": path, "is_dir": path.endswith("/")})
    return entries


def classify_entry(entry):
    path = entry["path"]
    parts = [part for part in path.rstrip("/").split("/") if part]
    for part in parts:
        lowered = part.lower()
        if any(fnmatch.fnmatch(lowered, pattern) for pattern in SENSITIVE_PATTERNS):
            return "sensitive"
    for part in parts:
        lowered = part.lower()
        if lowered in BUILD_DIRS:
            return "build"
        if any(fnmatch.fnmatch(lowered, pattern) for pattern in BUILD_PATTERNS):
            return "build"
    return "other"


def summarize_clean(entries):
    summary = {"sensitive": [], "build": [], "other": []}
    for entry in entries:
        summary[classify_entry(entry)].append(entry["path"])
    return summary


def deletion_plan(entries):
    summary = summarize_clean(entries)
    return {
        "safe_to_delete": summary["build"],
        "review_first": summary["sensitive"] + summary["other"],
    }


if __name__ == "__main__":
    import unittest

    SAMPLE = """Would remove build/
Would remove node_modules/
Would remove src/__pycache__/
Would remove .env
Would remove config/.env.local
Would remove keys/server.pem
Would remove notes.md
Would remove src/new_module.py
Would remove app.pyc
Would remove debug.log
"""

    class CleanDryRunTest(unittest.TestCase):
        def test_parse_dry_run_lines(self):
            entries = parse_dry_run("Would remove build/\nWould remove .env\n")
            self.assertEqual(
                entries,
                [
                    {"path": "build/", "is_dir": True},
                    {"path": ".env", "is_dir": False},
                ],
            )

        def test_parse_ignores_blank_lines(self):
            self.assertEqual(parse_dry_run("\n\nWould remove a.txt\n\n"), [{"path": "a.txt", "is_dir": False}])

        def test_parse_rejects_unexpected_line(self):
            with self.assertRaises(CleanParseError):
                parse_dry_run("Removing build/\n")

        def test_classify_sensitive_files(self):
            for path in (".env", "config/.env.local", "keys/server.pem", "id_rsa", "certs/app.key", "credentials.json"):
                self.assertEqual(classify_entry({"path": path, "is_dir": False}), "sensitive", path)

        def test_classify_build_artifacts(self):
            for path in ("node_modules/", "dist/", "src/__pycache__/", "app.pyc", "debug.log", "tmp/app.tmp", "pkg.egg-info/"):
                self.assertEqual(classify_entry({"path": path, "is_dir": path.endswith("/")}), "build", path)

        def test_classify_other_files(self):
            for path in ("notes.md", "src/new_module.py"):
                self.assertEqual(classify_entry({"path": path, "is_dir": False}), "other", path)

        def test_sensitive_wins_over_build(self):
            self.assertEqual(classify_entry({"path": "build/.env", "is_dir": False}), "sensitive")
            self.assertEqual(classify_entry({"path": "dist/server.key", "is_dir": False}), "sensitive")

        def test_summarize_clean(self):
            summary = summarize_clean(parse_dry_run(SAMPLE))
            self.assertEqual(summary["sensitive"], [".env", "config/.env.local", "keys/server.pem"])
            self.assertEqual(
                summary["build"],
                ["build/", "node_modules/", "src/__pycache__/", "app.pyc", "debug.log"],
            )
            self.assertEqual(summary["other"], ["notes.md", "src/new_module.py"])

        def test_deletion_plan(self):
            plan = deletion_plan(parse_dry_run(SAMPLE))
            self.assertEqual(plan["safe_to_delete"], ["build/", "node_modules/", "src/__pycache__/", "app.pyc", "debug.log"])
            self.assertEqual(
                plan["review_first"],
                [".env", "config/.env.local", "keys/server.pem", "notes.md", "src/new_module.py"],
            )

        def test_case_insensitive_sensitive_match(self):
            self.assertEqual(classify_entry({"path": ".ENV", "is_dir": False}), "sensitive")
            self.assertEqual(classify_entry({"path": "Keys/Server.PEM", "is_dir": False}), "sensitive")

    unittest.main()
~~~

## 工程思考

实际工作流是 `git clean -nd`（干跑）→ 把输出喂给 `parse_dry_run` 与 `deletion_plan` → 人工看 `review_first` 确认没有要保留的文件 → 再执行 `git clean -fd` 或只删 `safe_to_delete` 里的路径（`git clean -fd -- <path>`）。如果输出里出现 `.env` 或私钥，说明它们没被 `.gitignore` 忽略——应该补进 `.gitignore`，而不是删掉之后继续把新生成的又暴露一次。

`git clean -fd` 默认不删被忽略的文件（需要 `-x`），所以被 `.gitignore` 覆盖的构建产物通常不在干跑清单里；清单里出现 `node_modules/` 说明它没被忽略。`-n` 干跑选项对所有危险命令都适用：`git clean`、`git rm`、`git push` 都有类似预览方式，养成先看再删的习惯。

## 升级方向

可以加调用 `git clean -nd` 直接获取清单、支持 `-x` 模式（含被忽略文件）、把 `review_first` 输出为交互式确认、检测大文件（超过 N MB）与符号链接，以及生成只删除安全路径的命令。

## 参考资料

- [git-clean(1) Manual Page](https://git-scm.com/docs/git-clean)
- [gitignore(5) Manual Page](https://git-scm.com/docs/gitignore)
- [git-status(1) Manual Page](https://git-scm.com/docs/git-status)
- [git-ls-files(1) Manual Page](https://git-scm.com/docs/git-ls-files)
