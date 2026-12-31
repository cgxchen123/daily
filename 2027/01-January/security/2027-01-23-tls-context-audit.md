---
title: "别把 TLS 证书校验关掉：用默认上下文与配置审计守住连接"
date: 2027-01-23
category: security
tags: [security, tls, ssl, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 别把 TLS 证书校验关掉：用默认上下文与配置审计守住连接

## 真实痛点

调用 HTTPS 接口报证书错误，网上搜到的“最快解决办法”是 `verify=False` 或者 `ssl._create_unverified_context()`——连接立刻通了，中间人也能立刻解密和篡改所有流量。还有人在自定义 `SSLContext` 时只关了 `check_hostname`，以为“证书还是验的没关系”，结果攻击者拿任意域名的有效证书就能冒充目标站点。证书校验、主机名校验和最低 TLS 版本缺一不可，用 `ssl.create_default_context()` 建上下文，再用一个小审计函数检查配置，就能避免这类“为了跑通而关安全”的改动混进代码。

## 核心原理

- **`build_context(min_version, cafile)`**：基于 `ssl.create_default_context()` 创建客户端上下文，显式设置 `verify_mode = ssl.CERT_REQUIRED`、`check_hostname = True`、`minimum_version = TLSv1_2`（可传 TLSv1_3 或内部 CA 文件）。
- **`audit_context(context)`** 返回 `(severity, code, message)`：
  - `verify_mode` 不是 `CERT_REQUIRED` → `high` / `verify_disabled`；
  - `check_hostname` 为假 → `high` / `hostname_check_disabled`；
  - `minimum_version` 低于 TLS 1.2 → `medium` / `weak_min_version`。
- **`audit_url(url)`**：URL 协议不是 `https`（如 `http://`、`ftp://`）→ `high` / `insecure_scheme`，适合检查 webhook、回调地址配置。
- **测试覆盖**：默认上下文无问题、TLS 1.3 上下文通过、关闭校验与关闭主机名分别或同时被识别、TLS 1.0/1.1 最低版本被标出、明文 URL 与其他协议被标出，以及每次 `build_context()` 返回新实例。

## 完整可运行代码

保存为 `tls_client.py`，要求 Python 3.11+，只使用标准库。测试覆盖安全默认值、自定义最低版本、新实例、干净默认上下文、关闭校验与主机名、只关主机名、弱最低版本（TLS 1.1 与 TLS 1.0）、明文 HTTP，以及其他非 HTTPS 协议。

~~~bash
python -m unittest -v tls_client
~~~

完整代码如下：

~~~python
"""TLS 客户端配置检查：默认证书校验、最低版本与明文 URL。"""

import ssl
from urllib.parse import urlparse


def build_context(min_version=ssl.TLSVersion.TLSv1_2, cafile=None):
    context = ssl.create_default_context(cafile=cafile)
    context.minimum_version = min_version
    context.verify_mode = ssl.CERT_REQUIRED
    context.check_hostname = True
    return context


def audit_context(context):
    findings = []
    if context.verify_mode != ssl.CERT_REQUIRED:
        findings.append(("high", "verify_disabled", "certificate verification is not required"))
    if not context.check_hostname:
        findings.append(("high", "hostname_check_disabled", "hostname checking is disabled"))
    if context.minimum_version < ssl.TLSVersion.TLSv1_2:
        findings.append(
            ("medium", "weak_min_version", f"minimum TLS version is {context.minimum_version.name}")
        )
    return findings


def audit_url(url):
    parsed = urlparse(url)
    if parsed.scheme != "https":
        return [("high", "insecure_scheme", f"URL is not https: {url}")]
    return []


if __name__ == "__main__":
    import unittest

    class TlsClientTest(unittest.TestCase):
        def test_build_context_secure_defaults(self):
            context = build_context()
            self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(context.check_hostname)
            self.assertEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)

        def test_build_context_custom_min_version(self):
            context = build_context(min_version=ssl.TLSVersion.TLSv1_3)
            self.assertEqual(context.minimum_version, ssl.TLSVersion.TLSv1_3)
            self.assertEqual(audit_context(context), [])

        def test_build_context_returns_new_instance(self):
            self.assertIsNot(build_context(), build_context())

        def test_audit_clean_default_context_has_no_findings(self):
            self.assertEqual(audit_context(ssl.create_default_context()), [])

        def test_audit_detects_disabled_verification_and_hostname(self):
            context = build_context()
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
            codes = [(severity, code) for severity, code, _ in audit_context(context)]
            self.assertEqual(
                codes,
                [("high", "verify_disabled"), ("high", "hostname_check_disabled")],
            )

        def test_audit_detects_hostname_only(self):
            context = build_context()
            context.check_hostname = False
            codes = [code for _, code, _ in audit_context(context)]
            self.assertEqual(codes, ["hostname_check_disabled"])

        def test_audit_detects_weak_min_version(self):
            context = build_context()
            context.minimum_version = ssl.TLSVersion.TLSv1_1
            findings = audit_context(context)
            self.assertEqual(
                [(severity, code) for severity, code, _ in findings],
                [("medium", "weak_min_version")],
            )

        def test_audit_detects_tls10_min_version(self):
            context = build_context()
            context.minimum_version = ssl.TLSVersion.TLSv1
            findings = audit_context(context)
            self.assertEqual([code for _, code, _ in findings], ["weak_min_version"])

        def test_audit_url_flags_plain_http(self):
            findings = audit_url("http://example.com/api")
            self.assertEqual(
                [(severity, code) for severity, code, _ in findings],
                [("high", "insecure_scheme")],
            )
            self.assertEqual(audit_url("https://example.com/api"), [])

        def test_audit_url_flags_other_schemes(self):
            findings = audit_url("ftp://example.com/file")
            self.assertEqual([code for _, code, _ in findings], ["insecure_scheme"])

    unittest.main()
~~~

## 工程思考

证书报错时不要关校验：先看是证书过期、域名不匹配还是缺少中间证书，再修。内网自签证书的正确做法是把内部 CA 通过 `cafile` 传给 `create_default_context()`，而不是设 `CERT_NONE`。`requests`、`httpx` 默认都会校验证书与主机名，`urllib.request.urlopen()` 在现代 Python 里也默认校验——反模式通常来自从旧代码复制来的 `ssl._create_unverified_context()` 或 `verify=False`。

`audit_context()` 可以放进启动预检或代码审查脚本：把项目里构造的 SSLContext 传进去，`high` 级别直接失败。TLS 1.0 和 1.1 在 Python 3.12 里设置时已经会发出 `DeprecationWarning`，最低版本应该设为 TLS 1.2 或 1.3。`audit_url()` 则适合在加载配置时检查 webhook、回调、镜像地址是不是明文 `http://`。

## 升级方向

可以支持证书固定（pinning）配置、mTLS 客户端证书检查、用 AST 扫描代码里的 `verify=False` 与 `_create_unverified_context` 调用、检查 `minimum_version` 策略可配置，以及验证内部 CA 文件是否可读。

## 参考资料

- [Python ssl](https://docs.python.org/3/library/ssl.html)
- [Python ssl: Security considerations](https://docs.python.org/3/library/ssl.html#ssl-security)
- [OWASP Transport Layer Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Transport_Layer_Security_Cheat_Sheet.html)
- [CWE-295: Improper Certificate Validation](https://cwe.mitre.org/data/definitions/295.html)
