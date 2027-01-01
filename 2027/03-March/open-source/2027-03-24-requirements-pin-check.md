---
title: "requirements.txt 固定版本检查：==、范围与未固定依赖"
date: 2027-03-24
category: open-source
tags: [open-source, pip, requirements, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# requirements.txt 固定版本检查：==、范围与未固定依赖

## 真实痛点

`requirements.txt` 里写了 `requests` 或 `django>=4.0`，今天构建成功、下周构建就可能因为上游发了新版本而挂掉。要可复现构建，依赖应该用 `==` 固定到具体版本；范围说明（`>=`、`~=`）适合库的 `pyproject.toml` 声明，不适合部署用的锁文件。写个检查器解析 requirements 文件：区分固定版本、范围、未固定与可忽略行（`-r`、`--index-url`、URL），报告问题行号，还能抓出重复声明的依赖。

## 核心原理

- **`parse_requirements(text)`**：逐行解析并返回 `{name, specifier, line, kind}`：
  - 空行与 `#` 注释跳过；以 `-`、`http://`、`https://`、`git+`、`file:` 开头的行标为 `skipped`（`-r`、`--index-url`、URL 依赖、本地路径）；
  - 匹配 `^名称(\[extras\])?==版本` → `pinned`，版本取 `==` 后到空白或 `;`/`#` 之前的部分（行内注释不影响）；
  - 匹配名称后跟 `>=`、`<=`、`~=`、`!=`、`>`、`<` → `range`，保留完整说明符；
  - 其余按 `[<>=!~;\s]` 切出名称 → `unpinned`（包括只有环境标记的行 `tomli; python_version < "3.11"`）。
- **`_normalize(name)`**：包名转小写并把 `_` 换成 `-`（PEP 503 归一化），用于重复检测。
- **`audit_requirements(text)`**：重复依赖报 `duplicate requirement`（给出首次出现的行号）；`range` 报 `uses a version range, not ==`；`unpinned` 报 `is not pinned`；`skipped` 不检查。

## 完整可运行代码

保存为 `requirements_pin_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖固定版本解析、extras、行内注释、范围、`~=` 兼容版本、未固定、五类跳过行、环境标记、干净文件零问题、问题行号、大小写重复，以及下划线/连字符归一化后的重复。

~~~bash
python -m unittest -v requirements_pin_check
~~~

完整代码如下：

~~~python
"""检查 requirements.txt 是否固定了依赖版本：==、范围、未固定与可忽略行。"""

import re

_PIN_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]+\])?\s*==\s*([^\s;#]+)")
_RANGE_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]+\])?\s*(?:>=|<=|~=|!=|>|<)")


def parse_requirements(text):
    entries = []
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith(("-", "http://", "https://", "git+", "file:")):
            entries.append({"name": None, "specifier": None, "line": number, "kind": "skipped"})
            continue
        pinned = _PIN_RE.match(line)
        if pinned:
            entries.append({"name": pinned.group(1), "specifier": pinned.group(2), "line": number, "kind": "pinned"})
            continue
        ranged = _RANGE_RE.match(line)
        if ranged:
            name = ranged.group(1)
            entries.append({"name": name, "specifier": line[len(name):].strip(), "line": number, "kind": "range"})
            continue
        name = re.split(r"[<>=!~;\s]", line, 1)[0]
        entries.append({"name": name, "specifier": None, "line": number, "kind": "unpinned"})
    return entries


def _normalize(name):
    return name.lower().replace("_", "-")


def audit_requirements(text):
    issues = []
    seen = {}
    for entry in parse_requirements(text):
        if entry["kind"] == "skipped":
            continue
        key = _normalize(entry["name"])
        if key in seen:
            issues.append(f"line {entry['line']}: duplicate requirement {entry['name']} (first at line {seen[key]})")
        else:
            seen[key] = entry["line"]
        if entry["kind"] == "range":
            issues.append(f"line {entry['line']}: {entry['name']} uses a version range, not ==")
        elif entry["kind"] == "unpinned":
            issues.append(f"line {entry['line']}: {entry['name']} is not pinned")
    return issues


if __name__ == "__main__":
    import unittest

    class RequirementsPinCheckTest(unittest.TestCase):
        def test_pinned_requirement(self):
            entries = parse_requirements("requests==2.31.0\n")
            self.assertEqual(entries, [{"name": "requests", "specifier": "2.31.0", "line": 1, "kind": "pinned"}])

        def test_extras_parsed(self):
            entries = parse_requirements("uvicorn[standard]==0.27.0\n")
            self.assertEqual(entries[0]["name"], "uvicorn")
            self.assertEqual(entries[0]["kind"], "pinned")

        def test_inline_comment_ignored(self):
            entries = parse_requirements("flask==3.0.0  # web framework\n")
            self.assertEqual(entries[0]["specifier"], "3.0.0")

        def test_range_detected(self):
            entries = parse_requirements("django>=4.0,<5.0\n")
            self.assertEqual(entries[0]["kind"], "range")
            self.assertEqual(entries[0]["specifier"], ">=4.0,<5.0")

        def test_compatible_release_counts_as_range(self):
            self.assertEqual(parse_requirements("attrs~=23.1\n")[0]["kind"], "range")

        def test_unpinned_detected(self):
            entries = parse_requirements("numpy\n")
            self.assertEqual(entries, [{"name": "numpy", "specifier": None, "line": 1, "kind": "unpinned"}])

        def test_skipped_lines(self):
            text = "\n# comment\n-r base.txt\n--index-url https://pypi.org/simple\nhttps://example.com/pkg.whl\ngit+https://github.com/a/b.git\n"
            entries = parse_requirements(text)
            self.assertTrue(all(entry["kind"] == "skipped" for entry in entries))
            self.assertEqual(len(entries), 4)

        def test_marker_counts_as_unpinned(self):
            entries = parse_requirements('tomli; python_version < "3.11"\n')
            self.assertEqual(entries[0]["name"], "tomli")
            self.assertEqual(entries[0]["kind"], "unpinned")

        def test_clean_file_has_no_issues(self):
            self.assertEqual(audit_requirements("requests==2.31.0\nflask==3.0.0\n"), [])

        def test_issues_report_line_numbers(self):
            issues = audit_requirements("requests==2.31.0\ndjango>=4.0\nnumpy\n")
            self.assertEqual(
                issues,
                ["line 2: django uses a version range, not ==", "line 3: numpy is not pinned"],
            )

        def test_duplicate_requirement_reported(self):
            issues = audit_requirements("requests==2.31.0\nRequests==2.32.0\n")
            self.assertEqual(issues, ["line 2: duplicate requirement Requests (first at line 1)"])

        def test_duplicate_with_underscore_normalized(self):
            issues = audit_requirements("my_pkg==1.0\nmy-pkg==1.1\n")
            self.assertEqual(len(issues), 1)
            self.assertIn("duplicate requirement", issues[0])

    unittest.main()
~~~

## 工程思考

真实项目通常分两份文件：`requirements.in` 写宽松约束，用 `pip-compile`（pip-tools）或 `uv pip compile` 生成带全部传递依赖的 `requirements.txt` 锁文件。CI 里可以用 `pip install --require-hashes -r requirements.txt` 配合 `--hash` 行进一步防篡改；哈希校验比固定版本更强，能防止包被替换。`pyproject.toml` 里库的依赖声明用范围是合理的（下游需要弹性），要检查的是部署用的锁文件。

这个解析器不处理行内 `\` 续行、`--hash` 选项与 extras 的组合语义，只做静态文本检查；真正的依赖解析交给 pip。注意 `==` 后面可能是通配符 `==1.2.*`，那不是严格固定，可以再加一条检查拒绝 `*`。

## 升级方向

可以检查 `--hash` 行、拒绝 `==1.2.*` 通配符、校验行内续行、输出与 `pip freeze` 的差异、检查锁文件里是否有间接依赖缺失，以及集成到 CI 的 pull request 检查。

## 参考资料

- [pip: Requirements File Format](https://pip.pypa.io/en/stable/reference/requirements-file-format/)
- [PEP 440 – Version Identification and Dependency Specification](https://peps.python.org/pep-0440/)
- [PEP 508 – Dependency specification for Python Software Packages](https://peps.python.org/pep-0508/)
- [pip-tools: A set of tools to keep your pinned Python dependencies fresh](https://github.com/jazzband/pip-tools)
