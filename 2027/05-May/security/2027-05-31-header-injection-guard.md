---
title: "请求头别直接拼用户输入：CRLF 注入与非法头名校验"
date: 2027-05-31
category: security
tags: [security, http, header-injection, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 请求头别直接拼用户输入：CRLF 注入与非法头名校验

## 真实痛点

把一个用户可控的值塞进 HTTP 头——比如把 `redirect` 参数写进 `Location`，把昵称写进 `X-User-Name`，或者把文件名写进 `Content-Disposition`——如果这个值里带 `\r\n`，攻击者就能「提前结束这一行」，在响应里注入任意新头（`Set-Cookie`、`X-Forwarded-For`）甚至拆分出第二个响应体。老式 HTTP 库和手写响应拼接对这种情况非常脆弱；即使现代库大多会拒绝，把校验做在业务层也能让错误更早暴露、日志更清楚。另一个坑是头名本身：HTTP 头名只允许 RFC 9110 定义的 token 字符，带空格或冒号的「头名」会直接破坏报文结构。本文实现头名与头值的校验、批量构建和问题检查。

## 核心原理

- **`is_valid_header_name(name)`**：匹配 `^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$`——即 RFC 9110 的 token 字符集，字母、数字和 `!#$%&'*+-.^_`|~`，不允许空格、冒号、中文、空字符串。
- **`header_value_problem(value)`**：返回 `None` 表示合法，否则返回原因：
  - 非字符串 → `value must be a string`；
  - 含 `\r`、`\n`、`\0` → `forbidden character`（CRLF 注入的核心）；
  - 其他控制字符（`< 0x20` 且不是 `\t`，或 `0x7F`）→ `control character U+XXXX`；
  - `\t` 制表符、非 ASCII 字符（如中文）都允许——HTTP 字段值本来就允许这些。
- **`validate_header(name, value)`**：不合法抛 `HeaderInjectionError`。
- **`build_headers(pairs)`**：逐个校验后组装成 dict；头名重复（大小写不敏感，`X-Trace` 与 `x-trace` 算重复）抛 `HeaderInjectionError`。
- **`check_headers(headers)`**：不抛异常，返回问题字符串列表，适合对已有 dict 做审计。

## 完整可运行代码

保存为 `header_injection_guard.py`，要求 Python 3.11+，只使用标准库。测试覆盖合法头名（含 `_`、`~`）、带空格/冒号/空字符串的头名非法、普通值、`\r\n` 注入、单独 `\n`、`\0`、其他控制字符 `\x07`、`\t` 允许、中文值允许、非字符串值、`build_headers` 正常返回、非法头名报错、非法值报错、大小写不敏感重复报错、`check_headers` 干净、收集多个问题、重复检测，共 19 个用例。

~~~bash
python -m unittest -v header_injection_guard
~~~

完整代码如下：

~~~python
"""Validate HTTP header names and values against CRLF injection."""

from __future__ import annotations

import re

TOKEN_RE = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$")


class HeaderInjectionError(ValueError):
    pass


def is_valid_header_name(name: str) -> bool:
    return isinstance(name, str) and bool(TOKEN_RE.match(name))


def header_value_problem(value: str) -> str | None:
    if not isinstance(value, str):
        return "value must be a string"
    for ch in value:
        code = ord(ch)
        if ch in "\r\n\0":
            return f"forbidden character {ch!r}"
        if (code < 0x20 and ch != "\t") or code == 0x7F:
            return f"control character U+{code:04X}"
    return None


def validate_header(name: str, value: str) -> None:
    if not is_valid_header_name(name):
        raise HeaderInjectionError(f"invalid header name: {name!r}")
    problem = header_value_problem(value)
    if problem:
        raise HeaderInjectionError(f"invalid value for {name}: {problem}")


def build_headers(pairs: list[tuple[str, str]]) -> dict:
    headers: dict[str, str] = {}
    seen: set[str] = set()
    for name, value in pairs:
        validate_header(name, value)
        lowered = name.lower()
        if lowered in seen:
            raise HeaderInjectionError(f"duplicate header: {name}")
        seen.add(lowered)
        headers[name] = value
    return headers


def check_headers(headers: dict) -> list[str]:
    issues: list[str] = []
    seen: set[str] = set()
    for name, value in headers.items():
        if not is_valid_header_name(name):
            issues.append(f"invalid header name: {name!r}")
            continue
        problem = header_value_problem(value)
        if problem:
            issues.append(f"{name}: {problem}")
        lowered = name.lower()
        if lowered in seen:
            issues.append(f"duplicate header (case-insensitive): {name}")
        seen.add(lowered)
    return issues


if __name__ == "__main__":
    import unittest

    class HeaderInjectionGuardTests(unittest.TestCase):
        def test_valid_header_names(self):
            for name in ("X-Request-Id", "Content-Type", "x_custom~1"):
                self.assertTrue(is_valid_header_name(name), name)

        def test_header_name_with_space_invalid(self):
            self.assertFalse(is_valid_header_name("X Bad"))

        def test_header_name_with_colon_invalid(self):
            self.assertFalse(is_valid_header_name("X:Y"))

        def test_empty_header_name_invalid(self):
            self.assertFalse(is_valid_header_name(""))

        def test_plain_value_ok(self):
            self.assertIsNone(header_value_problem("hello world"))

        def test_crlf_value_detected(self):
            self.assertIn("forbidden", header_value_problem("a\r\nX-Injected: 1"))

        def test_lone_newline_detected(self):
            self.assertIn("forbidden", header_value_problem("a\nb"))

        def test_null_byte_detected(self):
            self.assertIn("forbidden", header_value_problem("a\0b"))

        def test_other_control_char_detected(self):
            self.assertIn("U+0007", header_value_problem("a\x07b"))

        def test_tab_allowed(self):
            self.assertIsNone(header_value_problem("a\tb"))

        def test_non_ascii_value_allowed(self):
            self.assertIsNone(header_value_problem("中文值"))

        def test_non_string_value(self):
            self.assertEqual(header_value_problem(123), "value must be a string")

        def test_build_headers_returns_dict(self):
            headers = build_headers([("Content-Type", "application/json"), ("X-Trace", "abc")])
            self.assertEqual(headers, {"Content-Type": "application/json", "X-Trace": "abc"})

        def test_build_headers_invalid_name_raises(self):
            with self.assertRaises(HeaderInjectionError):
                build_headers([("Bad Name", "value")])

        def test_build_headers_invalid_value_raises(self):
            with self.assertRaises(HeaderInjectionError):
                build_headers([("X-Trace", "abc\r\nSet-Cookie: x=1")])

        def test_build_headers_duplicate_case_insensitive_raises(self):
            with self.assertRaises(HeaderInjectionError):
                build_headers([("X-Trace", "a"), ("x-trace", "b")])

        def test_check_headers_clean(self):
            self.assertEqual(check_headers({"Content-Type": "text/plain", "X-Ok": "1"}), [])

        def test_check_headers_collects_multiple_issues(self):
            issues = check_headers({"Bad Name": "x", "X-A": "a\r\nb", "X-B": "c\x01"})
            self.assertEqual(len(issues), 3)

        def test_check_headers_duplicate_detection(self):
            issues = check_headers({"X-Trace": "a", "x-trace": "b"})
            self.assertEqual(len(issues), 1)
            self.assertIn("duplicate", issues[0])

    unittest.main()
~~~

## 工程思考

为什么头值里要专门挡 `\r\n`？HTTP/1.1 报文用 CRLF 分隔头部行和正文。头值里出现 CRLF，解析方会认为这是「新的一行」，后面的内容就被当成新的头——这就是 HTTP 响应拆分（HTTP Response Splitting）。即使现代框架和代理大多拒绝这种请求，业务层先校验能避免把危险值写进日志、缓存或传给下一个不安全的组件。

为什么允许 `\t` 和非 ASCII？RFC 9110 规定字段值可以包含可见 ASCII、空格、水平制表符和 obs-text（0x80 以上字节）；中文昵称放进 `X-User-Name` 在 UTF-8 编码下是合法的。真正危险的是控制字符，尤其是 CR 和 LF，所以只对它们报错，而不是「只允许 ASCII 字母数字」一刀切。

为什么重复头名要报错？`build_headers` 返回的是 dict，同名头会互相覆盖——攻击者可能利用大小写差异（`X-Trace` vs `x-trace`）让某个中间件的校验看到第一个值、而实际发出去的是第二个。HTTP 允许同名头出现多次（如 `Set-Cookie`），但那是特定语义，普通请求头用 dict 表达时重复就说明调用方写错了。

## 升级方向

可以把校验接到 `requests` 的请求构造前，或者写一个 `sanitize_header_value` 把非法字符替换成空格用于展示场景；还可以检查头值长度上限（有些服务器限制 8KB）和 `Location` 头的 URL 合法性（结合开放重定向校验）。

## 参考资料

- [RFC 9110 — HTTP Semantics: Fields](https://www.rfc-editor.org/rfc/rfc9110.html#name-fields)
- [OWASP — HTTP Response Splitting](https://owasp.org/www-community/attacks/HTTP_Response_Splitting)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
