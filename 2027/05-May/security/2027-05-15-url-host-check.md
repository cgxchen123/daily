---
title: "别被 URL 里的 @ 骗了：主机名解析与展示检查"
date: 2027-05-15
category: security
tags: [security, url, phishing, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 别被 URL 里的 @ 骗了：主机名解析与展示检查

## 真实痛点

`https://github.com@evil.com/login` 看起来像 GitHub 的链接，实际访问的是 `evil.com`——URL 里 `@` 前面是 userinfo（用户名/密码），后面才是主机名。类似的混淆还有 Punycode 域名（`xn--...`）、尾点主机、IP 字面量、非标准端口、反斜杠（浏览器和解析器处理不一致）。如果日志、告警或界面直接展示原始 URL，用户很容易点进钓鱼站。用 `urllib.parse.urlsplit` 提取真正的 `hostname`，给出风险警告，并生成只含 `scheme://host[:port]` 的安全展示串。

## 核心原理

- **`analyze_url(url)`**：
  - 只接受 `http`/`https`（其它 scheme、空串、非字符串抛 `UrlCheckError`）；`urlsplit` 解析出 `hostname`（已小写、去掉 userinfo）、`port`（缺省按 scheme 取 80/443）；无主机名或端口非法抛 `UrlCheckError`；
  - 返回 `{"scheme", "hostname", "port", "path", "query", "fragment", "userinfo", "warnings"}`；
  - 警告规则：含用户名或密码 → `userinfo_in_url`；URL 含反斜杠 → `backslash_in_url`；任一主机标签以 `xn--` 开头 → `punycode_host`；主机以 `.` 结尾 → `trailing_dot`；主机是 IP 地址（IPv4 或 IPv6）→ `ip_literal`；显式端口且不是默认端口 → `non_standard_port`。
- **`display_host(url)`**：返回 `scheme://hostname`，非默认端口时加 `:port`；**丢弃 userinfo、路径、查询串与片段**——`https://good.com@evil.com/path` 显示为 `https://evil.com`。
- **`is_same_host(url_a, url_b)`**：主机名（去尾点、已小写）与有效端口都相同才返回 `True`，`https://a.com/` 与 `https://a.com:443/x` 视为同一主机。

## 完整可运行代码

保存为 `url_host_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖普通 HTTPS 解析、userinfo 欺骗暴露真实主机、用户名加密码、非标准端口告警、显式默认端口不告警、Punycode、IPv4 与 IPv6 字面量（带端口）、尾点主机、反斜杠、非 http(s) scheme 报错、缺主机名报错、非法端口报错、空值报错、`display_host` 去 userinfo/保留自定义端口/省略默认端口，以及 `is_same_host` 的大小写与尾点、默认端口等价、不同端口、userinfo 不影响主机判断，共 21 个用例。

~~~bash
python -m unittest -v url_host_check
~~~

完整代码如下：

~~~python
"""Analyze URLs to expose the real hostname behind userinfo tricks."""

from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit

DEFAULT_PORTS = {"http": 80, "https": 443}


class UrlCheckError(ValueError):
    pass


def analyze_url(url: str) -> dict:
    if not isinstance(url, str) or not url.strip():
        raise UrlCheckError("url must be a non-empty string")
    try:
        parts = urlsplit(url)
    except ValueError as exc:
        raise UrlCheckError(str(exc)) from exc
    scheme = parts.scheme.lower()
    if scheme not in DEFAULT_PORTS:
        raise UrlCheckError(f"unsupported scheme: {scheme or '<none>'}")
    try:
        hostname = parts.hostname
        port = parts.port
    except ValueError as exc:
        raise UrlCheckError(str(exc)) from exc
    if not hostname:
        raise UrlCheckError("url has no hostname")
    default_port = DEFAULT_PORTS[scheme]
    effective_port = port if port is not None else default_port
    warnings: list[str] = []
    has_userinfo = parts.username is not None or parts.password is not None
    if has_userinfo:
        warnings.append("userinfo_in_url")
    if "\\" in url:
        warnings.append("backslash_in_url")
    if any(label.startswith("xn--") for label in hostname.split(".")):
        warnings.append("punycode_host")
    if hostname.endswith("."):
        warnings.append("trailing_dot")
    bare = hostname.rstrip(".")
    try:
        ipaddress.ip_address(bare)
        warnings.append("ip_literal")
    except ValueError:
        pass
    if port is not None and port != default_port:
        warnings.append("non_standard_port")
    return {
        "scheme": scheme,
        "hostname": hostname,
        "port": effective_port,
        "path": parts.path,
        "query": parts.query,
        "fragment": parts.fragment,
        "userinfo": has_userinfo,
        "warnings": warnings,
    }


def display_host(url: str) -> str:
    info = analyze_url(url)
    host = info["hostname"]
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    if info["port"] != DEFAULT_PORTS[info["scheme"]]:
        return f"{info['scheme']}://{host}:{info['port']}"
    return f"{info['scheme']}://{host}"


def is_same_host(url_a: str, url_b: str) -> bool:
    first = analyze_url(url_a)
    second = analyze_url(url_b)
    return (
        first["hostname"].rstrip(".") == second["hostname"].rstrip(".")
        and first["port"] == second["port"]
    )


if __name__ == "__main__":
    import unittest

    class UrlHostCheckTests(unittest.TestCase):
        def test_plain_https_url(self):
            info = analyze_url("https://example.com/path?x=1#top")
            self.assertEqual(info["scheme"], "https")
            self.assertEqual(info["hostname"], "example.com")
            self.assertEqual(info["port"], 443)
            self.assertEqual(info["path"], "/path")
            self.assertEqual(info["query"], "x=1")
            self.assertEqual(info["fragment"], "top")
            self.assertEqual(info["warnings"], [])

        def test_userinfo_trick_exposes_real_host(self):
            info = analyze_url("https://good.com@evil.com/path")
            self.assertEqual(info["hostname"], "evil.com")
            self.assertTrue(info["userinfo"])
            self.assertIn("userinfo_in_url", info["warnings"])

        def test_username_and_password(self):
            info = analyze_url("https://user:pass@evil.com/")
            self.assertTrue(info["userinfo"])
            self.assertEqual(info["hostname"], "evil.com")

        def test_non_standard_port_warning(self):
            info = analyze_url("http://example.com:8080/x")
            self.assertEqual(info["port"], 8080)
            self.assertIn("non_standard_port", info["warnings"])

        def test_default_port_not_flagged(self):
            info = analyze_url("https://example.com:443/")
            self.assertEqual(info["port"], 443)
            self.assertNotIn("non_standard_port", info["warnings"])

        def test_punycode_host(self):
            info = analyze_url("https://xn--bcher-kva.example/")
            self.assertIn("punycode_host", info["warnings"])

        def test_ipv4_literal(self):
            info = analyze_url("http://192.168.1.1/admin")
            self.assertEqual(info["hostname"], "192.168.1.1")
            self.assertIn("ip_literal", info["warnings"])

        def test_ipv6_literal_with_port(self):
            info = analyze_url("http://[::1]:8080/")
            self.assertEqual(info["hostname"], "::1")
            self.assertEqual(info["port"], 8080)
            self.assertIn("ip_literal", info["warnings"])
            self.assertIn("non_standard_port", info["warnings"])

        def test_trailing_dot_host(self):
            info = analyze_url("https://example.com./")
            self.assertEqual(info["hostname"], "example.com.")
            self.assertIn("trailing_dot", info["warnings"])

        def test_backslash_in_url(self):
            info = analyze_url("https://example.com\\@evil.com/")
            self.assertIn("backslash_in_url", info["warnings"])

        def test_unsupported_scheme_raises(self):
            for url in ("ftp://example.com/", "javascript:alert(1)", "example.com/path"):
                with self.assertRaises(UrlCheckError, msg=url):
                    analyze_url(url)

        def test_missing_hostname_raises(self):
            with self.assertRaises(UrlCheckError):
                analyze_url("https:///path")

        def test_invalid_port_raises(self):
            with self.assertRaises(UrlCheckError):
                analyze_url("https://example.com:abc/")

        def test_empty_url_raises(self):
            for bad in ("", "   ", None):
                with self.assertRaises(UrlCheckError):
                    analyze_url(bad)

        def test_display_host_strips_userinfo(self):
            self.assertEqual(display_host("https://good.com@evil.com/path"), "https://evil.com")

        def test_display_host_keeps_custom_port(self):
            self.assertEqual(display_host("http://example.com:8080/x"), "http://example.com:8080")

        def test_display_host_omits_default_port(self):
            self.assertEqual(display_host("https://example.com:443/x"), "https://example.com")

        def test_same_host_case_and_trailing_dot(self):
            self.assertTrue(is_same_host("https://Example.com/", "https://example.com./a"))

        def test_same_host_default_port_equivalence(self):
            self.assertTrue(is_same_host("https://a.com/", "https://a.com:443/x"))

        def test_different_port_is_different_host(self):
            self.assertFalse(is_same_host("https://a.com/", "https://a.com:8443/"))

        def test_userinfo_does_not_change_host(self):
            self.assertTrue(is_same_host("https://a.com/", "https://a.com@a.com/"))

    unittest.main()
~~~

## 工程思考

`urllib.parse.urlsplit` 的 `hostname` 属性已经帮你做了两件关键的事：去掉 userinfo、转小写。但不同语言与库对「主机名到底是谁」的解析规则并不完全一致（比如反斜杠、制表符、换行符在浏览器里可能被忽略或当作斜杠），所以**不要自己用字符串 `split("@")` 或正则从原始 URL 里猜主机**，用标准库解析并配合警告规则。展示链接时用 `display_host` 的格式，用户看到的就是真正要访问的站点。

`userinfo_in_url` 不一定是攻击：`https://user@example.com` 这种合法用法也有，但它在展示场景下最容易误导，所以值得告警。`punycode_host` 同样需要人工确认——国际化域名本身合法，但攻击者常注册视觉相似的同形异义域名。这个检查适合放在告警通知、聊天机器人链接预览、安全审计日志里，用来决定展示形式或直接拦截。

## 升级方向

可以接入 IDNA 解码把 Punycode 转成 Unicode 做同形异义比对、维护允许的主机白名单、解析重定向链逐跳检查主机、检测 URL 里的控制字符，以及结合 IP 归属判断是否为内网地址。

## 参考资料

- [Python urllib.parse — URL parsing](https://docs.python.org/3/library/urllib.parse.html)
- [WHATWG URL Standard](https://url.spec.whatwg.org/)
- [RFC 3986: Uniform Resource Identifier (URI)](https://datatracker.ietf.org/doc/html/rfc3986)
- [MDN Web Docs: URL](https://developer.mozilla.org/en-US/docs/Web/API/URL)
