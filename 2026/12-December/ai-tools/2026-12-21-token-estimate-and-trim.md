---
title: "上下文快满了？用可解释的字符规则估算 token 并裁剪消息"
date: 2026-12-21
category: ai-tools
tags: [ai-tools, token-budget, context-window, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 上下文快满了？用可解释的字符规则估算 token 并裁剪消息

> 补档说明：本文归档日期为 2026-12-21；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

多轮对话越聊越长，某一天请求突然被接口拒绝：超过上下文窗口。想提前控制，就得知道消息列表大概占多少 token。精确计数要加载模型的 tokenizer 或调用计数接口，在每次拼装提示词前都跑一遍既重又慢；用 `len(text) / 4` 粗略估算，对中文又会严重低估——一个汉字在多数 tokenizer 里大约占 1 个 token，按 4 个字符算就把预算算成了实际的四分之一。

一个可解释的启发式估算器能先兜住大部分场景：CJK 字符按 1 字符 1 token，其他字符按 4 字符 1 token，每条消息再加固定开销。它不是精确计数，但规则透明、零依赖、偏保守，适合在拼装请求前快速判断“要不要裁剪”。

## 核心原理

- **字符分类**：`_is_cjk()` 判断常见 CJK 区段（汉字 `U+4E00–U+9FFF`、扩展 A、日文平假名/片假名、韩文音节、兼容汉字）。
- **估算公式**：`estimate_tokens(text) = ceil(cjk / 1) + ceil(other / 4)`；空字符串返回 0。CJK 与非 CJK 分开向上取整，混合文本不会互相“抵消”。
- **消息开销**：`estimate_messages()` 对每条消息累加 `estimate_tokens(content) + overhead_per_message`（默认 4，对应角色标记、分隔符等额外 token）。
- **预算检查**：`check_budget(messages, max_tokens)` 返回 `(fits, used)`，不修改输入。
- **裁剪**：`trim_to_budget(messages, max_tokens)` 在超预算时：
  1. 若第一条是 `system` 消息，先保留它；它自己就超预算则返回空列表；
  2. 从最后一条消息往前加，放不下就停止，不跳过它去加更早的消息，保持对话历史连续；
  3. 把保留的消息恢复原顺序返回；预算足够时返回原列表的副本。
- **参数校验**：`max_tokens <= 0` 抛 `ValueError`。

## 完整可运行代码

保存为 `token_estimate.py`，要求 Python 3.11+，只使用标准库。测试覆盖空文本、ASCII 四字符一 token、中文/日文/韩文一字符一 token、混合文本、消息开销、预算检查、未超预算原样返回、保留 system 与最近消息、放不下即停止、system 超预算返回空、无 system 只留最近消息和非法预算。

~~~bash
python -m unittest -v token_estimate
~~~

完整代码如下：

~~~python
from __future__ import annotations

import math
import unittest
from dataclasses import dataclass

CHARS_PER_TOKEN_ASCII = 4
CHARS_PER_TOKEN_CJK = 1
OVERHEAD_PER_MESSAGE = 4


@dataclass(frozen=True)
class Message:
    role: str
    content: str


def _is_cjk(ch: str) -> bool:
    code = ord(ch)
    return (
        0x4E00 <= code <= 0x9FFF
        or 0x3400 <= code <= 0x4DBF
        or 0x3040 <= code <= 0x30FF
        or 0xAC00 <= code <= 0xD7AF
        or 0xF900 <= code <= 0xFAFF
    )


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    cjk = sum(1 for ch in text if _is_cjk(ch))
    other = len(text) - cjk
    return math.ceil(cjk / CHARS_PER_TOKEN_CJK) + math.ceil(other / CHARS_PER_TOKEN_ASCII)


def estimate_messages(messages: list[Message], *, overhead_per_message: int = OVERHEAD_PER_MESSAGE) -> int:
    return sum(estimate_tokens(message.content) + overhead_per_message for message in messages)


def check_budget(messages: list[Message], *, max_tokens: int) -> tuple[bool, int]:
    if max_tokens <= 0:
        raise ValueError("max_tokens must be > 0")
    used = estimate_messages(messages)
    return used <= max_tokens, used


def trim_to_budget(messages: list[Message], *, max_tokens: int) -> list[Message]:
    if max_tokens <= 0:
        raise ValueError("max_tokens must be > 0")
    if estimate_messages(messages) <= max_tokens:
        return list(messages)
    kept: list[Message] = []
    used = 0
    has_system = bool(messages) and messages[0].role == "system"
    if has_system:
        system = messages[0]
        used += estimate_tokens(system.content) + OVERHEAD_PER_MESSAGE
        if used > max_tokens:
            return []
        kept.append(system)
    rest = messages[1:] if has_system else messages
    for message in reversed(rest):
        cost = estimate_tokens(message.content) + OVERHEAD_PER_MESSAGE
        if used + cost > max_tokens:
            break
        kept.append(message)
        used += cost
    if has_system:
        return [kept[0]] + list(reversed(kept[1:]))
    return list(reversed(kept))


class TokenEstimateTests(unittest.TestCase):
    def test_empty_text_is_zero(self) -> None:
        self.assertEqual(estimate_tokens(""), 0)

    def test_ascii_uses_four_chars_per_token(self) -> None:
        self.assertEqual(estimate_tokens("abcd"), 1)
        self.assertEqual(estimate_tokens("abcde"), 2)
        self.assertEqual(estimate_tokens("a" * 8), 2)

    def test_cjk_counts_one_token_per_char(self) -> None:
        self.assertEqual(estimate_tokens("你好"), 2)
        self.assertEqual(estimate_tokens("你好世界"), 4)
        self.assertEqual(estimate_tokens("こんにちは"), 5)
        self.assertEqual(estimate_tokens("안녕"), 2)

    def test_mixed_text_adds_both_parts(self) -> None:
        self.assertEqual(estimate_tokens("你好abcd"), 3)

    def test_estimate_messages_includes_overhead(self) -> None:
        messages = [Message("system", "abcd"), Message("user", "efgh")]
        self.assertEqual(estimate_messages(messages), 10)
        self.assertEqual(estimate_messages(messages, overhead_per_message=0), 2)

    def test_check_budget(self) -> None:
        messages = [Message("system", "abcd"), Message("user", "efgh")]
        self.assertEqual(check_budget(messages, max_tokens=10), (True, 10))
        self.assertEqual(check_budget(messages, max_tokens=9), (False, 10))

    def test_trim_keeps_everything_when_within_budget(self) -> None:
        messages = [Message("user", "abcd"), Message("assistant", "efgh")]
        result = trim_to_budget(messages, max_tokens=100)
        self.assertEqual(result, messages)
        self.assertIsNot(result, messages)

    def test_trim_keeps_system_and_most_recent_messages(self) -> None:
        messages = [
            Message("system", "system prompt"),
            Message("user", "abcd"),
            Message("assistant", "efgh"),
            Message("user", "ijkl"),
        ]
        result = trim_to_budget(messages, max_tokens=18)
        self.assertEqual([m.content for m in result], ["system prompt", "efgh", "ijkl"])
        self.assertEqual(result[0].role, "system")

    def test_trim_stops_when_next_message_does_not_fit(self) -> None:
        messages = [
            Message("system", "system prompt"),
            Message("user", "abcd"),
            Message("assistant", "efgh"),
            Message("user", "ijkl"),
        ]
        result = trim_to_budget(messages, max_tokens=12)
        self.assertEqual([m.content for m in result], ["system prompt"])

    def test_trim_returns_empty_when_system_exceeds_budget(self) -> None:
        messages = [Message("system", "system prompt"), Message("user", "abcd")]
        self.assertEqual(trim_to_budget(messages, max_tokens=5), [])

    def test_trim_without_system_keeps_latest_messages(self) -> None:
        messages = [Message("user", "abcd"), Message("assistant", "efgh"), Message("user", "ijkl")]
        result = trim_to_budget(messages, max_tokens=10)
        self.assertEqual([m.content for m in result], ["efgh", "ijkl"])

    def test_invalid_budget_is_rejected(self) -> None:
        messages = [Message("user", "abcd")]
        with self.assertRaises(ValueError):
            check_budget(messages, max_tokens=0)
        with self.assertRaises(ValueError):
            trim_to_budget(messages, max_tokens=-1)


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

这是一个“宁可多算”的估算：`ceil` 向上取整、每条消息加 4 token 开销，实际 tokenizer 算出来通常会比估算值略少，不容易因为低估而超限。但不同模型差异不小：英文单词常常 1 个词就是 1 个 token 多，代码和标点更碎；中文在部分 tokenizer 里 1 个字不到 1 个 token。上线前可以用真实 tokenizer（比如 `tiktoken` 或模型厂商的计数接口）对一批样本对比估算误差，再决定要不要调 `overhead_per_message` 或换精确计数。

裁剪策略要保留 system 提示词与最近的消息，因为最近的对话通常与当前请求最相关。如果消息里有工具调用与工具结果，要成对保留或成对删除，否则模型会看到没有对应调用的结果而困惑；可以在裁剪后再做一次配对检查。`trim_to_budget` 不修改原列表，方便调用方在裁剪前后记录日志。

估算结果也可以用于监控：把每次请求的 `used / max_tokens` 上报指标，接近上限时提前告警，比等到接口报错再排查更主动。

## 升级方向

可以接入真实 tokenizer 做精确计数、按角色分配预算（system / 历史 / 工具结果）、支持工具调用成对裁剪、把裁剪前后消息数写进日志，或者用滑动窗口保留最近 N 轮对话。

## 参考资料

- [tiktoken](https://github.com/openai/tiktoken)
- [Python math](https://docs.python.org/3/library/math.html)
- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
- [Python ord](https://docs.python.org/3/library/functions.html#ord)
