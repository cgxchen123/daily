---
title: "别把密码明文存库：用 PBKDF2、随机盐与恒定时间比较实现可升级的密码哈希"
date: 2026-11-11
category: security
tags: [security, password, pbkdf2, hashlib, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 别把密码明文存库：用 PBKDF2、随机盐与恒定时间比较实现可升级的密码哈希

> 补档说明：本文归档日期为 2026-11-11；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

密码存储常见三类错误：直接存明文或可逆加密，数据库一泄漏就等于泄露全部密码；用 `hashlib.md5(password)` 或 `sha256(password)` 这种快速哈希且不加盐，攻击者用彩虹表或 GPU 每秒可以尝试数十亿次；用 `==` 比较哈希值，比较过程会因前缀匹配长度不同而提前返回，给时序侧信道留下空间。

还有一个容易被忽略的问题：安全参数会过时。今天认为足够的迭代次数，几年后可能不够；但已有用户的哈希已经写进数据库，不能要求所有人立刻改密码。存储格式必须自描述，让系统能在用户下次登录时平滑升级参数。

## 核心原理

用标准库实现一个自描述的密码哈希格式：

~~~text
pbkdf2_sha256$600000$<base64 salt>$<base64 hash>
~~~

- **算法与迭代次数写在哈希串里**：验证时按存储的参数计算，未来调整默认值不会破坏旧哈希。
- **每个密码使用独立随机盐**：用 `secrets.token_bytes(16)`，即使两个用户密码相同，存储的哈希也不同，彩虹表失效。
- **慢哈希**：`hashlib.pbkdf2_hmac("sha256", ...)`，默认迭代次数 600000（OWASP 对 PBKDF2-HMAC-SHA256 的建议值），把离线爆破成本抬高。
- **恒定时间比较**：用 `hmac.compare_digest` 比较计算出的摘要与存储摘要，而不是 `==`。
- **可升级**：`needs_rehash` 判断存储的算法或迭代次数是否低于当前默认值；用户登录验证通过后，用新参数重新哈希并覆盖旧值。
- **失败即 False**：验证函数遇到格式错误、未知算法、非法 base64 都返回 `False`，不抛异常、不泄露具体原因。

注意：PBKDF2 是标准库里零依赖的稳妥选择；生产环境也可以使用 `argon2-cffi`、`bcrypt` 或 `hashlib.scrypt`，但原则相同：随机盐、足够大的成本参数、恒定时间比较、格式自描述、支持渐进升级。

## 完整可运行代码

保存为 `password_store.py`，要求 Python 3.11+，只使用标准库。直接运行会演示一次哈希、验证与升级判断；测试覆盖格式、随机盐、正确与错误密码、损坏格式、Unicode 密码与参数升级判断。

~~~bash
python password_store.py
python -m unittest -v password_store
~~~

完整代码如下：

~~~python
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import unittest

ALGORITHM = "pbkdf2_sha256"
DEFAULT_ITERATIONS = 600_000
MIN_ITERATIONS = 100_000
SALT_BYTES = 16
HASH_BYTES = 32


def hash_password(password: str, *, iterations: int = DEFAULT_ITERATIONS, salt: bytes | None = None) -> str:
    if not password:
        raise ValueError("password must not be empty")
    if iterations < MIN_ITERATIONS:
        raise ValueError(f"iterations must be at least {MIN_ITERATIONS}")
    salt = salt if salt is not None else secrets.token_bytes(SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, dklen=HASH_BYTES)
    return "$".join([
        ALGORITHM,
        str(iterations),
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"),
    ])


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations_text, salt_text, digest_text = stored.split("$")
        if algorithm != ALGORITHM:
            return False
        iterations = int(iterations_text)
        if iterations < 1:
            return False
        salt = base64.b64decode(salt_text, validate=True)
        expected = base64.b64decode(digest_text, validate=True)
    except (ValueError, TypeError):
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, dklen=len(expected))
    return hmac.compare_digest(candidate, expected)


def needs_rehash(stored: str, *, iterations: int = DEFAULT_ITERATIONS) -> bool:
    try:
        algorithm, iterations_text, _, _ = stored.split("$")
        return algorithm != ALGORITHM or int(iterations_text) < iterations
    except ValueError:
        return True


