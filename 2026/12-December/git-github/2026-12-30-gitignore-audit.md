---
title: ".gitignore 别漏掉该忽略的：用简化匹配规则审计常见敏感与生成文件"
date: 2026-12-30
category: git-github
tags: [git-github, gitignore, security, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# .gitignore 别漏掉该忽略的：用简化匹配规则审计常见敏感与生成文件

> 补档说明：本文归档日期为 2026-12-30；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

仓库的 `.gitignore` 往往是从旧项目复制来的，漏了 `.env`、`*.pem`、`*.key`、`node_modules/`、`__pycache__/` 中的某几条。开发时 `git add .` 一不小心就把本地密钥或生成物提交进去；等 CI 报错或密钥泄露才发现。`.gitignore` 本身的规则也容易写错：`node_modules/` 只匹配目录、`*.log` 匹配任意层级、`/config.json` 锚定根目录、`!` 表示取消忽略。

写一个简化版的匹配器，把常见敏感与生成文件作为样本逐个检查，就能在新建仓库或定期巡检时发现漏掉的规则。

## 核心原理

- **解析**：`parse_patterns(text)` 按行读取，跳过空行与 `#` 注释，去掉首尾空白。
- **目录模式**：以 `/` 结尾的模式去掉斜杠后，如果不含 `/`，匹配路径的任意一段（`node_modules/` 命中 `node_modules/pkg/index.js`）；如果含 `/`，匹配从仓库根开始的路径前缀（`docs/build/` 命中 `docs/build/index.html`，不命中 `src/docs/build/index.html`）。
- **文件模式**：不含 `/` 时匹配任意路径段（`*.log` 命中 `logs/app.log`）；含 `/` 时用 `fnmatch.fnmatchcase` 匹配完整相对路径（`config/secrets.json`）。
- **否定规则**：按顺序应用模式，`!` 开头的模式取消之前的匹配（`*.log` 后跟 `!important.log`，则 `logs/important.log` 不被忽略）。
- **大小写敏感**：用 `fnmatchcase` 而不是 `fnmatch`，避免在 Windows 上行为不一致。
- **审计**：`audit(patterns, samples=COMMON_PATTERNS)` 返回 `{"ignored": [...], "missing": [...]}`，`COMMON_PATTERNS` 包含 `.env`、`.env.*`、`*.pem`、`*.key`、`node_modules/`、`__pycache__/`、`*.pyc`、`.venv/`、`*.log`、`.DS_Store`、`dist/`、`build/`。

## 完整可运行代码

保存为 `gitignore_audit.py`，要求 Python 3.11+，只使用标准库。测试覆盖解析、文件名匹配任意段、目录匹配嵌套文件、路径锚定、否定规则、大小写敏感、审计结果、完整规则零缺失、空规则和子目录点文件。

~~~bash
python -m unittest -v gitignore_audit
~~~

完整代码如下：

~~~python
from __future__ import annotations

import fnmatch
import unittest

COMMON_PATTERNS = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "node_modules/",
    "__pycache__/",
    "*.pyc",
    ".venv/",
    "*.log",
    ".DS_Store",
    "dist/",
    "build/",
)


def parse_patterns(text: str) -> list[str]:
    patterns: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        patterns.append(line)
    return patterns


def _match_single(path: str, pattern: str) -> bool:
    directory = pattern.endswith("/")
    body = pattern.rstrip("/")
    if "/" in body:
        if directory:
            return path == body or path.startswith(body + "/")
        return fnmatch.fnmatchcase(path, body)
    segments = path.split("/")
    return any(fnmatch.fnmatchcase(segment, body) for segment in segments)


def is_ignored(path: str, patterns: list[str]) -> bool:
    normalized = path.strip("/")
    ignored = False
    for pattern in patterns:
        negated = pattern.startswith("!")
        if negated:
            pattern = pattern[1:]
        if _match_single(normalized, pattern):
            ignored = not negated
    return ignored


def audit(patterns: list[str], samples: tuple[str, ...] = COMMON_PATTERNS) -> dict[str, list[str]]:
    ignored = [sample for sample in samples if is_ignored(sample, patterns)]
    missing = [sample for sample in samples if sample not in ignored]
    return {"ignored": ignored, "missing": missing}


