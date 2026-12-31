---
title: "CORS 别配成反射任意来源：写一个响应头审计器"
date: 2027-01-06
category: security
tags: [security, cors, http, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# CORS 别配成反射任意来源：写一个响应头审计器

## 真实痛点

CORS 配置常见三种翻车：把 `Access-Control-Allow-Origin` 设成 `*` 同时打开 `Allow-Credentials: true`（浏览器会拒绝，但说明配置本身就是错的，很多框架还会把它变成“反射请求来源”）；为了省事把请求里的 `Origin` 原样写回响应头，等于允许任意网站带凭据读取接口；用 `Origin: null` 当白名单，结果沙箱 iframe、`data:` URL、本地文件都能通过。还有一种更隐蔽：按来源返回不同的 `ACAO` 却没加 `Vary: Origin`，CDN 或代理缓存把 A 站点的响应发给了 B 站点。

把一次响应里的 CORS 头解析出来逐条审计，能在上线前或巡检时发现这些问题。

## 核心原理

- **`parse_headers(raw)`**：把 `["Access-Control-Allow-Origin: *", ...]` 这类响应头行解析成小写键的字典；同名的多行合并成逗号分隔（`Vary` 常常出现多行）；没有冒号的行忽略。
- **`audit_cors(headers)`** 返回 `(severity, code, message)` 列表：
  - 没有 `Access-Control-Allow-Origin` → 未启用 CORS，返回空列表；
  - `*` 加 `Allow-Credentials: true` → `high` / `wildcard_with_credentials`；
  - 只有 `*` → `low` / `wildcard_origin`，提醒确认只用于公开内容；
  - `null` → `high` / `null_origin`；
  - 具体来源加 `Allow-Credentials: true`：缺少 `Vary: Origin` 报 `medium` / `missing_vary_origin`，同时给出 `low` / `credentialed_origin` 提醒确认来源在白名单内；`Allow-Methods: *` 报 `medium` / `wildcard_methods`，`Allow-Headers: *` 报 `medium` / `wildcard_headers_with_credentials`。
- **通配符与凭据的边界**：带凭据的请求里浏览器把 `*` 当作字面量，不会匹配任何方法或头；所以这两个通配符既容易写错，也说明配置没有按最小权限列出白名单。

## 完整可运行代码

保存为 `cors_audit.py`，要求 Python 3.11+，只使用标准库。测试覆盖响应头解析与小写化、重复头合并、无 CORS 头、通配符加凭据、单独通配符、`null` 来源、缺 `Vary: Origin`、带 `Vary: Origin`、方法通配符与请求头通配符。

~~~bash
python -m unittest -v cors_audit
~~~

完整代码如下：

~~~python
"""CORS 响应头审计：找出通配符、反射与凭据组合的风险。"""


def parse_headers(raw):
    headers = {}
    for line in raw:
        if ":" not in line:
            continue
        name, value = line.split(":", 1)
        key = name.strip().lower()
        value = value.strip()
        if key in headers:
            headers[key] = headers[key] + "," + value
        else:
            headers[key] = value
    return headers


def audit_cors(headers):
    findings = []
    origin = headers.get("access-control-allow-origin")
    if origin is None:
        return findings
    origin = origin.strip()
    credentials = headers.get("access-control-allow-credentials", "").lower() == "true"

    if origin == "*":
        if credentials:
            findings.append(
                (
                    "high",
                    "wildcard_with_credentials",
                    "Access-Control-Allow-Origin: * 与 Allow-Credentials: true 组合不合法且暴露凭据读取",
                )
            )
        else:
            findings.append(
                ("low", "wildcard_origin", "通配符来源允许任意站点读取响应，请确认只用于公开内容")
            )
        return findings

    if origin == "null":
        findings.append(
            ("high", "null_origin", "允许 null 来源可被沙箱 iframe 或本地文件利用")
        )
        return findings

    if credentials:
        vary_tokens = [token.strip().lower() for token in headers.get("vary", "").split(",")]
        if "origin" not in vary_tokens:
            findings.append(
                (
                    "medium",
                    "missing_vary_origin",
                    "按请求来源返回 ACAO 时缺少 Vary: Origin，缓存可能把凭据响应串给其他来源",
                )
            )
        findings.append(
            (
                "low",
                "credentialed_origin",
                f"响应只允许来源 {origin} 携带凭据，请确认它在白名单内",
            )
        )
        if headers.get("access-control-allow-methods", "").strip() == "*":
            findings.append(
                ("medium", "wildcard_methods", "Allow-Methods 使用通配符，请改为明确的方法列表")
            )
        if headers.get("access-control-allow-headers", "").strip() == "*":
            findings.append(
                (
                    "medium",
                    "wildcard_headers_with_credentials",
                    "Allow-Headers 使用通配符并携带凭据，请改为明确的请求头列表",
                )
            )
    return findings


if __name__ == "__main__":
    import unittest

    class CorsAuditTest(unittest.TestCase):
        def test_parse_headers_lowercases_and_strips(self):
            headers = parse_headers(
                ["Access-Control-Allow-Origin:  * ", "Content-Type: text/html"]
            )
            self.assertEqual(headers["access-control-allow-origin"], "*")
            self.assertEqual(headers["content-type"], "text/html")

        def test_parse_headers_merges_duplicates(self):
            headers = parse_headers(["Vary: Accept-Encoding", "vary: Origin"])
            self.assertEqual(headers["vary"], "Accept-Encoding,Origin")

        def test_no_cors_headers_no_findings(self):
            self.assertEqual(audit_cors({}), [])

        def test_wildcard_with_credentials_is_high(self):
            headers = {
                "access-control-allow-origin": "*",
                "access-control-allow-credentials": "true",
            }
            codes = [(severity, code) for severity, code, _ in audit_cors(headers)]
            self.assertEqual(codes, [("high", "wildcard_with_credentials")])

        def test_wildcard_without_credentials_is_low(self):
            findings = audit_cors({"access-control-allow-origin": "*"})
            self.assertEqual(
                [(severity, code) for severity, code, _ in findings],
                [("low", "wildcard_origin")],
            )

        def test_null_origin_is_high(self):
            findings = audit_cors({"access-control-allow-origin": "null"})
            self.assertEqual(
                [(severity, code) for severity, code, _ in findings],
                [("high", "null_origin")],
            )

        def test_credentialed_origin_without_vary_is_medium(self):
            headers = {
                "access-control-allow-origin": "https://app.example.com",
                "access-control-allow-credentials": "true",
            }
            codes = [code for _, code, _ in audit_cors(headers)]
            self.assertIn("missing_vary_origin", codes)
            self.assertIn("credentialed_origin", codes)

        def test_credentialed_origin_with_vary_is_ok(self):
            headers = {
                "access-control-allow-origin": "https://app.example.com",
                "access-control-allow-credentials": "true",
                "vary": "Accept-Encoding, Origin",
            }
            codes = [code for _, code, _ in audit_cors(headers)]
            self.assertNotIn("missing_vary_origin", codes)
            self.assertEqual(codes, ["credentialed_origin"])

        def test_wildcard_methods_flagged(self):
            headers = {
                "access-control-allow-origin": "https://app.example.com",
                "access-control-allow-credentials": "true",
                "access-control-allow-methods": "*",
                "vary": "Origin",
            }
            codes = [code for _, code, _ in audit_cors(headers)]
            self.assertIn("wildcard_methods", codes)

        def test_wildcard_headers_with_credentials_flagged(self):
            headers = {
                "access-control-allow-origin": "https://app.example.com",
                "access-control-allow-credentials": "true",
                "access-control-allow-headers": "*",
                "vary": "Origin",
            }
            codes = [code for _, code, _ in audit_cors(headers)]
            self.assertIn("wildcard_headers_with_credentials", codes)

    unittest.main()
~~~

## 工程思考

审计器只能看单个响应的头，判断不了“服务端是否在反射任意来源”。要抓反射，需要拿两个不同的 `Origin` 各请求一次，对比响应里的 `ACAO` 是否跟着变：如果 `Origin: https://evil.example` 也被原样写回，就说明没有白名单。上线前用测试环境请求一次，把响应头喂给 `parse_headers()` 再 `audit_cors()`，比肉眼看配置可靠。

`null` 来源比看起来危险：沙箱 iframe、`data:` URL、`file://` 页面以及某些重定向后的请求都会带 `Origin: null`，把它加进白名单等于对这些场景开放。带凭据的 CORS 应该明确列出允许的来源、方法和请求头，并且响应里加 `Vary: Origin`；如果接口不需要跨站携带 Cookie，就别开 `Allow-Credentials`，用 token 放在 `Authorization` 头里更简单。

CORS 不是服务端鉴权。它只控制浏览器里其他站点能否读取响应，不能阻止非浏览器客户端直接调用接口；真正的权限检查仍然要在服务端做。

## 升级方向

可以自动发两组不同 `Origin` 的请求对比是否反射、支持 `Access-Control-Max-Age` 过大提示、输出 JSON 供 CI 汇总、把审计接入部署后检查脚本，以及结合 CSP 审计一起输出安全响应头体检报告。

## 参考资料

- [MDN: Cross-Origin Resource Sharing (CORS)](https://developer.mozilla.org/en-US/docs/Web/HTTP/CORS)
- [Fetch Standard](https://fetch.spec.whatwg.org/)
- [OWASP Web Security Testing Guide](https://owasp.org/www-project-web-security-testing-guide/)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
