---
title: "模型调用客户端别写死网络：注入传输层与时钟，让重试和超时可测试"
date: 2026-11-26
category: ai-tools
tags: [ai-tools, testing, retry, timeout, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 模型调用客户端别写死网络：注入传输层与时钟，让重试和超时可测试

> 补档说明：本文归档日期为 2026-11-26；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

调用大模型接口的代码常常把 HTTP 请求写死在函数里：`requests.post(url, json=..., timeout=30)`，然后外面套一个 `while` 重试。结果是测试要么真的发网络请求，要么到处 monkeypatch 第三方库；重试退避用 `time.sleep(2)` 让测试真的等几秒；总超时、可重试错误、致命错误混在一起，线上出问题时也说不清到底尝试了几次、花了多久。

把“传输层”和“时钟”做成可注入的依赖，业务逻辑就能在纯内存里测试：用假传输层按顺序返回 429、503 或成功响应，用假时钟与假 `sleep` 精确验证退避时长和总预算耗尽，不需要真实网络，也不会让测试变慢或偶发失败。

## 核心原理

客户端只依赖四个可替换的东西：`transport(request, timeout=remaining)` 负责发一次请求，`clock()` 返回单调时间，`sleep(seconds)` 等待退避，以及配置参数 `timeout`（总预算）、`max_retries`（最多重试几次）、`backoff`（首次退避秒数）。

- **单次请求带剩余预算**：每次调用 transport 时传入 `deadline - clock()`，底层 HTTP 客户端的超时不会超过总预算。
- **可重试与致命错误分开**：`TransportError(retryable=True)` 表示 429/5xx 等可重试错误；`retryable=False`（如 400/401）立即抛出，不浪费重试次数。transport 抛出的 `TimeoutError` 也视为可重试。
- **指数退避且不超过剩余预算**：第 n 次失败后等待 `min(backoff * 2**(n-1), remaining)`，剩余为 0 就不再等待。
- **总预算耗尽**：循环开始前检查剩余时间，`<= 0` 抛 `TimeoutError`；成功时返回 `Completion(response, attempts, elapsed)`，把尝试次数与耗时留给日志与监控。
- **配置校验**：`timeout <= 0`、`max_retries < 0`、`backoff < 0` 直接报错。

## 完整可运行代码

保存为 `llm_client.py`，要求 Python 3.11+，只使用标准库。测试用假传输层与假时钟覆盖首次成功、429 重试后成功、重试耗尽、致命错误不重试、总预算耗尽、单次超时可重试与非法配置。

~~~bash
python -m unittest -v llm_client
~~~

完整代码如下：

~~~python
from __future__ import annotations

import time
import unittest
from dataclasses import dataclass
from typing import Any, Callable


class TransportError(Exception):
    def __init__(self, message: str, *, retryable: bool, status: int | None = None) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.status = status


@dataclass(frozen=True)
class Completion:
    response: dict[str, Any]
    attempts: int
    elapsed: float


class Client:
    def __init__(
        self,
        transport: Callable[..., dict[str, Any]],
        *,
        timeout: float = 10.0,
        max_retries: int = 2,
        backoff: float = 0.5,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if timeout <= 0 or max_retries < 0 or backoff < 0:
            raise ValueError("timeout must be > 0, max_retries and backoff must be >= 0")
        self.transport = transport
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff = backoff
        self.clock = clock
        self.sleep = sleep

    def complete(self, request: dict[str, Any]) -> Completion:
        start = self.clock()
        deadline = start + self.timeout
        attempts = 0
        while True:
            remaining = deadline - self.clock()
            if remaining <= 0:
                raise TimeoutError("request budget exhausted")
            attempts += 1
            try:
                response = self.transport(request, timeout=remaining)
                return Completion(response=response, attempts=attempts, elapsed=self.clock() - start)
            except TransportError as exc:
                if not exc.retryable or attempts > self.max_retries:
                    raise
            except TimeoutError:
                if attempts > self.max_retries:
                    raise
            delay = min(self.backoff * (2 ** (attempts - 1)), max(0.0, deadline - self.clock()))
            if delay > 0:
                self.sleep(delay)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class LlmClientTests(unittest.TestCase):
    def make_client(self, responses, *, timeout=10.0, max_retries=2, backoff=0.5):
        clock = FakeClock()
        calls: list[float] = []

        def transport(request, *, timeout):
            calls.append(timeout)
            clock.advance(0.1)
            action = responses.pop(0)
            if isinstance(action, Exception):
                raise action
            return action

        client = Client(
            transport,
            timeout=timeout,
            max_retries=max_retries,
            backoff=backoff,
            clock=clock,
            sleep=clock.sleep,
        )
        return client, clock, calls

    def test_first_attempt_success(self) -> None:
        client, clock, calls = self.make_client([{"text": "ok"}])
        result = client.complete({"prompt": "hi"})
        self.assertEqual(result.response, {"text": "ok"})
        self.assertEqual(result.attempts, 1)
        self.assertAlmostEqual(result.elapsed, 0.1)
        self.assertEqual(clock.sleeps, [])
        self.assertEqual(len(calls), 1)
        self.assertAlmostEqual(calls[0], 10.0)

    def test_retryable_error_then_success(self) -> None:
        rate_limited = TransportError("rate limited", retryable=True, status=429)
        client, clock, _ = self.make_client([rate_limited, {"text": "ok"}])
        result = client.complete({"prompt": "hi"})
        self.assertEqual(result.attempts, 2)
        self.assertEqual(clock.sleeps, [0.5])
        self.assertAlmostEqual(result.elapsed, 0.7)

    def test_retries_exhausted_raises_last_error(self) -> None:
        errors = [TransportError("server error", retryable=True, status=503) for _ in range(3)]
        client, clock, calls = self.make_client(errors, max_retries=2)
        with self.assertRaises(TransportError) as ctx:
            client.complete({"prompt": "hi"})
        self.assertEqual(ctx.exception.status, 503)
        self.assertEqual(len(calls), 3)
        self.assertEqual(clock.sleeps, [0.5, 1.0])

    def test_fatal_error_is_not_retried(self) -> None:
        fatal = TransportError("bad request", retryable=False, status=400)
        client, clock, calls = self.make_client([fatal, {"text": "never"}])
        with self.assertRaises(TransportError):
            client.complete({"prompt": "hi"})
        self.assertEqual(len(calls), 1)
        self.assertEqual(clock.sleeps, [])

    def test_total_budget_is_enforced(self) -> None:
        errors = [TransportError("rate limited", retryable=True, status=429) for _ in range(5)]
        client, clock, calls = self.make_client(errors, timeout=1.0, max_retries=5, backoff=0.5)
        with self.assertRaises(TimeoutError):
            client.complete({"prompt": "hi"})
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(clock.sleeps), 2)
        self.assertAlmostEqual(clock.sleeps[0], 0.5)
        self.assertAlmostEqual(clock.sleeps[1], 0.3)
        self.assertGreaterEqual(clock.now, 1.0)

    def test_transport_timeout_is_retried(self) -> None:
        client, clock, _ = self.make_client([TimeoutError("read timed out"), {"text": "ok"}])
        result = client.complete({"prompt": "hi"})
        self.assertEqual(result.attempts, 2)
        self.assertEqual(clock.sleeps, [0.5])

    def test_invalid_configuration_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            Client(lambda request, timeout: {}, timeout=0)
        with self.assertRaises(ValueError):
            Client(lambda request, timeout: {}, max_retries=-1)
        with self.assertRaises(ValueError):
            Client(lambda request, timeout: {}, backoff=-0.1)


if __name__ == "__main__":
    unittest.main()
~~~

## 工程思考

依赖注入不是为了“架构好看”，而是把不确定性收进可替换的边界：真实环境注入 HTTP 客户端，测试环境注入按脚本返回的假传输层。假时钟与假 `sleep` 让退避和超时测试在毫秒内完成，且能精确断言“第二次等待是 1.0 秒”“预算耗尽前只尝试了两次”。

重试前要确认请求是幂等的：文本生成通常可以重试，但涉及扣费、写库或工具副作用的调用，应带幂等键或在客户端禁用自动重试。`Completion` 里记录 `attempts` 与 `elapsed`，接入日志后能直接统计重试率与延迟分布；`TransportError` 的 `status` 字段也便于区分限流与上游故障。

单次 `timeout` 参数传给底层客户端时使用“剩余预算”，而不是每次都传完整的 `self.timeout`，否则重试几次后总耗时可能远超预期。真实传输层通常还会设置连接超时与读取超时，同样应取 `min(配置值, 剩余预算)`。

## 升级方向

可以加入随机抖动（jitter）避免多个客户端同时重试打满上游、按错误类型区分退避策略、把重试事件上报为指标，或接入熔断器。测试侧可以补充并发场景（多个请求共享客户端）与响应解析错误的重试策略，让客户端在真实故障下行为可预测。

## 参考资料

- [Python time.monotonic](https://docs.python.org/3/library/time.html#time.monotonic)
- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
- [AWS Architecture Blog: Exponential Backoff and Jitter](https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/)
