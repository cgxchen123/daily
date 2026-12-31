---
title: "重试别所有客户端一起冲：用 full/equal/decorrelated jitter 打散退避"
date: 2026-12-17
category: automation
tags: [automation, retry, backoff, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 重试别所有客户端一起冲：用 full/equal/decorrelated jitter 打散退避

> 补档说明：本文归档日期为 2026-12-17；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

接口超时或限流时，客户端会按指数退避重试：等 1 秒、2 秒、4 秒。可如果同一时刻有一千个客户端都失败，它们会在 1 秒后同时重试、2 秒后同时重试——像敲鼓一样一波一波冲击服务端，这就是 thundering herd。服务端刚恢复一点又被压垮，重试成功率反而更低。

解决办法是给退避加随机抖动（jitter），让每个客户端的等待时间错开。常见有三种策略：full jitter 在 `[0, cap]` 里均匀随机；equal jitter 保留一半固定时间，另一半随机；decorrelated jitter 基于上一次的等待时间随机，由 AWS 架构博客推荐，对连续失败的自适应更好。

## 核心原理

- **指数上限**：第 `attempt` 次重试的上限是 `cap = base * 2^(attempt - 1)`（`attempt` 从 1 开始，`base > 0`）。
- **full jitter**：`random_func() * cap`，范围 `[0, cap]`。平均等待更短，打散效果最强。
- **equal jitter**：`cap / 2 + random_func() * cap / 2`，范围 `[cap/2, cap]`，保证至少等一半。
- **decorrelated jitter**：`upper = min(cap, previous * 3)`；如果 `upper <= base` 返回 `min(cap, base)`；否则 `min(cap, base + random_func() * (upper - base))`，即在上次等待的 3 倍与上限之间随机，再用 `base` 托底。
- **可注入随机源**：三个函数都接受 `random_func` 参数，默认 `random.random`；测试传固定函数（如 `lambda: 0.5`）断言精确值，传 `random.Random(42).random` 验证可复现。
- **参数校验**：`base <= 0`、`attempt < 1`、`previous <= 0`、`cap <= 0` 都抛 `ValueError`。

## 完整可运行代码

保存为 `jitter.py`，要求 Python 3.11+，只使用标准库。测试覆盖 full jitter 随 attempt 增长、equal jitter 的下界、decorrelated jitter 的三种取值、cap 上限、`upper <= base` 的边界、固定种子可复现、默认随机落在范围内和非法参数。

~~~bash
python -m unittest -v jitter
~~~

完整代码如下：

~~~python
from __future__ import annotations

import random
import unittest
from typing import Callable


def full_jitter(base: float, attempt: int, *, random_func: Callable[[], float] = random.random) -> float:
    if base <= 0 or attempt < 1:
        raise ValueError("base must be > 0 and attempt must be >= 1")
    cap = base * (2 ** (attempt - 1))
    return random_func() * cap


def equal_jitter(base: float, attempt: int, *, random_func: Callable[[], float] = random.random) -> float:
    if base <= 0 or attempt < 1:
        raise ValueError("base must be > 0 and attempt must be >= 1")
    cap = base * (2 ** (attempt - 1))
    half = cap / 2
    return half + random_func() * half


def decorrelated_jitter(
    base: float,
    previous: float,
    *,
    cap: float = 30.0,
    random_func: Callable[[], float] = random.random,
) -> float:
    if base <= 0 or previous <= 0 or cap <= 0:
        raise ValueError("base, previous and cap must be > 0")
    upper = min(cap, previous * 3)
    if upper <= base:
        return min(cap, base)
    return min(cap, base + random_func() * (upper - base))


class JitterTests(unittest.TestCase):
    def test_full_jitter_scales_with_attempt(self) -> None:
        self.assertEqual(full_jitter(1.0, 1, random_func=lambda: 0.0), 0.0)
        self.assertEqual(full_jitter(1.0, 1, random_func=lambda: 1.0), 1.0)
        self.assertEqual(full_jitter(1.0, 3, random_func=lambda: 0.5), 2.0)
        self.assertEqual(full_jitter(1.0, 4, random_func=lambda: 1.0), 8.0)

    def test_equal_jitter_keeps_half_of_cap(self) -> None:
        self.assertEqual(equal_jitter(1.0, 1, random_func=lambda: 0.0), 0.5)
        self.assertEqual(equal_jitter(1.0, 1, random_func=lambda: 1.0), 1.0)
        self.assertEqual(equal_jitter(1.0, 2, random_func=lambda: 0.5), 1.5)
        self.assertEqual(equal_jitter(2.0, 3, random_func=lambda: 0.0), 4.0)

    def test_decorrelated_jitter_uses_previous_sleep(self) -> None:
        self.assertEqual(decorrelated_jitter(1.0, 1.0, cap=30.0, random_func=lambda: 0.0), 1.0)
        self.assertEqual(decorrelated_jitter(1.0, 1.0, cap=30.0, random_func=lambda: 0.5), 2.0)
        self.assertEqual(decorrelated_jitter(1.0, 1.0, cap=30.0, random_func=lambda: 1.0), 3.0)
        self.assertEqual(decorrelated_jitter(1.0, 0.5, cap=30.0, random_func=lambda: 1.0), 1.5)

    def test_decorrelated_jitter_respects_cap(self) -> None:
        self.assertEqual(decorrelated_jitter(1.0, 20.0, cap=30.0, random_func=lambda: 1.0), 30.0)
        self.assertEqual(decorrelated_jitter(1.0, 100.0, cap=30.0, random_func=lambda: 0.0), 1.0)

    def test_decorrelated_jitter_when_upper_below_base(self) -> None:
        self.assertEqual(decorrelated_jitter(5.0, 1.0, cap=30.0, random_func=lambda: 1.0), 5.0)
        self.assertEqual(decorrelated_jitter(50.0, 1.0, cap=30.0, random_func=lambda: 1.0), 30.0)

    def test_randomness_can_be_reproduced_with_seeded_random(self) -> None:
        first = full_jitter(1.0, 3, random_func=random.Random(42).random)
        second = full_jitter(1.0, 3, random_func=random.Random(42).random)
        self.assertEqual(first, second)
        self.assertGreaterEqual(first, 0.0)
        self.assertLessEqual(first, 4.0)

    def test_default_random_stays_in_range(self) -> None:
        for attempt in range(1, 6):
            value = equal_jitter(1.0, attempt)
            cap = 1.0 * (2 ** (attempt - 1))
            self.assertGreaterEqual(value, cap / 2)
            self.assertLessEqual(value, cap)

    def test_invalid_arguments_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            full_jitter(0, 1)
        with self.assertRaises(ValueError):
            full_jitter(1.0, 0)
        with self.assertRaises(ValueError):
            equal_jitter(-1, 1)
        with self.assertRaises(ValueError):
            equal_jitter(1.0, 0)
        with self.assertRaises(ValueError):
            decorrelated_jitter(1.0, 0)
        with self.assertRaises(ValueError):
            decorrelated_jitter(0, 1.0)
        with self.assertRaises(ValueError):
            decorrelated_jitter(1.0, 1.0, cap=0)


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

full jitter 的平均等待时间只有上限的一半，重试更快但也更容易再次撞上还没恢复的服务；equal jitter 折中，保证至少等 `cap/2`。decorrelated jitter 每次等待时间围绕上一次的 3 倍随机，连续失败时自然拉长间隔、偶尔回落到 `base` 附近，AWS 的测试里综合表现最好，但需要调用方记住上一次的等待值。

无论用哪种策略，都要配合最大重试次数与总时间预算（比如前面的可注入客户端），并且尊重服务端返回的 `Retry-After`。退避的随机源用标准库 `random` 就够了——它不需要密码学安全，但要注意多线程下共享 `random.Random` 实例会有锁竞争，高并发时每个线程用自己的实例或直接用模块级函数。

把每次实际等待时间写进日志或指标，能直接看到抖动是否生效：如果所有重试的等待时间分布得很窄，说明随机源没传对或者还在用固定退避。

## 升级方向

可以给 full/equal jitter 加一个最大等待上限（`min(cap, max_delay)`）、按错误类型选择不同策略、与令牌桶和超时预算组合成一个完整的重试器，或者用 `secrets` 之外的可复现随机源做回放测试。

## 参考资料

- [AWS Architecture Blog: Exponential Backoff and Jitter](https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/)
- [AWS Builders' Library: Timeouts, retries, and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/)
- [Python random](https://docs.python.org/3/library/random.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
- [Python typing](https://docs.python.org/3/library/typing.html)
