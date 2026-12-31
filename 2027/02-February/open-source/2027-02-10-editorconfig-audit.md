---
title: "编辑器设置别各写各的：.editorconfig 校验"
date: 2027-02-10
category: open-source
tags: [open-source, editorconfig, configuration, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 编辑器设置别各写各的：.editorconfig 校验

## 真实痛点

同一个仓库里有人用 2 空格缩进、有人用 Tab、有人保存成 CRLF、有人开了 UTF-8 BOM，diff 里全是无关的空白变化。`.editorconfig` 就是为解决这个而生的：主流编辑器都支持，按路径模式统一缩进、换行、字符集。但它本质是 INI 风格文本，写错属性名（`indent_style` 写成 `indent_style_`）或写错取值（`indent_style = spaces`、`charset = utf8`）时编辑器不会报错，只会悄悄不生效，提交者还以为规则已经生效。

## 核心原理

- **`_read(text)`**：`.editorconfig` 规范允许 `root = true` 写在第一个 section 之前，而 `configparser` 不允许无 section 的键值。所以先扫描第一行 section 之前的内容：把 `root = ...` 提取出来，其余行交给 `RawConfigParser(strict=False, interpolation=None)` 解析，解析成功后再把 `root` 放进 `DEFAULT`。这样 `parser.sections()` 只有真正的路径模式段，`root` 也不会被误当成每段继承的属性。
- **`parse_editorconfig(text)`**：返回 `{"root": ..., "sections": [{"pattern": "*.py", "options": {...}}]}`，`options` 过滤掉 `root`；解析失败抛 `ValueError`。
- **`validate_editorconfig(text)`**：返回问题列表：
  - `root` 若存在只能是 `true`（写 `false` 等于没写，还容易让人误以为关闭了上层配置）；
  - 至少要有一个 section（通常 `[*]`）；
  - 属性名必须在允许集合：`indent_style`、`indent_size`、`tab_width`、`end_of_line`、`charset`、`trim_trailing_whitespace`、`insert_final_newline`、`max_line_length`；
  - 取值必须合法（大小写不敏感）：`indent_style` 为 `tab`/`space`，`end_of_line` 为 `lf`/`crlf`/`cr`，`charset` 为 `latin1`/`utf-8`/`utf-8-bom`/`utf-16be`/`utf-16le`，布尔属性为 `true`/`false`；`indent_size` 可为 `tab` 或正整数，`tab_width` 为正整数，`max_line_length` 为 `off` 或正整数；
  - 解析失败返回 `parse error: ...`。

## 完整可运行代码

保存为 `editorconfig_audit.py`，要求 Python 3.11+，只使用标准库。测试覆盖完整文件解析、合法文件零问题、非法取值、数值属性与 `tab`/`off` 合法值、未知属性、`root = false`、缺少 section、解析错误、大小写不敏感取值，以及 `root` 不被继承进 section。

~~~bash
python -m unittest -v editorconfig_audit
~~~

完整代码如下：

~~~python
"""检查 .editorconfig 的语法与属性取值是否规范。"""

import configparser

_ALLOWED = {
    "indent_style": {"tab", "space"},
    "indent_size": {"tab"},
    "tab_width": set(),
    "end_of_line": {"lf", "crlf", "cr"},
    "charset": {"latin1", "utf-8", "utf-8-bom", "utf-16be", "utf-16le"},
    "trim_trailing_whitespace": {"true", "false"},
    "insert_final_newline": {"true", "false"},
    "max_line_length": {"off"},
}
_NUMERIC_KEYS = {"indent_size", "tab_width", "max_line_length"}


def _read(text):
    root = None
    seen_section = False
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if not seen_section:
            if stripped.startswith("["):
                seen_section = True
            elif stripped and not stripped.startswith(("#", ";")):
                key, sep, value = stripped.partition("=")
                if sep and key.strip().lower() == "root":
                    root = value.strip()
                    continue
        lines.append(line)
    parser = configparser.RawConfigParser(strict=False, interpolation=None)
    parser.read_string("\n".join(lines))
    if root is not None:
        parser["DEFAULT"]["root"] = root
    return parser


def parse_editorconfig(text):
    try:
        parser = _read(text)
    except configparser.Error as error:
        raise ValueError(str(error)) from error
    root = parser.defaults().get("root")
    sections = []
    for name in parser.sections():
        options = {key: value for key, value in parser.items(name) if key != "root"}
        sections.append({"pattern": name, "options": options})
    return {"root": root, "sections": sections}


def validate_editorconfig(text):
    try:
        parser = _read(text)
    except configparser.Error as error:
        return [f"parse error: {error}"]
    issues = []
    root = parser.defaults().get("root")
    if root is not None and root.strip().lower() != "true":
        issues.append(f"root should be 'true' when set, got {root!r}")
    if not parser.sections():
        issues.append("no section found; expected at least [*]")
    for name in parser.sections():
        if not name.strip():
            issues.append("empty section name")
        for key, value in parser.items(name):
            if key == "root":
                continue
            clean = value.strip()
            if key not in _ALLOWED:
                issues.append(f"unknown property: {key}")
                continue
            lowered = clean.lower()
            if lowered in _ALLOWED[key]:
                continue
            if key in _NUMERIC_KEYS and clean.isdigit() and int(clean) > 0:
                continue
            issues.append(f"invalid value for {key}: {clean!r}")
    return issues


if __name__ == "__main__":
    import unittest

    VALID = """root = true

[*]
charset = utf-8
end_of_line = lf
insert_final_newline = true
trim_trailing_whitespace = true
indent_style = space
indent_size = 4
max_line_length = 100

[*.py]
indent_size = 4
max_line_length = off
"""

    class EditorConfigAuditTest(unittest.TestCase):
        def test_parse_valid_file(self):
            parsed = parse_editorconfig(VALID)
            self.assertEqual(parsed["root"], "true")
            self.assertEqual([item["pattern"] for item in parsed["sections"]], ["*", "*.py"])
            self.assertEqual(parsed["sections"][0]["options"]["indent_style"], "space")
            self.assertEqual(parsed["sections"][1]["options"], {"indent_size": "4", "max_line_length": "off"})

        def test_valid_file_has_no_issues(self):
            self.assertEqual(validate_editorconfig(VALID), [])

        def test_invalid_values_reported(self):
            text = "[*]\nindent_style = spaces\nend_of_line = mac\ncharset = utf8\ntrim_trailing_whitespace = yes\n"
            issues = validate_editorconfig(text)
            joined = " | ".join(issues)
            for key in ("indent_style", "end_of_line", "charset", "trim_trailing_whitespace"):
                self.assertIn(f"invalid value for {key}", joined)

        def test_numeric_properties(self):
            text = "[*]\nindent_size = tab\ntab_width = 4\nmax_line_length = 120\n"
            self.assertEqual(validate_editorconfig(text), [])
            bad = "[*]\nindent_size = 0\ntab_width = wide\nmax_line_length = none\n"
            self.assertEqual(len(validate_editorconfig(bad)), 3)

        def test_unknown_property(self):
            issues = validate_editorconfig("[*]\nindent_style = space\nindent_size_ = 4\n")
            self.assertEqual(issues, ["unknown property: indent_size_"])

        def test_root_false_reported(self):
            issues = validate_editorconfig("root = false\n[*]\nindent_style = space\n")
            self.assertEqual(issues, ["root should be 'true' when set, got 'false'"])

        def test_no_sections_reported(self):
            issues = validate_editorconfig("root = true\n")
            self.assertEqual(issues, ["no section found; expected at least [*]"])

        def test_parse_error_reported(self):
            issues = validate_editorconfig("[unclosed\nindent_style = space\n")
            self.assertTrue(issues and issues[0].startswith("parse error:"))

        def test_case_insensitive_values(self):
            text = "[*]\nindent_style = SPACE\ntrim_trailing_whitespace = True\ninsert_final_newline = FALSE\n"
            self.assertEqual(validate_editorconfig(text), [])

        def test_root_not_inherited_into_sections(self):
            parsed = parse_editorconfig("root = true\n[*]\nindent_style = space\n")
            self.assertEqual(parsed["sections"][0]["options"], {"indent_style": "space"})

    unittest.main()
~~~

## 工程思考

`.editorconfig` 是「就近原则」：子目录里可以再放一个不带 `root` 的文件覆盖父目录设置，`root = true` 表示到此为止、不再往上层目录找。所以一个仓库通常只在根目录放一个带 `root = true` 的文件，子目录按需覆盖。CI 里可以遍历仓库所有 `.editorconfig` 文件跑 `validate_editorconfig`，避免拼写错误让规则失效。

它和格式化工具（Black、Prettier、gofmt）是互补的：`.editorconfig` 管编辑器行为（缩进、换行、尾随空格），格式化工具管代码风格；两者冲突时以格式化工具输出为准，比如 Black 默认用 4 空格缩进，`.editorconfig` 里的 `indent_size = 2` 对 `*.py` 就不该生效。

## 升级方向

可以加检查 section 的模式语法（`{js,py}`、`**`）、与 `.gitattributes` 的换行规则一致性检查、递归扫描仓库里的所有 `.editorconfig`，以及读取属性值时报告具体来自哪个 section。

## 参考资料

- [EditorConfig](https://editorconfig.org/)
- [EditorConfig Specification](https://spec.editorconfig.org/)
- [Python configparser](https://docs.python.org/3/library/configparser.html)
- [EditorConfig Core Tests](https://github.com/editorconfig/editorconfig-core-test)
