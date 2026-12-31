---
title: "别只要求 8 位加数字：用长度、黑名单与熵估算检查密码强度"
date: 2026-12-29
category: security
tags: [security, password, entropy, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 别只要求 8 位加数字：用长度、黑名单与熵估算检查密码强度

> 补档说明：本文归档日期为 2026-12-29；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

“至少 8 位，且包含字母和数字”——这条常见规则会放过 `password1`、`abc123`、`aaaaaaaa` 这类一眼就能猜到的密码。反过来，强制“必须有大写、数字、符号”又逼着用户写出 `Passw0rd!`、`Qwerty123!` 这种模式固定的密码，破解字典里早就有。

密码强度评估应该综合看：长度、字符种类、是否常见密码、是否重复字符，用一个可解释的分数和具体建议告诉用户哪里不够。本文用字符池熵做基础分，再用几条封顶规则修正明显的问题。

## 核心原理

- **字符分类**：`_char_classes()` 识别小写字母、大写字母、数字、符号四类。
- **熵估算**：`estimate_entropy()` 按出现的字符类别累加字符池大小（小写 26、大写 26、数字 10、符号 33），返回 `len(password) * log2(pool)` 比特；空字符串返回 0。
- **常见密码黑名单**：`COMMON_PASSWORDS` 收录常见弱密码，比较时转小写，命中直接 0 分（`very weak`）。
- **分档**：熵 `< 28` 为 1 分，`< 36` 为 2 分，`< 80` 为 3 分，`>= 80` 为 4 分；对应标签 `weak`、`fair`、`strong`、`very strong`。
- **封顶规则**：长度 `< 8` 最多 1 分；`< 12` 最多 2 分；不同字符种类 `<= 2` 最多 1 分（挡住 `aaaaaaaaaaaa`）；只含一类字符最多 2 分（挡住纯小写或纯数字）。
- **建议**：`suggestions` 按规则生成：少于 12 个字符、命中常见密码、重复字符、字符类型单一；强密码的建议列表为空。返回 `Strength(score, label, entropy_bits, suggestions)`。

## 完整可运行代码

保存为 `password_strength.py`，要求 Python 3.11+，只使用标准库。测试覆盖空密码、常见密码大小写不敏感、短密码封顶、重复字符封顶、单一字符类型封顶、长混合密码满分、字符池熵计算和熵值四舍五入。

~~~bash
python -m unittest -v password_strength
~~~

完整代码如下：

~~~python
from __future__ import annotations

import math
import unittest
from dataclasses import dataclass

COMMON_PASSWORDS = frozenset(
    {
        "password",
        "123456",
        "12345678",
        "qwerty",
        "abc123",
        "111111",
        "letmein",
        "welcome",
        "admin",
        "iloveyou",
        "monkey",
        "dragon",
        "123456789",
        "password1",
        "qwerty123",
    }
)
LABELS = {0: "very weak", 1: "weak", 2: "fair", 3: "strong", 4: "very strong"}


@dataclass(frozen=True)
class Strength:
    score: int
    label: str
    entropy_bits: float
    suggestions: tuple[str, ...]


def _char_classes(password: str) -> set[str]:
    classes: set[str] = set()
    for ch in password:
        if ch.islower():
            classes.add("lower")
        elif ch.isupper():
            classes.add("upper")
        elif ch.isdigit():
            classes.add("digit")
        else:
            classes.add("symbol")
    return classes


def estimate_entropy(password: str) -> float:
    if not password:
        return 0.0
    classes = _char_classes(password)
    pool = 0
    if "lower" in classes:
        pool += 26
    if "upper" in classes:
        pool += 26
    if "digit" in classes:
        pool += 10
    if "symbol" in classes:
        pool += 33
    return len(password) * math.log2(pool) if pool else 0.0


def evaluate(password: str) -> Strength:
    if not password:
        return Strength(0, "very weak", 0.0, ("password must not be empty",))
    suggestions: list[str] = []
    if len(password) < 12:
        suggestions.append("use at least 12 characters")
    if password.lower() in COMMON_PASSWORDS:
        suggestions.append("avoid common passwords")
    if len(set(password)) <= 2:
        suggestions.append("avoid repeated characters")
    classes = _char_classes(password)
    if len(classes) < 2:
        suggestions.append("mix letters, digits and symbols")
    entropy = estimate_entropy(password)
    if password.lower() in COMMON_PASSWORDS:
        return Strength(0, "very weak", round(entropy, 1), tuple(suggestions))
    if entropy < 28:
        score = 1
    elif entropy < 36:
        score = 2
    elif entropy < 80:
        score = 3
    else:
        score = 4
    if len(password) < 8:
        score = min(score, 1)
    elif len(password) < 12:
        score = min(score, 2)
    if len(set(password)) <= 2:
        score = min(score, 1)
    if len(classes) < 2:
        score = min(score, 2)
    return Strength(score, LABELS[score], round(entropy, 1), tuple(suggestions))


class PasswordStrengthTests(unittest.TestCase):
    def test_empty_password(self) -> None:
        result = evaluate("")
        self.assertEqual(result.score, 0)
        self.assertEqual(result.label, "very weak")
        self.assertEqual(result.entropy_bits, 0.0)
        self.assertEqual(result.suggestions, ("password must not be empty",))

    def test_common_passwords_are_rejected_case_insensitively(self) -> None:
        for password in ("password", "PASSWORD", "qwerty123"):
            with self.subTest(password=password):
                result = evaluate(password)
                self.assertEqual(result.score, 0)
                self.assertEqual(result.label, "very weak")
                self.assertIn("avoid common passwords", result.suggestions)

    def test_short_password_is_capped(self) -> None:
        result = evaluate("ab12cd")
        self.assertEqual(result.score, 1)
        self.assertEqual(result.label, "weak")
        self.assertIn("use at least 12 characters", result.suggestions)

    def test_repeated_characters_are_capped(self) -> None:
        result = evaluate("aaaaaaaaaaaa")
        self.assertEqual(result.score, 1)
        self.assertIn("avoid repeated characters", result.suggestions)
        self.assertIn("mix letters, digits and symbols", result.suggestions)

    def test_single_character_class_is_capped(self) -> None:
        result = evaluate("abcdefghij")
        self.assertEqual(result.score, 2)
        self.assertEqual(result.label, "fair")
        self.assertIn("mix letters, digits and symbols", result.suggestions)

    def test_long_mixed_password_is_very_strong(self) -> None:
        result = evaluate("Correct-Horse-Battery-Staple-42")
        self.assertEqual(result.score, 4)
        self.assertEqual(result.label, "very strong")
        self.assertEqual(result.suggestions, ())
        self.assertGreater(result.entropy_bits, 80)

    def test_entropy_uses_character_pool(self) -> None:
        self.assertEqual(estimate_entropy(""), 0.0)
        self.assertAlmostEqual(estimate_entropy("a"), math.log2(26))
        self.assertAlmostEqual(estimate_entropy("aA1!"), 4 * math.log2(95))
        self.assertAlmostEqual(estimate_entropy("ab"), 2 * math.log2(26))

    def test_entropy_is_rounded_in_result(self) -> None:
        result = evaluate("abcdefghij")
        self.assertEqual(result.entropy_bits, round(10 * math.log2(26), 1))


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

字符池熵假设每个字符都是随机独立选取的，它不考虑字典攻击和模式：`Password123!` 的字符池很大、熵很高，但它在破解字典里排得很前面。实际产品里通常会结合泄漏密码库（比如 Have I Been Pwned 的 Pwned Passwords，用 SHA-1 前 5 位做 k-anonymity 查询，不暴露完整密码）和模式检测（键盘序列、年份、重复词）来判断。

NIST SP 800-63B 的建议是：长度优先（至少 8 位，推荐更长）、不强制组合复杂字符、不要求定期更换、检查是否在常见密码或泄漏库里。强度检查应该作为注册或修改密码时的提示，而不是唯一防线；服务端还要限制尝试次数、在哈希存储时用 PBKDF2/Argon2（见前面写的密码哈希文章），并且不要把密码本身写进日志。

分数只是给用户看的直观反馈，不要在前端暴露太细的规则细节，避免被用来反向构造刚好及格的密码；也不要在日志里记录明文密码或强度评估时的输入。

## 升级方向

可以接入泄漏密码库查询、增加键盘序列与年份后缀检测、引入 zxcvbn 风格的模式匹配与字典评估，或者把常见密码列表做成可配置的策略文件。

## 参考资料

- [NIST SP 800-63B: Digital Identity Guidelines](https://pages.nist.gov/800-63-3/sp800-63b.html)
- [Have I Been Pwned: Pwned Passwords](https://haveibeenpwned.com/Passwords)
- [Python math](https://docs.python.org/3/library/math.html)
- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
