---
title: "Issue 模板校验：frontmatter 字段与表单结构"
date: 2027-03-16
category: open-source
tags: [open-source, github, issue-template, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# Issue 模板校验：frontmatter 字段与表单结构

## 真实痛点

仓库配了 `.github/ISSUE_TEMPLATE/bug_report.yml` 表单，但用户点「New issue」时模板没出现在列表里——多半是 frontmatter 少了 `name` 或 `about`，或者 `---` 没闭合；表单字段 `id` 重复、缺 `label`、`type` 拼错，GitHub 会直接忽略整份模板。改完模板不想每次手动点一遍验证，写个检查器：解析 frontmatter 的 `name`/`about`/`labels`，扫描 body 里的 `- type:` 字段块，校验类型白名单、`id` 唯一性、`label` 必填与 `markdown` 字段的豁免。

## 核心原理

- **`parse_frontmatter(text)`**：要求第一行是 `---`，向下找闭合 `---`（找不到抛错）；中间每行按 `key: value` 解析（跳过空行与 `#` 注释），值去掉首尾引号；没有冒号的行抛 `invalid frontmatter line`。
- **`parse_body_fields(text)`**：逐行扫描，遇到 `- type: xxx` 开始一个新字段，记录 `type`；后续行若以 `id:`、`label:`、`required:` 开头就填入当前字段（`required: true` 记为 `True`，其余为 `False`）。这样不用完整 YAML 解析器也能拿到表单结构。
- **`audit_template(text)`** 返回问题列表：
  - frontmatter 缺 `name` 报 `missing template name`；
  - `about` 与 `description` 都没有报 `missing template about/description`；
  - body 没有任何字段报 `no body fields defined`；
  - 字段 `type` 不在 `input`、`textarea`、`dropdown`、`checkboxes`、`markdown` 中报 `unknown type`；
  - `markdown` 字段不需要 `id` 和 `label`，跳过后续检查；
  - 其他字段缺 `id`、`id` 重复、缺 `label` 各自报错并带上字段序号。

## 完整可运行代码

保存为 `issue_template_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖 frontmatter 解析、缺开/闭分隔符、非法行、合法模板零问题、缺 name、缺 about、`description` 可替代 about、无字段、未知类型、缺 id、重复 id、缺 label、`markdown` 豁免、`required` 解析与字段顺序。

~~~bash
python -m unittest -v issue_template_check
~~~

完整代码如下：

~~~python
"""校验 GitHub Issue 模板（YAML 表单）的 frontmatter 与字段结构。"""

import re

_KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*):\s*(.*)$")
_FIELD_TYPES = {"input", "textarea", "dropdown", "checkboxes", "markdown"}


def parse_frontmatter(text):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("missing frontmatter opening '---'")
    try:
        end = next(index for index in range(1, len(lines)) if lines[index].strip() == "---")
    except StopIteration as error:
        raise ValueError("missing frontmatter closing '---'") from error
    data = {}
    for line in lines[1:end]:
        if not line.strip() or line.strip().startswith("#"):
            continue
        match = _KEY_RE.match(line.strip())
        if not match:
            raise ValueError(f"invalid frontmatter line: {line!r}")
        data[match.group(1)] = match.group(2).strip().strip("\"'")
    return data


def parse_body_fields(text):
    fields = []
    current = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("- type:"):
            if current is not None:
                fields.append(current)
            current = {
                "type": stripped.split(":", 1)[1].strip(),
                "id": None,
                "label": None,
                "required": False,
            }
        elif current is not None:
            if stripped.startswith("id:"):
                current["id"] = stripped.split(":", 1)[1].strip()
            elif stripped.startswith("label:"):
                current["label"] = stripped.split(":", 1)[1].strip()
            elif stripped.startswith("required:"):
                current["required"] = stripped.split(":", 1)[1].strip().lower() == "true"
    if current is not None:
        fields.append(current)
    return fields


def audit_template(text):
    try:
        front = parse_frontmatter(text)
    except ValueError as error:
        return [str(error)]
    issues = []
    if not front.get("name"):
        issues.append("missing template name")
    if not (front.get("about") or front.get("description")):
        issues.append("missing template about/description")
    fields = parse_body_fields(text)
    if not fields:
        issues.append("no body fields defined")
    ids = []
    for index, field in enumerate(fields, start=1):
        if field["type"] not in _FIELD_TYPES:
            issues.append(f"field {index}: unknown type {field['type']!r}")
        if field["type"] == "markdown":
            continue
        if not field["id"]:
            issues.append(f"field {index}: missing id")
        else:
            if field["id"] in ids:
                issues.append(f"field {index}: duplicate id {field['id']!r}")
            ids.append(field["id"])
        if not field["label"]:
            issues.append(f"field {index}: missing label")
    return issues


if __name__ == "__main__":
    import unittest

    BUG_REPORT = """---
name: Bug report
about: Report something that is broken
labels: bug
---

### What happened?

- type: textarea
  id: what-happened
  attributes:
    label: What happened?
    placeholder: Describe the bug
  validations:
    required: true

- type: input
  id: version
  attributes:
    label: Version

- type: markdown
  attributes:
    value: Thanks for reporting!
"""

    class IssueTemplateCheckTest(unittest.TestCase):
        def test_parse_frontmatter(self):
            front = parse_frontmatter(BUG_REPORT)
            self.assertEqual(front["name"], "Bug report")
            self.assertEqual(front["about"], "Report something that is broken")
            self.assertEqual(front["labels"], "bug")

        def test_frontmatter_requires_delimiters(self):
            with self.assertRaises(ValueError):
                parse_frontmatter("name: Bug report\n---\n")
            with self.assertRaises(ValueError):
                parse_frontmatter("---\nname: Bug report\n")

        def test_frontmatter_rejects_invalid_line(self):
            with self.assertRaises(ValueError):
                parse_frontmatter("---\nnot a key value line\n---\n")

        def test_valid_template_clean(self):
            self.assertEqual(audit_template(BUG_REPORT), [])

        def test_missing_name(self):
            text = "---\nabout: x\n---\n- type: input\n  id: a\n  attributes:\n    label: A\n"
            self.assertIn("missing template name", audit_template(text))

        def test_missing_about(self):
            text = "---\nname: Bug\n---\n- type: input\n  id: a\n  attributes:\n    label: A\n"
            self.assertIn("missing template about/description", audit_template(text))

        def test_description_counts_as_about(self):
            text = "---\nname: Bug\ndescription: x\n---\n- type: input\n  id: a\n  attributes:\n    label: A\n"
            self.assertEqual(audit_template(text), [])

        def test_no_body_fields(self):
            text = "---\nname: Bug\nabout: x\n---\n"
            self.assertEqual(audit_template(text), ["no body fields defined"])

        def test_unknown_field_type(self):
            text = "---\nname: Bug\nabout: x\n---\n- type: slider\n  id: a\n  attributes:\n    label: A\n"
            self.assertIn("field 1: unknown type 'slider'", audit_template(text))

        def test_missing_id(self):
            text = "---\nname: Bug\nabout: x\n---\n- type: input\n  attributes:\n    label: A\n"
            self.assertIn("field 1: missing id", audit_template(text))

        def test_duplicate_id(self):
            text = (
                "---\nname: Bug\nabout: x\n---\n"
                "- type: input\n  id: a\n  attributes:\n    label: A\n"
                "- type: input\n  id: a\n  attributes:\n    label: B\n"
            )
            self.assertIn("field 2: duplicate id 'a'", audit_template(text))

        def test_missing_label(self):
            text = "---\nname: Bug\nabout: x\n---\n- type: input\n  id: a\n"
            self.assertIn("field 1: missing label", audit_template(text))

        def test_markdown_field_skips_id_and_label(self):
            text = "---\nname: Bug\nabout: x\n---\n- type: markdown\n  attributes:\n    value: hello\n"
            self.assertEqual(audit_template(text), [])

        def test_required_flag_parsed(self):
            fields = parse_body_fields(BUG_REPORT)
            self.assertTrue(fields[0]["required"])
            self.assertFalse(fields[1]["required"])
            self.assertEqual(fields[0]["id"], "what-happened")

        def test_fields_parsed_in_order(self):
            fields = parse_body_fields(BUG_REPORT)
            self.assertEqual([field["type"] for field in fields], ["textarea", "input", "markdown"])

    unittest.main()
~~~

## 工程思考

真正的 YAML 解析应该用 `PyYAML`，但 Issue 表单的 frontmatter 很规整（`name`、`about`、`labels`、`title`、`assignees` 都是简单字符串），手写解析足够且零依赖；body 是嵌套的 YAML 列表，完整解析需要 YAML 库，这里只抽取 `type`/`id`/`label`/`required` 四个关键字段做结构检查。注意 `labels` 的值在真实模板里可能是逗号分隔字符串，也可能是 YAML 列表（`labels: [bug, triage]`），本解析器把整行当字符串保存，只检查非空不检查具体值。

CI 里可以遍历 `.github/ISSUE_TEMPLATE/*.yml` 跑 `audit_template`，也可以在添加新模板的 PR 里做一次检查。`config.yml`（选择模板页面的配置）不是表单，格式不同（`blank_issues_enabled`、`contact_links`），不应该喂给这个检查器。

## 升级方向

可以支持 `labels` 列表解析、校验 `dropdown` 的 `options` 非空、检查 `validations.required` 只在 input/textarea/dropdown/checkboxes 上出现、检查 `id` 只含小写字母与连字符，以及接入 `config.yml` 的 `contact_links` 检查。

## 参考资料

- [GitHub Docs: Syntax for issue forms](https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-issue-forms)
- [GitHub Docs: Configuring issue templates for your repository](https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/configuring-issue-templates-for-your-repository)
- [YAML 1.2.2 Specification](https://yaml.org/spec/1.2.2/)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
