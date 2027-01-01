---
title: "流式响应别只拼 content：增量 delta 与 tool_calls 分片合并"
date: 2027-05-17
category: ai-tools
tags: [ai-tools, streaming, tool-calls, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 流式响应别只拼 content：增量 delta 与 tool_calls 分片合并

## 真实痛点

流式调用模型时，每个 SSE chunk 里是 `delta` 增量而不是完整消息：`delta.content` 要一片片拼接，工具调用的 `delta.tool_calls` 更麻烦——`id` 和 `name` 只在第一个分片出现，`arguments` 是 JSON 字符串分片，多个并行工具调用还通过 `index` 交错出现。如果只拼 `content`，遇到工具调用就丢了参数；如果按出现顺序直接 `append`，并行调用会被拆成好几条。写一个 `assemble_stream` 把 chunk 列表还原成完整的 `content`、`tool_calls` 与 `finish_reason`。

## 核心原理

- **`assemble_stream(chunks)`** 遍历每个 chunk（非列表抛 `StreamAssembleError`）：
  - chunk 必须是 `dict`，`choices` 为空列表的 chunk（如用量统计块）直接跳过；取 `choices[0]`；
  - `finish_reason` 非 `None` 就更新，最终取**最后一个**非 `None` 值；
  - `delta` 缺失或为空对象都行；`delta.content` 是字符串就追加到内容片段列表（`None` 忽略）；
  - `delta.tool_calls` 必须是列表；每项必须有非负整数 `index`（`bool` 与负数都算非法），否则抛 `StreamAssembleError`；
  - 按 `index` 维护 `{"id", "type", "function": {"name", "arguments"}}`：`id` 与 `type` 非空时覆盖（`type` 默认 `"function"`），`name` 与 `arguments` 分片追加到已有值后面；
  - 最终按 `index` 升序输出 `tool_calls` 列表，`content` 为所有片段拼接。
- 返回 `{"content", "tool_calls", "finish_reason"}`；空 chunks 得到 `{"content": "", "tool_calls": [], "finish_reason": None}`。

## 完整可运行代码

保存为 `stream_assemble.py`，要求 Python 3.11+，只使用标准库。测试覆盖多片文本拼接、空列表、空 `choices` 跳过、`content` 为 `None` 忽略、最后一个 `finish_reason` 生效、单个工具调用、参数三段分片拼接、两个并行调用交错分片、`id` 与 `name` 只在首片出现、文本加工具调用、按 `index` 排序、缺 `index` 报错、负 `index` 报错、非列表 chunks 报错、非字典 chunk 报错、最终块无 `delta`、`tool_calls` 非列表报错、空参数字符串忽略、默认与显式 `type`，共 21 个用例。

~~~bash
python -m unittest -v stream_assemble
~~~

完整代码如下：

~~~python
"""Assemble streamed chat completion chunks into one response."""

from __future__ import annotations


class StreamAssembleError(ValueError):
    pass


def assemble_stream(chunks) -> dict:
    if not isinstance(chunks, list):
        raise StreamAssembleError("chunks must be a list")
    content_parts: list[str] = []
    tool_calls: dict[int, dict] = {}
    finish_reason = None
    for position, chunk in enumerate(chunks):
        if not isinstance(chunk, dict):
            raise StreamAssembleError(f"chunk {position} must be a dict")
        choices = chunk.get("choices") or []
        if not isinstance(choices, list):
            raise StreamAssembleError(f"chunk {position} choices must be a list")
        if not choices:
            continue
        choice = choices[0]
        if not isinstance(choice, dict):
            raise StreamAssembleError(f"chunk {position} choice must be a dict")
        if choice.get("finish_reason") is not None:
            finish_reason = choice["finish_reason"]
        delta = choice.get("delta") or {}
        if not isinstance(delta, dict):
            raise StreamAssembleError(f"chunk {position} delta must be a dict")
        content = delta.get("content")
        if isinstance(content, str):
            content_parts.append(content)
        delta_tool_calls = delta.get("tool_calls")
        if delta_tool_calls is None:
            continue
        if not isinstance(delta_tool_calls, list):
            raise StreamAssembleError(f"chunk {position} tool_calls must be a list")
        for call in delta_tool_calls:
            if not isinstance(call, dict):
                raise StreamAssembleError(f"chunk {position} tool call must be a dict")
            index = call.get("index")
            if not isinstance(index, int) or isinstance(index, bool) or index < 0:
                raise StreamAssembleError(f"chunk {position} tool call is missing a valid index")
            entry = tool_calls.get(index)
            if entry is None:
                entry = {"id": None, "type": "function", "function": {"name": "", "arguments": ""}}
                tool_calls[index] = entry
            if call.get("id"):
                entry["id"] = call["id"]
            if call.get("type"):
                entry["type"] = call["type"]
            function = call.get("function")
            if isinstance(function, dict):
                if function.get("name"):
                    entry["function"]["name"] += function["name"]
                if function.get("arguments"):
                    entry["function"]["arguments"] += function["arguments"]
    ordered = [tool_calls[index] for index in sorted(tool_calls)]
    return {
        "content": "".join(content_parts),
        "tool_calls": ordered,
        "finish_reason": finish_reason,
    }


if __name__ == "__main__":
    import unittest

    def chunk(delta=None, finish_reason=None):
        choice = {}
        if delta is not None:
            choice["delta"] = delta
        choice["finish_reason"] = finish_reason
        return {"choices": [choice]}

    class StreamAssembleTests(unittest.TestCase):
        def test_text_chunks_are_concatenated(self):
            chunks = [
                chunk({"content": "Hello"}),
                chunk({"content": ", "}),
                chunk({"content": "world"}),
                chunk({}, finish_reason="stop"),
            ]
            result = assemble_stream(chunks)
            self.assertEqual(result["content"], "Hello, world")
            self.assertEqual(result["finish_reason"], "stop")
            self.assertEqual(result["tool_calls"], [])

        def test_empty_chunks(self):
            result = assemble_stream([])
            self.assertEqual(result, {"content": "", "tool_calls": [], "finish_reason": None})

        def test_chunks_without_choices_are_skipped(self):
            chunks = [{"choices": []}, chunk({"content": "a"})]
            self.assertEqual(assemble_stream(chunks)["content"], "a")

        def test_none_content_is_ignored(self):
            chunks = [chunk({"content": None}), chunk({"content": "x"})]
            self.assertEqual(assemble_stream(chunks)["content"], "x")

        def test_last_finish_reason_wins(self):
            chunks = [chunk({"content": "a"}, finish_reason="length"), chunk({}, finish_reason="stop")]
            self.assertEqual(assemble_stream(chunks)["finish_reason"], "stop")

        def test_single_tool_call_chunk(self):
            chunks = [
                chunk(
                    {
                        "tool_calls": [
                            {
                                "index": 0,
                                "id": "call_1",
                                "type": "function",
                                "function": {"name": "get_weather", "arguments": '{"city": "Paris"}'},
                            }
                        ]
                    }
                )
            ]
            result = assemble_stream(chunks)
            self.assertEqual(
                result["tool_calls"],
                [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {"name": "get_weather", "arguments": '{"city": "Paris"}'},
                    }
                ],
            )

        def test_tool_call_arguments_are_fragmented(self):
            chunks = [
                chunk({"tool_calls": [{"index": 0, "id": "call_1", "function": {"name": "search", "arguments": '{"q"'}}]}),
                chunk({"tool_calls": [{"index": 0, "function": {"arguments": ': "cats"'}}]}),
                chunk({"tool_calls": [{"index": 0, "function": {"arguments": "}"}}]}),
            ]
            result = assemble_stream(chunks)
            self.assertEqual(result["tool_calls"][0]["function"]["arguments"], '{"q": "cats"}')

        def test_parallel_tool_calls_interleaved(self):
            chunks = [
                chunk({"tool_calls": [{"index": 0, "id": "c0", "function": {"name": "a", "arguments": '{"x"'}}]}),
                chunk({"tool_calls": [{"index": 1, "id": "c1", "function": {"name": "b", "arguments": '{"y"'}}]}),
                chunk({"tool_calls": [{"index": 0, "function": {"arguments": ": 1}"}}]}),
                chunk({"tool_calls": [{"index": 1, "function": {"arguments": ": 2}"}}]}),
            ]
            result = assemble_stream(chunks)
            self.assertEqual([call["id"] for call in result["tool_calls"]], ["c0", "c1"])
            self.assertEqual(result["tool_calls"][0]["function"]["arguments"], '{"x": 1}')
            self.assertEqual(result["tool_calls"][1]["function"]["arguments"], '{"y": 2}')

        def test_tool_call_id_only_in_first_fragment(self):
            chunks = [
                chunk({"tool_calls": [{"index": 0, "id": "call_x", "function": {"name": "f"}}]}),
                chunk({"tool_calls": [{"index": 0, "function": {"arguments": "{}"}}]}),
            ]
            result = assemble_stream(chunks)
            self.assertEqual(result["tool_calls"][0]["id"], "call_x")

        def test_tool_call_name_only_in_first_fragment(self):
            chunks = [
                chunk({"tool_calls": [{"index": 0, "function": {"name": "lookup"}}]}),
                chunk({"tool_calls": [{"index": 0, "function": {"arguments": "{}"}}]}),
            ]
            result = assemble_stream(chunks)
            self.assertEqual(result["tool_calls"][0]["function"]["name"], "lookup")

        def test_content_then_tool_call(self):
            chunks = [
                chunk({"content": "Let me check. "}),
                chunk({"tool_calls": [{"index": 0, "id": "c1", "function": {"name": "f", "arguments": "{}"}}]}),
                chunk({}, finish_reason="tool_calls"),
            ]
            result = assemble_stream(chunks)
            self.assertEqual(result["content"], "Let me check. ")
            self.assertEqual(result["finish_reason"], "tool_calls")
            self.assertEqual(len(result["tool_calls"]), 1)

        def test_tool_calls_sorted_by_index(self):
            chunks = [
                chunk({"tool_calls": [{"index": 1, "id": "c1", "function": {"name": "b"}}]}),
                chunk({"tool_calls": [{"index": 0, "id": "c0", "function": {"name": "a"}}]}),
            ]
            result = assemble_stream(chunks)
            self.assertEqual([call["id"] for call in result["tool_calls"]], ["c0", "c1"])

        def test_tool_call_missing_index_raises(self):
            chunks = [chunk({"tool_calls": [{"id": "c1", "function": {"name": "f"}}]})]
            with self.assertRaises(StreamAssembleError):
                assemble_stream(chunks)

        def test_negative_index_raises(self):
            chunks = [chunk({"tool_calls": [{"index": -1, "id": "c1"}]})]
            with self.assertRaises(StreamAssembleError):
                assemble_stream(chunks)

        def test_non_list_chunks_raises(self):
            with self.assertRaises(StreamAssembleError):
                assemble_stream("not a list")

        def test_non_dict_chunk_raises(self):
            with self.assertRaises(StreamAssembleError):
                assemble_stream(["bad"])

        def test_final_chunk_without_delta(self):
            chunks = [chunk({"content": "ok"}), {"choices": [{"finish_reason": "stop"}]}]
            result = assemble_stream(chunks)
            self.assertEqual(result["content"], "ok")
            self.assertEqual(result["finish_reason"], "stop")

        def test_tool_calls_not_a_list_raises(self):
            chunks = [chunk({"tool_calls": {"index": 0}})]
            with self.assertRaises(StreamAssembleError):
                assemble_stream(chunks)

        def test_empty_arguments_fragment_is_ignored(self):
            chunks = [
                chunk({"tool_calls": [{"index": 0, "id": "c", "function": {"name": "f", "arguments": ""}}]}),
                chunk({"tool_calls": [{"index": 0, "function": {"arguments": "{}"}}]}),
            ]
            self.assertEqual(assemble_stream(chunks)["tool_calls"][0]["function"]["arguments"], "{}")

        def test_type_defaults_to_function(self):
            chunks = [chunk({"tool_calls": [{"index": 0, "id": "c", "function": {"name": "f"}}]})]
            self.assertEqual(assemble_stream(chunks)["tool_calls"][0]["type"], "function")

        def test_explicit_type_is_kept(self):
            chunks = [chunk({"tool_calls": [{"index": 0, "id": "c", "type": "custom", "function": {"name": "f"}}]})]
            self.assertEqual(assemble_stream(chunks)["tool_calls"][0]["type"], "custom")

    unittest.main()
