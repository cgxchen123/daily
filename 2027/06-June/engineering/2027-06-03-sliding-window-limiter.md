---
title: "固定窗口会双倍突刺：滑动窗口日志限流实现"
date: 2027-06-03
category: engineering
tags: [engineering, rate-limiting, sliding-window, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 固定窗口会双倍突刺：滑动窗口日志限流实现

## 真实痛点

固定窗口限流（「每分钟最多 100 次」按整分钟重置）有个经典漏洞：在 00:59 的最后几毫秒打满 100 次，01:00 窗口一重置又打 100 次——两秒内 200 次请求，是限额的两倍。滑动窗口日志限流解决了这个问题：记录每次放行的时间戳，每次请求前把「已经滑出窗口」的记录删掉，再数窗口内还剩多少条。本文实现一个纯内存的滑动窗口限流器：`allow(now)` 判断是否放行、`remaining(now)` 看剩余额度、`retry_after(now)` 告诉调用方还要等多久，时间由调用方传入，测试里完全可控。

## 核心原理

- **`SlidingWindowLimiter(limit, window_s)`**：`limit <= 0` 或 `window_s <= 0` 抛 `RateLimitError`；内部用 `collections.deque` 按时间顺序保存已放行的时间戳。
- **`allow(now)`**：
  - 先检查时钟不回退（`now` 小于上次调用时间抛 `RateLimitError`）；
  - 从队头弹出所有 `ts + window_s <= now` 的过期记录——注意是「时间戳 + 窗口 <= 当前」，而不是「当前 - 窗口」，后者在浮点下会出现 `0.6 - 0.5 < 0.1` 的精度误差导致过期判断失灵；
  - 窗口内数量小于 `limit` 就记录 `now` 并返回 `True`，否则返回 `False` 且**不记录**——被拒绝的请求不占额度。
- **`remaining(now)`**：剔除过期记录后返回 `max(0, limit - 窗口内数量)`。
- **`retry_after(now)`**：额度未满返回 `0.0`；已满返回 `最早记录 + window_s - now`，即再等多少秒能放行下一条。

## 完整可运行代码

保存为 `sliding_window_limiter.py`，要求 Python 3.11+，只使用标准库。测试覆盖放行到限额、超限拒绝、窗口滑过后恢复、边界时间戳被剔除、`retry_after` 计算与未满返回 0、`remaining` 递减与过期恢复与不为负、`limit=1`、时钟回拨报错、非正 limit/window 报错、小数时间戳、被拒绝请求不占额度、多个窗口连续行为，共 16 个用例。

~~~bash
python -m unittest -v sliding_window_limiter
~~~

完整代码如下：

~~~python
"""A sliding window log rate limiter."""

from __future__ import annotations

from collections import deque


class RateLimitError(ValueError):
    pass


class SlidingWindowLimiter:
    def __init__(self, limit: int, window_s: float):
        if limit <= 0:
            raise RateLimitError("limit must be positive")
        if window_s <= 0:
            raise RateLimitError("window_s must be positive")
        self.limit = limit
        self.window_s = float(window_s)
        self._timestamps: deque[float] = deque()
        self._last_now: float | None = None

    def _evict(self, now: float) -> None:
        while self._timestamps and self._timestamps[0] + self.window_s <= now:
            self._timestamps.popleft()

    def _check_clock(self, now: float) -> None:
        if self._last_now is not None and now < self._last_now:
            raise RateLimitError("clock moved backwards")
        self._last_now = now

    def allow(self, now: float) -> bool:
        self._check_clock(now)
        self._evict(now)
        if len(self._timestamps) < self.limit:
            self._timestamps.append(now)
            return True
        return False

    def remaining(self, now: float) -> int:
        self._check_clock(now)
        self._evict(now)
        return max(0, self.limit - len(self._timestamps))

    def retry_after(self, now: float) -> float:
        self._check_clock(now)
        self._evict(now)
        if len(self._timestamps) < self.limit:
            return 0.0
        return self._timestamps[0] + self.window_s - now


if __name__ == "__main__":
    import unittest

    class SlidingWindowLimiterTests(unittest.TestCase):
        def test_allows_up_to_limit(self):
            limiter = SlidingWindowLimiter(3, 60)
            self.assertTrue(all(limiter.allow(0.0) for _ in range(3)))

        def test_rejects_over_limit(self):
            limiter = SlidingWindowLimiter(2, 60)
            limiter.allow(0.0)
            limiter.allow(1.0)
            self.assertFalse(limiter.allow(2.0))

        def test_allows_again_after_window_slides(self):
            limiter = SlidingWindowLimiter(1, 10)
            self.assertTrue(limiter.allow(0.0))
            self.assertFalse(limiter.allow(5.0))
            self.assertTrue(limiter.allow(10.0))

        def test_boundary_timestamp_evicted(self):
            limiter = SlidingWindowLimiter(1, 10)
            limiter.allow(0.0)
            self.assertTrue(limiter.allow(10.0))

        def test_retry_after_returns_time_until_oldest_expires(self):
            limiter = SlidingWindowLimiter(1, 10)
            limiter.allow(0.0)
            self.assertAlmostEqual(limiter.retry_after(4.0), 6.0)

        def test_retry_after_zero_when_not_full(self):
            limiter = SlidingWindowLimiter(5, 10)
            limiter.allow(0.0)
            self.assertEqual(limiter.retry_after(1.0), 0.0)

        def test_remaining_counts_down(self):
            limiter = SlidingWindowLimiter(3, 10)
            limiter.allow(0.0)
            limiter.allow(1.0)
            self.assertEqual(limiter.remaining(2.0), 1)

        def test_remaining_after_expiry(self):
            limiter = SlidingWindowLimiter(2, 10)
            limiter.allow(0.0)
            limiter.allow(1.0)
            self.assertEqual(limiter.remaining(11.0), 2)

        def test_limit_one(self):
            limiter = SlidingWindowLimiter(1, 5)
            self.assertTrue(limiter.allow(0.0))
            self.assertFalse(limiter.allow(0.1))

        def test_clock_backwards_raises(self):
            limiter = SlidingWindowLimiter(2, 10)
            limiter.allow(5.0)
            with self.assertRaises(RateLimitError):
                limiter.allow(4.0)

        def test_non_positive_limit_raises(self):
            with self.assertRaises(RateLimitError):
                SlidingWindowLimiter(0, 10)

        def test_non_positive_window_raises(self):
            with self.assertRaises(RateLimitError):
                SlidingWindowLimiter(1, 0)

        def test_fractional_timestamps(self):
            limiter = SlidingWindowLimiter(1, 0.5)
            self.assertTrue(limiter.allow(0.1))
            self.assertFalse(limiter.allow(0.4))
            self.assertTrue(limiter.allow(0.6))

        def test_rejected_requests_are_not_recorded(self):
            limiter = SlidingWindowLimiter(1, 10)
            self.assertTrue(limiter.allow(0.0))
            self.assertFalse(limiter.allow(1.0))
            self.assertFalse(limiter.allow(2.0))
            self.assertTrue(limiter.allow(10.0))

        def test_remaining_never_negative(self):
            limiter = SlidingWindowLimiter(1, 10)
            limiter.allow(0.0)
            limiter.allow(1.0)
            self.assertEqual(limiter.remaining(2.0), 0)

        def test_repeated_windows(self):
            limiter = SlidingWindowLimiter(2, 10)
            allowed = [limiter.allow(t) for t in (0.0, 1.0, 2.0, 10.0, 10.5, 11.0)]
            self.assertEqual(allowed, [True, True, False, True, False, True])

    unittest.main()
~~~

## 工程思考

为什么用 `deque` 而不是 `list`？过期剔除总是从最旧的一端弹出，`deque.popleft()` 是 O(1)；用 `list.pop(0)` 每次要搬动整个列表。窗口内的记录数最多是 `limit` 条，内存可控——这也是滑动窗口日志的代价：**要记住窗口内每一次放行的时间戳**，`limit` 很大（比如每秒十万）时内存就不划算了，那种场景更适合令牌桶或滑动窗口计数器（按时间桶近似）。

为什么拒绝的请求不记录？如果拒绝也记一条，那么当流量持续打满时，窗口会被拒绝记录填满，即使配额空出来也没法放行——限流器会「锁死」。只记录放行的请求，窗口内始终是「最近被允许的 limit 次请求」。

为什么检查时钟回退？`now` 来自调用方（通常是 `time.monotonic()`），如果传了系统时间（`time.time()`）可能被 NTP 校准回拨：回拨后 `deque` 里的时间戳看起来都在未来，过期判断失效。直接抛错比静默算错好；生产代码用单调时钟就不会有这个问题。

为什么不用 `now - window_s` 做截止时间？浮点数减法会引入误差：`0.6 - 0.5` 的结果是 `0.09999999999999998`，比 `0.1` 小，于是 `0.1 <= cutoff` 判为假，本该过期的记录留在窗口里。写成 `ts + window_s <= now`，`0.1 + 0.5 == 0.6` 正好成立，行为符合直觉。

## 升级方向

可以按 key 分桶（每个用户/API key 一个限流器，定期清理空桶），加上「窗口内请求数」指标输出，或者实现滑动窗口计数器版本做内存与精度的折中。

## 参考资料

- [Wikipedia — Rate limiting](https://en.wikipedia.org/wiki/Rate_limiting)
- [Cloudflare Learning — What is rate limiting?](https://www.cloudflare.com/learning/bots/what-is-rate-limiting/)
- [Python collections — deque](https://docs.python.org/3/library/collections.html#collections.deque)
