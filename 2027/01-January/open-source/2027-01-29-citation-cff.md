---
title: "论文和软件怎么被正确引用：CITATION.cff 校验"
date: 2027-01-29
category: open-source
tags: [open-source, citation, metadata, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 论文和软件怎么被正确引用：CITATION.cff 校验

## 真实痛点

开源项目常被论文、报告和其他软件引用，但引用格式往往靠用户自己猜：作者名写错、版本号漏掉、标题拼错。Citation File Format（CFF）就是为此设计的：在仓库根目录放一个 `CITATION.cff`，GitHub 会在仓库页面显示「Cite this repository」，把作者、标题、版本、许可证整理成 BibTeX 或 APA 格式。问题是 CFF 是 YAML，字段名拼错、作者信息缺失、日期格式不对都很常见，而很多小项目没有工具去检查它。

## 核心原理

- **只覆盖常用 YAML 子集**：`parse_cff(text)` 用行式解析器处理缩进映射、列表、`- key: value` 列表项、引号标量、行尾注释和 `---`/`...` 文档标记；遇到不支持的流式写法（`[a, b]`、`{a: b}`）抛出 `CffParseError`，而不是悄悄解析错。真实项目要完整 YAML 时换成 `yaml.safe_load` 即可，校验逻辑不变。
- **`_strip_comment`**：扫描整行时跟踪单双引号，只在引号外遇到 `#` 才截断，保证 `message: "Cite: please" # 注释` 这种行不会把引号里的内容截掉。
- **`_normalize`**：把 `- family-names: Zhang` 拆成 `-` 行加缩进 2 格的 `family-names: Zhang` 行，这样列表项里的映射和普通映射共用同一套解析代码；`_split_key` 用正则 `^[A-Za-z0-9_.-]+:(?:\s|$)` 判断是不是键值，避免把 `- https://example.com` 误当成键值。
- **`validate_cff(data)` 返回问题列表**：必填字段 `cff-version`（须是 `1.x` 字符串，如 `1.2.0`）、`message`、`title`、`authors`（非空列表）；每个作者要么有 `name`（机构或团体），要么同时有 `family-names` 与 `given-names`；`type` 存在时须是非空字符串；`license` 可以是字符串或字符串列表但不能为空；`date-released` 须匹配 `YYYY-MM-DD`；`url` 须以 `https://` 开头。
- **`check_file(path)`**：读文件后串联解析与校验，适合接进 CI 或 pre-commit。

## 完整可运行代码

保存为 `citation_cff.py`，要求 Python 3.11+，只使用标准库。测试覆盖完整样例解析、合法文件零问题、缺失必填字段、非法版本号、作者字段组合、许可证字符串与列表、日期与 URL 校验、行尾注释与引号、不支持的流式语法，以及通过临时文件调用 `check_file`。

~~~bash
python -m unittest -v citation_cff
~~~

完整代码如下：

~~~python
"""校验 CITATION.cff：解析常用 YAML 子集并检查必填字段与取值。"""

import re
from pathlib import Path

_KEY_RE = re.compile(r"^[A-Za-z0-9_.-]+:(?:\s|$)")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class CffParseError(ValueError):
    """CITATION.cff 使用了本解析器不支持的 YAML 语法。"""


def _strip_comment(line):
    in_single = False
    in_double = False
    for index, char in enumerate(line):
        if char == "'" and not in_double:
            in_single = not in_single
        elif char == '"' and not in_single:
            in_double = not in_double
        elif char == "#" and not in_single and not in_double:
            return line[:index]
    return line


def _split_key(text):
    if not _KEY_RE.match(text):
        return None
    key, _, rest = text.partition(":")
    return key, rest.strip()


def _parse_scalar(text):
    text = text.strip()
    if not text:
        return ""
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        return text[1:-1]
    lowered = text.lower()
    if lowered in ("true", "false"):
        return lowered == "true"
    if lowered in ("null", "~"):
        return None
    if text.startswith("[") or text.startswith("{"):
        raise CffParseError(f"flow collections are not supported: {text!r}")
    try:
        return int(text)
    except ValueError:
        return text


def _normalize(lines):
    normalized = []
    for indent, content in lines:
        if content.startswith("- ") and _split_key(content[2:]) is not None:
            normalized.append((indent, "-"))
            normalized.append((indent + 2, content[2:]))
            continue
        normalized.append((indent, content))
    return normalized


def _parse_block(lines, index, indent):
    content = lines[index][1]
    if content == "-" or content.startswith("- "):
        return _parse_list(lines, index, indent)
    return _parse_map(lines, index, indent)


def _parse_map(lines, index, indent):
    mapping = {}
    while index < len(lines):
        line_indent, content = lines[index]
        if line_indent < indent:
            break
        if line_indent > indent:
            raise CffParseError(f"unexpected indentation: {content!r}")
        if content == "-" or content.startswith("- "):
            break
        split = _split_key(content)
        if split is None:
            raise CffParseError(f"expected 'key: value': {content!r}")
        key, rest = split
        index += 1
        if rest:
            mapping[key] = _parse_scalar(rest)
        elif index < len(lines) and lines[index][0] > indent:
            mapping[key], index = _parse_block(lines, index, lines[index][0])
        else:
            mapping[key] = None
    return mapping, index


def _parse_list(lines, index, indent):
    items = []
    while index < len(lines):
        line_indent, content = lines[index]
        if line_indent < indent:
            break
        if line_indent > indent:
            raise CffParseError(f"unexpected indentation: {content!r}")
        if not (content == "-" or content.startswith("- ")):
            break
        rest = content[2:].strip() if content.startswith("- ") else ""
        index += 1
        if rest:
            items.append(_parse_scalar(rest))
        elif index < len(lines) and lines[index][0] > indent:
            value, index = _parse_block(lines, index, lines[index][0])
            items.append(value)
        else:
            items.append(None)
    return items, index


def parse_cff(text):
    lines = []
    for raw in text.splitlines():
        cleaned = _strip_comment(raw).rstrip()
        if not cleaned.strip() or cleaned.strip() in ("---", "..."):
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        if "\t" in cleaned[:indent]:
            raise CffParseError("tabs are not allowed for indentation")
        lines.append((indent, cleaned.strip()))
    if not lines:
        return {}
    lines = _normalize(lines)
    data, index = _parse_block(lines, 0, lines[0][0])
    if index != len(lines):
        raise CffParseError(f"unexpected content: {lines[index][1]!r}")
    if not isinstance(data, dict):
        raise CffParseError("top level must be a mapping")
    return data


def validate_cff(data):
    issues = []
    if not isinstance(data, dict):
        return ["top level must be a mapping"]
    version = data.get("cff-version")
    if version is None:
        issues.append("missing required field: cff-version")
    elif not isinstance(version, str) or not version.startswith("1."):
        issues.append(f"cff-version should be a 1.x string such as '1.2.0', got {version!r}")
    message = data.get("message")
    if not isinstance(message, str) or not message.strip():
        issues.append("missing required field: message")
    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        issues.append("missing required field: title")
    authors = data.get("authors")
    if not isinstance(authors, list) or not authors:
        issues.append("authors must be a non-empty list")
    else:
        for position, author in enumerate(authors, start=1):
            label = f"authors[{position}]"
            if not isinstance(author, dict):
                issues.append(f"{label} must be a mapping")
                continue
            name = author.get("name")
            family = author.get("family-names")
            given = author.get("given-names")
            if isinstance(name, str) and name.strip():
                continue
            if isinstance(family, str) and family.strip() and isinstance(given, str) and given.strip():
                continue
            issues.append(f"{label} needs 'name' or both 'family-names' and 'given-names'")
    if "type" in data and (not isinstance(data["type"], str) or not data["type"].strip()):
        issues.append("type must be a non-empty string when present")
    if "license" in data:
        license_value = data["license"]
        valid = bool(
            (isinstance(license_value, str) and license_value.strip())
            or (
                isinstance(license_value, list)
                and license_value
                and all(isinstance(item, str) and item.strip() for item in license_value)
            )
        )
        if not valid:
            issues.append("license must be a non-empty string or list of strings")
    released = data.get("date-released")
    if released is not None and (not isinstance(released, str) or not _DATE_RE.match(released)):
        issues.append(f"date-released should look like YYYY-MM-DD, got {released!r}")
    url = data.get("url")
    if url is not None and (not isinstance(url, str) or not url.startswith("https://")):
        issues.append(f"url should start with https://, got {url!r}")
    return issues


def check_file(path):
    text = Path(path).read_text(encoding="utf-8")
    return validate_cff(parse_cff(text))


if __name__ == "__main__":
    import tempfile
    import unittest

    SAMPLE = """---
cff-version: 1.2.0
message: "If you use this software, please cite it as below."
title: "Example Tool"
type: software
license: MIT
version: 1.0.0
date-released: 2027-01-29
url: https://github.com/example/tool
authors:
  - family-names: Zhang
    given-names: San
  - name: Example Research Group
"""

    class CitationCffTest(unittest.TestCase):
        def test_parse_full_citation(self):
            data = parse_cff(SAMPLE)
            self.assertEqual(data["cff-version"], "1.2.0")
            self.assertEqual(data["title"], "Example Tool")
            self.assertEqual(data["version"], "1.0.0")
            self.assertEqual(data["date-released"], "2027-01-29")
            self.assertEqual(data["url"], "https://github.com/example/tool")
            self.assertEqual(len(data["authors"]), 2)
            self.assertEqual(data["authors"][0]["family-names"], "Zhang")
            self.assertEqual(data["authors"][0]["given-names"], "San")
            self.assertEqual(data["authors"][1]["name"], "Example Research Group")

        def test_valid_citation_has_no_issues(self):
            self.assertEqual(validate_cff(parse_cff(SAMPLE)), [])

        def test_missing_required_fields(self):
            issues = validate_cff({})
            joined = " | ".join(issues)
            for field in ("cff-version", "message", "title", "authors"):
                self.assertIn(field, joined)

        def test_bad_cff_version(self):
            data = parse_cff(SAMPLE)
            data["cff-version"] = "2.0.0"
            issues = validate_cff(data)
            self.assertTrue(any("cff-version" in issue for issue in issues))

        def test_author_needs_name_or_person_fields(self):
            data = parse_cff(SAMPLE)
            data["authors"] = [
                {"given-names": "San"},
                {"family-names": "Li"},
                "not a mapping",
                {"name": "Team"},
            ]
            issues = validate_cff(data)
            self.assertEqual(len([i for i in issues if i.startswith("authors[")]), 3)

        def test_license_accepts_list(self):
            text = SAMPLE.replace("license: MIT", "license:\n  - MIT\n  - Apache-2.0")
            data = parse_cff(text)
            self.assertEqual(data["license"], ["MIT", "Apache-2.0"])
            self.assertEqual(validate_cff(data), [])
            data["license"] = []
            self.assertTrue(any("license" in issue for issue in validate_cff(data)))

        def test_invalid_date_and_url(self):
            data = parse_cff(SAMPLE)
            data["date-released"] = "2027/01/29"
            data["url"] = "http://github.com/example/tool"
            issues = validate_cff(data)
            self.assertTrue(any("date-released" in issue for issue in issues))
            self.assertTrue(any("url" in issue for issue in issues))

        def test_comments_and_quotes(self):
            text = SAMPLE.replace(
                'message: "If you use this software, please cite it as below."',
                'message: "Cite: please"  # 行尾注释',
            )
            data = parse_cff(text)
            self.assertEqual(data["message"], "Cite: please")

        def test_unsupported_flow_collection(self):
            text = SAMPLE + "keywords: [a, b]\n"
            with self.assertRaises(CffParseError):
                parse_cff(text)

        def test_check_file_reports_issues(self):
            with tempfile.TemporaryDirectory() as folder:
                good = Path(folder) / "CITATION.cff"
                good.write_text(SAMPLE, encoding="utf-8")
                self.assertEqual(check_file(good), [])
                bad = Path(folder) / "CITATION.cff"
                bad.write_text("cff-version: 1.2.0\ntitle: Broken\n", encoding="utf-8")
                issues = check_file(bad)
                self.assertTrue(any("message" in issue for issue in issues))
                self.assertTrue(any("authors" in issue for issue in issues))

    unittest.main()
~~~

## 工程思考

校验通过只是第一步，CITATION.cff 里的 `title`、`version`、`authors` 应该和 `pyproject.toml`、发布说明保持一致，发布新版本时一起更新，否则 GitHub 展示的引用信息会停在旧版本。`preferred-citation` 字段用于「引用这篇论文而不是软件本身」的场景，本解析器能把它读成嵌套映射，但校验规则只覆盖了顶层字段——如果要支持，可以递归检查 `preferred-citation` 的 `type`、`authors` 和 `title`。

另外，本实现刻意对不支持的 YAML 语法抛异常而不是尽力猜测，这样在 CI 里能立刻发现文件用了超出解析器能力的写法，提醒你换 `yaml.safe_load` 或简化文件。解析器不认识锚点、多行字符串 `|`/`>` 和流式集合，真实项目如果用到这些，把 `parse_cff` 替换为 `yaml.safe_load`，`validate_cff` 与 `check_file` 可以原样保留。

## 升级方向

可以加 `preferred-citation` 递归校验、与 `pyproject.toml` 版本号一致性检查、`authors` 的 ORCID 格式校验、`doi` 字段格式校验，以及输出 BibTeX/APA 的转换。

## 参考资料

- [Citation File Format](https://citation-file-format.github.io/)
- [citation-file-format/citation-file-format](https://github.com/citation-file-format/citation-file-format)
- [GitHub Docs: About citation files](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-citation-files)
- [YAML 1.2.2 Specification](https://yaml.org/spec/1.2.2/)
