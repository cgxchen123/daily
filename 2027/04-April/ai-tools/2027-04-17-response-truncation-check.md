---
title: "识别模型响应截断：finish_reason 归一化与处理建议"
date: 2027-04-17
category: ai-tools
tags: [ai-tools, llm, truncation, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 识别模型响应截断：finish_reason 归一化与处理建议

## 真实痛点

调用大模型时，输出可能因为达到 `max_tokens` 上限被硬生生截断——JSON 只吐了一半、代码块没有结尾。如果直接把截断的内容当完整结果用，解析失败还算好，最怕静默丢数据。不同厂商表示「截断」的字段和取值还不一样：OpenAI Chat Completions 用 `choices[0].finish_reason == "length"`；Anthropic 用 `stop_reason == "max_tokens"`；OpenAI Responses API 用 `status == "incomplete"` 加 `incomplete_details.reason == "max_output_tokens"`。写一个归一化层：从各种响应结构里取出原因、归类状态，并给出下一步动作。

## 核心原理

- **归一化 `normalize_finish_reason(reason)`**：非字符串返回 `"unknown"`；去空白转小写；空串返回 `"unknown"`。
- **分类 `classify_finish_reason(reason)`**：
  - `length` / `max_tokens` / `max_output_tokens` → `truncated`；
  - `stop` / `end_turn` / `stop_sequence` / `eos` → `complete`；
  - `content_filter` / `refusal` / `safety` → `blocked`；
  - `tool_calls` / `function_call` / `tool_use` → `tool_call`；
  - 其余（含 `None`、空串）→ `unknown`。
- **`is_truncated(reason)`**：分类结果为 `truncated` 时为 `True`。
- **`extract_finish_reason(response)`**：按顺序兼容三种响应结构——`choices[0].finish_reason`（Chat Completions）、`stop_reason`（Anthropic Messages）、`incomplete_details.reason`（Responses API），最后看 `status == "incomplete"`；都取不到返回 `None`。
- **`truncation_advice(reason, completion_tokens=None, max_tokens=None)`**：返回 `{"status", "action", "message"}`。截断时若 `completion_tokens >= max_tokens` 则 `raise_max_tokens`（提示确实顶到了上限），否则 `retry_with_higher_limit`；正常 `accept`；被过滤 `review_content`；工具调用 `run_tool`；未知 `inspect_raw_response`。

## 完整可运行代码

保存为 `truncation_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖三类截断原因、正常停止原因、工具调用与内容过滤分类、空值与未知值、大小写和空白归一化、三种响应结构的抽取、缺字段返回 `None`，以及各状态对应的处理建议和顶到上限时的提示。

~~~bash
python -m unittest -v truncation_check
~~~

完整代码如下：

~~~python
"""Classify LLM finish reasons and flag truncated responses."""

from __future__ import annotations

TRUNCATION_REASONS = frozenset({"length", "max_tokens", "max_output_tokens"})
COMPLETE_REASONS = frozenset({"stop", "end_turn", "stop_sequence", "eos"})
BLOCKED_REASONS = frozenset({"content_filter", "refusal", "safety"})
TOOL_REASONS = frozenset({"tool_calls", "function_call", "tool_use"})


def normalize_finish_reason(reason: str | None) -> str:
    if not isinstance(reason, str):
        return "unknown"
    cleaned = reason.strip().lower()
    return cleaned or "unknown"


def classify_finish_reason(reason: str | None) -> str:
    key = normalize_finish_reason(reason)
    if key in TRUNCATION_REASONS:
        return "truncated"
    if key in COMPLETE_REASONS:
        return "complete"
    if key in BLOCKED_REASONS:
        return "blocked"
    if key in TOOL_REASONS:
        return "tool_call"
    return "unknown"


def is_truncated(reason: str | None) -> bool:
    return classify_finish_reason(reason) == "truncated"


def extract_finish_reason(response: object) -> str | None:
    if not isinstance(response, dict):
        return None
    choices = response.get("choices")
    if isinstance(choices, list) and choices:
        first = choices[0]
        if isinstance(first, dict) and first.get("finish_reason") is not None:
            return str(first["finish_reason"])
    stop_reason = response.get("stop_reason")
    if stop_reason is not None:
        return str(stop_reason)
    incomplete = response.get("incomplete_details")
    if isinstance(incomplete, dict) and incomplete.get("reason") is not None:
        return str(incomplete["reason"])
    if response.get("status") == "incomplete":
        return "incomplete"
    return None


def truncation_advice(
    finish_reason: str | None,
    completion_tokens: int | None = None,
    max_tokens: int | None = None,
) -> dict:
    status = classify_finish_reason(finish_reason)
    if status == "truncated":
        hit_limit = (
            isinstance(completion_tokens, int)
            and isinstance(max_tokens, int)
            and max_tokens > 0
            and completion_tokens >= max_tokens
        )
        if hit_limit:
            action = "raise_max_tokens"
            message = (
                f"completion_tokens ({completion_tokens}) reached max_tokens ({max_tokens}); "
                "raise the limit or ask the model to continue."
            )
        else:
            action = "retry_with_higher_limit"
            message = "response stopped at the length limit; retry with a higher max_tokens."
    elif status == "complete":
        action = "accept"
        message = "response finished normally."
    elif status == "blocked":
        action = "review_content"
        message = "response was blocked by safety filters; review the prompt and output."
    elif status == "tool_call":
        action = "run_tool"
        message = "model requested a tool call; execute it and continue the loop."
    else:
        action = "inspect_raw_response"
        message = "finish reason is missing or unrecognized; inspect the raw response."
    return {"status": status, "action": action, "message": message}


if __name__ == "__main__":
    import unittest

    class TruncationCheckTests(unittest.TestCase):
        def test_openai_length_is_truncated(self):
            self.assertTrue(is_truncated("length"))

        def test_anthropic_max_tokens_is_truncated(self):
            self.assertTrue(is_truncated("max_tokens"))

        def test_responses_max_output_tokens_is_truncated(self):
            self.assertTrue(is_truncated("max_output_tokens"))

        def test_normal_stop_reasons_are_not_truncated(self):
            for reason in ("stop", "end_turn", "stop_sequence", "eos"):
                self.assertFalse(is_truncated(reason), reason)

        def test_tool_reasons_are_not_truncated(self):
            for reason in ("tool_calls", "function_call", "tool_use"):
                self.assertEqual(classify_finish_reason(reason), "tool_call")

        def test_blocked_reasons(self):
            for reason in ("content_filter", "refusal", "safety"):
                self.assertEqual(classify_finish_reason(reason), "blocked")

        def test_missing_or_unknown_reasons(self):
            for reason in (None, "", "   ", "weird_reason", 123):
                self.assertFalse(is_truncated(reason))
                self.assertEqual(classify_finish_reason(reason), "unknown")

        def test_normalization_strips_and_lowercases(self):
            self.assertTrue(is_truncated("  LENGTH "))
            self.assertEqual(classify_finish_reason("End_Turn"), "complete")

        def test_classify_statuses(self):
            self.assertEqual(classify_finish_reason("stop"), "complete")
            self.assertEqual(classify_finish_reason("max_tokens"), "truncated")
            self.assertEqual(classify_finish_reason("refusal"), "blocked")
            self.assertEqual(classify_finish_reason("tool_use"), "tool_call")

        def test_extract_from_chat_completions(self):
            response = {"choices": [{"message": {"content": "hi"}, "finish_reason": "length"}]}
            self.assertEqual(extract_finish_reason(response), "length")

        def test_extract_from_anthropic_message(self):
            self.assertEqual(extract_finish_reason({"stop_reason": "max_tokens"}), "max_tokens")

        def test_extract_from_responses_api(self):
            response = {"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}}
            self.assertEqual(extract_finish_reason(response), "max_output_tokens")

        def test_extract_missing_fields_returns_none(self):
            self.assertIsNone(extract_finish_reason({}))
            self.assertIsNone(extract_finish_reason({"choices": []}))
            self.assertIsNone(extract_finish_reason(None))
            self.assertIsNone(extract_finish_reason({"status": "completed"}))

        def test_advice_for_truncated_hitting_limit(self):
            advice = truncation_advice("length", completion_tokens=512, max_tokens=512)
            self.assertEqual(advice["status"], "truncated")
            self.assertEqual(advice["action"], "raise_max_tokens")
            self.assertIn("512", advice["message"])

        def test_advice_for_truncated_without_limit_info(self):
            advice = truncation_advice("max_tokens")
            self.assertEqual(advice["action"], "retry_with_higher_limit")

        def test_advice_for_other_statuses(self):
            self.assertEqual(truncation_advice("stop")["action"], "accept")
            self.assertEqual(truncation_advice("content_filter")["action"], "review_content")
            self.assertEqual(truncation_advice("tool_calls")["action"], "run_tool")
            self.assertEqual(truncation_advice(None)["action"], "inspect_raw_response")

    unittest.main()
~~~

## 工程思考

归一化层适合放在 API 客户端的统一返回处：不管底层是哪家模型，上层拿到的都是同一套 `status`。对 `truncated` 的默认策略是重试或续写——续写时把已生成内容作为 assistant 消息放回对话，再追加一句「请从断开处继续」，同时注意续写也可能再次截断，需要设置最大重试次数。对 `blocked` 不要盲目重试同样的提示词，应该记录并转人工或改写输入。

`unknown` 也不能当成功处理：可能是新字段、流式响应还没收完、或者响应结构异常，记日志排查比静默放行安全。流式场景下 finish reason 往往在最后一个 chunk 才出现，收集完所有 chunk 再分类。

## 升级方向

可以加流式响应 chunk 的 finish_reason 聚合、自动续写循环（带最大续写次数）、按模型厂商映射表配置、与 token 计数结合估算剩余额度，以及把分类结果接入监控指标统计截断率。

## 参考资料

- [OpenAI API Reference: Chat Completions object](https://platform.openai.com/docs/api-reference/chat/object)
- [OpenAI API Reference: Responses object](https://platform.openai.com/docs/api-reference/responses/object)
- [Anthropic API Reference: Messages](https://docs.anthropic.com/en/api/messages)
- [Python unittest — Unit testing framework](https://docs.python.org/3/library/unittest.html)