~~~

## 工程思考

流式响应的本质是「服务端把一次响应切成多个增量事件」，所以客户端必须自己维护合并状态。`content` 拼接很直观，容易踩坑的是 `tool_calls`：OpenAI 的流式工具调用里，第一条分片带 `id`、`type`、`function.name` 和一小段 `arguments`，后续分片只带 `index` 和 `arguments` 的续片；并行调用时不同 `index` 的分片会交替到达，所以**必须按 `index` 归并而不是按到达顺序**。拼完之后 `arguments` 仍是 JSON 字符串，需要再 `json.loads` 并做参数校验。

如果你自己解析 SSE 事件流（参考「按规范解析 SSE 事件流」那篇），把每个 `data:` JSON 交给 `assemble_stream` 即可；`[DONE]` 标记不属于 chunk，应在传入前过滤。除了 `content` 与 `tool_calls`，流式响应还可能带 `reasoning_content` 等新字段，按同样思路扩展即可。本文只做拼接不做校验——拼出来的 JSON 是否合法、参数是否满足 schema，是下一步的事。

## 升级方向

可以支持 `reasoning_content` 等其他增量字段、流式回调（每来一片触发一次 `on_delta`）、流中途取消、拼接完成后自动 `json.loads` 与 schema 校验，以及统计首 token 延迟与总时长。

## 参考资料

- [OpenAI API Reference: Chat Completions streaming](https://platform.openai.com/docs/api-reference/chat/streaming)
- [OpenAI API: Function calling](https://platform.openai.com/docs/guides/function-calling)
- [Python dict — Mapping types](https://docs.python.org/3/library/stdtypes.html#mapping-types-dict)
- [Python unittest — Unit testing framework](https://docs.python.org/3/library/unittest.html)
