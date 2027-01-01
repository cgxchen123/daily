---
title: "yaml.load 不是 SafeLoader 就别用：YAML 反序列化安全审计"
date: 2027-06-08
category: security
tags: [security, yaml, deserialization, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# yaml.load 不是 SafeLoader 就别用：YAML 反序列化安全审计

## 真实痛点

PyYAML 的 `yaml.load()` 历史上默认使用不安全的 `Loader`，能构造任意 Python 对象——恶意 YAML 里的 `!!python/object/apply:os.system` 可以直接执行命令。新版 PyYAML 把 `load()` 的默认行为改成了报错，但代码里只要显式传了 `Loader=yaml.FullLoader`、`yaml.Loader` 或者干脆用了 `yaml.unsafe_load()`、`yaml.full_load()`，风险就还在；反过来，`yaml.load(data, Loader=yaml.SafeLoader)` 才是安全的。翻代码库逐行看太累，本文写一个静态扫描器：找出所有 `yaml.load` / `yaml.full_load` / `yaml.unsafe_load` 调用，判断参数里有没有 `SafeLoader`，把不安全的调用连行号一起报出来。

## 核心原理

- **定位调用**：正则 `yaml\.(load|full_load|unsafe_load)\s*\(` 找函数名和左括号位置；`yaml.safe_load(` 不在匹配范围内（它本身就是安全的）。
- **跨行取参数**：从 `(` 开始做括号深度计数，找到匹配的 `)`，取出括号之间的参数字符串——支持 `yaml.load(\n    text,\n    Loader=yaml.SafeLoader,\n)` 这种多行写法。
- **判定规则**：
  - `unsafe_load`：永远不安全（允许任意 Python 对象）；
  - `full_load`：不安全（支持 Python 特定标签）；
  - `load`：参数文本里出现 `SafeLoader`（`yaml.SafeLoader`、`yaml.CSafeLoader`、`SafeLoader`、位置参数都算）且不含 `UnsafeLoader` → 安全；否则不安全。`FullLoader`、`Loader`、不传 Loader 都判不安全。
- **注释过滤**：调用位置所在行在 `#` 之前没有代码前缀就跳过——注释掉的示例代码不报；行内注释 `x = 1  # yaml.load(...)` 也跳过。
- **`scan_yaml_loads(source)`** 返回 `[{"line", "call", "safe", "reason"}]`；`unsafe_calls(source)` 只返回不安全的那些。

## 完整可运行代码

保存为 `yaml_load_audit.py`，要求 Python 3.11+，只使用标准库。测试覆盖无 Loader 的 `load`、`SafeLoader`/`CSafeLoader`/导入的 `SafeLoader`、`FullLoader`/`UnsafeLoader` 判不安全、`unsafe_load` 与 `full_load` 判不安全、`safe_load` 不报告、多行调用安全与不安全、纯注释与行内注释忽略、多处调用顺序与行号、`Loader = yaml.SafeLoader` 带空格、位置参数传 `SafeLoader`、`unsafe_calls` 过滤、带前导代码时的行号，共 18 个用例。

~~~bash
python -m unittest -v yaml_load_audit
~~~

完整代码如下：

~~~python
"""Scan Python source for unsafe yaml.load / full_load / unsafe_load calls."""

from __future__ import annotations

import re

CALL_RE = re.compile(r"yaml\.(load|full_load|unsafe_load)\s*\(")


def _extract_args(source: str, open_paren: int) -> tuple[str, int]:
    depth = 0
    for index in range(open_paren, len(source)):
        ch = source[index]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return source[open_paren + 1 : index], index + 1
    return source[open_paren + 1 :], len(source)


def scan_yaml_loads(source: str) -> list[dict]:
    findings: list[dict] = []
    for match in CALL_RE.finditer(source):
        line_start = source.rfind("\n", 0, match.start()) + 1
        line_prefix = source[line_start : match.start()]
        if "#" in line_prefix:
            continue
        func = match.group(1)
        open_paren = source.find("(", match.start())
        args_text, _ = _extract_args(source, open_paren)
        line_no = source.count("\n", 0, match.start()) + 1
        if func == "unsafe_load":
            safe = False
            reason = "unsafe_load always allows arbitrary objects"
        elif func == "full_load":
            safe = False
            reason = "full_load supports python-specific tags"
        else:
            safe = "SafeLoader" in args_text and "UnsafeLoader" not in args_text
            reason = "uses SafeLoader" if safe else "missing SafeLoader"
        findings.append({"line": line_no, "call": f"yaml.{func}", "safe": safe, "reason": reason})
    return findings


def unsafe_calls(source: str) -> list[dict]:
    return [item for item in scan_yaml_loads(source) if not item["safe"]]


if __name__ == "__main__":
    import unittest

    class YamlLoadAuditTests(unittest.TestCase):
        def test_load_without_loader_is_unsafe(self):
            findings = scan_yaml_loads("data = yaml.load(text)\n")
            self.assertEqual(len(findings), 1)
            self.assertFalse(findings[0]["safe"])
            self.assertEqual(findings[0]["call"], "yaml.load")

        def test_load_with_safe_loader(self):
            findings = scan_yaml_loads("data = yaml.load(text, Loader=yaml.SafeLoader)\n")
            self.assertTrue(findings[0]["safe"])

        def test_load_with_csafe_loader(self):
            findings = scan_yaml_loads("data = yaml.load(text, Loader=yaml.CSafeLoader)\n")
            self.assertTrue(findings[0]["safe"])

        def test_load_with_imported_safe_loader(self):
            findings = scan_yaml_loads("data = yaml.load(text, Loader=SafeLoader)\n")
            self.assertTrue(findings[0]["safe"])

        def test_load_with_full_loader_is_unsafe(self):
            findings = scan_yaml_loads("data = yaml.load(text, Loader=yaml.FullLoader)\n")
            self.assertFalse(findings[0]["safe"])

        def test_load_with_unsafe_loader_is_unsafe(self):
            findings = scan_yaml_loads("data = yaml.load(text, Loader=yaml.UnsafeLoader)\n")
            self.assertFalse(findings[0]["safe"])

        def test_unsafe_load_is_unsafe(self):
            findings = scan_yaml_loads("data = yaml.unsafe_load(text)\n")
            self.assertFalse(findings[0]["safe"])
            self.assertIn("unsafe_load", findings[0]["reason"])

        def test_full_load_is_unsafe(self):
            findings = scan_yaml_loads("data = yaml.full_load(text)\n")
            self.assertFalse(findings[0]["safe"])

        def test_safe_load_not_reported(self):
            self.assertEqual(scan_yaml_loads("data = yaml.safe_load(text)\n"), [])

        def test_multiline_call_with_safe_loader(self):
            source = "data = yaml.load(\n    text,\n    Loader=yaml.SafeLoader,\n)\n"
            findings = scan_yaml_loads(source)
            self.assertTrue(findings[0]["safe"])
            self.assertEqual(findings[0]["line"], 1)

        def test_multiline_call_without_loader_is_unsafe(self):
            source = "data = yaml.load(\n    text,\n)\n"
            self.assertFalse(scan_yaml_loads(source)[0]["safe"])

        def test_commented_call_ignored(self):
            self.assertEqual(scan_yaml_loads("# data = yaml.load(text)\n"), [])

        def test_inline_comment_ignored(self):
            self.assertEqual(scan_yaml_loads("x = 1  # yaml.load(text)\n"), [])

        def test_multiple_calls_in_order(self):
            source = "a = yaml.load(x)\nb = yaml.load(y, Loader=yaml.SafeLoader)\nc = yaml.unsafe_load(z)\n"
            findings = scan_yaml_loads(source)
            self.assertEqual([item["line"] for item in findings], [1, 2, 3])
            self.assertEqual([item["safe"] for item in findings], [False, True, False])

        def test_loader_with_spaces(self):
            findings = scan_yaml_loads("data = yaml.load(text, Loader = yaml.SafeLoader)\n")
            self.assertTrue(findings[0]["safe"])

        def test_positional_safe_loader(self):
            findings = scan_yaml_loads("data = yaml.load(text, yaml.SafeLoader)\n")
            self.assertTrue(findings[0]["safe"])

        def test_unsafe_calls_filters_safe(self):
            source = "a = yaml.load(x, Loader=yaml.SafeLoader)\nb = yaml.load(y)\n"
            unsafe = unsafe_calls(source)
            self.assertEqual(len(unsafe), 1)
            self.assertEqual(unsafe[0]["line"], 2)

        def test_line_numbers_with_leading_code(self):
            source = "import yaml\n\ndef parse(text):\n    return yaml.load(text)\n"
            self.assertEqual(scan_yaml_loads(source)[0]["line"], 4)

    unittest.main()
~~~

## 工程思考

为什么 `SafeLoader` 就安全？`SafeLoader` 只构造 YAML 标准类型（字符串、数字、列表、字典、日期等），遇到 `!!python/...` 标签直接抛错，不会实例化任意对象。`FullLoader` 支持更多 YAML 标签，`UnsafeLoader`/`Loader` 允许构造 Python 对象——这三者的区别在 PyYAML 的 deprecation 文档里有详细说明。扫描器把「SafeLoader 出现且不是 UnsafeLoader」作为唯一的安全条件，保守但清晰。

为什么要自己扫而不是只靠 `bandit`？`bandit` 也能报 `yaml.load`，但一个仓库里往往混着 `yaml.load(x)` 和 `yaml.load(x, Loader=yaml.SafeLoader)`——前者要改、后者是修复后的写法。这个扫描器能区分两者，把「已经修好的」过滤掉，只列真正需要改的调用，适合做存量代码的迁移清单。

这个扫描器的局限：基于正则和括号计数，不解析 Python AST——字符串字面量里出现 `yaml.load(` 会误报，注释里的 `#` 在字符串里也会被误判。对于「扫一遍找风险点」的用途足够了；要更精确可以换成 `ast` 模块遍历 `Call` 节点。

## 升级方向

可以改成 `ast` 遍历精确识别调用、检查 `Loader=` 关键字参数的完整表达式（而不仅是子串匹配）、顺带检查 `pickle.loads`/`marshal.loads` 等其他反序列化调用，或者输出可直接贴进 issue 的 Markdown 清单。

## 参考资料

- [PyYAML Documentation](https://pyyaml.org/wiki/PyYAMLDocumentation)
- [PyYAML — yaml.load(input) Deprecation](https://github.com/yaml/pyyaml/wiki/PyYAML-yaml.load(input)-Deprecation)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
