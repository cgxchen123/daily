---
title: "AIMD 自适应并发限制：成功加性增，失败乘性减"
date: 2027-03-18
category: engineering
tags: [engineering, concurrency, aimd, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# AIMD 自适应并发限制：成功加性增，失败乘性减

## 真实痛点

给下游服务设并发上限，写死一个数字很难对：设小了浪费吞吐，设大了下游一抖动就雪崩。TCP 拥塞控制给了一个经典答案——AIMD（加性增、乘性减）：一切顺利时每次（或每 N 次）成功把并发上限加 1，慢慢试探更高的吞吐；一旦失败或超时就把上限乘性减半（如 0.5），快速退让；最低不低于一个保底值。这样系统能自动找到当前容量附近的工作点，又不会因为一次偶发失败就跌到谷底。

## 核心原理

- **`AimdLimiter(initial, minimum=1, maximum=100, increase_every=1, decrease_factor=0.5)`**：校验参数——`initial`、`minimum` 至少为 1，`maximum >= minimum`，`decrease_factor` 在 (0, 1) 之间，`increase_every` 至少为 1，否则抛 `AimdError`；`limit` 初始化为 `initial` 并夹在 `[minimum, maximum]` 内。
- **`on_success()`**：成功计数加 1；达到 `increase_every` 后清零计数，若 `limit < maximum` 则 `limit += 1`（加性增）；返回当前上限。
- **`on_failure()`**：清零成功计数（避免「失败前攒的成功次数」马上又把上限加回去）；`limit = max(minimum, int(limit * decrease_factor))`（乘性减，向下取整）；返回当前上限。
- 典型参数：`increase_every=10` 让上限爬升更保守，`decrease_factor=0.5` 或 `0.8` 控制退让幅度；`minimum` 保证最低并发，`maximum` 防止无限增长。

## 完整可运行代码

保存为 `aimd_limiter.py`，要求 Python 3.11+，只使用标准库。测试覆盖初始值夹取、非法参数（上下界颠倒、`decrease_factor` 为 0/1、`increase_every` 为 0）、阈值后加性增、上限封顶、连续乘性减、最低值保底、失败重置成功计数、自定义 `decrease_factor`、`increase_every=1`、失败后的恢复路径，以及方法返回值等于当前上限。

~~~bash
python -m unittest -v aimd_limiter
~~~

完整代码如下：

~~~python
"""AIMD 自适应并发限制：成功时加性增，失败时乘性减。"""


class AimdError(ValueError):
    """参数不合法。"""


class AimdLimiter:
    def __init__(self, initial, minimum=1, maximum=100, increase_every=1, decrease_factor=0.5):
        if initial < 1 or minimum < 1 or maximum < minimum:
            raise AimdError("invalid limit bounds")
        if not 0 < decrease_factor < 1:
            raise AimdError("decrease_factor must be between 0 and 1")
        if increase_every < 1:
            raise AimdError("increase_every must be positive")
        self.minimum = minimum
        self.maximum = maximum
        self.increase_every = increase_every
        self.decrease_factor = decrease_factor
        self.limit = min(max(initial, minimum), maximum)
        self._successes = 0

    def on_success(self):
        self._successes += 1
        if self._successes >= self.increase_every:
            self._successes = 0
            if self.limit < self.maximum:
                self.limit += 1
        return self.limit

    def on_failure(self):
        self._successes = 0
        reduced = int(self.limit * self.decrease_factor)
        self.limit = max(self.minimum, reduced)
        return self.limit


if __name__ == "__main__":
    import unittest

    class AimdLimiterTest(unittest.TestCase):
        def test_initial_limit_is_clamped(self):
            self.assertEqual(AimdLimiter(5, minimum=1, maximum=10).limit, 5)
            self.assertEqual(AimdLimiter(50, minimum=1, maximum=10).limit, 10)
            self.assertEqual(AimdLimiter(1, minimum=3, maximum=10).limit, 3)

        def test_invalid_parameters_raise(self):
            with self.assertRaises(AimdError):
                AimdLimiter(5, minimum=10, maximum=3)
            with self.assertRaises(AimdError):
                AimdLimiter(5, decrease_factor=1)
            with self.assertRaises(AimdError):
                AimdLimiter(5, decrease_factor=0)
            with self.assertRaises(AimdError):
                AimdLimiter(5, increase_every=0)

        def test_additive_increase_after_threshold(self):
            limiter = AimdLimiter(10, increase_every=3)
            self.assertEqual(limiter.on_success(), 10)
            self.assertEqual(limiter.on_success(), 10)
            self.assertEqual(limiter.on_success(), 11)

        def test_increase_is_capped_at_maximum(self):
            limiter = AimdLimiter(10, maximum=10, increase_every=1)
            self.assertEqual(limiter.on_success(), 10)

        def test_multiplicative_decrease(self):
            limiter = AimdLimiter(10)
            self.assertEqual(limiter.on_failure(), 5)
            self.assertEqual(limiter.on_failure(), 2)
            self.assertEqual(limiter.on_failure(), 1)

        def test_decrease_never_below_minimum(self):
            limiter = AimdLimiter(10, minimum=4)
            self.assertEqual(limiter.on_failure(), 5)
            self.assertEqual(limiter.on_failure(), 4)
            self.assertEqual(limiter.on_failure(), 4)

        def test_failure_resets_success_counter(self):
            limiter = AimdLimiter(10, increase_every=3)
            limiter.on_success()
            limiter.on_success()
            limiter.on_failure()
            self.assertEqual(limiter.on_success(), 5)
            self.assertEqual(limiter.on_success(), 5)
            self.assertEqual(limiter.on_success(), 6)

        def test_custom_decrease_factor(self):
            limiter = AimdLimiter(10, decrease_factor=0.8)
            self.assertEqual(limiter.on_failure(), 8)

        def test_every_success_increases_when_configured(self):
            limiter = AimdLimiter(10, increase_every=1)
            self.assertEqual(limiter.on_success(), 11)
            self.assertEqual(limiter.on_success(), 12)

        def test_recovery_after_failure(self):
            limiter = AimdLimiter(10, increase_every=3)
            limiter.on_failure()
            for _ in range(3):
                result = limiter.on_success()
            self.assertEqual(result, 6)

        def test_methods_return_current_limit(self):
            limiter = AimdLimiter(10, increase_every=2)
            limiter.on_success()
            self.assertEqual(limiter.on_success(), limiter.limit)
            self.assertEqual(limiter.on_failure(), limiter.limit)

    unittest.main()
~~~

## 工程思考

AIMD 在并发控制里的用法：每个请求开始前问 limiter「现在允许多少并发」，用信号量按 `limit` 限制在途请求数；请求成功调用 `on_success()`，超时/5xx 调用 `on_failure()`。与令牌桶限流（控制速率）不同，AIMD 控制的是**在途并发数**，更适合保护下游延迟敏感服务。Netflix 的 `concurrency-limits` 库就是这套思路的工程实现，还加了队列等待时间梯度等信号。

几个实践细节：失败信号要区分「下游过载」与「请求本身非法」——400/404 不应该触发减半；减半后恢复需要时间，可以像 TCP 慢启动那样在低并发时增长更快（乘性增）再切换到加性增；多实例部署时每个实例各自维护 limiter，效果是总和近似自适应。

## 升级方向

可以加慢启动阶段、按延迟梯度（而非仅失败）调节、信号量集成、滑动窗口统计失败率、指标导出（当前 limit 随时间变化），以及多信号（超时、5xx、队列延迟）融合。

## 参考资料

- [RFC 5681: TCP Congestion Control](https://www.rfc-editor.org/rfc/rfc5681)
- [Wikipedia: Additive increase/multiplicative decrease](https://en.wikipedia.org/wiki/Additive_increase/multiplicative_decrease)
- [Wikipedia: TCP congestion control](https://en.wikipedia.org/wiki/TCP_congestion_control)
- [Netflix concurrency-limits](https://github.com/Netflix/concurrency-limits)
- [AWS Builders' Library: Timeouts, retries, and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/)
