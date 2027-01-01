---
title: "密码存储格式：PBKDF2 哈希、校验与参数审计"
date: 2027-03-19
category: security
tags: [security, password, hashing, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 密码存储格式：PBKDF2 哈希、校验与参数审计

## 真实痛点

密码不能明文存，也不能直接 `sha256(password)`——没有盐会被彩虹表撞库，迭代太快会被 GPU 暴力破解。正确做法是用带盐的慢哈希（PBKDF2、scrypt、Argon2），把算法、迭代次数、盐和摘要一起存成自描述字符串，校验时用常量时间比较，审计时能看出哪些旧记录的迭代次数已经落后。用标准库 `hashlib.pbkdf2_hmac` 实现一套 `pbkdf2_sha256$迭代次数$盐$摘要` 格式，顺便把参数审计也写出来。

## 核心原理

- **`hash_password(password, salt=None, iterations=600000)`**：迭代次数必须为正；盐默认 `secrets.token_bytes(16)` 随机生成，长度小于 16 字节抛 `PasswordHashError`；`hashlib.pbkdf2_hmac("sha256", ...)` 计算摘要；返回 `pbkdf2_sha256$<iterations>$<salt hex>$<digest hex>`。
- **`parse_hash(stored)`**：按 `$` 拆成四段，校验算法名、迭代次数是正整数、盐与摘要是合法十六进制且非空，返回 `{"iterations", "salt", "digest"}`，任何不合法抛 `PasswordHashError`。
- **`verify_password(password, stored)`**：先解析（格式不合法返回 `False` 而不是抛异常），用**存储里的**迭代次数重算摘要，再用 `hmac.compare_digest` 常量时间比较——避免按字节提前返回泄露信息。
- **`audit_hash(stored)`**：迭代次数低于 600000 报 `iterations below 600000`；盐短于 16 字节报 `salt shorter than 16 bytes`；合规返回空列表。

## 完整可运行代码

保存为 `password_hash_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖哈希格式、正确与错误密码、随机盐产生不同哈希、非法输入（短盐、零迭代）、解析正常、五种畸形字符串、`verify` 对畸形字符串返回 `False`、低迭代与短盐审计、强哈希零问题、篡改摘要校验失败、默认参数符合 OWASP 建议，以及校验使用存储里的迭代次数。

~~~bash
python -m unittest -v password_hash_check
~~~

完整代码如下：

~~~python
"""密码存储：PBKDF2-HMAC-SHA256 哈希、常量时间校验与参数审计。"""

import hashlib
import hmac
import secrets

ALGORITHM = "pbkdf2_sha256"
DEFAULT_ITERATIONS = 600_000
MIN_ITERATIONS = 600_000
MIN_SALT_BYTES = 16


class PasswordHashError(ValueError):
    """哈希字符串格式不合法。"""


def hash_password(password, *, salt=None, iterations=DEFAULT_ITERATIONS):
    if iterations < 1:
        raise PasswordHashError("iterations must be positive")
    if salt is None:
        salt = secrets.token_bytes(MIN_SALT_BYTES)
    if len(salt) < MIN_SALT_BYTES:
        raise PasswordHashError("salt must be at least 16 bytes")
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{ALGORITHM}${iterations}${salt.hex()}${digest.hex()}"


def parse_hash(stored):
    parts = stored.split("$")
    if len(parts) != 4:
        raise PasswordHashError("expected 4 parts")
    algorithm, iterations_text, salt_hex, digest_hex = parts
    if algorithm != ALGORITHM:
        raise PasswordHashError(f"unsupported algorithm: {algorithm!r}")
    if not iterations_text.isdigit() or int(iterations_text) < 1:
        raise PasswordHashError("invalid iterations")
    try:
        salt = bytes.fromhex(salt_hex)
        digest = bytes.fromhex(digest_hex)
    except ValueError as error:
        raise PasswordHashError("invalid hex encoding") from error
    if not salt or not digest:
        raise PasswordHashError("empty salt or digest")
    return {"iterations": int(iterations_text), "salt": salt, "digest": digest}


def verify_password(password, stored):
    try:
        parsed = parse_hash(stored)
    except PasswordHashError:
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), parsed["salt"], parsed["iterations"])
    return hmac.compare_digest(candidate, parsed["digest"])


def audit_hash(stored):
    parsed = parse_hash(stored)
    issues = []
    if parsed["iterations"] < MIN_ITERATIONS:
        issues.append(f"iterations below {MIN_ITERATIONS}: {parsed['iterations']}")
    if len(parsed["salt"]) < MIN_SALT_BYTES:
        issues.append(f"salt shorter than {MIN_SALT_BYTES} bytes")
    return issues


if __name__ == "__main__":
    import unittest

    SALT = b"0123456789abcdef"
    DIGEST = "ab" * 32

    class PasswordHashCheckTest(unittest.TestCase):
        def test_hash_format(self):
            stored = hash_password("secret", salt=SALT, iterations=1000)
            self.assertTrue(stored.startswith("pbkdf2_sha256$1000$"))
            self.assertEqual(len(stored.split("$")), 4)

        def test_verify_correct_password(self):
            stored = hash_password("secret", salt=SALT, iterations=1000)
            self.assertTrue(verify_password("secret", stored))

        def test_verify_wrong_password(self):
            stored = hash_password("secret", salt=SALT, iterations=1000)
            self.assertFalse(verify_password("wrong", stored))

        def test_random_salts_differ(self):
            first = hash_password("secret", iterations=1000)
            second = hash_password("secret", iterations=1000)
            self.assertNotEqual(first, second)

        def test_invalid_inputs_raise(self):
            with self.assertRaises(PasswordHashError):
                hash_password("secret", salt=b"short", iterations=1000)
            with self.assertRaises(PasswordHashError):
                hash_password("secret", salt=SALT, iterations=0)

        def test_parse_hash(self):
            stored = hash_password("secret", salt=SALT, iterations=1000)
            parsed = parse_hash(stored)
            self.assertEqual(parsed["iterations"], 1000)
            self.assertEqual(parsed["salt"], SALT)
            self.assertEqual(len(parsed["digest"]), 32)

        def test_parse_rejects_malformed(self):
            for bad in (
                "plain-text",
                "bcrypt$1000$abcd$abcd",
                "pbkdf2_sha256$abc$abcd$abcd",
                "pbkdf2_sha256$1000$zz$abcd",
                "pbkdf2_sha256$1000$$abcd",
            ):
                with self.assertRaises(PasswordHashError):
                    parse_hash(bad)

        def test_verify_returns_false_for_malformed(self):
            self.assertFalse(verify_password("secret", "not-a-hash"))

        def test_audit_reports_low_iterations(self):
            issues = audit_hash(f"pbkdf2_sha256$1000${SALT.hex()}${DIGEST}")
            self.assertTrue(any("iterations below" in issue for issue in issues))

        def test_audit_reports_short_salt(self):
            issues = audit_hash(f"pbkdf2_sha256$600000${(b'ab' * 4).hex()}${DIGEST}")
            self.assertTrue(any("salt shorter" in issue for issue in issues))

        def test_audit_clean_for_strong_hash(self):
            stored = f"pbkdf2_sha256$600000${SALT.hex()}${DIGEST}"
            self.assertEqual(audit_hash(stored), [])

        def test_tampered_digest_fails_verification(self):
            stored = hash_password("secret", salt=SALT, iterations=1000)
            tampered = stored[:-1] + ("0" if stored[-1] != "0" else "1")
            self.assertFalse(verify_password("secret", tampered))

        def test_defaults_meet_owasp_guidance(self):
            self.assertEqual(DEFAULT_ITERATIONS, 600_000)
            self.assertEqual(MIN_ITERATIONS, 600_000)

        def test_verify_uses_stored_iterations(self):
            stored = hash_password("secret", salt=SALT, iterations=2000)
            self.assertTrue(verify_password("secret", stored))

    unittest.main()
~~~

## 工程思考

PBKDF2-HMAC-SHA256 迭代 600000 次是 OWASP 目前的推荐值（随硬件提升需要定期上调）。更现代的方案是 Argon2id（内存硬）或 scrypt，Python 标准库有 `hashlib.scrypt`，Argon2 需要第三方库。格式里带迭代次数让「升级参数」成为可能：用户下次登录校验通过时，如果 `audit_hash` 发现参数落后，就用新参数重新哈希并更新存储——不用强制所有人改密码。

几个注意点：`hmac.compare_digest` 只保证比较耗时恒定，解析格式错误直接返回 `False` 不泄露细节；`verify_password` 用存储里的迭代次数意味着攻击者可以构造超高迭代的哈希让校验变慢（DoS），生产里应该对存储值做上限检查；密码本身要做长度限制（比如 8–128 字符）和 Unicode 规范化，避免同一密码因编码不同校验失败。

## 升级方向

可以加 Argon2id/scrypt 支持、登录成功时自动重哈希（参数升级）、迭代上限防护、密码强度检查、哈希格式版本迁移，以及伪造 `verify` 耗时均衡（对不存在的用户也算一次假哈希防用户名枚举）。

## 参考资料

- [Python hashlib — Secure hashes and message digests](https://docs.python.org/3/library/hashlib.html)
- [Python hmac — Keyed-Hashing for Message Authentication](https://docs.python.org/3/library/hmac.html)
- [Python secrets — Generate secure random numbers for managing secrets](https://docs.python.org/3/library/secrets.html)
- [OWASP Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
- [RFC 8018: PKCS #5: Password-Based Cryptography Specification Version 2.1](https://www.rfc-editor.org/rfc/rfc8018)
