---
title: "发布前先审一遍 pyproject.toml：用 tomllib 检查必填字段与常见遗漏"
date: 2027-01-21
category: open-source
tags: [open-source, pyproject, packaging, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 发布前先审一遍 pyproject.toml：用 tomllib 检查必填字段与常见遗漏

## 真实痛点

Python 包发布到 PyPI 后才发现：`readme` 没配，项目页面空白；`requires-python` 没写，pip 不知道该装哪个版本；`license` 同时写了 `text` 和 `file`，构建工具直接报错；`classifiers` 里没有 Python 版本，搜索和筛选都找不到；`requires-python = "3.11"` 写成裸版本号，结果只有 3.11.0 能装。这些都能在本地用 `tomllib` 解析 `pyproject.toml` 提前检查出来，不需要装任何第三方库。

## 核心原理

- **`load_project(text)`**：用 Python 3.11 标准库 `tomllib.loads()` 解析 TOML，取 `[project]` 表；没有这个表抛 `ValueError`。
- **`audit_pyproject(text)`** 返回 `(severity, code, message)` 列表：
  - 必填字段 `name`、`version`、`description`、`readme`、`requires-python` 缺失 → `high` / `missing_field`；如果字段名在 `dynamic` 列表里（例如版本由构建后端生成），不要求静态值；
  - 推荐字段 `license`、`authors`、`urls`、`classifiers`、`keywords` 缺失 → `low` / `missing_recommended`；
  - `license` 同时写了 `text` 和 `file` → `high` / `license_conflict`；
  - `dependencies` 不是列表 → `high` / `invalid_dependencies`；
  - `requires-python` 不含 `>`、`<`、`=`、`~` 中任何符号（如裸写 `"3.11"`）→ `medium` / `invalid_requires_python`；
  - `classifiers` 里没有 `Programming Language :: Python ::` 开头项 → `low` / `missing_python_classifiers`。
- **`license = "MIT"` 字符串形式**：PEP 639 推荐用 SPDX 表达式字符串，`audit_pyproject` 不报问题。

## 完整可运行代码

保存为 `pyproject_audit.py`，要求 Python 3.11+，只使用标准库。测试覆盖完整配置零问题、必填缺失为 high、`dynamic` 版本放行、推荐字段缺失为 low、`license` 冲突、字符串许可证通过、`dependencies` 类型错误、可疑 `requires-python`、缺 Python classifiers，以及缺 `[project]` 表报错。

~~~bash
python -m unittest -v pyproject_audit
~~~

完整代码如下：

~~~python
"""pyproject.toml 元数据审计：检查 [project] 必填字段与常见遗漏。"""

import tomllib

REQUIRED_FIELDS = ("name", "version", "description", "readme", "requires-python")
RECOMMENDED_FIELDS = ("license", "authors", "urls", "classifiers", "keywords")


def load_project(text):
    data = tomllib.loads(text)
    project = data.get("project")
    if not isinstance(project, dict):
        raise ValueError("missing [project] table")
    return project


def audit_pyproject(text):
    findings = []
    project = load_project(text)
    dynamic = set(project.get("dynamic", []))
    for field in REQUIRED_FIELDS:
        if field in dynamic:
            continue
        if not project.get(field):
            findings.append(("high", "missing_field", f"project.{field} is required"))
    for field in RECOMMENDED_FIELDS:
        if field not in project:
            findings.append(("low", "missing_recommended", f"project.{field} is not set"))
    license_value = project.get("license")
    if isinstance(license_value, dict) and "text" in license_value and "file" in license_value:
        findings.append(
            ("high", "license_conflict", "license must set either text or file, not both")
        )
    if "dependencies" in project and not isinstance(project["dependencies"], list):
        findings.append(
            ("high", "invalid_dependencies", "project.dependencies must be a list")
        )
    requires_python = project.get("requires-python")
    if (
        isinstance(requires_python, str)
        and requires_python.strip()
        and not any(symbol in requires_python for symbol in (">", "<", "=", "~"))
    ):
        findings.append(
            ("medium", "invalid_requires_python", f"suspicious requires-python: {requires_python!r}")
        )
    classifiers = project.get("classifiers", [])
    if isinstance(classifiers, list) and not any(
        item.startswith("Programming Language :: Python ::") for item in classifiers
    ):
        findings.append(
            ("low", "missing_python_classifiers", "no Python version classifiers")
        )
    return findings


if __name__ == "__main__":
    import unittest

    VALID = """
[project]
name = "demo"
version = "0.1.0"
description = "Demo package"
readme = "README.md"
requires-python = ">=3.11"
license = "MIT"
authors = [{ name = "Demo" }]
urls = { Homepage = "https://example.com" }
classifiers = ["Programming Language :: Python :: 3.11"]
keywords = ["demo"]
"""

    class PyprojectAuditTest(unittest.TestCase):
        def test_valid_pyproject_has_no_findings(self):
            self.assertEqual(audit_pyproject(VALID), [])

        def test_missing_required_fields_are_high(self):
            findings = audit_pyproject('[project]\nname = "demo"\n')
            missing = [f for f in findings if f[1] == "missing_field"]
            self.assertEqual(len(missing), 4)
            self.assertTrue(all(severity == "high" for severity, _, _ in missing))

        def test_dynamic_version_is_allowed(self):
            text = """
[project]
name = "demo"
dynamic = ["version"]
description = "Demo"
readme = "README.md"
requires-python = ">=3.11"
"""
            codes = [code for _, code, _ in audit_pyproject(text)]
            self.assertNotIn("missing_field", codes)

        def test_missing_recommended_fields_are_low(self):
            text = """
[project]
name = "demo"
version = "0.1.0"
description = "Demo"
readme = "README.md"
requires-python = ">=3.11"
"""
            findings = audit_pyproject(text)
            recommended = [f for f in findings if f[1] == "missing_recommended"]
            self.assertEqual(len(recommended), 5)
            self.assertTrue(all(severity == "low" for severity, _, _ in recommended))
            self.assertIn("missing_python_classifiers", [f[1] for f in findings])

        def test_license_dict_with_text_and_file_is_high(self):
            text = '[project]\nname = "d"\nlicense = { text = "MIT", file = "LICENSE" }\n'
            findings = audit_pyproject(text)
            self.assertIn(("high", "license_conflict"), [(s, c) for s, c, _ in findings])

        def test_license_string_is_accepted(self):
            findings = audit_pyproject(VALID)
            self.assertEqual(findings, [])

        def test_invalid_dependencies_type_is_high(self):
            text = '[project]\nname = "d"\ndependencies = "requests"\n'
            findings = audit_pyproject(text)
            self.assertIn(("high", "invalid_dependencies"), [(s, c) for s, c, _ in findings])

        def test_invalid_requires_python_flagged(self):
            bad = audit_pyproject('[project]\nname = "d"\nrequires-python = "3.11"\n')
            self.assertIn(
                ("medium", "invalid_requires_python"), [(s, c) for s, c, _ in bad]
            )
            good = audit_pyproject('[project]\nname = "d"\nrequires-python = ">=3.11"\n')
            self.assertNotIn(
                "invalid_requires_python", [code for _, code, _ in good]
            )

        def test_missing_python_classifiers_flagged(self):
            text = '[project]\nname = "d"\nclassifiers = ["License :: OSI Approved :: MIT License"]\n'
            findings = audit_pyproject(text)
            self.assertIn(
                ("low", "missing_python_classifiers"), [(s, c) for s, c, _ in findings]
            )

        def test_missing_project_table_raises(self):
            with self.assertRaises(ValueError):
                audit_pyproject("[tool.ruff]\nline-length = 100\n")

    unittest.main()
~~~

## 工程思考

`requires-python = "3.11"` 是典型的坑：PEP 440 里裸版本号等价于精确匹配，`>=3.11` 才能覆盖 3.11 的所有补丁版本和更高版本，所以审计器把它标成 `medium`。`dynamic = ["version"]` 常见于用 `setuptools-scm` 从 Git 标签生成版本的项目，必填检查会跳过它；但发布前最好还是核对构建出的 wheel 里版本号是否正确（前面写过 tag、清单与 CHANGELOG 版本一致性检查）。

把 `audit_pyproject()` 接进发布前检查：`high` 级别直接失败，`low` 级别只提示不挡发布。`tomllib` 是 Python 3.11 标准库，读配置不需要额外依赖，也不执行任何代码——比用 `eval` 或第三方库解析 TOML 安全。

## 升级方向

可以检查 `[project.optional-dependencies]` 与 `[project.scripts]` 入口、URL 格式、README 文件是否存在、classifiers 与 `requires-python` 是否一致、许可证与 license classifier 是否一致，以及 `[build-system]` 配置是否完整。

## 参考资料

- [Python Packaging User Guide: Writing your pyproject.toml](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/)
- [PEP 621: Storing project metadata in pyproject.toml](https://peps.python.org/pep-0621/)
- [PEP 639: Improving License Clarity with Better Package Metadata](https://peps.python.org/pep-0639/)
- [Python tomllib](https://docs.python.org/3/library/tomllib.html)
