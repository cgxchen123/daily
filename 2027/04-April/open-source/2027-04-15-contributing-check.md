---
title: "CONTRIBUTING.md 检查：环境搭建、测试与 PR 流程"
date: 2027-04-15
category: open-source
tags: [open-source, contributing, documentation, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# CONTRIBUTING.md 检查：环境搭建、测试与 PR 流程

## 真实痛点

开源仓库放了 `CONTRIBUTING.md`，新贡献者看完还是不知道从哪下手：没写怎么装开发环境、没写怎么跑测试、没写 PR 流程、没提代码风格、也没链到行为准则。结果是每个 PR 都要维护者手动指导一遍。写个检查器扫描 `CONTRIBUTING.md` 的标题与正文，确认五个关键主题都有覆盖：环境搭建（install/setup/安装）、测试（test/测试）、PR 流程（pull request/PR）、代码风格（style/lint/规范）、行为准则引用（CODE_OF_CONDUCT/行为准则），外加至少一个 Markdown 标题。

## 核心原理

- **`audit_contributing(text)`** 返回缺失项列表：
  - 空文本 → `["contributing guide is empty"]`；
  - 环境搭建：`install`、`setup`、`development environment`、`安装`、`环境搭建`；
  - 测试：`test`、`testing`、`测试`；
  - PR 流程：`pull request`（允许中间任意空白）、独立词 `PR`、`merge request`；
  - 代码风格：`style`、`format`、`lint`、`convention`、`规范`、`风格`；
  - 行为准则：`CODE_OF_CONDUCT`、`code of conduct`、`行为准则`；
  - 标题：`^#{1,3}\s+\S`。
  - 所有匹配不区分大小写；中文关键词不依赖 `\b`（`\b` 对中文字符不生效），直接做子串匹配。

## 完整可运行代码

保存为 `contributing_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖完整指南零问题、空文本、缺环境搭建、缺测试、缺 PR 流程、缺风格指引、缺行为准则、缺标题、中文关键词、多问题收集、大小写不敏感，以及 `PR` 单独出现即可通过。

~~~bash
python -m unittest -v contributing_check
~~~

完整代码如下：

~~~python
"""检查 CONTRIBUTING.md：环境搭建、测试、PR 流程、代码风格与行为准则链接。"""

import re

_SECTION_RE = re.compile(r"^#{1,3}\s+\S", re.MULTILINE)


def _has(text, pattern):
    return re.search(pattern, text, re.IGNORECASE) is not None


def audit_contributing(text):
    if not text.strip():
        return ["contributing guide is empty"]
    issues = []
    if not _has(text, r"install|setup|development environment|安装|环境搭建"):
        issues.append("missing setup instructions")
    if not _has(text, r"test|testing|测试"):
        issues.append("missing test instructions")
    if not _has(text, r"pull\s+request|\bPR\b|merge\s+request"):
        issues.append("missing pull request process")
    if not _has(text, r"style|format|lint|convention|规范|风格"):
        issues.append("missing code style guidance")
    if not _has(text, r"CODE_OF_CONDUCT|code of conduct|行为准则"):
        issues.append("missing code of conduct reference")
    if not _SECTION_RE.search(text):
        issues.append("missing section headings")
    return issues


if __name__ == "__main__":
    import unittest

    COMPLETE = """# Contributing

## Development environment

Install dependencies with `pip install -e .[dev]`.

## Running tests

Run `python -m unittest` before opening a pull request.

## Pull request process

Fork the repo, create a branch, and open a pull request with a clear description.

## Code style

Follow PEP 8 and run the linter.

## Code of Conduct

This project follows the CODE_OF_CONDUCT.md guidelines.
"""

    class ContributingCheckTest(unittest.TestCase):
        def test_complete_guide_is_clean(self):
            self.assertEqual(audit_contributing(COMPLETE), [])

        def test_empty_guide(self):
            self.assertEqual(audit_contributing(""), ["contributing guide is empty"])

        def test_missing_setup(self):
            text = COMPLETE.replace("## Development environment", "## Getting started").replace("Install dependencies with `pip install -e .[dev]`.", "Clone the repo.")
            self.assertIn("missing setup instructions", audit_contributing(text))

        def test_missing_tests(self):
            text = COMPLETE.replace("## Running tests\n\nRun `python -m unittest` before opening a pull request.", "## Notes\n\nBe careful.")
            self.assertIn("missing test instructions", audit_contributing(text))

        def test_missing_pull_request_process(self):
            text = COMPLETE.replace("pull request", "change").replace("Pull request", "Change")
            self.assertIn("missing pull request process", audit_contributing(text))

        def test_missing_style_guidance(self):
            text = COMPLETE.replace("## Code style", "## Quality").replace("Follow PEP 8 and run the linter.", "Write clean code.")
            self.assertIn("missing code style guidance", audit_contributing(text))

        def test_missing_code_of_conduct(self):
            text = COMPLETE.replace("This project follows the CODE_OF_CONDUCT.md guidelines.", "Be nice.").replace("Code of Conduct", "Community")
            self.assertIn("missing code of conduct reference", audit_contributing(text))

        def test_missing_headings(self):
            text = "install test PR style CODE_OF_CONDUCT"
            self.assertIn("missing section headings", audit_contributing(text))

        def test_chinese_keywords_accepted(self):
            text = "## 贡献指南\n\n安装依赖后运行测试。提交 PR 前检查代码规范，遵守行为准则。\n"
            self.assertEqual(audit_contributing(text), [])

        def test_multiple_issues_collected(self):
            issues = audit_contributing("some text")
            self.assertEqual(len(issues), 6)

        def test_case_insensitive_matching(self):
            text = "## Setup\nINSTALL it. TEST it. OPEN A PR. FOLLOW STYLE. SEE CODE_OF_CONDUCT."
            self.assertEqual(audit_contributing(text), [])

        def test_pr_keyword_alone_passes(self):
            text = "## Dev\ninstall test\nPR welcome\nstyle guide\nCODE_OF_CONDUCT\n"
            self.assertEqual(audit_contributing(text), [])

    unittest.main()
~~~

## 工程思考

GitHub 会在新建 issue/PR 时提示贡献者阅读 `CONTRIBUTING.md`（放在根目录、`.github/` 或 `docs/`），内容质量直接影响社区体验。这份检查只是「主题覆盖度」的关键词检查——真正好的贡献指南还应该有可复制的命令（`make setup`、`pytest`）、明确的 PR 审查标准、提交信息规范（如 Conventional Commits）和响应时限预期。关键词检查容易误判：标题里写了「Testing」但正文没有测试命令也会通过，所以它是提醒补全的起点，不是质量评分。

CI 里可以把 `audit_contributing` 用在文档变更的 PR 上，提醒作者补充缺失部分；也可以在发布前跑一次作为仓库健康度检查的一部分（配合 README/ROADMAP/SECURITY/CODE_OF_CONDUCT 检查）。

## 升级方向

可以检查指南里是否有可执行的命令块（` ```bash `）、是否链接了行为准则文件路径且文件存在、检查 PR 模板与贡献指南的一致性、按语言检测（中英文分规则），以及输出仓库健康度评分。

## 参考资料

- [GitHub Docs: Setting guidelines for repository contributors](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/setting-guidelines-for-repository-contributors)
- [Open Source Guides: How to Contribute to Open Source](https://opensource.guide/how-to-contribute/)
- [Contributor Covenant](https://www.contributor-covenant.org/)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