class GitignoreAuditTests(unittest.TestCase):
    def test_parse_patterns_skips_comments_and_blank_lines(self) -> None:
        text = "# secrets\n.env\n\n  node_modules/  \n# build output\ndist/\n"
        self.assertEqual(parse_patterns(text), [".env", "node_modules/", "dist/"])

    def test_filename_pattern_matches_any_segment(self) -> None:
        patterns = ["*.log"]
        self.assertTrue(is_ignored("app.log", patterns))
        self.assertTrue(is_ignored("logs/app.log", patterns))
        self.assertFalse(is_ignored("app.txt", patterns))

    def test_directory_pattern_matches_nested_files(self) -> None:
        self.assertTrue(is_ignored("node_modules/pkg/index.js", ["node_modules/"]))
        self.assertTrue(is_ignored("src/__pycache__/x.pyc", ["__pycache__/"]))
        self.assertFalse(is_ignored("src/node_modules_backup/x.js", ["node_modules/"]))

    def test_path_pattern_matches_from_repository_root(self) -> None:
        patterns = ["docs/build/"]
        self.assertTrue(is_ignored("docs/build/index.html", patterns))
        self.assertFalse(is_ignored("src/docs/build/index.html", patterns))
        self.assertTrue(is_ignored("config/secrets.json", ["config/secrets.json"]))

    def test_negation_reenables_a_file(self) -> None:
        patterns = ["*.log", "!important.log"]
        self.assertTrue(is_ignored("app.log", patterns))
        self.assertFalse(is_ignored("logs/important.log", patterns))
        self.assertFalse(is_ignored("important.log", patterns))

    def test_matching_is_case_sensitive(self) -> None:
        self.assertFalse(is_ignored("app.log", ["*.LOG"]))

    def test_audit_reports_ignored_and_missing_samples(self) -> None:
        result = audit([".env", "node_modules/", "*.log"])
        self.assertEqual(result["ignored"], [".env", "node_modules/", "*.log"])
        self.assertIn(".env.*", result["missing"])
        self.assertIn("*.pem", result["missing"])
        self.assertIn("dist/", result["missing"])

    def test_audit_with_all_common_patterns_has_no_missing(self) -> None:
        result = audit(list(COMMON_PATTERNS))
        self.assertEqual(result["missing"], [])
        self.assertEqual(len(result["ignored"]), len(COMMON_PATTERNS))

    def test_audit_with_no_patterns(self) -> None:
        result = audit([])
        self.assertEqual(result["ignored"], [])
        self.assertEqual(result["missing"], list(COMMON_PATTERNS))

    def test_dotfiles_in_subdirectories_are_matched(self) -> None:
        self.assertTrue(is_ignored("src/.DS_Store", [".DS_Store"]))
        self.assertTrue(is_ignored("config/.env.local", [".env.*"]))


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

这是一个刻意简化的匹配器：不处理 `**` 通配、字符类 `[a-z]`、转义 `\#`、以及“否定规则不能重新包含被忽略目录里的文件”等细节。它适合做提醒和模板检查，不能替代 Git 的判断。要确认某个文件是否真的被忽略，用 `git check-ignore -v path/to/file`，`-v` 会打印命中的规则与行号。

`.gitignore` 只对未跟踪的文件生效。已经提交进历史的敏感文件，补一条 `.gitignore` 并不会让它消失：需要 `git rm --cached` 从索引移除、提交，然后轮换密钥（密钥一旦进过仓库就视为已泄露）。如果历史里有很多不该有的文件，还要评估是否用 `git filter-repo` 清理历史。

把这个审计接到新仓库模板的初始化脚本里，或者在 CI 里对 `.gitignore` 文本跑一遍，能挡住“复制模板时漏了一行”这类低级错误。按项目类型可以扩展样本集，比如 Java 的 `target/`、前端项目的 `.next/`。

## 升级方向

可以支持 `**` 与字符类、调用 `git check-ignore` 做权威校验、按项目类型提供多套样本、检查 `.git/info/exclude` 与全局忽略文件，以及输出命中的规则行号。

## 参考资料

- [gitignore documentation](https://git-scm.com/docs/gitignore)
- [git check-ignore](https://git-scm.com/docs/git-check-ignore)
- [GitHub Docs: Ignoring files](https://docs.github.com/en/get-started/getting-started-with-git/ignoring-files)
- [Python fnmatch](https://docs.python.org/3/library/fnmatch.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
