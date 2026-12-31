---
title: "下载链接别永久有效：用 HMAC 签名与过期时间保护资源 URL"
date: 2026-12-22
category: security
tags: [security, signed-url, hmac, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 下载链接别永久有效：用 HMAC 签名与过期时间保护资源 URL

> 补档说明：本文归档日期为 2026-12-22；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

给用户发文件下载链接，最常见的是 `/files/report.pdf` 直接返回文件：路径一猜就中，改个文件名就能下载别人的资料。于是有人把文件名换成随机 UUID，觉得“猜不到就安全”——但链接一旦被转发、进浏览器历史或日志，就永久有效，也没有撤销手段。

签名 URL（signed URL）是对象存储常用的方案：链接里带上过期时间与基于路径的 HMAC 签名，服务端验证签名与时间，过期或不匹配就拒绝。不需要数据库记录每个链接，也不需要登录态，适合下载、分享、临时访问。

## 核心原理

- **签名内容**：`path + "\n" + expires`。用 `HMAC-SHA256(secret, payload)` 计算摘要，再转成 URL 安全的 Base64 并去掉末尾的 `=`（`_sign()`）。
- **生成链接 `sign_url(url, secret, ttl, now=None)`**：`expires = int(now 或 time.time()) + ttl`；解析原 URL，保留已有查询参数与 fragment（去掉旧的 `expires`/`signature`），追加 `expires` 与 `signature` 后重新拼接。
- **验证 `verify_url(url, secret, now=None)`**：缺少 `expires` 或 `signature` 返回 `False`；`expires` 不是整数返回 `False`；当前时间大于 `expires` 返回 `False`；重新计算签名并用 `hmac.compare_digest` 恒定时间比较。
- **边界**：`now == expires` 仍有效，`now > expires` 过期；篡改路径、篡改过期时间、换密钥都会让签名不匹配；`ttl <= 0` 或 `secret` 为空抛 `ValueError`。
- **URL 安全**：签名只含 Base64 URL 安全字符，不会出现 `+`、`/`、`=`。

## 完整可运行代码

保存为 `signed_url.py`，要求 Python 3.11+，只使用标准库。测试覆盖有效期内验证、过期拒绝、篡改路径、篡改过期时间、错误密钥、缺失或非法参数、保留原有查询参数与 fragment、签名 URL 安全字符、不同路径签名不同和非法参数。

~~~bash
python -m unittest -v signed_url
~~~

完整代码如下：

~~~python
from __future__ import annotations

import base64
import hashlib
import hmac
import time
import unittest
from dataclasses import dataclass
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit


@dataclass(frozen=True)
class SignedUrl:
    url: str
    expires: int
    signature: str


def _sign(secret: str, path: str, expires: int) -> str:
    payload = f"{path}\n{expires}".encode("utf-8")
    digest = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def sign_url(url: str, *, secret: str, ttl: int, now: float | None = None) -> SignedUrl:
    if ttl <= 0:
        raise ValueError("ttl must be > 0")
    if not secret:
        raise ValueError("secret must be non-empty")
    timestamp = int(time.time() if now is None else now)
    expires = timestamp + ttl
    parts = urlsplit(url)
    signature = _sign(secret, parts.path, expires)
    query = parse_qs(parts.query, keep_blank_values=True)
    pairs = [
        (key, value)
        for key, values in query.items()
        if key not in ("expires", "signature")
        for value in values
    ]
    pairs.append(("expires", str(expires)))
    pairs.append(("signature", signature))
    signed = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(pairs), parts.fragment))
    return SignedUrl(url=signed, expires=expires, signature=signature)


def verify_url(url: str, *, secret: str, now: float | None = None) -> bool:
    parts = urlsplit(url)
    query = parse_qs(parts.query, keep_blank_values=True)
    expires_values = query.get("expires")
    signature_values = query.get("signature")
    if not expires_values or not signature_values:
        return False
    try:
        expires = int(expires_values[0])
    except ValueError:
        return False
    timestamp = int(time.time() if now is None else now)
    if timestamp > expires:
        return False
    expected = _sign(secret, parts.path, expires)
    return hmac.compare_digest(expected, signature_values[0])


