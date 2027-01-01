---
title: "SECURITY.md 检查：支持版本、报告渠道与响应时限"
date: 2027-04-01
category: open-source
tags: [open-source, security-policy, github, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# SECURITY.md 检查：支持版本、报告渠道与响应时限

## 真实痛点

仓库里放了一份 `SECURITY.md`，但内容只有一句「发现漏洞请联系我们」——没有说明哪些版本还在支持、没有给私密报告渠道（邮箱或 GitHub Security Advisories）、没有承诺多久响应、也没提醒「不要在公开 issue 里报漏洞」。GitHub 的 Security 页面会展示安全策略，但不会检查内容完整性。写个检查器：解析 Markdown，确认四件事——支持版本表（`| Version |` 或 `| 版本 |` 表头）、私密渠道（邮箱或 advisories 链接）、响应时限（`within N days`）、公开 issue 警告，并提取承诺的响应天数。

## 核心原理

- **`audit_security_policy(text)`** 返回缺失项列表：
  - 空文本 → `["policy is empty"]`；
  - 支持版本表：匹配行首 `| Version |` 或 `| 版本 |`（不区分大小写、多行模式）；
  - 报告渠道：任意邮箱地址，或 `github.com/<owner>/<repo>/security/advisories` 链接；
  - 响应时限：`within <N> days` 或 `within <N> business days`；
  - 公开 issue 警告：`do not`/`don't`/`avoid`/`不要`/`请勿` 后跟 `public`/`公开` 与 `issue` 的提示句。
  - 四项独立检查，缺哪项报哪项。
- **`response_days(text)`**：从响应时限句子中提取整数天数（支持 business days），没有承诺返回 `None`。

## 完整可运行代码

保存为 `security_policy_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖完整策略零问题、空文本、缺版本表、中文版本表头、缺报告渠道、仅邮箱、仅 advisories 链接、缺响应时限、缺公开 issue 警告、`response_days` 普通/工作日/缺失，以及四个问题同时收集。

~~~bash
python -m unittest -v security_policy_check
~~~

完整代码如下：

~~~python
"""检查 SECURITY.md 安全策略：支持版本表、报告渠道、响应时限与公开 issue 提示。"""

import re

_VERSION_TABLE_RE = re.compile(r"^\|\s*(?:version|版本)\s*\|", re.IGNORECASE | re.MULTILINE)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_ADVISORY_RE = re.compile(r"github\.com/[^\s)]+/security/advisories", re.IGNORECASE)
_DAYS_RE = re.compile(r"within\s+(\d+)\s+(?:business\s+)?days", re.IGNORECASE)
_NO_PUBLIC_ISSUE_RE = re.compile(
    r"(?:do not|don't|avoid|不要|请勿)[^\n]{0,60}(?:public|公开)[^\n]{0,30}issue",
    re.IGNORECASE,
)


def audit_security_policy(text):
    issues = []
    if not text.strip():
        return ["policy is empty"]
    if not _VERSION_TABLE_RE.search(text):
        issues.append("missing supported versions table")
    if not (_EMAIL_RE.search(text) or _ADVISORY_RE.search(text)):
        issues.append("missing private reporting channel")
    if not _DAYS_RE.search(text):
        issues.append("missing response time commitment")
    if not _NO_PUBLIC_ISSUE_RE.search(text):
        issues.append("missing warning against public issue reports")
    return issues


def response_days(text):
    match = _DAYS_RE.search(text)
    if not match:
        return None
    return int(match.group(1))


if __name__ == "__main__":
    import unittest

    COMPLETE = """# Security Policy

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| 2.x     | :white_check_mark: |
| 1.x     | :x:                |

## Reporting a Vulnerability

Please do not report security issues in public issues.
Email security@example.com or use https://github.com/example/repo/security/advisories/new.
We will respond within 3 days.
"""

    class SecurityPolicyCheckTest(unittest.TestCase):
        def test_complete_policy_is_clean(self):
            self.assertEqual(audit_security_policy(COMPLETE), [])

        def test_empty_policy(self):
            self.assertEqual(audit_security_policy("   \n"), ["policy is empty"])

        def test_missing_version_table(self):
            text = COMPLETE.replace("| Version | Supported          |\n| ------- | ------------------ |\n| 2.x     | :white_check_mark: |\n| 1.x     | :x:                |", "")
            self.assertIn("missing supported versions table", audit_security_policy(text))

        def test_chinese_version_header_accepted(self):
            text = COMPLETE.replace("| Version |", "| 版本 |")
            self.assertEqual(audit_security_policy(text), [])

        def test_missing_reporting_channel(self):
            text = COMPLETE.replace("Email security@example.com or use https://github.com/example/repo/security/advisories/new.", "Contact us.")
            self.assertIn("missing private reporting channel", audit_security_policy(text))

        def test_email_alone_is_enough(self):
            text = COMPLETE.replace(" or use https://github.com/example/repo/security/advisories/new", "")
            self.assertEqual(audit_security_policy(text), [])

        def test_advisory_link_alone_is_enough(self):
            text = COMPLETE.replace("Email security@example.com or use ", "")
            self.assertEqual(audit_security_policy(text), [])

        def test_missing_response_commitment(self):
            text = COMPLETE.replace("We will respond within 3 days.", "")
            self.assertIn("missing response time commitment", audit_security_policy(text))

        def test_missing_public_issue_warning(self):
            text = COMPLETE.replace("Please do not report security issues in public issues.", "")
            self.assertIn("missing warning against public issue reports", audit_security_policy(text))

        def test_response_days_plain(self):
            self.assertEqual(response_days("We will respond within 3 days."), 3)

        def test_response_days_business(self):
            self.assertEqual(response_days("We reply within 5 business days."), 5)

        def test_response_days_missing(self):
            self.assertIsNone(response_days("No commitment here."))

        def test_multiple_issues_collected(self):
            issues = audit_security_policy("# Security Policy\n\nNothing here yet.\n")
            self.assertEqual(len(issues), 4)

    unittest.main()
~~~

## 工程思考

GitHub 会从仓库根目录、`docs/` 或 `.github/` 读取 `SECURITY.md`（优先级按此顺序），内容会出现在仓库的 Security 标签页；如果仓库启用了私密漏洞报告（Private vulnerability reporting），Security 页面还会提供「Report a vulnerability」按钮，文档里可以引导用户用它。响应时限的承诺要现实：个人项目写「within 7 days」比写「24 小时」更可信，写不出来就不承诺，但 CI 检查会提醒补上。

检查器只做结构完整性，不验证邮箱是否可达、链接是否有效；真实 CI 里可以再加一次 HTTP 探测（注意别把私密邮箱暴露在公开日志里）。响应时限的正则只认英文 `within N days` 与 `business days`，中文「N 天内」可以按需扩展。

## 升级方向

可以支持中文天数表达、检查 `SECURITY.md` 位置优先级、验证 advisories 链接格式、检查是否提到 CVE/CVSS 流程、生成 GitHub Security 页面预览，以及结合 dependabot 的告警配置做整体安全审计。

## 参考资料

- [GitHub Docs: Adding a security policy to your repository](https://docs.github.com/en/code-security/getting-started/adding-a-security-policy-to-your-repository)
- [GitHub Docs: Privately reporting a security vulnerability](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)
- [GitHub Docs: About coordinated disclosure of security vulnerabilities](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/about-coordinated-disclosure-of-security-vulnerabilities)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
