---
title: "API Key 别自己拼随机数：用 secrets 生成、哈希存储与脱敏展示"
date: 2026-12-16
category: security
tags: [security, api-keys, secrets, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# API Key 别自己拼随机数：用 secrets 生成、哈希存储与脱敏展示

> 补档说明：本文归档日期为 2026-12-16；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

给开放 API 发密钥时，常见做法是 `uuid.uuid4().hex` 或 `"".join(random.choices(...))`。前者不是为密钥设计的，后者用的是可预测的伪随机数生成器——种子泄漏或被观测到足够输出后就能预测后续密钥。更严重的是存储方式：数据库里直接存明文 key，一旦备份泄露或 SQL 注入，所有用户的密钥全部暴露；日志里打印完整 key，也会跟着日志系统到处扩散。

用标准库 `secrets` 生成高熵密钥、数据库只存哈希、展示时脱敏，是 API Key 生命周期的基本做法，代码量很小。

## 核心原理

- **密码学安全随机源**：`secrets.token_urlsafe(24)` 生成 24 字节随机数并做 URL 安全 Base64 编码，得到 32 个字符，不需要额外转义，适合放在请求头或 URL 里。
- **带前缀的密钥**：`key = f"{prefix}_{token}"`，默认前缀 `sk`，结果形如 `sk_xxxxx`。`prefix` 只允许小写 ASCII 字母和数字，便于在数据库里建索引快速定位候选；`nbytes < 16` 直接拒绝。
- **哈希存储**：`hash_key()` 用 SHA-256 计算十六进制摘要。API key 本身是高熵随机串，不需要 PBKDF2 那种慢哈希（慢哈希是为低熵密码抵抗暴力破解设计的）；数据库只存 `key_hash`。
- **恒定时间验证**：`verify_key()` 用 `hmac.compare_digest` 比较哈希，避免通过响应时间逐位猜测。
- **脱敏展示**：`mask_key()` 只保留前 7 个字符与后 4 个字符，中间用 `...`，长度不超过 10 的值直接返回 `***`；`GeneratedKey.hint` 就是脱敏后的展示值，可以安全地放进日志与后台页面。
- **一次性明文**：`GeneratedKey.key` 是完整明文，只在创建时返回一次；之后系统只保存 `key_hash`、`prefix` 与 `hint`。

## 完整可运行代码

保存为 `api_keys.py`，要求 Python 3.11+，只使用标准库。测试覆盖前缀与长度、两次生成唯一、哈希与验证往返、错误 key 拒绝、hint 不泄露完整 key、短值脱敏、自定义前缀、非法前缀与长度，以及哈希确定性。

~~~bash
python -m unittest -v api_keys
~~~

完整代码如下：

~~~python
from __future__ import annotations

import hashlib
import hmac
import secrets
import unittest
from dataclasses import dataclass

DEFAULT_PREFIX = "sk"
KEY_BYTES = 24
DISPLAY_TAIL = 4


@dataclass(frozen=True)
class GeneratedKey:
    key: str
    prefix: str
    key_hash: str
    hint: str


def _validate_prefix(prefix: str) -> None:
    if not prefix or not all(ch.isascii() and (ch.islower() or ch.isdigit()) for ch in prefix):
        raise ValueError("prefix must be lowercase ASCII letters or digits")


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def mask_key(key: str) -> str:
    if len(key) <= 10:
        return "***"
    return f"{key[:7]}...{key[-DISPLAY_TAIL:]}"


def generate_key(*, prefix: str = DEFAULT_PREFIX, nbytes: int = KEY_BYTES) -> GeneratedKey:
    _validate_prefix(prefix)
    if nbytes < 16:
        raise ValueError("nbytes must be >= 16")
    key = f"{prefix}_{secrets.token_urlsafe(nbytes)}"
    return GeneratedKey(key=key, prefix=f"{prefix}_", key_hash=hash_key(key), hint=mask_key(key))


def verify_key(candidate: str, stored_hash: str) -> bool:
    if not candidate or not stored_hash:
        return False
    return hmac.compare_digest(hash_key(candidate), stored_hash)


class ApiKeyTests(unittest.TestCase):
    def test_generated_key_has_prefix_and_expected_length(self) -> None:
        generated = generate_key()
        self.assertTrue(generated.key.startswith("sk_"))
        self.assertEqual(generated.prefix, "sk_")
        self.assertEqual(len(generated.key), len("sk_") + 32)

    def test_generated_keys_are_unique(self) -> None:
        first = generate_key()
        second = generate_key()
        self.assertNotEqual(first.key, second.key)
        self.assertNotEqual(first.key_hash, second.key_hash)

    def test_hash_and_verify_round_trip(self) -> None:
        generated = generate_key()
        self.assertEqual(generated.key_hash, hash_key(generated.key))
        self.assertTrue(verify_key(generated.key, generated.key_hash))
        self.assertFalse(verify_key(generated.key + "x", generated.key_hash))
        self.assertFalse(verify_key("sk_wrong", generated.key_hash))
        self.assertFalse(verify_key("", generated.key_hash))
        self.assertFalse(verify_key(generated.key, ""))

    def test_hint_does_not_leak_full_key(self) -> None:
        generated = generate_key()
        self.assertTrue(generated.hint.startswith("sk_"))
        self.assertTrue(generated.hint.endswith(generated.key[-4:]))
        self.assertIn("...", generated.hint)
        self.assertNotIn(generated.key, generated.hint)
        self.assertLess(len(generated.hint), len(generated.key))

    def test_mask_key_short_values(self) -> None:
        self.assertEqual(mask_key("abc"), "***")
        self.assertEqual(mask_key("sk_abcdefghijklmnop"), "sk_abcd...mnop")

    def test_custom_prefix(self) -> None:
        generated = generate_key(prefix="app1")
        self.assertTrue(generated.key.startswith("app1_"))
        self.assertEqual(generated.prefix, "app1_")
        self.assertTrue(generated.hint.startswith("app1_"))

    def test_invalid_prefix_and_size_are_rejected(self) -> None:
        for prefix in ("", "SK", "sk_", "sk key", "中文"):
            with self.subTest(prefix=prefix):
                with self.assertRaises(ValueError):
                    generate_key(prefix=prefix)
        with self.assertRaises(ValueError):
            generate_key(nbytes=15)

    def test_hash_is_deterministic(self) -> None:
        self.assertEqual(hash_key("sk_demo"), hash_key("sk_demo"))
        self.assertNotEqual(hash_key("sk_demo"), hash_key("sk_demo2"))
        self.assertEqual(len(hash_key("sk_demo")), 64)


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

验证请求里的 key 时，先用 `prefix` 从数据库查出候选记录（前缀相同的可能有多条），再对每条记录调用 `verify_key(candidate, stored_hash)`。数据库表里保存 `prefix`、`key_hash`、`hint`、`created_at`、`last_used_at`、`revoked_at`、权限范围等字段，不保存明文。密钥泄漏时可以把 `revoked_at` 置为当前时间立即失效，并给用户重新生成。

`hint` 适合放在后台列表里让用户辨认“这是哪一把 key”，也适合写进日志；完整 key 不要进日志、不要进错误消息、不要进 URL 查询参数（会进访问日志）。生成接口应该只在创建成功的那一次响应里返回完整 key，之后再也查不到。

`secrets` 模块底层使用操作系统的密码学随机源（Windows 上是 `CryptGenRandom`/`BCryptGenRandom`），不要用 `random` 模块或 `uuid.uuid4()` 替代。密钥长度至少 128 位熵，`token_urlsafe(24)` 是 192 位，留足余量。

## 升级方向

可以增加过期时间与自动轮换、按前缀分片存储、权限范围（scopes）校验、使用次数与频率限制、审计日志记录每次验证结果，以及为每个 key 生成对应的测试用 key。

## 参考资料

- [Python secrets](https://docs.python.org/3/library/secrets.html)
- [Python hashlib](https://docs.python.org/3/library/hashlib.html)
- [Python hmac](https://docs.python.org/3/library/hmac.html)
- [OWASP: Secrets Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html)
- [OWASP: Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
