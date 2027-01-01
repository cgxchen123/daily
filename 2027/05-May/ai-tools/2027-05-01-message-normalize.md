---
title: "发给模型前的消息整理：合并连续角色与校验工具调用配对"
date: 2027-05-01
category: ai-tools
tags: [ai-tools, chat-messages, tool-calling, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 发给模型前的消息整理：合并连续角色与校验工具调用配对

## 真实痛点

拼接对话历史时很容易发出「脏」消息列表：两条连续的 `user` 消息、内容是空白的占位消息、`assistant` 的 `tool_calls` 后面没有对应的 `tool` 响应。前两者有些模型能容忍，但会浪费 token 或让模型困惑；后者会直接被 API 拒绝，或者在多轮 Agent 循环里把上下文搅乱。发请求之前先做两件事：规范化消息（去掉空消息、合并连续同角色消息），校验工具调用配对（每个 `tool_call` 都有且只有一个响应）。

## 核心原理

消息沿用 Chat Completions 风格：`{"role": "system"|"user"|"assistant"|"tool", "content", "tool_calls", "tool_call_id"}`。

- **`normalize_messages(messages)`**：
  - 输入必须是列表，每条是 `dict` 且 `role` 合法，否则抛 `MessageError`；
  - 丢弃内容为空的消息：`content` 为 `None`、空串、全空白或空列表，且没有 `tool_calls`；带 `tool_calls` 的 `assistant` 消息即使 `content` 为空也保留；
  - 合并连续的 `user` 或连续的 `assistant` 消息（仅当两条都没有 `tool_calls` 且 `content` 都是字符串），内容用 `\n\n` 连接；`system` 与 `tool` 消息不合并；
  - 不修改输入对象，返回新的列表与新的字典。
- **`validate_tool_pairs(messages)`**：返回问题字符串列表，空列表表示合法：
  - `assistant` 带 `tool_calls` 后，后续出现的 `tool` 消息必须按 `tool_call_id` 对应到这些调用，缺响应（遇到下一条普通消息、下一条带工具调用的 `assistant` 或对话结束）都会报 `tool calls not answered ...`；
  - `tool` 消息前没有等待中的 `assistant` 工具调用 → 报 `not preceded by an assistant tool call`；
  - `tool_call_id` 不在当前待响应的调用里 → 报 `unknown tool_call_id`；
  - 同一调用收到重复响应 → 报 `duplicate tool result`；
  - 同一条 `assistant` 的 `tool_calls` 里出现重复 id → 报 `duplicate tool call ids`；调用缺 `id` 或 `tool_calls` 不是列表抛 `MessageError`。
- **`check_messages(messages)`**：先规范化再校验，返回 `{"messages", "problems", "ok"}`。

## 完整可运行代码

保存为 `message_normalize.py`，要求 Python 3.11+，只使用标准库。测试覆盖空列表、丢弃各类空内容消息、保留带 `tool_calls` 的空内容消息、合并连续 `user` 与连续 `assistant`、不合并 `system`、不合并带工具调用的消息、不跨角色合并、不修改输入、非法 role/非字典/非列表报错、合法工具配对、缺响应（中间与结尾）、孤立 `tool` 消息、未知 `tool_call_id`、重复响应、重复调用 id、调用缺 id 报错、`check_messages` 规范化后通过、`check_messages` 报告问题、并行工具调用全部响应与只响应部分，共 24 个用例。

~~~bash
python -m unittest -v message_normalize
~~~

完整代码如下：

~~~python
"""Normalize chat messages and validate tool call pairing."""

from __future__ import annotations

VALID_ROLES = frozenset({"system", "user", "assistant", "tool"})


class MessageError(ValueError):
    pass


def _is_empty_content(message: dict) -> bool:
    content = message.get("content")
    if content is None:
        return True
    if isinstance(content, str) and not content.strip():
        return True
    if isinstance(content, list) and not content:
        return True
    return False


def normalize_messages(messages: list[dict]) -> list[dict]:
    if not isinstance(messages, list):
        raise MessageError("messages must be a list")
    cleaned: list[dict] = []
    for index, message in enumerate(messages):
        if not isinstance(message, dict):
            raise MessageError(f"message {index} must be a dict")
        role = message.get("role")
        if role not in VALID_ROLES:
            raise MessageError(f"message {index} has invalid role {role!r}")
        copy = dict(message)
        if _is_empty_content(copy) and not copy.get("tool_calls"):
            continue
        if (
            cleaned
            and cleaned[-1]["role"] == role
            and role in ("user", "assistant")
            and not cleaned[-1].get("tool_calls")
            and not copy.get("tool_calls")
            and isinstance(cleaned[-1].get("content"), str)
            and isinstance(copy.get("content"), str)
        ):
            previous = cleaned[-1]
            previous["content"] = f"{previous['content']}\n\n{copy['content']}"
            continue
        cleaned.append(copy)
    return cleaned


def validate_tool_pairs(messages: list[dict]) -> list[str]:
    problems: list[str] = []
    pending_calls: list[str] | None = None
    pending_answered: set[str] = set()

    def close_pending(reason: str) -> None:
        nonlocal pending_calls, pending_answered
        if pending_calls is None:
            return
        missing = [call_id for call_id in pending_calls if call_id not in pending_answered]
        if missing:
            problems.append(f"{reason}: {', '.join(missing)}")
        pending_calls = None
        pending_answered = set()

    for index, message in enumerate(messages):
        role = message.get("role")
        if role == "assistant" and message.get("tool_calls"):
            close_pending(f"tool calls not answered before index {index}")
            calls = message["tool_calls"]
            if not isinstance(calls, list):
                raise MessageError(f"message {index} tool_calls must be a list")
            ids: list[str] = []
            for call in calls:
                if not isinstance(call, dict) or not call.get("id"):
                    raise MessageError(f"message {index} has a tool call without an id")
                ids.append(call["id"])
            if len(set(ids)) != len(ids):
                problems.append(f"assistant message at index {index} has duplicate tool call ids")
            pending_calls = ids
            pending_answered = set()
        elif role == "tool":
            call_id = message.get("tool_call_id")
            if pending_calls is None:
                problems.append(f"tool message at index {index} is not preceded by an assistant tool call")
            elif call_id not in pending_calls:
                problems.append(f"tool message at index {index} references unknown tool_call_id {call_id!r}")
            elif call_id in pending_answered:
                problems.append(f"duplicate tool result for tool_call_id {call_id!r} at index {index}")
            else:
                pending_answered.add(call_id)
        else:
            close_pending(f"tool calls not answered before index {index}")
    close_pending("tool calls not answered at end of conversation")
    return problems


def check_messages(messages: list[dict]) -> dict:
    normalized = normalize_messages(messages)
    problems = validate_tool_pairs(normalized)
    return {"messages": normalized, "problems": problems, "ok": not problems}


if __name__ == "__main__":
    import unittest

    class MessageNormalizeTests(unittest.TestCase):
        def test_empty_list(self):
            self.assertEqual(normalize_messages([]), [])

        def test_drops_empty_messages(self):
            messages = [
                {"role": "system", "content": "   "},
                {"role": "user", "content": ""},
                {"role": "assistant", "content": None},
                {"role": "user", "content": "hello"},
            ]
            normalized = normalize_messages(messages)
            self.assertEqual(normalized, [{"role": "user", "content": "hello"}])

        def test_keeps_tool_call_message_without_content(self):
            messages = [
                {"role": "assistant", "content": None, "tool_calls": [{"id": "call_1"}]},
                {"role": "tool", "tool_call_id": "call_1", "content": "42"},
            ]
            normalized = normalize_messages(messages)
            self.assertEqual(len(normalized), 2)
            self.assertIsNone(normalized[0]["content"])

        def test_merges_consecutive_user_messages(self):
            messages = [
                {"role": "user", "content": "first"},
                {"role": "user", "content": "second"},
            ]
            normalized = normalize_messages(messages)
            self.assertEqual(normalized, [{"role": "user", "content": "first\n\nsecond"}])

        def test_merges_consecutive_assistant_messages(self):
            messages = [
                {"role": "assistant", "content": "part one"},
                {"role": "assistant", "content": "part two"},
            ]
            self.assertEqual(
                normalize_messages(messages),
                [{"role": "assistant", "content": "part one\n\npart two"}],
            )

        def test_does_not_merge_system_messages(self):
            messages = [
                {"role": "system", "content": "rule one"},
                {"role": "system", "content": "rule two"},
            ]
            self.assertEqual(len(normalize_messages(messages)), 2)

        def test_does_not_merge_messages_with_tool_calls(self):
            messages = [
                {"role": "assistant", "content": "thinking", "tool_calls": [{"id": "c1"}]},
                {"role": "assistant", "content": "more"},
            ]
            self.assertEqual(len(normalize_messages(messages)), 2)

        def test_does_not_merge_across_other_roles(self):
            messages = [
                {"role": "user", "content": "a"},
                {"role": "assistant", "content": "b"},
                {"role": "user", "content": "c"},
            ]
            self.assertEqual(len(normalize_messages(messages)), 3)

        def test_does_not_mutate_input(self):
            messages = [
                {"role": "user", "content": "first"},
                {"role": "user", "content": "second"},
            ]
            snapshot = [dict(message) for message in messages]
            normalize_messages(messages)
            self.assertEqual(messages, snapshot)

        def test_invalid_role_raises(self):
            with self.assertRaises(MessageError):
                normalize_messages([{"role": "wizard", "content": "hi"}])

        def test_non_dict_message_raises(self):
            with self.assertRaises(MessageError):
                normalize_messages(["hello"])

        def test_non_list_raises(self):
            with self.assertRaises(MessageError):
                normalize_messages("hello")

        def test_valid_tool_pairs(self):
            messages = [
                {"role": "user", "content": "weather?"},
                {"role": "assistant", "content": None, "tool_calls": [{"id": "call_1"}]},
                {"role": "tool", "tool_call_id": "call_1", "content": "sunny"},
                {"role": "assistant", "content": "It is sunny."},
            ]
            self.assertEqual(validate_tool_pairs(messages), [])

        def test_missing_tool_response_reported(self):
            messages = [
                {"role": "assistant", "content": None, "tool_calls": [{"id": "call_1"}]},
                {"role": "assistant", "content": "done"},
            ]
            problems = validate_tool_pairs(messages)
            self.assertEqual(len(problems), 1)
            self.assertIn("call_1", problems[0])

        def test_missing_tool_response_at_end_reported(self):
            messages = [
                {"role": "assistant", "content": None, "tool_calls": [{"id": "call_1"}]},
            ]
            problems = validate_tool_pairs(messages)
            self.assertTrue(any("end of conversation" in problem for problem in problems))

        def test_orphan_tool_message_reported(self):
            messages = [{"role": "tool", "tool_call_id": "call_9", "content": "x"}]
            problems = validate_tool_pairs(messages)
            self.assertTrue(any("not preceded" in problem for problem in problems))

        def test_unknown_tool_call_id_reported(self):
            messages = [
                {"role": "assistant", "content": None, "tool_calls": [{"id": "call_1"}]},
                {"role": "tool", "tool_call_id": "call_2", "content": "x"},
            ]
            problems = validate_tool_pairs(messages)
            self.assertTrue(any("unknown tool_call_id" in problem for problem in problems))

        def test_duplicate_tool_result_reported(self):
            messages = [
                {"role": "assistant", "content": None, "tool_calls": [{"id": "call_1"}]},
                {"role": "tool", "tool_call_id": "call_1", "content": "a"},
                {"role": "tool", "tool_call_id": "call_1", "content": "b"},
            ]
            problems = validate_tool_pairs(messages)
            self.assertTrue(any("duplicate tool result" in problem for problem in problems))

        def test_duplicate_call_ids_reported(self):
            messages = [
                {"role": "assistant", "content": None, "tool_calls": [{"id": "call_1"}, {"id": "call_1"}]},
                {"role": "tool", "tool_call_id": "call_1", "content": "a"},
            ]
            problems = validate_tool_pairs(messages)
            self.assertTrue(any("duplicate tool call ids" in problem for problem in problems))

        def test_tool_call_without_id_raises(self):
            messages = [{"role": "assistant", "content": None, "tool_calls": [{"name": "search"}]}]
            with self.assertRaises(MessageError):
                validate_tool_pairs(messages)

        def test_check_messages_ok_after_normalization(self):
            messages = [
                {"role": "user", "content": "hi"},
                {"role": "user", "content": " "},
                {"role": "assistant", "content": None, "tool_calls": [{"id": "call_1"}]},
                {"role": "tool", "tool_call_id": "call_1", "content": "ok"},
            ]
            result = check_messages(messages)
            self.assertTrue(result["ok"])
            self.assertEqual(len(result["messages"]), 3)

        def test_check_messages_reports_problems(self):
            result = check_messages([{"role": "tool", "tool_call_id": "x", "content": "y"}])
            self.assertFalse(result["ok"])
            self.assertEqual(len(result["problems"]), 1)

        def test_parallel_tool_calls_all_answered(self):
            messages = [
                {"role": "assistant", "content": None, "tool_calls": [{"id": "c1"}, {"id": "c2"}]},
                {"role": "tool", "tool_call_id": "c2", "content": "two"},
                {"role": "tool", "tool_call_id": "c1", "content": "one"},
                {"role": "assistant", "content": "done"},
            ]
            self.assertEqual(validate_tool_pairs(messages), [])

        def test_partial_parallel_answers_reported(self):
            messages = [
                {"role": "assistant", "content": None, "tool_calls": [{"id": "c1"}, {"id": "c2"}]},
                {"role": "tool", "tool_call_id": "c1", "content": "one"},
                {"role": "assistant", "content": "done"},
            ]
            problems = validate_tool_pairs(messages)
            self.assertTrue(any("c2" in problem for problem in problems))

    unittest.main()
~~~

## 工程思考

合并连续同角色消息是一种「无损压缩」：两条 `user` 消息之间没有 `assistant` 回复，模型看到的语义等同于把它们拼在一起。但**不要合并带 `tool_calls` 的 `assistant` 消息**——工具调用块需要和后面的 `tool` 响应严格对应，合并会破坏配对。多模态内容（`content` 是列表）本实现保持原样不合并，因为图片块与文本块的顺序语义更微妙。

工具调用配对校验适合放在 Agent 循环的出口：每轮把历史消息交给它检查，`ok=False` 时打印 `problems`，能立刻发现「循环提前退出导致工具响应丢失」这类问题。真正的修复是在循环里保证 `tool_calls` 与 `tool` 消息成对追加；规范化只是兜底。注意 Anthropic 的 `tool_use`/`tool_result` 是内容块而非独立消息，配对逻辑思路相同，字段名不同。

## 升级方向

可以支持 Anthropic 内容块格式的配对校验、限制单条消息最大长度并自动截断、校验 `tool_call_id` 的唯一性跨轮次、输出规范化前后 token 估算对比，以及把问题列表接入日志与监控。

## 参考资料

- [OpenAI API Reference: Chat Completions](https://platform.openai.com/docs/api-reference/chat)
- [OpenAI API: Function calling](https://platform.openai.com/docs/guides/function-calling)
- [Anthropic API Reference: Messages](https://docs.anthropic.com/en/api/messages)
- [Python unittest — Unit testing framework](https://docs.python.org/3/library/unittest.html)
