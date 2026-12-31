---
title: "登录后的 next 参数别乱跳：开放重定向校验"
date: 2027-02-04
category: security
tags: [security, open-redirect, web, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 登录后的 next 参数别乱跳：开放重定向校验

## 真实痛点

登录页常见 `?next=/dashboard`，登录成功后跳到 `next` 指定的地址。如果服务端直接 `redirect(next)`，攻击者可以构造 `https://app.example.com/login?next=https://evil.com`，用户看到的是自己信任的域名，登录后却被带到钓鱼页面；`//evil.com`、`/\evil.com`、`/%2f%2fevil.com` 这些变体也能绕过只检查 `startswith("/")` 的粗糙实现。开放重定向本身不泄露数据，但常被用于钓鱼和 OAuth 流程里的令牌窃取。

## 核心原理

- **`check_redirect(target, allowed_hosts=(), require_https=True)`** 返回 `None` 表示安全，否则返回拒绝原因：
  - 非字符串、空字符串或全空白 → 拒绝；
  - 含控制字符（`ord(char) < 32` 或 `\x7f`）→ 拒绝，防止响应头注入；
  - 含反斜杠 `\` → 拒绝，浏览器会把 `\` 当 `/`，`/\evil.com` 等价于 `//evil.com`；
  - 以 `//` 开头 → 拒绝（协议相对 URL 指向其他主机）；
  - `unquote` 解码后再检查一次：解码结果以 `//` 开头或含 `\` → 拒绝，拦住 `/%2f%2fevil.com` 与 `/%5cevil.com`；
  - `urlsplit` 解析后有 scheme：只允许 `http`/`https`，`require_https=True` 时拒绝 `http`，`hostname` 必须在小写的 `allowed_hosts` 集合里（`https://app.example.com@evil.com/` 的 hostname 是 `evil.com`，会被拒绝）；`javascript:`、`data:` 等直接拒绝；
  - 没有 scheme 时：不能有 netloc，且必须以单个 `/` 开头（`dashboard`、`../admin` 拒绝）。
- **`is_safe_redirect(target, ...)`**：`check_redirect(...) is None` 的布尔封装。
- **`sanitize_redirect(target, allowed_hosts=(), default="/", require_https=True)`**：不安全时返回 `default`，用于直接拿到可跳转的地址。

## 完整可运行代码

保存为 `redirect_guard.py`，要求 Python 3.11+，只使用标准库。测试覆盖站内相对路径、协议相对与反斜杠变体、编码斜杠、允许主机的绝对地址、其他主机与 userinfo 混淆、http 与 require_https、危险 scheme、控制字符、不以 `/` 开头的相对路径、空值与非字符串、`sanitize_redirect` 回退，以及 `is_safe_redirect` 封装。

~~~bash
python -m unittest -v redirect_guard
~~~

完整代码如下：

~~~python
"""校验登录后跳转目标，防止开放重定向（open redirect）。"""

from urllib.parse import unquote, urlsplit


def check_redirect(target, allowed_hosts=(), require_https=True):
    if not isinstance(target, str) or not target.strip():
        return "empty redirect target"
    if any(ord(char) < 32 or char == "\x7f" for char in target):
        return "control character in redirect target"
    if "\\" in target:
        return "backslash is treated as a slash by browsers"
    if target.startswith("//"):
        return "protocol-relative URL points to another host"
    decoded = unquote(target)
    if decoded.startswith("//") or "\\" in decoded:
        return "encoded redirect points to another host"
    parts = urlsplit(target)
    if parts.scheme:
        scheme = parts.scheme.lower()
        if scheme not in ("http", "https"):
            return f"unsupported scheme: {scheme}"
        if scheme == "http" and require_https:
            return "http scheme is not allowed"
        host = (parts.hostname or "").lower()
        allowed = {item.lower() for item in allowed_hosts}
        if host not in allowed:
            return f"host not allowed: {host or '<empty>'}"
        return None
    if parts.netloc:
        return "network location without scheme is not allowed"
    if not target.startswith("/"):
        return "relative path must start with '/'"
    return None


def is_safe_redirect(target, allowed_hosts=(), require_https=True):
    return check_redirect(target, allowed_hosts, require_https) is None


def sanitize_redirect(target, allowed_hosts=(), default="/", require_https=True):
    if is_safe_redirect(target, allowed_hosts, require_https):
        return target
    return default


if __name__ == "__main__":
    import unittest

    ALLOWED = ("app.example.com",)

    class RedirectGuardTest(unittest.TestCase):
        def test_relative_paths_allowed(self):
            for target in ("/", "/dashboard", "/settings/profile?tab=1", "/docs#intro"):
                self.assertIsNone(check_redirect(target, ALLOWED), target)

        def test_protocol_relative_and_backslash_rejected(self):
            self.assertTrue(check_redirect("//evil.com", ALLOWED).startswith("protocol-relative"))
            self.assertTrue(check_redirect("/\\evil.com", ALLOWED).startswith("backslash"))
            self.assertTrue(check_redirect("\\\\evil.com", ALLOWED).startswith("backslash"))

        def test_encoded_slash_rejected(self):
            self.assertIn("encoded", check_redirect("/%2f%2fevil.com", ALLOWED))
            self.assertIn("encoded", check_redirect("/%5cevil.com", ALLOWED))

        def test_absolute_url_with_allowed_host(self):
            self.assertIsNone(check_redirect("https://app.example.com/home", ALLOWED))
            self.assertIsNone(check_redirect("https://APP.EXAMPLE.COM/home", ALLOWED))

        def test_absolute_url_with_other_host_rejected(self):
            self.assertTrue(check_redirect("https://evil.com/", ALLOWED).startswith("host not allowed"))
            self.assertTrue(check_redirect("https://app.example.com@evil.com/", ALLOWED).startswith("host not allowed"))
            self.assertTrue(check_redirect("https:///evil.com", ALLOWED).startswith("host not allowed"))

        def test_http_scheme_requires_https(self):
            self.assertEqual(check_redirect("http://app.example.com/x", ALLOWED), "http scheme is not allowed")
            self.assertIsNone(check_redirect("http://app.example.com/x", ALLOWED, require_https=False))

        def test_dangerous_schemes_rejected(self):
            self.assertTrue(check_redirect("javascript:alert(1)", ALLOWED).startswith("unsupported scheme"))
            self.assertTrue(check_redirect("data:text/html,x", ALLOWED).startswith("unsupported scheme"))

        def test_control_characters_rejected(self):
            self.assertIn("control character", check_redirect("/ok\r\nSet-Cookie: a=1", ALLOWED))
            self.assertIn("control character", check_redirect("/ok\x00", ALLOWED))

        def test_relative_without_leading_slash_rejected(self):
            self.assertTrue(check_redirect("dashboard", ALLOWED).startswith("relative path must start"))
            self.assertTrue(check_redirect("../admin", ALLOWED).startswith("relative path must start"))

        def test_empty_and_non_string(self):
            self.assertEqual(check_redirect("", ALLOWED), "empty redirect target")
            self.assertEqual(check_redirect("   ", ALLOWED), "empty redirect target")
            self.assertEqual(check_redirect(None, ALLOWED), "empty redirect target")
            self.assertEqual(check_redirect(123, ALLOWED), "empty redirect target")

        def test_sanitize_redirect_falls_back(self):
            self.assertEqual(sanitize_redirect("https://evil.com", ALLOWED), "/")
            self.assertEqual(sanitize_redirect("//evil.com", ALLOWED, default="/home"), "/home")
            self.assertEqual(sanitize_redirect("/dashboard", ALLOWED), "/dashboard")

        def test_is_safe_redirect_wrapper(self):
            self.assertTrue(is_safe_redirect("/dashboard", ALLOWED))
            self.assertFalse(is_safe_redirect("https://evil.com", ALLOWED))

    unittest.main()
~~~

## 工程思考

`allowed_hosts` 应该来自配置里的站点域名，不要用请求的 `Host` 头动态拼——攻击者可以伪造 `Host` 让 evil.com 变成「允许的主机」。如果登录流程支持多域名（例如主站与子站），把它们显式列出来；子域名通配要谨慎，`*.example.com` 里如果有用户可以注册内容的子域，同样可能被用来钓鱼。

`sanitize_redirect` 回退到 `/` 比返回错误页体验更好，但要记录一条日志（`check_redirect` 返回的原因字符串正好用来记录），方便发现有人在探测。OAuth 的 `redirect_uri` 是另一套机制（需要与注册值精确匹配），不要用这个函数代替；这里只负责「站内跳转参数」这类场景。

## 升级方向

可以加子域名通配匹配、从配置读取允许域名列表、记录被拒绝的跳转用于监控告警，以及把拒绝原因映射为结构化日志字段。

## 参考资料

- [OWASP: Unvalidated Redirects and Forwards Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Unvalidated_Redirects_and_Forwards_Cheat_Sheet.html)
- [CWE-601: URL Redirection to Untrusted Site ('Open Redirect')](https://cwe.mitre.org/data/definitions/601.html)
- [RFC 3986: Uniform Resource Identifier (URI): Generic Syntax](https://www.rfc-editor.org/rfc/rfc3986)
- [Python urllib.parse](https://docs.python.org/3/library/urllib.parse.html)
