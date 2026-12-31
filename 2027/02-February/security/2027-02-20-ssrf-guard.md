---
title: "用户给的 URL 别直接请求：SSRF 防护检查"
date: 2027-02-20
category: security
tags: [security, ssrf, url, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 用户给的 URL 别直接请求：SSRF 防护检查

## 真实痛点

「填入图片链接，我们帮你抓取」这类功能如果服务端直接请求用户给的 URL，攻击者可以填 `http://169.254.169.254/latest/meta-data/iam/security-credentials/` 读取云服务器凭据，或填 `http://127.0.0.1:6379/`、`http://10.0.0.5/admin` 探测内网服务。只检查 URL 里有没有 `localhost` 不够：`http://[::1]/`、`http://2130706433/`（十进制 IP）、解析到内网 IP 的域名、带 `user:pass@` 的地址都能绕过。SSRF 防护要解析主机名拿到全部 IP，再判断这些 IP 是否属于内网、回环、链路本地等禁止范围。

## 核心原理

- **`check_url(url, resolve=None)`** 返回 `None` 表示允许，否则返回拒绝原因：
  - 非字符串或空白 → `empty url`；含控制字符（`ord(char) < 32`）→ 拒绝，防止请求头注入；
  - `urlsplit` 解析后 scheme 只允许 `http`/`https`（`file:`、`ftp:`、`gopher:` 拒绝）；含 `username` 或 `password` → 拒绝（`http://user:pass@host/` 常被用来混淆主机）；
  - 主机名小写并去掉末尾点，为空拒绝；`BLOCKED_HOSTNAMES`（`localhost`、`localhost.localdomain`、`metadata.google.internal`）直接拒绝；
  - 主机名本身就是 IP（`ipaddress.ip_address` 可解析）时：`_is_blocked_ip` 检查 `is_private`、`is_loopback`、`is_link_local`、`is_multicast`、`is_reserved`、`is_unspecified`，任一为真拒绝；
  - 主机名是域名时调用 `resolve(host)`（默认 `socket.getaddrinfo`）拿到全部 IP，**任一**地址被拦截就拒绝整条 URL（防止 DNS 返回公网 + 内网混合地址）；解析失败或空列表拒绝；无法解析为 IP 的返回值也拒绝。
- **`is_safe_url(url, resolve=None)`**：布尔封装。`resolve` 参数可注入，测试用假解析器，不依赖真实 DNS。

## 完整可运行代码

保存为 `ssrf_guard.py`，要求 Python 3.11+，只使用标准库。测试覆盖公网 IP 与公网域名放行、回环与 `localhost`、私有与链路本地地址（含 `169.254.169.254`）、域名解析到内网、混合地址、带凭据的 URL 与危险 scheme、元数据主机名、空值与控制字符、缺少主机与解析失败、`is_safe_url` 封装，以及 IPv6 私有地址与公网地址。

~~~bash
python -m unittest -v ssrf_guard
~~~

完整代码如下：

~~~python
"""校验用户提供的 URL，防止服务端请求伪造（SSRF）访问内网与元数据地址。"""

import ipaddress
import socket
from urllib.parse import urlsplit

ALLOWED_SCHEMES = {"http", "https"}
BLOCKED_HOSTNAMES = {"localhost", "localhost.localdomain", "metadata.google.internal"}


class SsrfError(ValueError):
    """URL 不允许被服务端请求。"""


def _is_blocked_ip(ip):
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _resolve_host(host):
    infos = socket.getaddrinfo(host, None)
    return sorted({info[4][0] for info in infos})


def check_url(url, resolve=None):
    if not isinstance(url, str) or not url.strip():
        return "empty url"
    if any(ord(char) < 32 for char in url):
        return "control character in url"
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in ALLOWED_SCHEMES:
        return f"unsupported scheme: {parts.scheme or '<empty>'}"
    if parts.username or parts.password:
        return "credentials in url are not allowed"
    host = (parts.hostname or "").lower().rstrip(".")
    if not host:
        return "missing host"
    if host in BLOCKED_HOSTNAMES:
        return f"blocked hostname: {host}"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None:
        if _is_blocked_ip(ip):
            return f"blocked ip address: {host}"
        return None
    resolver = resolve or _resolve_host
    try:
        addresses = resolver(host)
    except OSError as error:
        return f"cannot resolve host: {host} ({error})"
    if not addresses:
        return f"cannot resolve host: {host}"
    for address in addresses:
        try:
            resolved_ip = ipaddress.ip_address(address)
        except ValueError:
            return f"invalid resolved address: {address}"
        if _is_blocked_ip(resolved_ip):
            return f"host resolves to blocked address: {address}"
    return None


def is_safe_url(url, resolve=None):
    return check_url(url, resolve) is None


if __name__ == "__main__":
    import unittest

    def public_resolver(host):
        return ["93.184.216.34"]

    def private_resolver(host):
        return ["10.0.0.5"]

    def mixed_resolver(host):
        return ["93.184.216.34", "127.0.0.1"]

    def failing_resolver(host):
        raise OSError("dns failure")

    class SsrfGuardTest(unittest.TestCase):
        def test_allows_public_ip(self):
            self.assertIsNone(check_url("http://8.8.8.8/path"))

        def test_allows_public_hostname(self):
            self.assertIsNone(check_url("https://example.com/x", resolve=public_resolver))

        def test_blocks_loopback_and_localhost(self):
            self.assertTrue(check_url("http://127.0.0.1/").startswith("blocked ip"))
            self.assertTrue(check_url("http://localhost:8080/").startswith("blocked hostname"))
            self.assertTrue(check_url("http://[::1]/").startswith("blocked ip"))

        def test_blocks_private_and_link_local(self):
            for url in (
                "http://10.0.0.1/",
                "http://192.168.1.1/",
                "http://172.16.0.1/",
                "http://169.254.169.254/latest/meta-data/",
            ):
                self.assertTrue(check_url(url).startswith("blocked ip"), url)

        def test_blocks_hostname_resolving_to_private(self):
            reason = check_url("https://internal.example.com/", resolve=private_resolver)
            self.assertEqual(reason, "host resolves to blocked address: 10.0.0.5")

        def test_blocks_hostname_with_mixed_addresses(self):
            reason = check_url("https://mixed.example.com/", resolve=mixed_resolver)
            self.assertEqual(reason, "host resolves to blocked address: 127.0.0.1")

        def test_blocks_credentials_and_schemes(self):
            self.assertEqual(check_url("http://user:pass@example.com/"), "credentials in url are not allowed")
            for url in ("file:///etc/passwd", "ftp://example.com/x", "gopher://example.com/"):
                self.assertTrue(check_url(url).startswith("unsupported scheme"), url)

        def test_blocks_metadata_hostname(self):
            self.assertEqual(check_url("http://metadata.google.internal/"), "blocked hostname: metadata.google.internal")

        def test_empty_and_control_characters(self):
            self.assertEqual(check_url(""), "empty url")
            self.assertEqual(check_url(None), "empty url")
            self.assertEqual(check_url("http://example.com/\r\nX: 1"), "control character in url")

        def test_missing_host_and_unresolvable(self):
            self.assertEqual(check_url("http:///path"), "missing host")
            self.assertTrue(check_url("https://nope.example.com/", resolve=failing_resolver).startswith("cannot resolve"))
            self.assertTrue(check_url("https://empty.example.com/", resolve=lambda host: []).startswith("cannot resolve"))

        def test_is_safe_url_wrapper(self):
            self.assertTrue(is_safe_url("https://example.com/", resolve=public_resolver))
            self.assertFalse(is_safe_url("http://127.0.0.1/"))

        def test_blocks_ipv6_private(self):
            self.assertTrue(check_url("http://[fc00::1]/").startswith("blocked ip"))
            self.assertTrue(check_url("http://[fe80::1]/").startswith("blocked ip"))
            self.assertIsNone(check_url("http://[2001:4860:4860::8888]/"))

    unittest.main()
~~~

## 工程思考

检查通过到真正发起请求之间还有窗口：DNS 可能在这期间改答案（DNS rebinding），所以严格场景应该在建立连接时把解析到的 IP 固定下来，或使用连接池/自定义 `resolver` 只连接已校验的 IP。另外要禁止自动跟随重定向，或者对每一跳重定向目标重新调用 `check_url`——攻击者可以让公网 URL 302 跳到内网地址。

`resolve` 参数既方便测试，也方便生产环境换成带缓存的解析器。对返回给用户的内容，还可以限制端口（只允许 80/443）、响应大小与超时，避免被用来做端口扫描或拖垮服务。云环境的元数据服务（`169.254.169.254`）是最常见的目标，除了应用层拦截，还应在云控制台开启元数据访问的会话限制（IMDSv2）。

## 升级方向

可以加端口白名单、逐跳校验重定向、自定义解析器缓存、允许的域名白名单、连接时固定 IP，以及拦截十进制/八进制 IP 等非常规写法。

## 参考资料

- [OWASP: Server-Side Request Forgery Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html)
- [CWE-918: Server-Side Request Forgery (SSRF)](https://cwe.mitre.org/data/definitions/918.html)
- [Python ipaddress](https://docs.python.org/3/library/ipaddress.html)
- [Python urllib.parse](https://docs.python.org/3/library/urllib.parse.html)