class PasswordStoreTests(unittest.TestCase):
    TEST_ITERATIONS = MIN_ITERATIONS

    def make(self, password: str) -> str:
        return hash_password(password, iterations=self.TEST_ITERATIONS)

    def test_hash_format_is_self_describing(self) -> None:
        stored = self.make("correct horse battery staple")
        algorithm, iterations, salt_text, digest_text = stored.split("$")
        self.assertEqual(algorithm, ALGORITHM)
        self.assertEqual(iterations, str(self.TEST_ITERATIONS))
        self.assertEqual(len(base64.b64decode(salt_text, validate=True)), SALT_BYTES)
        self.assertEqual(len(base64.b64decode(digest_text, validate=True)), HASH_BYTES)

    def test_same_password_gets_different_salt(self) -> None:
        first = self.make("same password")
        second = self.make("same password")
        self.assertNotEqual(first, second)
        self.assertTrue(verify_password("same password", first))
        self.assertTrue(verify_password("same password", second))

    def test_verify_accepts_correct_and_rejects_wrong_password(self) -> None:
        stored = self.make("s3cret-密码-🚀")
        self.assertTrue(verify_password("s3cret-密码-🚀", stored))
        self.assertFalse(verify_password("s3cret-密码", stored))
        self.assertFalse(verify_password("", stored))

    def test_verify_rejects_malformed_stored_values(self) -> None:
        stored = self.make("password")
        _, iterations, salt_text, digest_text = stored.split("$")
        bad_values = [
            "",
            "not-a-hash",
            f"md5${iterations}${salt_text}${digest_text}",
            f"{ALGORITHM}$abc${salt_text}${digest_text}",
            f"{ALGORITHM}$0${salt_text}${digest_text}",
            f"{ALGORITHM}${iterations}$***${digest_text}",
            f"{ALGORITHM}${iterations}${salt_text}",
        ]
        for bad in bad_values:
            with self.subTest(bad=bad):
                self.assertFalse(verify_password("password", bad))

    def test_needs_rehash_detects_old_parameters(self) -> None:
        stored = self.make("password")
        self.assertFalse(needs_rehash(stored, iterations=self.TEST_ITERATIONS))
        self.assertTrue(needs_rehash(stored, iterations=self.TEST_ITERATIONS + 1))
        self.assertTrue(needs_rehash("md5$1$aa$bb"))
        self.assertTrue(needs_rehash("broken"))

    def test_rejects_weak_iteration_count(self) -> None:
        with self.assertRaises(ValueError):
            hash_password("password", iterations=MIN_ITERATIONS - 1)
        with self.assertRaises(ValueError):
            hash_password("")


def demo() -> None:
    stored = hash_password("correct horse battery staple", iterations=MIN_ITERATIONS)
    print(stored)
    print("ok:", verify_password("correct horse battery staple", stored))
    print("wrong:", verify_password("wrong password", stored))
    print("needs rehash:", needs_rehash(stored))


if __name__ == "__main__":
    demo()
~~~

## 工程思考

格式里把迭代次数写进去，是为了让“升级参数”变成一次普通登录的副作用：用户输入正确密码 → `verify_password` 返回 `True` → 检查 `needs_rehash` → 若为 `True`，用当前默认参数重新 `hash_password` 并更新数据库。整个过程不需要用户改密码，也不会让旧哈希失效。

盐必须用 `secrets` 而不是 `random`；盐不需要保密，但要不可预测且唯一。验证函数对任何格式错误都返回 `False`，不要区分“算法未知”“base64 损坏”“迭代次数非法”，避免给攻击者提供额外信息。比较摘要时用 `hmac.compare_digest`，同时注意 `len(expected)` 可能被损坏的输入影响，生产代码可以额外要求 `len(expected) == HASH_BYTES` 以保持长度固定。

测试用 `MIN_ITERATIONS` 而不是默认的 600000，是为了让单元测试保持快速；默认值本身应该有测试覆盖（例如断言 `DEFAULT_ITERATIONS >= 600_000`），避免有人为了跑得快把生产默认值调低。生产环境还可以加入登录限流、失败审计和密码强度检查，这些是密码哈希之外的独立防线。

## 升级方向

可以把 `verify_password` 与 `needs_rehash` 封装成用户表的登录流程；需要支持多种算法时，按存储串的算法前缀分派到对应验证函数（如 `argon2id$...`、`bcrypt$...`），并在登录成功时统一升级为当前首选算法。密码哈希串本身不是密钥，但仍属于敏感数据，日志和导出中不应原样输出。

## 参考资料

- [Python hashlib.pbkdf2_hmac](https://docs.python.org/3/library/hashlib.html#hashlib.pbkdf2_hmac)
- [Python hmac.compare_digest](https://docs.python.org/3/library/hmac.html#hmac.compare_digest)
- [Python secrets](https://docs.python.org/3/library/secrets.html)
- [OWASP Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
