---
title: "开源仓库别缺治理文件：用一个脚本检查 README、LICENSE、贡献与安全说明"
date: 2026-12-13
category: open-source
tags: [open-source, governance, repository, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 开源仓库别缺治理文件：用一个脚本检查 README、LICENSE、贡献与安全说明

> 补档说明：本文归档日期为 2026-12-13；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

很多开源仓库只有代码和一份 README。访客想用却看不到 LICENSE——没有许可证意味着默认“保留所有权利”，别人不能合法复用；想参与不知道从哪开始，因为没有 CONTRIBUTING；发现安全漏洞不知道往哪报，因为没有 SECURITY.md 说明私下渠道；issue 区里全是“能不能加个功能”的零散讨论，因为没有模板引导。

GitHub 的社区健康检查会提示这些文件，但只显示在仓库首页的一个小角落。写一个几十行的检查脚本，把这 8 类治理文件变成清单，就能在新建仓库、季度巡检或 CI 里快速发现缺口。

## 核心原理

- **规则表**：`Rule(key, label, patterns)` 描述一项检查和它的候选路径，`DEFAULT_RULES` 包含 8 项：README、LICENSE、CONTRIBUTING、CODE_OF_CONDUCT、SECURITY、CHANGELOG、issue 模板、CI 工作流。
- **候选文件名**：每项支持多种常见写法，例如 `LICENSE`/`LICENSE.md`/`COPYING`、`CHANGELOG.md`/`CHANGES.md`/`HISTORY.md`、`.github/SECURITY.md`。
- **通配符**：issue 模板与 CI 工作流用 `Path.glob()` 匹配 `.github/ISSUE_TEMPLATE/*.md` 等模式，有任意一个文件就算通过。
- **报告**：`check_repository(root, rules)` 返回 `HealthReport(present, missing, score)`，`score = 100 * len(present) // total`；目录不存在抛 `ValueError`。
- **输出**：`render_report()` 打印三行：`score`、`present`、`missing`，没有内容时显示 `-`。

## 完整可运行代码

保存为 `repo_health.py`，要求 Python 3.11+，只使用标准库。测试用临时目录构造完整仓库、最小仓库、替代文件名仓库、空目录、不存在的目录、自定义规则，并验证报告输出。

~~~bash
python -m unittest -v repo_health
~~~

完整代码如下：

~~~python
from __future__ import annotations

import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Rule:
    key: str
    label: str
    patterns: tuple[str, ...]


DEFAULT_RULES = (
    Rule("readme", "README", ("README.md", "README.rst", "README.txt", "README")),
    Rule("license", "LICENSE", ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING")),
    Rule("contributing", "CONTRIBUTING", ("CONTRIBUTING.md", "CONTRIBUTING.rst", ".github/CONTRIBUTING.md")),
    Rule("code_of_conduct", "CODE_OF_CONDUCT", ("CODE_OF_CONDUCT.md", "CODE_OF_CONDUCT.rst", ".github/CODE_OF_CONDUCT.md")),
    Rule("security", "SECURITY", ("SECURITY.md", ".github/SECURITY.md")),
    Rule("changelog", "CHANGELOG", ("CHANGELOG.md", "CHANGELOG.rst", "CHANGES.md", "HISTORY.md")),
    Rule(
        "issue_template",
        "Issue template",
        (".github/ISSUE_TEMPLATE/*.md", ".github/ISSUE_TEMPLATE/*.yml", ".github/ISSUE_TEMPLATE/*.yaml"),
    ),
    Rule("ci", "CI workflow", (".github/workflows/*.yml", ".github/workflows/*.yaml")),
)


@dataclass(frozen=True)
class HealthReport:
    present: tuple[str, ...]
    missing: tuple[str, ...]
    score: int


def check_repository(root: str | Path, rules: tuple[Rule, ...] = DEFAULT_RULES) -> HealthReport:
    base = Path(root)
    if not base.is_dir():
        raise ValueError(f"not a directory: {base}")
    present: list[str] = []
    missing: list[str] = []
    for rule in rules:
        if any(any(base.glob(pattern)) for pattern in rule.patterns):
            present.append(rule.key)
        else:
            missing.append(rule.key)
    total = len(rules)
    score = 100 * len(present) // total if total else 100
    return HealthReport(present=tuple(present), missing=tuple(missing), score=score)


def render_report(report: HealthReport) -> str:
    lines = [
        f"score: {report.score}%",
        "present: " + (", ".join(report.present) if report.present else "-"),
        "missing: " + (", ".join(report.missing) if report.missing else "-"),
    ]
    return "\n".join(lines)


def touch(root: Path, relative: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x", encoding="utf-8")


class RepoHealthTests(unittest.TestCase):
    def test_complete_repository_scores_full_marks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for relative in (
                "README.md",
                "LICENSE",
                "CONTRIBUTING.md",
                "CODE_OF_CONDUCT.md",
                "SECURITY.md",
                "CHANGELOG.md",
                ".github/ISSUE_TEMPLATE/bug.md",
                ".github/workflows/ci.yml",
            ):
                touch(root, relative)
            report = check_repository(root)
        self.assertEqual(report.missing, ())
        self.assertEqual(report.score, 100)
        self.assertEqual(len(report.present), len(DEFAULT_RULES))

    def test_minimal_repository_reports_missing_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            touch(root, "README.md")
            touch(root, "LICENSE")
            report = check_repository(root)
        self.assertEqual(report.present, ("readme", "license"))
        self.assertEqual(
            report.missing,
            ("contributing", "code_of_conduct", "security", "changelog", "issue_template", "ci"),
        )
        self.assertEqual(report.score, 25)

    def test_alternative_filenames_are_recognized(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            touch(root, "README.rst")
            touch(root, "LICENSE.txt")
            touch(root, "CONTRIBUTING.rst")
            touch(root, ".github/CODE_OF_CONDUCT.md")
            touch(root, ".github/SECURITY.md")
            touch(root, "CHANGES.md")
            touch(root, ".github/ISSUE_TEMPLATE/feature_request.yml")
            touch(root, ".github/workflows/test.yaml")
            report = check_repository(root)
        self.assertEqual(report.missing, ())
        self.assertEqual(report.score, 100)

    def test_empty_directory_scores_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = check_repository(tmp)
        self.assertEqual(report.present, ())
        self.assertEqual(len(report.missing), len(DEFAULT_RULES))
        self.assertEqual(report.score, 0)

    def test_missing_directory_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                check_repository(Path(tmp) / "does-not-exist")

    def test_custom_rules_are_supported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            touch(root, "README.md")
            rules = (Rule("readme", "README", ("README.md",)), Rule("license", "LICENSE", ("LICENSE",)))
            report = check_repository(root, rules)
        self.assertEqual(report.present, ("readme",))
        self.assertEqual(report.missing, ("license",))
        self.assertEqual(report.score, 50)

    def test_render_report(self) -> None:
        report = HealthReport(present=("readme", "license"), missing=("ci",), score=66)
        self.assertEqual(render_report(report), "score: 66%\npresent: readme, license\nmissing: ci")
        empty = HealthReport(present=(), missing=("readme",), score=0)
        self.assertEqual(render_report(empty), "score: 0%\npresent: -\nmissing: readme")


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

`LICENSE` 缺失通常比 `README` 缺失更严重：没有许可证，别人无法合法使用你的代码，公司也不会允许引入这样的依赖。`SECURITY.md` 要写清楚报告渠道（专用邮箱或 GitHub 私密漏洞报告）和大致响应时间，而不是让报告者去开公开 issue。`CONTRIBUTING.md` 哪怕只有几行“如何跑测试、提交 PR 前要检查什么”也比没有强。

规则表是给团队裁剪用的：内部仓库可以不要求 `CODE_OF_CONDUCT`，开源项目则建议全部齐备；也可以按语言或项目类型追加规则，比如 `requirements.txt`/`pyproject.toml`。检查脚本适合放进季度巡检或新建仓库的模板流程，而不是每次 PR 都跑——治理文件的变化频率很低。

`Path.glob` 在 Linux 上区分大小写、在 Windows 上不区分，所以候选列表里同时写上常见的大写形式（`LICENSE`、`README.md`），跨平台结果才一致。`score` 只是一个直观提示，不要把它当 KPI：一份空洞的 `CODE_OF_CONDUCT.md` 不如没有，检查通过之后内容质量还得靠人看。

## 升级方向

可以检查文件是否为空或仍是占位模板、支持 `--json` 输出给仪表盘、批量巡检多个仓库、增加 `.github/PULL_REQUEST_TEMPLATE.md` 与 `CODEOWNERS` 规则，以及把检查结果直接写成 issue 待办。

## 参考资料

- [GitHub Docs: Adding a license to a repository](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/adding-a-license-to-a-repository)
- [GitHub Docs: About community profiles for public repositories](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/about-community-profiles-for-public-repositories)
- [GitHub Docs: Adding a security policy to your repository](https://docs.github.com/en/code-security/getting-started/adding-a-security-policy-to-your-repository)
- [Open Source Guides: Starting an open source project](https://opensource.guide/starting-a-project/)
- [Python pathlib](https://docs.python.org/3/library/pathlib.html)
