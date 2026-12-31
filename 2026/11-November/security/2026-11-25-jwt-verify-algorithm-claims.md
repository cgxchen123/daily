---
title: "JWT 校验别只解码不验签：固定算法白名单并检查 exp、nbf 与 aud"
date: 2026-11-25
category: security
tags: [security, jwt, authentication, hmac, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# JWT 校验别只解码不验签：固定算法白名单并检查 exp、nbf 与 aud

> 补档说明：本文归档日期为 2026-11-25；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

JWT 由三段 base64url 组成：`header.payload.signature`。因为前两段只是编码不是加密，任何人都能解开看到内容，也能随便改 payload。最常见的错误是“只解码不验签”：服务端拿到 token 直接 `base64` 解出 `sub` 就相信了，攻击者把 `sub` 改成管理员即可越权。

另一类错误是信任 header 里的 `alg`：攻击者把算法改成 `none`（去掉签名），或者把 `RS256` 改成 `HS256`（诱导服务端用公钥当 HMAC 密钥），就能伪造任意 token。就算验了签名，不检查 `exp`（过期时间）、`nbf`（生效时间）、`aud`（受众）与 `iss`（签发者），过期 token 或别的服务签发的 token 仍然能通过。

## 核心原理

严格按固定步骤校验 HS256 令牌：

1. **格式**：必须恰好三段，base64url 解码失败直接拒绝。
2. **算法白名单**：先解析 header，只接受 `alg == "HS256"`；`none`、`RS256` 或其他值一律拒绝，绝不按 header 声明的算法动态分派。
3. **验签**：用 `HMAC-SHA256(secret, "header.payload")` 计算期望签名，与 token 中的签名用 `hmac.compare_digest` 比较（恒定时间），不相等就拒绝。
4. **声明校验**：`exp` 必须存在且为数字，`now > exp + leeway` 视为过期；`nbf` 存在时 `now + leeway < nbf` 视为尚未生效；`iat` 存在且晚于当前时间加 leeway 视为签发时间异常；传入 `audience` 时要求 `aud`（字符串或数组）包含它；传入 `issuer` 时要求 `iss` 相等。
5. **任何失败都抛 `ValueError`**，不返回部分解析结果；`leeway` 用于容忍服务之间的时钟偏差。

## 完整可运行代码

保存为 `jwt_verify.py`，要求 Python 3.11+，只使用标准库（`hmac`、`hashlib`、`base64`、`json`）。测试覆盖正常校验、篡改 payload/签名、错误密钥、`alg=none` 与其他算法、过期与 leeway、缺 `exp`、`nbf`/`iat`、`aud`/`iss` 与格式错误。

~~~bash
python jwt_verify.py
python -m unittest -v jwt_verify
~~~

完整代码如下：

~~~python
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import unittest
from typing import Any

ALLOWED_ALGORITHMS = {"HS256"}


def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    if not isinstance(text, str) or not text:
        raise ValueError("invalid base64url segment")
    padded = text + "=" * (-len(text) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii"))
    except (ValueError, UnicodeError) as exc:
        raise ValueError("invalid base64url segment") from exc


def _sign(signing_input: bytes, secret: str) -> bytes:
    return hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()


def issue_hs256(payload: dict[str, Any], secret: str, *, header: dict[str, Any] | None = None) -> str:
    header = header if header is not None else {"alg": "HS256", "typ": "JWT"}
    encoded_header = b64url_encode(json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    encoded_payload = b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    signing_input = f"{encoded_header}.{encoded_payload}".encode("ascii")
    signature = b64url_encode(_sign(signing_input, secret))
    return f"{encoded_header}.{encoded_payload}.{signature}"


def verify(
    token: str,
    secret: str,
    *,
    now: float,
    audience: str | None = None,
    issuer: str | None = None,
    leeway: float = 0.0,
) -> dict[str, Any]:
    if not isinstance(token, str):
        raise ValueError("token must be a string")
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("malformed token")
    header_b64, payload_b64, signature_b64 = parts
    try:
        header = json.loads(b64url_decode(header_b64))
    except json.JSONDecodeError as exc:
        raise ValueError("invalid token JSON") from exc
    if not isinstance(header, dict):
        raise ValueError("token header must be an object")
    algorithm = header.get("alg")
    if algorithm not in ALLOWED_ALGORITHMS:
        raise ValueError(f"unsupported algorithm: {algorithm!r}")
    try:
        payload = json.loads(b64url_decode(payload_b64))
    except json.JSONDecodeError as exc:
        raise ValueError("invalid token JSON") from exc
    if not isinstance(payload, dict):
        raise ValueError("token payload must be an object")
    provided_signature = b64url_decode(signature_b64)
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_signature = _sign(signing_input, secret)
    if not hmac.compare_digest(expected_signature, provided_signature):
        raise ValueError("invalid signature")
    exp = payload.get("exp")
    if exp is None:
        raise ValueError("missing exp claim")
    if not isinstance(exp, (int, float)) or isinstance(exp, bool):
        raise ValueError("exp must be a number")
    if now > exp + leeway:
        raise ValueError("token expired")
    nbf = payload.get("nbf")
    if nbf is not None:
        if not isinstance(nbf, (int, float)) or isinstance(nbf, bool):
            raise ValueError("nbf must be a number")
        if now + leeway < nbf:
            raise ValueError("token not yet valid")
    iat = payload.get("iat")
    if iat is not None and isinstance(iat, (int, float)) and not isinstance(iat, bool) and iat > now + leeway:
        raise ValueError("token issued in the future")
    if audience is not None:
        aud = payload.get("aud")
        audiences = aud if isinstance(aud, list) else [aud]
        if audience not in audiences:
            raise ValueError("audience mismatch")
    if issuer is not None and payload.get("iss") != issuer:
        raise ValueError("issuer mismatch")
    return payload


class JwtVerifyTests(unittest.TestCase):
    SECRET = "test-secret-key"

    def token(self, payload: dict[str, Any], secret: str | None = None, **kwargs: Any) -> str:
        return issue_hs256(payload, secret or self.SECRET, **kwargs)

    def base_payload(self) -> dict[str, Any]:
        return {"sub": "user-1", "exp": 1000, "aud": "api", "iss": "auth"}

    def test_valid_token_returns_payload(self) -> None:
        payload = self.base_payload()
        token = self.token(payload)
        self.assertEqual(verify(token, self.SECRET, now=900, audience="api", issuer="auth"), payload)

    def test_tampered_payload_is_rejected(self) -> None:
        token = self.token(self.base_payload())
        header, _, signature = token.split(".")
        changed = dict(self.base_payload(), sub="admin")
        forged_payload = b64url_encode(json.dumps(changed, separators=(",", ":"), sort_keys=True).encode("utf-8"))
        with self.assertRaisesRegex(ValueError, "invalid signature"):
            verify(f"{header}.{forged_payload}.{signature}", self.SECRET, now=900)

    def test_tampered_signature_is_rejected(self) -> None:
        token = self.token(self.base_payload())
        header, payload, _ = token.split(".")
        bad_signature = b64url_encode(b"\x00" * 32)
        with self.assertRaisesRegex(ValueError, "invalid signature"):
            verify(f"{header}.{payload}.{bad_signature}", self.SECRET, now=900)

    def test_different_secret_is_rejected(self) -> None:
        token = self.token(self.base_payload(), secret="other-secret")
        with self.assertRaisesRegex(ValueError, "invalid signature"):
            verify(token, self.SECRET, now=900)

    def test_alg_none_and_other_algorithms_are_rejected(self) -> None:
        header = b64url_encode(json.dumps({"alg": "none"}).encode("utf-8"))
        payload = b64url_encode(json.dumps(self.base_payload()).encode("utf-8"))
        with self.assertRaisesRegex(ValueError, "unsupported algorithm"):
            verify(f"{header}.{payload}.", self.SECRET, now=900)
        rs256 = self.token(self.base_payload(), header={"alg": "RS256", "typ": "JWT"})
        with self.assertRaisesRegex(ValueError, "unsupported algorithm"):
            verify(rs256, self.SECRET, now=900)

    def test_expired_token_and_leeway(self) -> None:
        token = self.token(self.base_payload())
        with self.assertRaisesRegex(ValueError, "expired"):
            verify(token, self.SECRET, now=1001)
        self.assertEqual(verify(token, self.SECRET, now=1004, leeway=5)["sub"], "user-1")
        with self.assertRaisesRegex(ValueError, "expired"):
            verify(token, self.SECRET, now=1006, leeway=5)

    def test_missing_exp_is_rejected(self) -> None:
        token = self.token({"sub": "user-1"})
        with self.assertRaisesRegex(ValueError, "missing exp"):
            verify(token, self.SECRET, now=900)

    def test_nbf_and_iat_checks(self) -> None:
        payload = dict(self.base_payload(), exp=3000, nbf=2000)
        token = self.token(payload)
        with self.assertRaisesRegex(ValueError, "not yet valid"):
            verify(token, self.SECRET, now=1900)
        self.assertEqual(verify(token, self.SECRET, now=1900, leeway=200)["sub"], "user-1")
        future_iat = self.token(dict(self.base_payload(), exp=3000, iat=1500))
        with self.assertRaisesRegex(ValueError, "issued in the future"):
            verify(future_iat, self.SECRET, now=900)

    def test_audience_and_issuer(self) -> None:
        token = self.token(dict(self.base_payload(), aud=["api", "web"]))
        self.assertEqual(verify(token, self.SECRET, now=900, audience="web")["sub"], "user-1")
        with self.assertRaisesRegex(ValueError, "audience mismatch"):
            verify(token, self.SECRET, now=900, audience="other")
        with self.assertRaisesRegex(ValueError, "issuer mismatch"):
            verify(token, self.SECRET, now=900, issuer="other-issuer")

    def test_malformed_tokens_are_rejected(self) -> None:
        for bad in ["", "a.b", "a.b.c.d", "@@@.@@@.@@@", "not-a-token"]:
            with self.subTest(token=bad):
                with self.assertRaises(ValueError):
                    verify(bad, self.SECRET, now=900)
        non_object = b64url_encode(json.dumps([1, 2, 3]).encode("utf-8"))
        header = b64url_encode(json.dumps({"alg": "HS256"}).encode("utf-8"))
        signature = b64url_encode(_sign(f"{header}.{non_object}".encode("ascii"), self.SECRET))
        with self.assertRaisesRegex(ValueError, "payload must be an object"):
            verify(f"{header}.{non_object}.{signature}", self.SECRET, now=900)


def demo() -> None:
    secret = "demo-secret"
    token = issue_hs256({"sub": "user-1", "exp": 2000, "aud": "api"}, secret)
    print("verified:", verify(token, secret, now=1500, audience="api"))
    for label, now in [("expired", 2500)]:
        try:
            verify(token, secret, now=now, audience="api")
        except ValueError as exc:
            print(f"{label}: {exc}")
    try:
        verify(token + "x", secret, now=1500, audience="api")
    except ValueError as exc:
        print(f"tampered: {exc}")


if __name__ == "__main__":
    demo()
~~~

## 工程思考

算法白名单是 JWT 校验里最重要的一条：不要读取 header 里的 `alg` 再决定用哪种方式验证，而是固定服务端期望的算法，header 里的值只用来做“是否等于允许值”的判断。`alg=none` 在规范里用于无签名场景，服务端接受它等于接受任意伪造 token；`RS256` 改成 `HS256` 的算法混淆攻击则利用了“HMAC 密钥可以是任意字节”这一点。

`exp` 设为必须存在，是为了避免漏写过期时间导致永久有效；`leeway` 一般设 30–60 秒，容忍签发方与校验方的时钟偏差，不要设得太大。`aud` 与 `iss` 校验能防止把 A 服务的 token 拿到 B 服务使用。签名比较必须用 `hmac.compare_digest`，不能用 `==`。

JWT 本身无法主动撤销：签发后到过期前都有效。需要“登出即失效”的场景，要么把有效期设得很短并配合刷新令牌，要么维护吊销表（例如按 `jti` 记录已撤销的 token）。另外 payload 只是 base64 编码，不要放密码、密钥或敏感个人信息。

## 升级方向

需要 RS256/ES256 时应使用成熟库（如 `PyJWT` 配合 `cryptography`），但仍要固定允许的算法列表、支持 `kid` 与 JWKS 密钥轮换、校验 `exp`/`nbf`/`aud`/`iss`。生产环境把密钥放在环境变量或密钥管理服务里，不写进代码和仓库；可以增加按秒的 `jti` 防重放或令牌吊销缓存。

## 参考资料

- [RFC 7519: JSON Web Token (JWT)](https://www.rfc-editor.org/rfc/rfc7519)
- [RFC 7518: JSON Web Algorithms (JWA)](https://www.rfc-editor.org/rfc/rfc7518)
- [OWASP: JSON Web Token Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/JSON_Web_Token_for_Java_Cheat_Sheet.html)
- [Python hmac.compare_digest](https://docs.python.org/3/library/hmac.html#hmac.compare_digest)
