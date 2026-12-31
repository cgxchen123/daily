---
title: "流式响应别无限等：给首 token 与总时长设置独立超时预算"
date: 2026-11-12
category: ai-tools
tags: [ai-tools, streaming, timeout, python, reliability]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 流式响应别无限等：给首 token 与总时长设置独立超时预算

> 补档说明：本文归档日期为 2026-11-12；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

调用流式大模型接口时，只设置一个“总超时”往往不够：上游排队或过载时，第一个 token 可能几十秒都不来，用户盯着空白界面干等；而模型一旦开始输出，长回答又可能持续几分钟，总超时太短会截断正常回答，太长则让卡住的连接占着资源。

更糟的是网络半开：连接没有断开，但再也收不到数据，调用方一直阻塞在读取上，线程和连接池被慢慢耗尽。我们需要两层独立的预算：首 token 超时控制“多久没开始就放弃”，总时长超时控制“整个请求最多占用多久”；同时要限制输出长度，避免模型无限输出把内存和费用打满。

## 核心原理

从发出请求开始计时，用 `time.monotonic()` 计算经过的时间（不受系统时钟调整影响）：

- **首 token 超时**：收到第一个 chunk 时，如果 `now - start > first_token_timeout`，抛出 `FirstTokenTimeout`。
- **总时长超时**：每收到一个 chunk 都检查 `now - start > total_timeout`，超过就抛出 `TotalTimeout`。
- **空流也要检查**：如果流正常结束但一个 chunk 都没有，同样按首 token 超时判断，避免“空响应”被当成成功。
- **输出上限**：累计字符数超过 `max_chars` 时抛错，防止无限输出。
- **超时不返回半截内容**：异常直接抛出，调用方不会把不完整的文本当成完整回答展示或入库。

示例把时钟做成可注入参数，单元测试用假时钟精确控制每个 chunk 的到达时间，不依赖 `sleep`，也不会偶发失败。真实接入时把底层 HTTP 客户端的 socket 超时设为“剩余预算”，并在超时后关闭响应流。

## 完整可运行代码

保存为 `stream_budget.py`，要求 Python 3.11+，只使用标准库。直接运行会演示正常流、首 token 超时与总时长超时三种结果；测试覆盖边界值（恰好等于超时不算超时）、空流、输出上限与异常类型。

~~~bash
python stream_budget.py
python -m unittest -v stream_budget
~~~

完整代码如下：

~~~python
from __future__ import annotations

import time
import unittest
from typing import Iterable


class StreamTimeout(Exception):
    pass


class FirstTokenTimeout(StreamTimeout):
    pass


class TotalTimeout(StreamTimeout):
    pass


def collect_stream(
    chunks: Iterable[str],
    *,
    first_token_timeout: float,
    total_timeout: float,
    max_chars: int | None = None,
    clock=time.monotonic,
) -> str:
    if first_token_timeout <= 0 or total_timeout <= 0:
        raise ValueError("timeouts must be positive")
    start = clock()
    first_seen = False
    total_chars = 0
    parts: list[str] = []
    for chunk in chunks:
        now = clock()
        if not first_seen:
            first_seen = True
            if now - start > first_token_timeout:
                raise FirstTokenTimeout(f"no first token within {first_token_timeout}s")
        if now - start > total_timeout:
            raise TotalTimeout(f"stream exceeded {total_timeout}s")
        parts.append(chunk)
        total_chars += len(chunk)
        if max_chars is not None and total_chars > max_chars:
            raise ValueError(f"stream exceeded {max_chars} characters")
    if not first_seen and clock() - start > first_token_timeout:
        raise FirstTokenTimeout(f"no first token within {first_token_timeout}s")
    return "".join(parts)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def timed_stream(clock: FakeClock, events: list[tuple[float, str]]):
    for delay, chunk in events:
        clock.advance(delay)
        yield chunk


