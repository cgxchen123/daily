---
title: "工具返回的日志太长别整个塞回模型：头尾保留截断"
date: 2027-06-10
category: ai-tools
tags: [ai-tools, context, truncation, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 工具返回的日志太长别整个塞回模型：头尾保留截断

## 真实痛点

给模型接一个「读日志」「查文件」「跑命令」的工具，返回结果动辄几万字符——整个塞回上下文，token 预算瞬间爆掉，还把前面的对话挤出去。直接 `result[:2000]` 截断也不对：日志最有价值的信息往往在**末尾**（报错堆栈、最终状态），砍掉尾巴等于把答案砍了。更好的做法是头尾都保留，中间用一行标记说明截掉了多少。本文写两个纯函数：按字符数截断的 `truncate_text`（头占 2/3、尾占 1/3）和按行数截断的 `truncate_lines`（同时限制单行长度）。

## 核心原理

- **`truncate_text(text, max_chars, marker)`**：
  - `len(text) <= max_chars` 原样返回，`truncated=False`；
  - 超长时先算 `removed = len(text) - max_chars`，把 `marker` 里的 `{n}` 替换成这个数；
  - `budget = max_chars - len(marker_text)`，预算不够放标记（`< 0`）抛 `TruncateError`；
  - 头部取 `budget * 2 // 3` 个字符、尾部取剩余，拼成 `text[:head] + marker_text + text[-tail:]`；`tail` 为 0 时不加尾部。结果长度一定不超过 `max_chars`；
  - 返回 `{"text", "truncated", "original_chars", "removed_chars"}`。
- **`truncate_lines(text, max_lines, max_line_chars=200)`**：
  - 每行超过 `max_line_chars` 先截成 `line[:max_line_chars] + "..."`；
  - 总行数超过 `max_lines` 时保留前 `max_lines * 2 // 3` 行和后 `max_lines - head` 行，中间插入 `... [N lines omitted] ...`；
  - 返回 `{"text", "truncated", "original_lines"}`（截断行数时附 `omitted_lines`）。
- 两个函数都只处理字符串，不碰模型和网络——纯函数好测试。

## 完整可运行代码

保存为 `tool_result_truncate.py`，要求 Python 3.11+，只使用标准库。测试覆盖短文本不变、恰好等于上限不截断、超长截断且不超过上限、标记含截掉字符数、头尾保留、非正上限报错、上限小到放不下标记报错、自定义标记、尾部为 0 的边界、空文本、多字节中文按字符计、按行截断短输入、保留头尾并标注省略行数、单行过长截断、非法行数上限报错，共 15 个用例。

~~~bash
python -m unittest -v tool_result_truncate
~~~

完整代码如下：

~~~python
"""Truncate long tool results while keeping head and tail context."""

from __future__ import annotations


class TruncateError(ValueError):
    pass


def truncate_text(text: str, max_chars: int, marker: str = "\n... [truncated {n} chars] ...\n") -> dict:
    if max_chars <= 0:
        raise TruncateError("max_chars must be positive")
    if len(text) <= max_chars:
        return {"text": text, "truncated": False, "original_chars": len(text)}
    removed = len(text) - max_chars
    marker_text = marker.format(n=removed)
    budget = max_chars - len(marker_text)
    if budget < 0:
        raise TruncateError("max_chars is too small to fit the marker")
    head = budget * 2 // 3
    tail = budget - head
    result = text[:head] + marker_text + (text[-tail:] if tail else "")
    return {"text": result, "truncated": True, "original_chars": len(text), "removed_chars": len(text) - len(result)}


def truncate_lines(text: str, max_lines: int, max_line_chars: int = 200) -> dict:
    if max_lines <= 0 or max_line_chars <= 0:
        raise TruncateError("limits must be positive")
    lines = text.splitlines()
    clipped = [line if len(line) <= max_line_chars else line[:max_line_chars] + "..." for line in lines]
    if len(clipped) <= max_lines:
        return {"text": "\n".join(clipped), "truncated": any(len(line) > max_line_chars for line in lines), "original_lines": len(lines)}
    head_count = max_lines * 2 // 3
    tail_count = max_lines - head_count
    head = clipped[:head_count]
    tail = clipped[-tail_count:] if tail_count else []
    omitted = len(clipped) - len(head) - len(tail)
    result = "\n".join(head + [f"... [{omitted} lines omitted] ..."] + tail)
    return {"text": result, "truncated": True, "original_lines": len(lines), "omitted_lines": omitted}


if __name__ == "__main__":
    import unittest

    class ToolResultTruncateTests(unittest.TestCase):
        def test_short_text_unchanged(self):
            result = truncate_text("hello", 100)
            self.assertEqual(result["text"], "hello")
            self.assertFalse(result["truncated"])
            self.assertEqual(result["original_chars"], 5)

        def test_exact_length_not_truncated(self):
            result = truncate_text("a" * 50, 50)
            self.assertFalse(result["truncated"])
            self.assertEqual(result["text"], "a" * 50)

        def test_long_text_truncated_within_limit(self):
            result = truncate_text("x" * 10_000, 500)
            self.assertTrue(result["truncated"])
            self.assertLessEqual(len(result["text"]), 500)

        def test_marker_contains_removed_count(self):
            result = truncate_text("x" * 1000, 200)
            self.assertIn("truncated", result["text"])
            self.assertIn(str(result["removed_chars"]), result["text"])

        def test_head_and_tail_preserved(self):
            text = "HEAD" + "m" * 5000 + "TAIL"
            result = truncate_text(text, 300)
            self.assertTrue(result["text"].startswith("HEAD"))
            self.assertTrue(result["text"].endswith("TAIL"))

        def test_non_positive_max_chars_raises(self):
            with self.assertRaises(TruncateError):
                truncate_text("abc", 0)

        def test_too_small_for_marker_raises(self):
            with self.assertRaises(TruncateError):
                truncate_text("a" * 100, 10)

        def test_custom_marker(self):
            result = truncate_text("a" * 200, 100, marker="[...]")
            self.assertIn("[...]", result["text"])

        def test_tail_zero_case(self):
            result = truncate_text("a" * 200, 60, marker="012345678901234567890123456789012345678901234567890123456789")
            self.assertTrue(result["truncated"])
            self.assertLessEqual(len(result["text"]), 60)

        def test_empty_text(self):
            result = truncate_text("", 10)
            self.assertEqual(result["text"], "")
            self.assertFalse(result["truncated"])

        def test_multibyte_characters_counted_by_char(self):
            text = "中" * 1000
            result = truncate_text(text, 200)
            self.assertLessEqual(len(result["text"]), 200)
            self.assertTrue(result["text"].startswith("中"))

        def test_truncate_lines_short_input(self):
            result = truncate_lines("a\nb\nc", max_lines=5, max_line_chars=10)
            self.assertFalse(result["truncated"])
            self.assertEqual(result["text"], "a\nb\nc")

        def test_truncate_lines_keeps_head_and_tail(self):
            text = "\n".join(f"line-{i}" for i in range(100))
            result = truncate_lines(text, max_lines=10, max_line_chars=50)
            self.assertTrue(result["truncated"])
            self.assertTrue(result["text"].startswith("line-0"))
            self.assertTrue(result["text"].endswith("line-99"))
            self.assertIn("lines omitted", result["text"])

        def test_truncate_lines_clips_long_lines(self):
            result = truncate_lines("short\n" + "x" * 500, max_lines=10, max_line_chars=20)
            self.assertTrue(result["truncated"])
            self.assertIn("x" * 20 + "...", result["text"])

        def test_truncate_lines_invalid_limits(self):
            with self.assertRaises(TruncateError):
                truncate_lines("a", max_lines=0)
            with self.assertRaises(TruncateError):
                truncate_lines("a", max_lines=1, max_line_chars=0)

    unittest.main()
~~~

## 工程思考

为什么头占 2/3、尾占 1/3？工具输出里「开头」通常是结构说明、命令行、请求头这类定位信息，「结尾」是结果、错误和堆栈——两边都有用，但开头往往更重要（知道这是什么输出），所以给头部多一点。比例不是硬规则，改成可配置参数也行，但固定一个默认值能让截断行为可预期。

为什么截断前先减去标记的长度？如果先取 `max_chars` 再拼标记，结果会超长——调用方按 `max_chars` 估 token 就会算少。先算预算再分配，保证「返回的字符串长度 ≤ max_chars」这个不变量，比看起来精确多花几行代码值得。

为什么要 `truncate_lines`？有些工具输出是「一行一条记录」的结构化日志，按字符切会把一行拦腰截断，模型看到半行 JSON 更难理解。按行截断 + 限制单行长度，能保留每条记录的完整性；单行过长（比如压缩过的 JSON）单独截断，避免一条记录撑爆预算。

## 升级方向

可以按 token 数而不是字符数估算上限（接入之前的 token 估算函数）、对 JSON 数组做「保留首尾元素 + 标注省略数量」的语义截断，或者把被截掉的完整内容写到文件里，在标记里附上路径让模型需要时再读。

## 参考资料

- [OpenAI — Function calling](https://platform.openai.com/docs/guides/function-calling)
- [Anthropic — Tool use overview](https://docs.anthropic.com/en/docs/build-with-claude/tool-use/overview)
- [Python — Text Sequence Type str](https://docs.python.org/3/library/stdtypes.html#text-sequence-type-str)
