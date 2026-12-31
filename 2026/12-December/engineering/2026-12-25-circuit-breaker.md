---
title: "下游挂了别一直硬等：用断路器在失败过多时快速拒绝"
date: 2026-12-25
category: engineering
tags: [engineering, circuit-breaker, resilience, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 下游挂了别一直硬等：用断路器在失败过多时快速拒绝

> 补档说明：本文归档日期为 2026-12-25；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

依赖的下游服务挂掉时，调用方通常还在按正常流程走：每次请求等 30 秒超时、重试 3 次、再返回错误。并发一上来，工作线程和连接池全被这些注定失败的请求占满，故障从下游扩散到本服务，最后整个链路都不可用。

断路器（Circuit Breaker）的做法是：连续失败达到阈值就“跳闸”，后续请求不再真的调用下游，直接快速失败；过一段恢复时间后进入“半开”状态，放少量请求试探；试探成功足够多次就恢复正常，失败则重新跳闸。本文用状态机实现一个时钟可注入、可测试的断路器。

## 核心原理

- **三个状态**：`CLOSED`（正常放行，统计连续失败）、`OPEN`（直接拒绝）、`HALF_OPEN`（放行试探请求，统计成功次数）。
- **参数**：`failure_threshold`（连续失败多少次跳闸）、`recovery_timeout`（跳闸后等多久进入半开）、`success_threshold`（半开状态下连续成功多少次恢复）；都要求大于 0。
- **`allow()`**：`OPEN` 状态下，若 `clock() - opened_at >= recovery_timeout` 则切到 `HALF_OPEN` 并返回 `True`，否则返回 `False`；其他状态返回 `True`。
- **`record_success()`**：`HALF_OPEN` 时成功计数加一，达到 `success_threshold` 就切回 `CLOSED` 并清空计数；`CLOSED` 时把连续失败计数清零。
- **`record_failure()`**：`CLOSED` 时失败计数加一，达到 `failure_threshold` 就切到 `OPEN` 并记录时间；`HALF_OPEN` 时立即重新切到 `OPEN` 并刷新时间，避免下游没恢复时反复试探。
- **时钟注入**：`clock` 默认 `time.monotonic`，测试传假时钟精确控制时间推进。

## 完整可运行代码

保存为 `circuit_breaker.py`，要求 Python 3.11+，只使用标准库。测试用假时钟覆盖初始关闭、达到阈值跳闸、成功清零失败计数、恢复时间到点进入半开、半开成功达到阈值恢复、半开失败立即重开、单次成功即恢复，以及非法参数。

~~~bash
python -m unittest -v circuit_breaker
~~~

完整代码如下：

~~~python
from __future__ import annotations

import time
import unittest
from enum import Enum


class State(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    def __init__(
        self,
        *,
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0,
        success_threshold: int = 2,
        clock=time.monotonic,
    ) -> None:
        if failure_threshold <= 0 or recovery_timeout <= 0 or success_threshold <= 0:
            raise ValueError("thresholds and timeout must be > 0")
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.success_threshold = success_threshold
        self.clock = clock
        self.state = State.CLOSED
        self.failures = 0
        self.successes = 0
        self._opened_at: float | None = None

    def allow(self) -> bool:
        if self.state is State.OPEN:
            assert self._opened_at is not None
            if self.clock() - self._opened_at >= self.recovery_timeout:
                self.state = State.HALF_OPEN
                self.successes = 0
                return True
            return False
        return True

    def record_success(self) -> None:
        if self.state is State.HALF_OPEN:
            self.successes += 1
            if self.successes >= self.success_threshold:
                self.state = State.CLOSED
                self.failures = 0
                self.successes = 0
                self._opened_at = None
        elif self.state is State.CLOSED:
            self.failures = 0

    def record_failure(self) -> None:
        if self.state is State.HALF_OPEN:
            self.state = State.OPEN
            self._opened_at = self.clock()
            self.successes = 0
            return
        if self.state is State.CLOSED:
            self.failures += 1
            if self.failures >= self.failure_threshold:
                self.state = State.OPEN
                self._opened_at = self.clock()


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class CircuitBreakerTests(unittest.TestCase):
    def make_breaker(self, **kwargs) -> tuple[CircuitBreaker, FakeClock]:
        clock = FakeClock()
        defaults = {"failure_threshold": 3, "recovery_timeout": 10.0, "success_threshold": 2, "clock": clock}
        defaults.update(kwargs)
        return CircuitBreaker(**defaults), clock

    def test_starts_closed(self) -> None:
        breaker, _ = self.make_breaker()
        self.assertIs(breaker.state, State.CLOSED)
        self.assertTrue(breaker.allow())

    def test_opens_after_failure_threshold(self) -> None:
        breaker, _ = self.make_breaker()
        breaker.record_failure()
        breaker.record_failure()
        self.assertIs(breaker.state, State.CLOSED)
        self.assertTrue(breaker.allow())
        breaker.record_failure()
        self.assertIs(breaker.state, State.OPEN)
        self.assertFalse(breaker.allow())

    def test_success_resets_failure_count(self) -> None:
        breaker, _ = self.make_breaker()
        breaker.record_failure()
        breaker.record_failure()
        breaker.record_success()
        self.assertEqual(breaker.failures, 0)
        breaker.record_failure()
        breaker.record_failure()
        self.assertIs(breaker.state, State.CLOSED)
        breaker.record_failure()
        self.assertIs(breaker.state, State.OPEN)

    def test_recovery_timeout_moves_to_half_open(self) -> None:
        breaker, clock = self.make_breaker()
        for _ in range(3):
            breaker.record_failure()
        self.assertIs(breaker.state, State.OPEN)
        clock.advance(9.9)
        self.assertFalse(breaker.allow())
        clock.advance(0.1)
        self.assertTrue(breaker.allow())
        self.assertIs(breaker.state, State.HALF_OPEN)

    def test_half_open_closes_after_success_threshold(self) -> None:
        breaker, clock = self.make_breaker(success_threshold=2)
        for _ in range(3):
            breaker.record_failure()
        clock.advance(10)
        self.assertTrue(breaker.allow())
        breaker.record_success()
        self.assertIs(breaker.state, State.HALF_OPEN)
        self.assertTrue(breaker.allow())
        breaker.record_success()
        self.assertIs(breaker.state, State.CLOSED)
        self.assertEqual(breaker.failures, 0)
        self.assertTrue(breaker.allow())

    def test_half_open_failure_reopens_immediately(self) -> None:
        breaker, clock = self.make_breaker(success_threshold=2)
        for _ in range(3):
            breaker.record_failure()
        clock.advance(10)
        self.assertTrue(breaker.allow())
        breaker.record_failure()
        self.assertIs(breaker.state, State.OPEN)
        clock.advance(5)
        self.assertFalse(breaker.allow())
        clock.advance(5)
        self.assertTrue(breaker.allow())

    def test_single_success_threshold_closes_on_first_success(self) -> None:
        breaker, clock = self.make_breaker(success_threshold=1)
        for _ in range(3):
            breaker.record_failure()
        clock.advance(10)
        self.assertTrue(breaker.allow())
        breaker.record_success()
        self.assertIs(breaker.state, State.CLOSED)

    def test_invalid_parameters_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            CircuitBreaker(failure_threshold=0)
        with self.assertRaises(ValueError):
            CircuitBreaker(recovery_timeout=0)
        with self.assertRaises(ValueError):
            CircuitBreaker(success_threshold=0)
        with self.assertRaises(ValueError):
            CircuitBreaker(failure_threshold=-1)


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

失败阈值和恢复时间要按下游特性调：对延迟敏感的接口可以阈值低一些（比如连续 3 次失败就跳闸）、恢复时间短一些（5～10 秒）；批处理任务可以更宽容。半开状态放行的试探请求在高并发下可能不止一个，生产实现通常会加一个“半开并发上限”，或者只在半开时放行单个请求，其余仍然拒绝。

断路器应该和超时、重试一起用：超时设短、重试次数少，断路器才能在合理时间内统计到失败并跳闸。按下游服务或接口维度各建一个断路器，不要全局共用一个，否则一个不重要的接口挂掉会把所有请求都拒掉。状态变化（closed→open、open→half_open）最好打日志和指标，便于观察故障与恢复时间线。

本文用的是“连续失败次数”，对间歇性失败不敏感；需要更平滑时可以改成滑动窗口内的失败率。`record_failure` 也应该只对真正的下游故障计数，参数错误（400）这类不该算失败。

## 升级方向

可以限制半开状态的并发试探数、改用滑动窗口失败率、按错误类型区分是否计数、加状态变化回调，以及和重试、超时、限流组合成一个完整的调用保护层。

## 参考资料

- [Martin Fowler: CircuitBreaker](https://martinfowler.com/bliki/CircuitBreaker.html)
- [Microsoft Azure Architecture Center: Circuit Breaker pattern](https://learn.microsoft.com/en-us/azure/architecture/patterns/circuit-breaker)
- [Python enum](https://docs.python.org/3/library/enum.html)
- [Python time.monotonic](https://docs.python.org/3/library/time.html#time.monotonic)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