class StreamBudgetTests(unittest.TestCase):
    def collect(self, events, *, first=1.0, total=5.0, max_chars=None):
        clock = FakeClock()
        return collect_stream(
            timed_stream(clock, events),
            first_token_timeout=first,
            total_timeout=total,
            max_chars=max_chars,
            clock=clock,
        )

    def test_normal_stream(self) -> None:
        self.assertEqual(self.collect([(0.2, "你"), (0.3, "好"), (0.1, "！")]), "你好！")

    def test_first_token_timeout(self) -> None:
        with self.assertRaises(FirstTokenTimeout):
            self.collect([(1.5, "late")])

    def test_total_timeout(self) -> None:
        events = [(0.5, "a"), (0.6, "b"), (2.0, "c")]
        with self.assertRaises(TotalTimeout):
            self.collect(events, first=1.0, total=2.5)

    def test_exact_boundary_is_not_timeout(self) -> None:
        self.assertEqual(self.collect([(1.0, "a"), (4.0, "b")], first=1.0, total=5.0), "ab")

    def test_empty_stream_returns_empty_string(self) -> None:
        self.assertEqual(self.collect([]), "")

    def test_empty_stream_after_deadline_raises(self) -> None:
        clock = FakeClock()

        def empty():
            clock.advance(2.0)
            return
            yield ""

        with self.assertRaises(FirstTokenTimeout):
            collect_stream(empty(), first_token_timeout=1.0, total_timeout=5.0, clock=clock)

    def test_max_chars_is_enforced(self) -> None:
        with self.assertRaises(ValueError):
            self.collect([(0.1, "abc"), (0.1, "def")], max_chars=5)

    def test_invalid_timeouts_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.collect([], first=0.0)
        with self.assertRaises(ValueError):
            self.collect([], total=-1.0)


def demo() -> None:
    clock = FakeClock()
    print("ok:", collect_stream(timed_stream(clock, [(0.2, "你"), (0.3, "好")]), first_token_timeout=1.0, total_timeout=5.0, clock=clock))
    for label, events, first, total in [
        ("first-token-timeout", [(1.5, "late")], 1.0, 5.0),
        ("total-timeout", [(0.5, "a"), (0.6, "b"), (2.0, "c")], 1.0, 2.5),
    ]:
        clock = FakeClock()
        try:
            collect_stream(timed_stream(clock, events), first_token_timeout=first, total_timeout=total, clock=clock)
        except StreamTimeout as exc:
            print(f"{label}: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    demo()
~~~

运行 `python stream_budget.py` 会输出：

~~~text
ok: 你好
first-token-timeout: FirstTokenTimeout: no first token within 1.0s
total-timeout: TotalTimeout: stream exceeded 2.5s
~~~

## 工程思考

为什么首 token 超时要单独设置？它和生成阶段的耗时分布完全不同：排队或冷启动可能让首 token 延迟到几十秒，而开始生成后每秒能吐出几十个 token。共用一个总超时，要么首 token 等待时间不够导致误杀，要么总时长放得太宽让卡死的连接长期占用资源。

重试策略也因超时类型而异：首 token 超时说明还没开始生成，请求通常可以安全重试；总时长超时说明已经产生了部分输出和费用，直接重试可能重复计费，更适合记录指标并降级。示例在异常时不返回已收集的片段，就是为了避免上层把半截回答当完整结果。

真实接入 HTTP 客户端时，要把 `first_token_timeout` 和 `total_timeout` 换算成 socket 的读超时：每次读之前用 `min(first_token_remaining, total_remaining)` 设置，这样底层阻塞读取不会超过预算；超时后记得关闭响应连接（`with` 上下文或 `close()`）。如果使用 `httpx`，可以分别配置 connect/read/write/pool 超时，再在迭代 chunk 时做同样的总时长检查。

## 升级方向

异步场景可以用 `asyncio.timeout()` 包住整个读取过程，并在每个 chunk 处检查首 token 与总时长；需要更细的预算时可以记录首 token 延迟、生成速率与总时长，作为指标上报。输出上限也可以换成 token 计数或字节数，与计费口径对齐。把这些逻辑封装成统一客户端，避免每个调用点各自写一套超时判断。

## 参考资料

- [Python time.monotonic](https://docs.python.org/3/library/time.html#time.monotonic)
- [httpx Timeouts](https://www.python-httpx.org/advanced/timeouts/)
- [OpenAI API: Streaming](https://platform.openai.com/docs/api-reference/streaming)
