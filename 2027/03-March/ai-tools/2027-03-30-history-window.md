---
title: "多轮对话历史裁剪：token 预算与 system 消息保留"
date: 2027-03-30
category: ai-tools
tags: [ai-tools, context-window, chat, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 多轮对话历史裁剪：token 预算与 system 消息保留

## 真实痛点

多轮对话越聊越长，早晚撞上模型的上下文上限：要么请求被拒，要么费用越来越高、延迟越来越慢。简单截断「只保留最后 N 条」会把 system 提示词一起截掉（模型立刻忘了自己是谁），或者按条数截断在一条长回复之后照样超限。正确做法是按 **token 预算**从最新消息往回保留，system 消息永远保留并计入预算，一旦某条消息放不下就停止——不跳过中间去保留更旧的小消息，保持对话连续。

## 核心原理

- **输入**：`messages` 是 `[{"role", "content", "tokens"}]`，`tokens` 是调用方预先算好的 token 数（用 tiktoken 或模型返回的 usage）；`max_tokens` 是总预算。
- **校验**：预算不能为负；每条消息必须有 `role` 与 `tokens`；`tokens` 不能为负——否则抛 `HistoryError`。
- **`trim_history(messages, max_tokens)`**：
  - 把所有 `role == "system"` 的消息分出来，它们的 token 总和先计入 `used`，且始终保留；
  - 其余对话消息从最后一条往前遍历：`used + tokens <= max_tokens` 就保留并累加，否则立即 `break`（更旧的也不再看）；
  - 返回 `(kept, dropped)`：`kept` 是 `system 消息（原顺序）+ 保留的最近对话（原顺序）`，`dropped` 是被丢弃的较早消息（原顺序）。
- 不修改输入列表；返回新列表。

## 完整可运行代码

保存为 `history_window.py`，要求 Python 3.11+，只使用标准库。测试覆盖预算充足全保留、只保留最近消息、system 始终保留、system 计入预算、遇到放不下的消息立即停止、顺序保持、空列表、负预算、缺字段、负 tokens、单条超大消息全丢、多个 system 消息都保留，以及输入不被修改。

~~~bash
python -m unittest -v history_window
~~~

完整代码如下：

~~~python
"""多轮对话历史裁剪：按 token 预算保留最近消息，system 消息始终保留。"""


class HistoryError(ValueError):
    """消息或预算不合法。"""


def trim_history(messages, max_tokens):
    if max_tokens < 0:
        raise HistoryError("max_tokens must be non-negative")
    for message in messages:
        if "role" not in message or "tokens" not in message:
            raise HistoryError("each message needs role and tokens")
        if message["tokens"] < 0:
            raise HistoryError("tokens must be non-negative")
    system = [message for message in messages if message["role"] == "system"]
    conversation = [message for message in messages if message["role"] != "system"]
    used = sum(message["tokens"] for message in system)
    kept_reversed = []
    for message in reversed(conversation):
        if used + message["tokens"] <= max_tokens:
            kept_reversed.append(message)
            used += message["tokens"]
        else:
            break
    kept_count = len(kept_reversed)
    kept = system + list(reversed(kept_reversed))
    dropped = conversation[:len(conversation) - kept_count]
    return kept, dropped


if __name__ == "__main__":
    import unittest

    def msg(role, tokens, content=""):
        return {"role": role, "content": content or role, "tokens": tokens}

    class HistoryWindowTest(unittest.TestCase):
        def test_full_history_when_budget_allows(self):
            messages = [msg("user", 5), msg("assistant", 5)]
            kept, dropped = trim_history(messages, 100)
            self.assertEqual(kept, messages)
            self.assertEqual(dropped, [])

        def test_keeps_most_recent_messages(self):
            messages = [msg("user", 10, "u1"), msg("assistant", 10, "a1"), msg("user", 10, "u2")]
            kept, dropped = trim_history(messages, 20)
            self.assertEqual([item["content"] for item in kept], ["a1", "u2"])
            self.assertEqual([item["content"] for item in dropped], ["u1"])

        def test_system_message_always_kept(self):
            messages = [msg("system", 10), msg("user", 100)]
            kept, dropped = trim_history(messages, 15)
            self.assertEqual([item["role"] for item in kept], ["system"])
            self.assertEqual([item["role"] for item in dropped], ["user"])

        def test_system_counts_toward_budget(self):
            messages = [msg("system", 10), msg("user", 10), msg("assistant", 10), msg("user", 10)]
            kept, dropped = trim_history(messages, 30)
            self.assertEqual([item["role"] for item in kept], ["system", "assistant", "user"])
            self.assertEqual(len(dropped), 1)

        def test_stops_at_first_message_that_does_not_fit(self):
            messages = [msg("user", 5, "old-small"), msg("user", 50, "big"), msg("user", 5, "new")]
            kept, dropped = trim_history(messages, 20)
            self.assertEqual([item["content"] for item in kept], ["new"])
            self.assertEqual([item["content"] for item in dropped], ["old-small", "big"])

        def test_order_preserved(self):
            messages = [msg("user", 5, "a"), msg("assistant", 5, "b"), msg("user", 5, "c")]
            kept, _ = trim_history(messages, 10)
            self.assertEqual([item["content"] for item in kept], ["b", "c"])

        def test_empty_messages(self):
            self.assertEqual(trim_history([], 100), ([], []))

        def test_negative_budget_raises(self):
            with self.assertRaises(HistoryError):
                trim_history([], -1)

        def test_missing_fields_raise(self):
            with self.assertRaises(HistoryError):
                trim_history([{"role": "user"}], 10)
            with self.assertRaises(HistoryError):
                trim_history([{"tokens": 5}], 10)

        def test_negative_tokens_raise(self):
            with self.assertRaises(HistoryError):
                trim_history([msg("user", -1)], 10)

        def test_single_oversized_message_dropped(self):
            kept, dropped = trim_history([msg("user", 50)], 10)
            self.assertEqual(kept, [])
            self.assertEqual(len(dropped), 1)

        def test_multiple_system_messages_kept(self):
            messages = [msg("system", 5), msg("user", 5), msg("system", 5), msg("user", 5)]
            kept, dropped = trim_history(messages, 15)
            self.assertEqual([item["role"] for item in kept], ["system", "system", "user"])
            self.assertEqual(len(dropped), 1)

        def test_input_not_modified(self):
            messages = [msg("user", 10), msg("user", 10)]
            snapshot = [dict(item) for item in messages]
            trim_history(messages, 10)
            self.assertEqual(messages, snapshot)

    unittest.main()
~~~

## 工程思考

真实系统里 `tokens` 需要准确计算：`tiktoken` 能算 OpenAI 模型的 token 数，其他模型各有 tokenizer；也可以直接用上一次响应返回的 `usage` 累计。预算要留出「回复空间」：模型的最大上下文是 `prompt + completion` 的总和，裁剪时 `max_tokens` 应该是 `上下文上限 - 期望回复长度`。被丢弃的消息不要直接扔掉——可以把它们交给模型做摘要，作为一条新的 system/摘要消息插到对话前面（「之前讨论了……」），这就是滑动窗口 + 摘要的经典组合；「Lost in the Middle」的研究也提示模型对长上下文中间部分的信息利用较差，把重要内容放头尾更稳。

裁剪时保持「用户/助手」轮次完整：如果保留的第一条是 assistant 回复而它的 user 问题被丢了，模型可能困惑；可以在裁剪后检查首条角色，必要时再丢一条。多 system 消息的顺序与优先级（多个 system 时哪个在前）也要按业务约定处理。

## 升级方向

可以加摘要回调（把 dropped 交给模型生成摘要）、轮次完整性检查、按角色不同预算、token 计数的 tiktoken 集成、工具调用消息（tool role）配对保护，以及预算使用率指标。

## 参考资料

- [OpenAI API Reference: Chat Completions](https://platform.openai.com/docs/api-reference/chat)
- [openai/tiktoken: tiktoken is a fast BPE tokeniser for use with OpenAI's models](https://github.com/openai/tiktoken)
- [Liu et al. (2023): Lost in the Middle: How Language Models Use Long Contexts](https://arxiv.org/abs/2307.03172)
- [Python Data Structures: Lists](https://docs.python.org/3/tutorial/datastructures.html)
