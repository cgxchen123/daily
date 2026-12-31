---
title: "HTTP 安全响应头巡检：CSP、HSTS 与版本泄露"
date: 2027-03-04
category: security
tags: [security, http, headers, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# HTTP 安全响应头巡检：CSP、HSTS 与版本泄露

## 真实痛点

上线检查时打开浏览器开发者工具，响应头里常常只有 `Server: nginx/1.25.3` 和 `X-Powered-By: Express`，没有 `Content-Security-Policy`，没有 `Strict-Transport-Security`，`X-Content-Type-Options` 也没设。这些头单看都不起眼，合起来却决定了 XSS 能不能执行内联脚本、HTTP 能不能被降级、浏览器会不会猜错文件类型、点击劫持有没有防护。手工逐项核对容易漏，写个脚本对响应头做一次体检：缺什么、哪个值太弱、哪个头泄露了技术栈版本。

## 核心原理

- **`parse_headers(raw)`**：把 `Name: value` 多行文本解析成小写键的字典；重复的键（如多个 `Set-Cookie`）用 `, ` 合并；没有冒号的行抛 `ValueError`。
- **`audit_headers(headers)`** 返回问题列表：
  - **CSP**：缺失报错；包含 `'unsafe-inline'` 或 `'unsafe-eval'` 报弱策略。
  - **`X-Content-Type-Options`**：必须等于 `nosniff`，否则报错。
  - **`X-Frame-Options`**：必须是 `DENY` 或 `SAMEORIGIN`；或者 CSP 里带 `frame-ancestors` 指令（现代替代方案）也算通过。
  - **`Referrer-Policy`**：缺失报错；只接受 `no-referrer`、`same-origin`、`strict-origin`、`strict-origin-when-cross-origin`，`unsafe-url` 等弱策略报错。
  - **HSTS**：缺失报错；解析 `max-age=...` 与 `includeSubDomains`，`max-age` 小于 15552000（180 天）或缺少 `includeSubDomains` 报错。
  - **信息泄露**：出现 `X-Powered-By` 报错；`Server` 值里带数字（如 `nginx/1.25.3`）视为暴露版本号。
- 返回空列表表示全部通过。

## 完整可运行代码

保存为 `security_headers_audit.py`，要求 Python 3.11+，只使用标准库。测试覆盖解析、重复头合并、非法行报错、完整安全配置零问题、缺 CSP、CSP 含 `'unsafe-inline'` / `'unsafe-eval'`、错误的 `X-Content-Type-Options`、CSP `frame-ancestors` 替代 `X-Frame-Options`、弱 `Referrer-Policy`、缺 `Referrer-Policy`、HSTS `max-age` 过短、HSTS 缺 `includeSubDomains`、`X-Powered-By` 与 `Server` 版本号泄露。

~~~bash
python -m unittest -v security_headers_audit
~~~

完整代码如下：

~~~python
"""检查 HTTP 安全响应头：CSP、X-Content-Type-Options、X-Frame-Options、Referrer-Policy、HSTS 等。"""

ALLOWED_REFERRER = {
    "no-referrer",
    "same-origin",
    "strict-origin",
    "strict-origin-when-cross-origin",
}
MIN_HSTS_MAX_AGE = 15552000


def parse_headers(raw):
    headers = {}
    for line in raw.splitlines():
        if not line.strip():
            continue
        if ":" not in line:
            raise ValueError(f"invalid header line: {line!r}")
        name, value = line.split(":", 1)
        key = name.strip().lower()
        if key in headers:
            headers[key] = headers[key] + ", " + value.strip()
        else:
            headers[key] = value.strip()
    return headers


def audit_headers(headers):
    issues = []
    csp = headers.get("content-security-policy", "").lower()
    if "content-security-policy" not in headers:
        issues.append("missing Content-Security-Policy")
    else:
        if "'unsafe-inline'" in csp:
            issues.append("CSP allows 'unsafe-inline'")
        if "'unsafe-eval'" in csp:
            issues.append("CSP allows 'unsafe-eval'")
    if headers.get("x-content-type-options", "").lower() != "nosniff":
        issues.append("X-Content-Type-Options should be nosniff")
    xfo = headers.get("x-frame-options", "").lower()
    if xfo not in ("deny", "sameorigin") and "frame-ancestors" not in csp:
        issues.append("missing X-Frame-Options or CSP frame-ancestors")
    referrer = headers.get("referrer-policy", "").lower()
    if not referrer:
        issues.append("missing Referrer-Policy")
    elif referrer not in ALLOWED_REFERRER:
        issues.append(f"weak Referrer-Policy: {referrer}")
    hsts = headers.get("strict-transport-security")
    if not hsts:
        issues.append("missing Strict-Transport-Security")
    else:
        directives = {}
        for part in hsts.split(";"):
            part = part.strip()
            if not part:
                continue
            name, _, value = part.partition("=")
            directives[name.strip().lower()] = value.strip()
        max_age = directives.get("max-age", "")
        if not max_age.isdigit() or int(max_age) < MIN_HSTS_MAX_AGE:
            issues.append("HSTS max-age below 15552000")
        if "includesubdomains" not in directives:
            issues.append("HSTS missing includeSubDomains")
    if "x-powered-by" in headers:
        issues.append("X-Powered-By reveals stack")
    server = headers.get("server", "")
    if any(char.isdigit() for char in server):
        issues.append(f"Server header exposes version: {server}")
    return issues


if __name__ == "__main__":
    import unittest

    SECURE = """Content-Security-Policy: default-src 'self'; frame-ancestors 'none'
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: strict-origin-when-cross-origin
Strict-Transport-Security: max-age=31536000; includeSubDomains
Server: cloudflare
"""

    class SecurityHeadersAuditTest(unittest.TestCase):
        def test_parse_headers(self):
            headers = parse_headers(SECURE)
            self.assertEqual(headers["x-content-type-options"], "nosniff")
            self.assertEqual(headers["server"], "cloudflare")

        def test_parse_headers_merges_duplicates(self):
            headers = parse_headers("Set-Cookie: a=1\nset-cookie: b=2\n")
            self.assertEqual(headers["set-cookie"], "a=1, b=2")

        def test_parse_headers_rejects_invalid_line(self):
            with self.assertRaises(ValueError):
                parse_headers("not a header line\n")

        def test_audit_secure_headers_clean(self):
            self.assertEqual(audit_headers(parse_headers(SECURE)), [])

        def test_missing_csp_reported(self):
            headers = parse_headers(SECURE)
            del headers["content-security-policy"]
            self.assertIn("missing Content-Security-Policy", audit_headers(headers))

        def test_csp_unsafe_inline_reported(self):
            headers = parse_headers(SECURE)
            headers["content-security-policy"] = "default-src 'self' 'unsafe-inline'"
            self.assertIn("CSP allows 'unsafe-inline'", audit_headers(headers))

        def test_csp_unsafe_eval_reported(self):
            headers = parse_headers(SECURE)
            headers["content-security-policy"] = "script-src 'self' 'unsafe-eval'"
            self.assertIn("CSP allows 'unsafe-eval'", audit_headers(headers))

        def test_wrong_content_type_options_reported(self):
            headers = parse_headers(SECURE)
            headers["x-content-type-options"] = "sniff"
            self.assertIn("X-Content-Type-Options should be nosniff", audit_headers(headers))

        def test_csp_frame_ancestors_covers_xfo(self):
            headers = parse_headers(SECURE)
            del headers["x-frame-options"]
            self.assertEqual(audit_headers(headers), [])
            headers["content-security-policy"] = "default-src 'self'"
            self.assertIn("missing X-Frame-Options or CSP frame-ancestors", audit_headers(headers))

        def test_weak_referrer_policy_reported(self):
            headers = parse_headers(SECURE)
            headers["referrer-policy"] = "unsafe-url"
            self.assertIn("weak Referrer-Policy: unsafe-url", audit_headers(headers))

        def test_missing_referrer_policy_reported(self):
            headers = parse_headers(SECURE)
            del headers["referrer-policy"]
            self.assertIn("missing Referrer-Policy", audit_headers(headers))

        def test_hsts_short_max_age_reported(self):
            headers = parse_headers(SECURE)
            headers["strict-transport-security"] = "max-age=3600; includeSubDomains"
            self.assertIn("HSTS max-age below 15552000", audit_headers(headers))

        def test_hsts_missing_include_subdomains_reported(self):
            headers = parse_headers(SECURE)
            headers["strict-transport-security"] = "max-age=31536000"
            self.assertIn("HSTS missing includeSubDomains", audit_headers(headers))

        def test_x_powered_by_reported(self):
            headers = parse_headers(SECURE)
            headers["x-powered-by"] = "Express"
            self.assertIn("X-Powered-By reveals stack", audit_headers(headers))

        def test_server_version_reported(self):
            headers = parse_headers(SECURE)
            headers["server"] = "nginx/1.25.3"
            self.assertIn("Server header exposes version: nginx/1.25.3", audit_headers(headers))

    unittest.main()
~~~

## 工程思考

实际巡检时把 `curl -sI https://example.com` 的输出喂给 `parse_headers` 即可；注意重定向链上每一跳都要检查，HSTS 只在 HTTPS 响应里才有意义。CSP 的 `'unsafe-inline'` 检查是简化版：带 nonce 或 hash 的白名单场景可能需要 `'unsafe-inline'` 作为回退，这时应该人工复核而不是直接判失败。`frame-ancestors` 只能出现在 CSP 的 HTTP 头里，写在 `<meta>` 标签中无效。

安全头不是越严越好：`Cross-Origin-Embedder-Policy: require-corp` 会挡掉没有 CORP 头的第三方资源，`Permissions-Policy` 需要按功能逐项开放。先在报告模式下观察，再逐步收紧。

## 升级方向

可以加 `Permissions-Policy` 与 COOP/COEP/CORP 检查、重定向链批量扫描、把 `curl -sI` 输出接进来做 CLI、对 CSP 指令做完整解析（区分 `default-src` 与 `script-src` 的 `'unsafe-inline'` 差异）。

## 参考资料

- [OWASP Secure Headers Project](https://owasp.org/www-project-secure-headers/)
- [MDN: HTTP headers](https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers)
- [MDN: Content-Security-Policy](https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Content-Security-Policy)
- [MDN: Strict-Transport-Security](https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Strict-Transport-Security)
- [RFC 6797: HTTP Strict Transport Security (HSTS)](https://www.rfc-editor.org/rfc/rfc6797)
