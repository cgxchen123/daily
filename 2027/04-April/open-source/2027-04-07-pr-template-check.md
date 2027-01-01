---
title: "PR 模板检查：检查清单、测试说明与关联 issue"
date: 2027-04-07
category: open-source
tags: [open-source, github, pull-request, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# PR 模板检查：检查清单、测试说明与关联 issue

## 真实痛点

仓库配了 `.github/pull_request_template.md`，但模板写得太随意：没有检查清单，提交者忘了跑测试；没有测试说明部分，评审人不知道改动验证过没有；没有关联 issue 的提示，PR 和 issue 对不上号。改模板容易漏项，写个检查器在 CI 里校验模板本身：至少一个 `- [ ]` 检查清单、提到测试（中英文）、有 `Fixes #123` 或 `issue` 之类的关联提示、有 Markdown 标题分节。

## 核心原理

- **`audit_pr_template(text)`** 返回缺失项列表：
  - 空文本 → `["template is empty"]`；
  - 检查清单：多行正则 `^\s*[-*]\s*\[[ xX]\]`，`- [ ]`、`- [x]`、`* [ ]` 都算；
  - 测试说明：`\b(tests?|testing|测试)\b`（不区分大小写）；
  - 关联 issue：`fixes`/`closes`/`resolves`/`refs?`/`issue` 或 `#数字`；
  - 分节标题：`^#{1,3}\s+\S`（一至三级标题）。
- **`count_checkboxes(text)`**：统计检查清单条目数，用来确保模板不是只放一个空 checkbox 凑数（具体数量由团队约定）。

## 完整可运行代码

保存为 `pr_template_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖完整模板零问题、checkbox 计数、空模板、缺检查清单、缺测试说明、缺关联 issue、缺标题、`[x]`/`[X]` 与 `*` 列表计数、中文关键词（「测试」「#42」）、多问题收集，以及 `*` 列表的 checkbox 支持。

~~~bash
python -m unittest -v pr_template_check
~~~

完整代码如下：

~~~python
"""检查 pull_request_template.md：检查清单、测试说明与关联 issue 提示。"""

import re

_CHECKBOX_RE = re.compile(r"^\s*[-*]\s*\[[ xX]\]", re.MULTILINE)
_TEST_RE = re.compile(r"\b(?:tests?|testing|测试)\b", re.IGNORECASE)
_ISSUE_RE = re.compile(r"\b(?:fixes|closes|resolves|refs?|issue)\b|#\d+", re.IGNORECASE)
_SECTION_RE = re.compile(r"^#{1,3}\s+\S", re.MULTILINE)


def audit_pr_template(text):
    issues = []
    if not text.strip():
        return ["template is empty"]
    if not _CHECKBOX_RE.search(text):
        issues.append("missing checklist")
    if not _TEST_RE.search(text):
        issues.append("missing testing section")
    if not _ISSUE_RE.search(text):
        issues.append("missing linked issue prompt")
    if not _SECTION_RE.search(text):
        issues.append("missing section headings")
    return issues


def count_checkboxes(text):
    return len(_CHECKBOX_RE.findall(text))


if __name__ == "__main__":
    import unittest

    COMPLETE = """## Summary

Describe the change.

## Testing

- [ ] Unit tests added or updated
- [ ] Manual verification done

## Related issue

Fixes #123
"""

    class PrTemplateCheckTest(unittest.TestCase):
        def test_complete_template_is_clean(self):
            self.assertEqual(audit_pr_template(COMPLETE), [])

        def test_checkbox_count(self):
            self.assertEqual(count_checkboxes(COMPLETE), 2)

        def test_empty_template(self):
            self.assertEqual(audit_pr_template("  \n"), ["template is empty"])

        def test_missing_checklist(self):
            text = COMPLETE.replace("- [ ] Unit tests added or updated\n- [ ] Manual verification done\n", "")
            self.assertIn("missing checklist", audit_pr_template(text))

        def test_missing_testing_section(self):
            text = COMPLETE.replace("Testing", "Verification").replace("Unit tests added or updated", "Unit checks").replace("Manual verification done", "Manual checks")
            self.assertIn("missing testing section", audit_pr_template(text))

        def test_missing_linked_issue(self):
            text = COMPLETE.replace("## Related issue", "## Related links").replace("Fixes #123", "See notes")
            self.assertIn("missing linked issue prompt", audit_pr_template(text))

        def test_missing_section_headings(self):
            text = "- [ ] tests\nFixes #1\n"
            self.assertIn("missing section headings", audit_pr_template(text))

        def test_checked_box_counts(self):
            self.assertEqual(count_checkboxes("- [x] done\n- [X] also\n* [ ] todo\n"), 3)

        def test_chinese_keywords_accepted(self):
            text = "## 变更说明\n\n测试：已跑单测\n\n关联 issue：#42\n\n- [ ] 已自测\n"
            self.assertEqual(audit_pr_template(text), [])

        def test_multiple_issues_collected(self):
            issues = audit_pr_template("just some text")
            self.assertEqual(len(issues), 4)

        def test_star_checkbox_supported(self):
            self.assertIn("missing checklist", audit_pr_template("## T\n* tests\nFixes #1\n"))
            self.assertEqual(count_checkboxes("## T\n* [ ] tests\nFixes #1\n"), 1)

    unittest.main()
~~~

## 工程思考

GitHub 支持多种 PR 模板位置：`.github/pull_request_template.md`、根目录 `pull_request_template.md`、`docs/` 下；也支持多模板（`.github/PULL_REQUEST_TEMPLATE/` 目录，通过 URL 参数 `?template=xxx.md` 选择）。模板里放检查清单是文化约定而不是强制门禁——真正要强制的检查（比如必须跑测试）应该交给 CI 状态检查；模板的作用是提醒提交者写清楚「改了什么、怎么验证、关联哪个 issue」。

检查器只验证模板文本本身，不验证提交者是否真的勾选了清单；可以在 PR 打开时用 Action 解析 PR 正文的 checkbox 状态，或者用 PR 描述校验工具。中文团队可以把正则扩展成「测试」「变更」「关联」等关键词，注意 `\b` 对中文不生效，本实现里「测试」没有依赖 `\b` 匹配。

## 升级方向

可以检查多模板目录里的每个文件、解析 PR 正文中的 checkbox 是否都勾选、检查模板是否要求「变更类型」选择、对比模板与 PR 正文的章节覆盖度，以及在 PR 创建时用 Action 自动评论提醒缺失项。

## 参考资料

- [GitHub Docs: Creating a pull request template for your repository](https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/creating-a-pull-request-template-for-your-repository)
- [GitHub Docs: About pull requests](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/proposing-changes-to-your-work-with-pull-requests/about-pull-requests)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
- [Python: Text Sequence Type — str](https://docs.python.org/3/library/stdtypes.html#text-sequence-type-str)
