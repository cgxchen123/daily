---
title: "行为准则别留占位符：CODE_OF_CONDUCT.md 检查"
date: 2027-04-20
category: open-source
tags: [open-source, governance, code-of-conduct, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 行为准则别留占位符：CODE_OF_CONDUCT.md 检查

## 真实痛点

不少开源仓库从 Contributor Covenant 模板复制了 `CODE_OF_CONDUCT.md`，却忘了把 `[INSERT CONTACT METHOD]` 换成真实邮箱——读者想举报违规行为，发现根本没有渠道。还有的仓库写了准则却没写执行部分，或者版本号缺失、引用了早已过时的 1.0 版。写一个检查器：确认文件存在、识别 Contributor Covenant 版本、找出遗留占位符、检查联系邮箱和执行章节，输出可读的问题列表。

## 核心原理

- **`detect_covenant_version(text)`**：先匹配 URL 形式 `contributor-covenant.org/version/2/1/`（拼成 `2.1`），再匹配文本形式 `Contributor Covenant ... version 2.1`（大小写不敏感、允许 `v` 前缀）；都匹配不到返回 `None`。
- **`check_code_of_conduct(text)`**：
  - 文本为 `None`、空串或全空白：返回 `present=False`、`ok=False`、`issues=["CODE_OF_CONDUCT.md is missing or empty"]`；
  - 不含 `Contributor Covenant`：报 `does not reference Contributor Covenant`；
  - 提到 Covenant 但没有版本号：报 `Contributor Covenant version not stated`；
  - 版本不在支持的 `{2.1, 2.0, 1.4}` 里：报 `unsupported Contributor Covenant version: X`；
  - 文本（转小写后）包含占位符 `[insert contact method]`、`insert contact method`、`your-email@example.com`、`replace-with-contact` 中任意一个：逐个报 `placeholder text left in: ...`；
  - 找不到任何邮箱（正则 `[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}`）：报 `no contact email found`；
  - 既没有 `enforcement` 也没有 `consequences` 关键词：报 `no enforcement section found`；
  - 返回 `{"present", "ok", "covenant_version", "issues"}`，`ok` 为问题列表为空。

## 完整可运行代码

保存为 `code_of_conduct_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖合规 2.1 文本通过、空值与空白文本、未引用 Covenant、缺版本号、从 URL 与文本两种形式识别版本、不支持的版本、占位符联系方式、示例邮箱占位符、缺邮箱、缺执行章节、`consequences` 可替代执行章节、2.0 版本支持、多问题同时报告、版本识别大小写不敏感、无版本返回 `None`，以及带子域邮箱的正常识别。

~~~bash
python -m unittest -v code_of_conduct_check
~~~

完整代码如下：

~~~python
"""Audit a CODE_OF_CONDUCT.md file for version, placeholders and contact info."""

from __future__ import annotations

import re

SUPPORTED_VERSIONS = frozenset({"2.1", "2.0", "1.4"})
PLACEHOLDERS = (
    "[insert contact method]",
    "insert contact method",
    "your-email@example.com",
    "replace-with-contact",
)
CONTACT_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
VERSION_IN_URL = re.compile(r"contributor-covenant\.org/version/(\d)/(\d)", re.IGNORECASE)
VERSION_IN_TEXT = re.compile(
    r"contributor covenant[^\n]{0,120}?version\s+v?(\d+\.\d+)", re.IGNORECASE
)


def detect_covenant_version(text: str) -> str | None:
    match = VERSION_IN_URL.search(text)
    if match:
        return f"{match.group(1)}.{match.group(2)}"
    match = VERSION_IN_TEXT.search(text)
    if match:
        return match.group(1)
    return None


def check_code_of_conduct(text: str | None) -> dict:
    if not text or not text.strip():
        return {
            "present": False,
            "ok": False,
            "covenant_version": None,
            "issues": ["CODE_OF_CONDUCT.md is missing or empty"],
        }
    lower = text.lower()
    issues: list[str] = []
    version = detect_covenant_version(text)
    if "contributor covenant" not in lower:
        issues.append("does not reference Contributor Covenant")
    elif version is None:
        issues.append("Contributor Covenant version not stated")
    elif version not in SUPPORTED_VERSIONS:
        issues.append(f"unsupported Contributor Covenant version: {version}")
    for placeholder in PLACEHOLDERS:
        if placeholder in lower:
            issues.append(f"placeholder text left in: {placeholder}")
    if not CONTACT_RE.search(text):
        issues.append("no contact email found")
    if "enforcement" not in lower and "consequences" not in lower:
        issues.append("no enforcement section found")
    return {
        "present": True,
        "ok": not issues,
        "covenant_version": version,
        "issues": issues,
    }


if __name__ == "__main__":
    import unittest

    GOOD = """# Contributor Covenant Code of Conduct

## Our Pledge

We as members pledge to make participation a harassment-free experience.

## Enforcement

Instances of abusive behavior may be reported to conduct@example.org.

## Attribution

This Code of Conduct is adapted from the Contributor Covenant, version 2.1.
https://www.contributor-covenant.org/version/2/1/code_of_conduct/
"""

    class CodeOfConductCheckTests(unittest.TestCase):
        def test_good_covenant_21_passes(self):
            result = check_code_of_conduct(GOOD)
            self.assertTrue(result["ok"])
            self.assertTrue(result["present"])
            self.assertEqual(result["covenant_version"], "2.1")
            self.assertEqual(result["issues"], [])

        def test_none_text_is_missing(self):
            result = check_code_of_conduct(None)
            self.assertFalse(result["present"])
            self.assertFalse(result["ok"])
            self.assertEqual(result["issues"], ["CODE_OF_CONDUCT.md is missing or empty"])

        def test_blank_text_is_missing(self):
            result = check_code_of_conduct("   \n\t\n")
            self.assertFalse(result["present"])

        def test_text_without_covenant_reference(self):
            result = check_code_of_conduct("Be nice to each other. Report issues to abuse@example.org. Enforcement: ban.")
            self.assertFalse(result["ok"])
            self.assertIn("does not reference Contributor Covenant", result["issues"])

        def test_covenant_without_version(self):
            text = "Contributor Covenant\nEnforcement: report to abuse@example.org\n"
            result = check_code_of_conduct(text)
            self.assertEqual(result["covenant_version"], None)
            self.assertIn("Contributor Covenant version not stated", result["issues"])

        def test_version_from_url(self):
            self.assertEqual(detect_covenant_version("https://www.contributor-covenant.org/version/2/1/code_of_conduct/"), "2.1")
            self.assertEqual(detect_covenant_version("https://www.contributor-covenant.org/version/2/0/code_of_conduct.html"), "2.0")

        def test_unsupported_version(self):
            text = "Contributor Covenant, version 1.0\nEnforcement: contact abuse@example.org\n"
            result = check_code_of_conduct(text)
            self.assertIn("unsupported Contributor Covenant version: 1.0", result["issues"])

        def test_placeholder_contact_is_flagged(self):
            text = GOOD.replace("conduct@example.org", "[INSERT CONTACT METHOD]")
            result = check_code_of_conduct(text)
            self.assertIn("placeholder text left in: [insert contact method]", result["issues"])
            self.assertIn("no contact email found", result["issues"])

        def test_example_email_placeholder_flagged(self):
            text = GOOD.replace("conduct@example.org", "your-email@example.com")
            result = check_code_of_conduct(text)
            self.assertTrue(any("placeholder text left in" in issue for issue in result["issues"]))

        def test_missing_contact_email(self):
            text = GOOD.replace("conduct@example.org", "the project maintainers")
            result = check_code_of_conduct(text)
            self.assertIn("no contact email found", result["issues"])

        def test_missing_enforcement_section(self):
            text = GOOD.replace("Enforcement", "Reporting").replace("consequences", "outcomes")
            result = check_code_of_conduct(text)
            self.assertIn("no enforcement section found", result["issues"])

        def test_consequences_counts_as_enforcement(self):
            text = (
                "Contributor Covenant version 2.1\n"
                "Report to team@example.org. Violations have consequences.\n"
            )
            result = check_code_of_conduct(text)
            self.assertTrue(result["ok"], result["issues"])

        def test_version_20_is_supported(self):
            text = (
                "This Code of Conduct is adapted from the Contributor Covenant, version 2.0.\n"
                "Enforcement: report to conduct@example.org\n"
            )
            result = check_code_of_conduct(text)
            self.assertEqual(result["covenant_version"], "2.0")
            self.assertTrue(result["ok"])

        def test_multiple_issues_reported_together(self):
            result = check_code_of_conduct("Contributor Covenant\n")
            self.assertGreaterEqual(len(result["issues"]), 3)
            self.assertFalse(result["ok"])

        def test_detect_version_case_insensitive(self):
            self.assertEqual(detect_covenant_version("CONTRIBUTOR COVENANT, VERSION 2.1"), "2.1")

        def test_detect_version_none_when_absent(self):
            self.assertIsNone(detect_covenant_version("no covenant here"))

        def test_contact_email_pattern(self):
            result = check_code_of_conduct(GOOD.replace("conduct@example.org", "coc@sub.example.org"))
            self.assertTrue(result["ok"], result["issues"])

    unittest.main()
~~~

## 工程思考

检查器适合放在仓库治理巡检脚本或 CI 里，对 `CODE_OF_CONDUCT.md` 的存在性和内容做守门。Contributor Covenant 2.1 是目前主流版本，官方提供多种语言译本，引用时最好附上版本号与链接。联系方式建议用团队邮箱或专用别名（如 `conduct@your-project.org`），而不是某个人的私人邮箱，避免维护者变动后渠道失效。

需要注意这个检查只是文本启发式：它不能判断准则是否真的被执行，只能挡住「模板没改完就发布」这类低级遗漏。`ok=False` 时输出 `issues` 列表，逐条修完再合并。

## 升级方向

可以支持更多行为准则模板（Citizen Code of Conduct 等）、检查多语言版本是否齐全、校验联系邮箱域名与项目主页一致、把结果接入 `check_repository` 风格的批量巡检，以及输出 Markdown 格式的审计报告。

## 参考资料

- [Contributor Covenant](https://www.contributor-covenant.org/)
- [Contributor Covenant 2.1](https://www.contributor-covenant.org/version/2/1/code_of_conduct/)
- [GitHub Docs: Adding a code of conduct to your project](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/adding-a-code-of-conduct-to-your-project)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
