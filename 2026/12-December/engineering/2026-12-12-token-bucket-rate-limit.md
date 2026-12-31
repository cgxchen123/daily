---
title: "接口限流别用固定窗口：用令牌桶控制突发与平均速率"
date: 2026-12-12
category: engineering
tags: [engineering, rate-limit, token-bucket, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 接口限流别用固定窗口：用令牌桶控制突发与平均速率

> 补档说明：本文归档日期为 2026-12-12；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

最常见的限流写法是固定窗口计数：按分钟分桶，`count < 60` 就放行。它有两个毛病：窗口边界会放过 2 倍流量——第 59 秒来 60 个请求，第 60 秒又来 60 个，两秒内实际通过了 120 个；另外，被拒绝的客户端不知道要等多久，只能盲目重试。

令牌桶是更自然的模型：桶里最多存 `capacity` 个令牌，以每秒 `refill_per_second` 的速率补充；每个请求消耗 `cost` 个令牌，够就放行，不够就拒绝。它允许短时突发（最多 `capacity` 个），又保证长期平均速率不超过补充速率，还能直接算出“还要等多久”。

## 核心原理

- **状态**：`_tokens`（当前令牌数，初始为容量）与 `_last`（上次补充时间）；`clock` 参数默认 `time.monotonic`，测试注入假时钟。
- **补充**：`_refill()` 计算 `elapsed = max(0.0, now - _last)`，时钟回拨也不会多给令牌；`_tokens = min(capacity, _tokens + elapsed * refill_per_second)`，永远不超过容量。
- **放行**：`allow(cost=1.0)` 先补充，令牌足够就扣减并返回 `True`，否则返回 `False`；`cost <= 0` 抛 `ValueError`。
- **等待时间**：`retry_after(cost=1.0)` 令牌足够返回 `0.0`，否则返回 `(cost - tokens) / refill_per_second`；`cost > capacity` 永远无法满足，直接抛 `ValueError`。
- **构造校验**：`capacity` 与 `refill_per_second` 必须大于 0。

## 完整可运行代码

保存为 `rate_limit.py`，要求 Python 3.11+，只使用标准库。测试用假时钟覆盖突发上限、按时间补充、补充不超过容量、`retry_after` 计算、带权重 cost、cost 超过容量、时钟回拨和非法参数。

~~~bash
python -m unittest -v rate_limit
~~~

完整代码如下：

~~~python
from __future__ import annotations

import time
import unittest


class TokenBucket:
    def __init__(self, *, capacity: float, refill_per_second: float, clock=time.monotonic) -> None:
        if capacity <= 0 or refill_per_second <= 0:
            raise ValueError("capacity and refill_per_second must be > 0")
        self.capacity = capacity
        self.refill_per_second = refill_per_second
        self.clock = clock
        self._tokens = float(capacity)
        self._last = clock()

    def _refill(self) -> None:
        now = self.clock()
        elapsed = max(0.0, now - self._last)
        self._tokens = min(self.capacity, self._tokens + elapsed * self.refill_per_second)
        self._last = now

    def allow(self, cost: float = 1.0) -> bool:
        if cost <= 0:
            raise ValueError("cost must be > 0")
        self._refill()
        if self._tokens >= cost:
            self._tokens -= cost
            return True
        return False

    def retry_after(self, cost: float = 1.0) -> float:
        if cost <= 0:
            raise ValueError("cost must be > 0")
        if cost > self.capacity:
            raise ValueError("cost exceeds bucket capacity")
        self._refill()
        if self._tokens >= cost:
            return 0.0
        return (cost - self._tokens) / self.refill_per_second


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class TokenBucketTests(unittest.TestCase):
    def make_bucket(self, capacity: float = 3, rate: float = 1.0) -> tuple[TokenBucket, FakeClock]:
        clock = FakeClock()
        return TokenBucket(capacity=capacity, refill_per_second=rate, clock=clock), clock

    def test_burst_up_to_capacity_then_reject(self) -> None:
        bucket, _ = self.make_bucket(capacity=3, rate=1.0)
        self.assertTrue(bucket.allow())
        self.assertTrue(bucket.allow())
        self.assertTrue(bucket.allow())
        self.assertFalse(bucket.allow())

    def test_tokens_refill_over_time(self) -> None:
        bucket, clock = self.make_bucket(capacity=2, rate=1.0)
        self.assertTrue(bucket.allow())
        self.assertTrue(bucket.allow())
        self.assertFalse(bucket.allow())
        clock.advance(0.5)
        self.assertFalse(bucket.allow())
        clock.advance(0.5)
        self.assertTrue(bucket.allow())

    def test_refill_never_exceeds_capacity(self) -> None:
        bucket, clock = self.make_bucket(capacity=2, rate=1.0)
        self.assertTrue(bucket.allow())
        self.assertTrue(bucket.allow())
        clock.advance(1000)
        self.assertTrue(bucket.allow())
        self.assertTrue(bucket.allow())
        self.assertFalse(bucket.allow())

    def test_retry_after_reports_wait_time(self) -> None:
        bucket, clock = self.make_bucket(capacity=2, rate=2.0)
        bucket.allow()
        bucket.allow()
        self.assertAlmostEqual(bucket.retry_after(), 0.5)
        clock.advance(0.25)
        self.assertAlmostEqual(bucket.retry_after(), 0.25)
        clock.advance(0.25)
        self.assertEqual(bucket.retry_after(), 0.0)

    def test_weighted_cost(self) -> None:
        bucket, _ = self.make_bucket(capacity=5, rate=1.0)
        self.assertTrue(bucket.allow(3))
        self.assertFalse(bucket.allow(3))
        self.assertAlmostEqual(bucket.retry_after(3), 1.0)
        self.assertTrue(bucket.allow(2))
        self.assertFalse(bucket.allow())

    def test_cost_above_capacity(self) -> None:
        bucket, _ = self.make_bucket(capacity=2, rate=1.0)
        self.assertFalse(bucket.allow(10))
        with self.assertRaises(ValueError):
            bucket.retry_after(10)

    def test_clock_going_backwards_does_not_add_tokens(self) -> None:
        bucket, clock = self.make_bucket(capacity=1, rate=1.0)
        self.assertTrue(bucket.allow())
        clock.advance(-5.0)
        self.assertFalse(bucket.allow())

    def test_invalid_parameters_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            TokenBucket(capacity=0, refill_per_second=1.0)
        with self.assertRaises(ValueError):
            TokenBucket(capacity=1, refill_per_second=0)
        bucket, _ = self.make_bucket()
        with self.assertRaises(ValueError):
            bucket.allow(0)
        with self.assertRaises(ValueError):
            bucket.retry_after(-1)


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

`capacity` 决定允许的突发大小，`refill_per_second` 决定长期平均速率。例如“每秒 10 次、允许 30 次突发”就是 `capacity=30, refill_per_second=10`。令牌桶允许突发是有意为之：正常流量本来就是一阵一阵的，固定窗口的边界突刺才是问题。

单进程内存里的令牌桶只适合单实例服务。多实例部署时每个实例各算各的，总流量会变成 N 倍；需要把令牌桶状态放到 Redis，用 Lua 脚本保证“读时间、算补充、扣令牌”的原子性，或者用网关层的集中限流。按用户或租户分桶时，key 用 `user_id`，并给桶加过期时间，避免无限增长。

服务端被限流时，响应里返回 `429 Too Many Requests` 和 `Retry-After` 头（可以用 `retry_after` 向上取整），客户端据此退避而不是立刻重试。重查询或高成本接口可以用 `cost` 加权：普通查询消耗 1 个令牌，导出报表消耗 10 个，同一个桶就能同时限制请求数和资源消耗。

## 升级方向

可以增加分布式实现（Redis + Lua）、按用户/租户的桶管理与过期清理、滑动窗口计数对比、令牌消耗日志与监控指标，以及根据系统负载动态调整补充速率。

## 参考资料

- [Wikipedia: Token bucket](https://en.wikipedia.org/wiki/Token_bucket)
- [Stripe: Scaling your API with rate limiters](https://stripe.com/blog/rate-limiters)
- [IETF RFC 2697: A Single Rate Three Color Marker](https://www.rfc-editor.org/rfc/rfc2697)
- [Python time.monotonic](https://docs.python.org/3/library/time.html#time.monotonic)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
