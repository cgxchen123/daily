---
title: "HS256 JWT 校验：签名、算法白名单与声明检查"
date: 2027-03-12
category: security
tags: [security, jwt, authentication, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# HS256 JWT 校验：签名、算法白名单与声明检查

## 真实痛点

JWT 校验的坑几乎都出在「只解码不验证」：把 `alg` 改成 `none` 就能绕过签名；把算法换成 `HS512` 或非对称算法制造混淆；签名比对用 `==` 留出时序攻击空间；只检查签名不检查 `exp`，过期令牌照样能用；不核对 `iss`/`aud`，别的系统签发的令牌也能登录你的服务。用标准库写一个只接受 HS256 的校验器：算法白名单、`hmac.compare_digest` 常量时间比对、`exp`/`nbf`/`iat`/`iss`/`aud` 全套声明检查，并支持时钟偏移容忍。

## 核心原理

- **Base64URL**：`_b64url_decode` 补齐 `=` 填充后解码，非法输入抛 `JwtError`；`_b64url_encode` 去掉尾部 `=`。
- **`_sign(signing_input, secret)`**：`hmac.new(secret, "header.payload", hashlib.sha256)` 的摘要再做 Base64URL 编码。
- **`decode_jwt(token, secret)`**：要求正好三段；解码 header 与 claims 并确认都是 JSON 对象；**只接受 `alg == "HS256"`**——`none`、`HS512` 等一律拒绝，从根上避免算法混淆；用 `hmac.compare_digest` 比较签名与期望值，不匹配抛 `signature mismatch`。
- **`validate_claims(claims, now, leeway=0, issuer=None, audience=None)`**：
  - `exp`：`now > exp + leeway` 抛 `token expired`，`now == exp` 仍有效；
  - `nbf`：`now < nbf - leeway` 抛 `token not yet valid`；
  - `iat`：`iat > now + leeway` 抛 `token issued in the future`；
  - `iss`：期望值不为 `None` 时必须相等；
  - `aud`：支持字符串或列表，期望值不在其中则抛 `audience mismatch`。
  - 没有 `exp` 的令牌不强制过期（是否允许由业务决定）。

## 完整可运行代码

保存为 `jwt_claims_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖有效令牌解码、错误密钥、篡改 payload、两段令牌、非法 JSON、`alg: none`、`HS512`、过期、`now == exp` 边界、`leeway` 容忍时钟偏移、`nbf` 未生效、`iat` 在未来、`iss` 不匹配、`aud` 字符串与列表、无 `exp` 通过，以及「解码 + 声明校验」完整流程。

~~~bash
python -m unittest -v jwt_claims_check
~~~

完整代码如下：

~~~python
"""校验 HS256 JWT 的签名与标准声明（exp、nbf、iat、iss、aud）。"""

import base64
import hashlib
import hmac
import json


class JwtError(ValueError):
    """JWT 格式、签名或声明不合法。"""


def _b64url_decode(segment):
    padding = "=" * (-len(segment) % 4)
    try:
        return base64.urlsafe_b64decode(segment + padding)
    except Exception as error:
        raise JwtError("invalid base64url segment") from error


def _b64url_encode(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _sign(signing_input, secret):
    digest = hmac.new(secret.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256).digest()
    return _b64url_encode(digest)


def decode_jwt(token, secret):
    parts = token.split(".")
    if len(parts) != 3:
        raise JwtError("token must have three segments")
    header_segment, payload_segment, signature_segment = parts
    try:
        header = json.loads(_b64url_decode(header_segment))
        claims = json.loads(_b64url_decode(payload_segment))
    except json.JSONDecodeError as error:
        raise JwtError("invalid JSON in token") from error
    if not isinstance(header, dict) or not isinstance(claims, dict):
        raise JwtError("header and claims must be JSON objects")
    if header.get("alg") != "HS256":
        raise JwtError(f"unsupported algorithm: {header.get('alg')!r}")
    expected = _sign(f"{header_segment}.{payload_segment}", secret)
    if not hmac.compare_digest(expected, signature_segment):
        raise JwtError("signature mismatch")
    return {"header": header, "claims": claims}


def validate_claims(claims, now, leeway=0, issuer=None, audience=None):
    if "exp" in claims and now > claims["exp"] + leeway:
        raise JwtError("token expired")
    if "nbf" in claims and now < claims["nbf"] - leeway:
        raise JwtError("token not yet valid")
    if "iat" in claims and claims["iat"] > now + leeway:
        raise JwtError("token issued in the future")
    if issuer is not None and claims.get("iss") != issuer:
        raise JwtError("issuer mismatch")
    if audience is not None:
        aud = claims.get("aud")
        ok = audience in aud if isinstance(aud, list) else aud == audience
        if not ok:
            raise JwtError("audience mismatch")
    return claims


if __name__ == "__main__":
    import unittest

    SECRET = "test-secret"

    def make_token(header, claims, secret=SECRET):
        h = _b64url_encode(json.dumps(header, separators=(",", ":")).encode())
        p = _b64url_encode(json.dumps(claims, separators=(",", ":")).encode())
        return f"{h}.{p}.{_sign(f'{h}.{p}', secret)}"

    class JwtClaimsCheckTest(unittest.TestCase):
        def test_decode_valid_token(self):
            token = make_token({"alg": "HS256", "typ": "JWT"}, {"sub": "42", "exp": 1000})
            result = decode_jwt(token, SECRET)
            self.assertEqual(result["claims"]["sub"], "42")
            self.assertEqual(result["header"]["alg"], "HS256")

        def test_wrong_secret_rejected(self):
            token = make_token({"alg": "HS256"}, {"sub": "42"})
            with self.assertRaises(JwtError):
                decode_jwt(token, "other-secret")

        def test_tampered_payload_rejected(self):
            token = make_token({"alg": "HS256"}, {"sub": "42"})
            h, p, s = token.split(".")
            forged = _b64url_encode(json.dumps({"sub": "admin"}).encode())
            with self.assertRaises(JwtError):
                decode_jwt(f"{h}.{forged}.{s}", SECRET)

        def test_two_segments_rejected(self):
            with self.assertRaises(JwtError):
                decode_jwt("abc.def", SECRET)

        def test_invalid_json_rejected(self):
            h = _b64url_encode(b"not json")
            with self.assertRaises(JwtError):
                decode_jwt(f"{h}.{h}.{h}", SECRET)

        def test_alg_none_rejected(self):
            token = make_token({"alg": "none"}, {"sub": "42"})
            with self.assertRaises(JwtError):
                decode_jwt(token, SECRET)

        def test_other_algorithm_rejected(self):
            token = make_token({"alg": "HS512"}, {"sub": "42"})
            with self.assertRaises(JwtError):
                decode_jwt(token, SECRET)

        def test_expired_token_rejected(self):
            with self.assertRaises(JwtError):
                validate_claims({"exp": 100}, now=101)

        def test_exp_equal_now_is_valid(self):
            self.assertEqual(validate_claims({"exp": 100}, now=100)["exp"], 100)

        def test_leeway_tolerates_clock_skew(self):
            self.assertEqual(validate_claims({"exp": 100}, now=105, leeway=10)["exp"], 100)

        def test_nbf_rejected_before_time(self):
            with self.assertRaises(JwtError):
                validate_claims({"nbf": 200}, now=199)
            self.assertEqual(validate_claims({"nbf": 200}, now=190, leeway=10)["nbf"], 200)

        def test_iat_in_future_rejected(self):
            with self.assertRaises(JwtError):
                validate_claims({"iat": 200}, now=100)

        def test_issuer_mismatch_rejected(self):
            self.assertEqual(validate_claims({"iss": "auth"}, now=1, issuer="auth")["iss"], "auth")
            with self.assertRaises(JwtError):
                validate_claims({"iss": "other"}, now=1, issuer="auth")

        def test_audience_string_and_list(self):
            self.assertEqual(validate_claims({"aud": "api"}, now=1, audience="api")["aud"], "api")
            self.assertEqual(validate_claims({"aud": ["web", "api"]}, now=1, audience="api")["aud"], ["web", "api"])
            with self.assertRaises(JwtError):
                validate_claims({"aud": ["web"]}, now=1, audience="api")

        def test_claims_without_exp_pass(self):
            self.assertEqual(validate_claims({"sub": "42"}, now=1), {"sub": "42"})

        def test_full_flow(self):
            claims = {"sub": "42", "exp": 2000, "nbf": 1000, "iss": "auth", "aud": "api"}
            token = make_token({"alg": "HS256", "typ": "JWT"}, claims)
            decoded = decode_jwt(token, SECRET)
            validated = validate_claims(decoded["claims"], now=1500, issuer="auth", audience="api")
            self.assertEqual(validated["sub"], "42")

    unittest.main()
~~~

## 工程思考

HS256 是对称算法：签发方和校验方共享同一个密钥，任何能校验的服务都能签发令牌，所以密钥只能在内部服务间共享，不能下发给客户端。需要第三方验证时应该用 RS256/ES256 这类非对称算法，并严格按 `kid` 选择公钥、按算法白名单校验，不能信任令牌头里的 `alg`。真实项目优先使用成熟库（如 PyJWT、python-jose）并显式传 `algorithms=["HS256"]`，手写实现的价值在于理解每一层检查。

几个容易漏的点：`exp`/`nbf`/`iat` 必须是数字（字符串或布尔值应该拒绝，本实现未做类型检查，可以补上）；`leeway` 一般设 30–60 秒容忍时钟偏移，不能设太大；令牌里不要放敏感数据——payload 只是 Base64URL 编码，不是加密。

## 升级方向

可以加声明类型校验（数字时间戳、`sub` 字符串）、`kid` 多密钥轮换、RS256 支持、`jti` 重放黑名单，以及把 `exp` 检查做成可配置的必选项。

## 参考资料

- [RFC 7519: JSON Web Token (JWT)](https://www.rfc-editor.org/rfc/rfc7519)
- [RFC 7515: JSON Web Signature (JWS)](https://www.rfc-editor.org/rfc/rfc7515)
- [RFC 7518: JSON Web Algorithms (JWA)](https://www.rfc-editor.org/rfc/rfc7518)
- [OWASP Cheat Sheet Series: JSON Web Token for Java](https://cheatsheetseries.owasp.org/cheatsheets/JSON_Web_Token_for_Java_Cheat_Sheet.html)
- [Python hmac — Keyed-Hashing for Message Authentication](https://docs.python.org/3/library/hmac.html)
