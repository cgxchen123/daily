---
title: "Agent 别在同一个工具调用上打转：用步数上限与重复调用检测兜底"
date: 2026-12-11
category: ai-tools
tags: [ai-tools, agent, guardrails, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# Agent 别在同一个工具调用上打转：用步数上限与重复调用检测兜底

> 补档说明：本文归档日期为 2026-12-11；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

让模型循环调用工具完成任务时，最常见的事故是打转：搜索没找到结果，模型原样再搜一次；工具报错，模型把同样的参数再发一遍；或者干脆陷入“调用—思考—再调用”的无限循环。每一次都在消耗 token 与 API 配额，用户等了半分钟只看到重复日志。

只靠提示词说“不要重复调用”并不可靠。执行器需要一个硬性兜底：限制总步数，检测完全相同的工具调用（工具名 + 规范化参数）并拒绝超过阈值的重复，把明确的错误交给上层决定是回传给模型还是直接终止。

## 核心原理

- **调用签名**：`call_signature(tool, arguments)` 用 `json.dumps(arguments, sort_keys=True, separators=(",", ":"), ensure_ascii=False)` 把参数规范化（键顺序不同也得到同一字符串），再取 `sha256` 前 16 位十六进制，拼成 `tool:digest`。参数里如果有敏感内容，签名也不会泄露原文。
- **`CallGuard`**：构造时接受 `max_steps`（默认 10）与 `max_identical_calls`（默认 2），两者必须大于 0。
- **`check(tool, arguments)`**：先判断 `steps >= max_steps` 抛 `StepLimitExceeded`；再查签名计数，`>= max_identical_calls` 抛 `RepeatedCallError`；都通过后 `steps += 1`、计数 `+1`，返回签名。
- **被拒绝的调用不消耗步数**：重复调用被拒绝后，模型换成新参数仍然可以继续；步数只统计真正放行的调用。
- **不同工具互不影响**：工具名不同，相同参数也是不同签名。

## 完整可运行代码

保存为 `agent_guard.py`，要求 Python 3.11+，只使用标准库。测试覆盖签名对键顺序稳定、嵌套对象归一、工具或参数不同则签名不同、重复调用上限、步数上限、被拒调用不消耗步数、不同工具隔离、中文参数和非法限制。

~~~bash
python -m unittest -v agent_guard
~~~

完整代码如下：

~~~python
from __future__ import annotations

import hashlib
import json
import unittest
from typing import Any


class StepLimitExceeded(Exception):
    pass


class RepeatedCallError(Exception):
    pass


def call_signature(tool: str, arguments: dict[str, Any]) -> str:
    canonical = json.dumps(arguments, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
    return f"{tool}:{digest}"


class CallGuard:
    def __init__(self, *, max_steps: int = 10, max_identical_calls: int = 2) -> None:
        if max_steps <= 0 or max_identical_calls <= 0:
            raise ValueError("limits must be > 0")
        self.max_steps = max_steps
        self.max_identical_calls = max_identical_calls
        self.steps = 0
        self._counts: dict[str, int] = {}

    def check(self, tool: str, arguments: dict[str, Any]) -> str:
        if self.steps >= self.max_steps:
            raise StepLimitExceeded(f"step limit reached: {self.max_steps}")
        signature = call_signature(tool, arguments)
        count = self._counts.get(signature, 0)
        if count >= self.max_identical_calls:
            raise RepeatedCallError(f"repeated call: {tool} with identical arguments ({count} times)")
        self.steps += 1
        self._counts[signature] = count + 1
        return signature


class CallGuardTests(unittest.TestCase):
    def test_signature_is_stable_for_key_order(self) -> None:
        first = call_signature("search", {"query": "python", "limit": 5})
        second = call_signature("search", {"limit": 5, "query": "python"})
        self.assertEqual(first, second)

    def test_signature_normalizes_nested_objects(self) -> None:
        first = call_signature("search", {"filters": {"lang": "zh", "year": 2026}})
        second = call_signature("search", {"filters": {"year": 2026, "lang": "zh"}})
        self.assertEqual(first, second)

    def test_signature_differs_by_tool_or_arguments(self) -> None:
        base = call_signature("search", {"query": "python"})
        self.assertNotEqual(base, call_signature("fetch", {"query": "python"}))
        self.assertNotEqual(base, call_signature("search", {"query": "rust"}))
        self.assertNotEqual(base, call_signature("search", {"query": "python", "limit": 5}))

    def test_identical_calls_are_limited(self) -> None:
        guard = CallGuard(max_steps=10, max_identical_calls=2)
        guard.check("search", {"query": "python"})
        guard.check("search", {"query": "python"})
        with self.assertRaises(RepeatedCallError) as ctx:
            guard.check("search", {"query": "python"})
        self.assertEqual(str(ctx.exception), "repeated call: search with identical arguments (2 times)")
        self.assertEqual(guard.steps, 2)

    def test_step_limit_is_enforced(self) -> None:
        guard = CallGuard(max_steps=3, max_identical_calls=5)
        for index in range(3):
            guard.check("search", {"query": f"q{index}"})
        with self.assertRaises(StepLimitExceeded) as ctx:
            guard.check("search", {"query": "q3"})
        self.assertEqual(str(ctx.exception), "step limit reached: 3")
        self.assertEqual(guard.steps, 3)

    def test_rejected_calls_do_not_consume_steps(self) -> None:
        guard = CallGuard(max_steps=2, max_identical_calls=1)
        guard.check("search", {"query": "a"})
        with self.assertRaises(RepeatedCallError):
            guard.check("search", {"query": "a"})
        self.assertEqual(guard.steps, 1)
        guard.check("search", {"query": "b"})
        self.assertEqual(guard.steps, 2)
        with self.assertRaises(StepLimitExceeded):
            guard.check("search", {"query": "c"})

    def test_same_arguments_with_different_tools_are_separate(self) -> None:
        guard = CallGuard(max_steps=10, max_identical_calls=1)
        guard.check("search", {"query": "python"})
        guard.check("fetch", {"query": "python"})
        self.assertEqual(guard.steps, 2)

    def test_unicode_arguments_are_supported(self) -> None:
        first = call_signature("translate", {"text": "你好", "target": "en"})
        second = call_signature("translate", {"target": "en", "text": "你好"})
        self.assertEqual(first, second)

    def test_invalid_limits_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            CallGuard(max_steps=0)
        with self.assertRaises(ValueError):
            CallGuard(max_identical_calls=0)
        with self.assertRaises(ValueError):
            CallGuard(max_steps=-1)


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

执行器在真正调用工具之前先 `guard.check(name, args)`：通过就执行并把结果回传给模型；抛 `RepeatedCallError` 时，把“这个调用已经重复过，请换参数或换工具”作为工具结果回传，模型往往能调整策略；抛 `StepLimitExceeded` 时直接结束循环，返回已有结果或让模型总结，避免继续烧配额。异常里带工具名和次数，接入日志或监控后能直接看到哪个工具最容易打转。

`max_identical_calls=2` 允许一次原样重试（比如临时网络错误），第三次就拒绝；如果是明确的参数错误，一次都不该重试。`max_steps` 按任务复杂度设置，搜索类任务 5～10 步通常够用，超过就应该检查提示词或工具描述是否让模型误解了。

`arguments` 必须是 JSON 可序列化的 dict，这本来就是工具调用的参数格式；如果参数里有时间戳、随机数这类每次都变的值，相同调用的检测会失效，这时可以在工具层把易变字段排除后再计算签名。

## 升级方向

可以按工具设置不同的重复上限、用滑动窗口检测“近似重复”调用（参数大部分相同）、把每次调用签名与结果写入 trace 便于回放、超限时返回结构化错误让模型总结当前进度。结合前面的重试与超时客户端，可以让 Agent 循环在预算内可控地结束。

## 参考资料

- [Python json](https://docs.python.org/3/library/json.html)
- [Python hashlib](https://docs.python.org/3/library/hashlib.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
- [Python typing](https://docs.python.org/3/library/typing.html)
- [Python data model: exceptions](https://docs.python.org/3/reference/datamodel.html#exceptions)