class SignedUrlTests(unittest.TestCase):
    BASE = "https://cdn.example.com/file/report.pdf"

    def test_signed_url_verifies_before_expiry(self) -> None:
        signed = sign_url(self.BASE, secret="s3cret", ttl=300, now=1000)
        self.assertEqual(signed.expires, 1300)
        self.assertIn("expires=1300", signed.url)
        self.assertIn("signature=", signed.url)
        self.assertTrue(verify_url(signed.url, secret="s3cret", now=1000))
        self.assertTrue(verify_url(signed.url, secret="s3cret", now=1300))

    def test_expired_url_is_rejected(self) -> None:
        signed = sign_url(self.BASE, secret="s3cret", ttl=300, now=1000)
        self.assertFalse(verify_url(signed.url, secret="s3cret", now=1301))

    def test_tampered_path_is_rejected(self) -> None:
        signed = sign_url(self.BASE, secret="s3cret", ttl=300, now=1000)
        tampered = signed.url.replace("report.pdf", "secret.pdf")
        self.assertFalse(verify_url(tampered, secret="s3cret", now=1000))

    def test_tampered_expiry_is_rejected(self) -> None:
        signed = sign_url(self.BASE, secret="s3cret", ttl=300, now=1000)
        tampered = signed.url.replace("expires=1300", "expires=9999")
        self.assertFalse(verify_url(tampered, secret="s3cret", now=1000))

    def test_wrong_secret_is_rejected(self) -> None:
        signed = sign_url(self.BASE, secret="s3cret", ttl=300, now=1000)
        self.assertFalse(verify_url(signed.url, secret="other", now=1000))

    def test_missing_or_invalid_parameters_are_rejected(self) -> None:
        self.assertFalse(verify_url(self.BASE, secret="s3cret", now=1000))
        self.assertFalse(verify_url(self.BASE + "?expires=abc&signature=x", secret="s3cret", now=1000))
        self.assertFalse(verify_url(self.BASE + "?expires=1300", secret="s3cret", now=1000))
        self.assertFalse(verify_url(self.BASE + "?signature=abc", secret="s3cret", now=1000))

    def test_existing_query_and_fragment_are_preserved(self) -> None:
        url = "https://cdn.example.com/a?download=1#top"
        signed = sign_url(url, secret="s3cret", ttl=60, now=1000)
        self.assertIn("download=1", signed.url)
        self.assertTrue(signed.url.endswith("#top"))
        self.assertTrue(verify_url(signed.url, secret="s3cret", now=1000))

    def test_signature_is_url_safe(self) -> None:
        signed = sign_url(self.BASE, secret="s3cret", ttl=300, now=1000)
        self.assertNotIn("+", signed.signature)
        self.assertNotIn("/", signed.signature)
        self.assertNotIn("=", signed.signature)

    def test_different_paths_have_different_signatures(self) -> None:
        first = sign_url("https://cdn.example.com/a.pdf", secret="s3cret", ttl=300, now=1000)
        second = sign_url("https://cdn.example.com/b.pdf", secret="s3cret", ttl=300, now=1000)
        self.assertNotEqual(first.signature, second.signature)

    def test_invalid_arguments_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            sign_url(self.BASE, secret="s3cret", ttl=0)
        with self.assertRaises(ValueError):
            sign_url(self.BASE, secret="", ttl=60)
        with self.assertRaises(ValueError):
            sign_url(self.BASE, secret="s3cret", ttl=-5)


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

本文的签名只覆盖路径与过期时间，其他查询参数（如 `download=1`）不参与签名：篡改它们不会让签名失效。如果这些参数影响返回内容或权限，应该把它们按固定顺序排序后一起纳入签名内容，并在验证时用同样的规则重建。

签名 URL 会出现在浏览器历史、访问日志和 Referer 里，所以：必须走 HTTPS；TTL 要短（下载文件几分钟到几小时足够）；敏感资源不要用长期有效的链接；密钥不能写进代码，应放在密钥管理服务里并支持轮换——验证时可以依次尝试当前密钥与上一把密钥，平滑过渡。

签名 URL 是无状态的，无法单独撤销某一条未过期的链接。需要即时撤销时，可以加 `nonce` 并在服务端记录已撤销列表，或者给 URL 绑定用户/会话，或者轮换密钥让所有旧链接失效。校验时用 `hmac.compare_digest` 而不是 `==`，避免时序攻击。

## 升级方向

可以把 HTTP 方法、全部查询参数、客户端 IP 或用户 ID 纳入签名，支持多密钥轮换，生成一次性链接，或者与 CDN 的签名参数格式对齐。

## 参考资料

- [AWS: Sharing objects using presigned URLs](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html)
- [Python hmac](https://docs.python.org/3/library/hmac.html)
- [Python hashlib](https://docs.python.org/3/library/hashlib.html)
- [Python urllib.parse](https://docs.python.org/3/library/urllib.parse.html)
- [OWASP: Insecure Direct Object Reference Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Insecure_Direct_Object_Reference_Prevention_Cheat_Sheet.html)
