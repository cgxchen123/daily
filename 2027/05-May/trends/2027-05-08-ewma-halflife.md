---
title: "指标曲线别抖成锯齿：EWMA 指数加权移动平均与半衰期"
date: 2027-05-08
category: trends
tags: [trends, statistics, ewma, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 指标曲线别抖成锯齿：EWMA 指数加权移动平均与半衰期

## 真实痛点

延迟、成功率、请求量这些按分钟统计的指标天然带噪音：画成折线图锯齿一片，看不出趋势；直接算全局平均又反应迟钝，服务变慢十分钟了均值还几乎不动。指数加权移动平均（EWMA）用一个参数 α 在「平滑」与「灵敏」之间取舍：`s_t = α·x_t + (1−α)·s_{t−1}`。但 α 不好凭感觉调——用「半衰期」表达更直观：N 步之后，旧数据的权重正好衰减到一半。本文实现 EWMA 序列、最新值与半衰期换算。

## 核心原理

- **`ewma_series(values, alpha)`**：校验非空、元素为数字（拒绝 `bool`）、`alpha` 在 `(0, 1]`，否则抛 `EwmaError`；第一个平滑值等于第一个样本，之后 `s = alpha * x + (1 - alpha) * s_prev`；返回与输入等长的序列。
- **`ewma(values, alpha)`**：返回序列最后一个值（最新平滑值）。
- **`alpha_from_halflife(halflife)`**：`halflife` 为正数，否则抛 `EwmaError`；返回 `1 - 0.5 ** (1 / halflife)`——权重经过 `halflife` 步后恰好衰减一半。
- **`ewma_halflife(values, halflife)`**：等价于 `ewma(values, alpha_from_halflife(halflife))`。
- 性质：`alpha=1` 时不平滑（等于最后一个样本）；常数序列保持常数；`alpha` 越小越平滑。

## 完整可运行代码

保存为 `ewma.py`，要求 Python 3.11+，只使用标准库。测试覆盖单值返回自身、两值手算、`alpha=1` 跟踪最新值、常数序列不变、空列表报错、非法 alpha（0、负数、大于 1、bool、字符串）报错、序列长度与首值、序列手算 `[2,4,6]` → `[2,3,4.5]`、最新值与 `ewma` 一致、`alpha_from_halflife(1)=0.5` 与 `halflife=2` 的值、非法半衰期报错、两种入口结果一致、半衰期 4 时权重在 4 步后恰好减半、非数值元素报错、元组输入、不修改输入，以及小 alpha 更平滑。

~~~bash
python -m unittest -v ewma
~~~

完整代码如下：

~~~python
"""Exponential weighted moving average with half-life helpers."""

from __future__ import annotations


class EwmaError(ValueError):
    pass


def _validate_values(values) -> list[float]:
    if not values:
        raise EwmaError("values must not be empty")
    cleaned: list[float] = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise EwmaError(f"value must be a number, got {value!r}")
        cleaned.append(float(value))
    return cleaned


def _validate_alpha(alpha) -> float:
    if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) or not 0 < alpha <= 1:
        raise EwmaError("alpha must be a number in (0, 1]")
    return float(alpha)


def alpha_from_halflife(halflife) -> float:
    if isinstance(halflife, bool) or not isinstance(halflife, (int, float)) or halflife <= 0:
        raise EwmaError("halflife must be a positive number")
    return 1.0 - 0.5 ** (1.0 / halflife)


def ewma_series(values, alpha) -> list[float]:
    cleaned = _validate_values(values)
    weight = _validate_alpha(alpha)
    result = [cleaned[0]]
    for value in cleaned[1:]:
        result.append(weight * value + (1.0 - weight) * result[-1])
    return result


def ewma(values, alpha) -> float:
    return ewma_series(values, alpha)[-1]


def ewma_halflife(values, halflife) -> float:
    return ewma(values, alpha_from_halflife(halflife))


if __name__ == "__main__":
    import unittest

    class EwmaTests(unittest.TestCase):
        def test_single_value_returns_itself(self):
            self.assertAlmostEqual(ewma([42], 0.3), 42.0)

        def test_two_values(self):
            self.assertAlmostEqual(ewma([10, 20], 0.5), 15.0)

        def test_alpha_one_tracks_latest(self):
            self.assertAlmostEqual(ewma([10, 20, 30], 1.0), 30.0)

        def test_constant_series_stays_constant(self):
            self.assertAlmostEqual(ewma([7, 7, 7, 7], 0.2), 7.0)

        def test_empty_values_raise(self):
            with self.assertRaises(EwmaError):
                ewma([], 0.5)

        def test_invalid_alpha_raises(self):
            for bad in (0, -0.1, 1.1, True, "0.5"):
                with self.assertRaises(EwmaError, msg=bad):
                    ewma([1, 2], bad)

        def test_series_has_same_length(self):
            series = ewma_series([2, 4, 6], 0.5)
            self.assertEqual(len(series), 3)

        def test_series_first_value_is_input(self):
            series = ewma_series([2, 4, 6], 0.5)
            self.assertAlmostEqual(series[0], 2.0)

        def test_series_matches_manual_computation(self):
            series = ewma_series([2, 4, 6], 0.5)
            self.assertEqual(len(series), 3)
            self.assertAlmostEqual(series[1], 3.0)
            self.assertAlmostEqual(series[2], 4.5)

        def test_latest_matches_ewma(self):
            values = [5, 9, 2, 8, 4]
            self.assertAlmostEqual(ewma(values, 0.3), ewma_series(values, 0.3)[-1])

        def test_alpha_from_halflife_one(self):
            self.assertAlmostEqual(alpha_from_halflife(1), 0.5)

        def test_alpha_from_halflife_two(self):
            self.assertAlmostEqual(alpha_from_halflife(2), 1 - 0.5 ** 0.5)

        def test_alpha_from_invalid_halflife_raises(self):
            for bad in (0, -1, True, "2"):
                with self.assertRaises(EwmaError, msg=bad):
                    alpha_from_halflife(bad)

        def test_ewma_halflife_matches_alpha_version(self):
            values = [10, 12, 11, 15]
            self.assertAlmostEqual(
                ewma_halflife(values, 4),
                ewma(values, alpha_from_halflife(4)),
            )

        def test_halflife_weights_decay_by_half(self):
            series = ewma_series([1.0, 0.0, 0.0, 0.0, 0.0], alpha_from_halflife(4))
            self.assertAlmostEqual(series[-1], 0.5, places=9)

        def test_non_numeric_values_raise(self):
            for bad in ([1, "2"], [1, None], [True, 2]):
                with self.assertRaises(EwmaError):
                    ewma(bad, 0.5)

        def test_tuple_input_works(self):
            self.assertAlmostEqual(ewma((2, 4), 0.5), 3.0)

        def test_series_does_not_mutate_input(self):
            values = [1, 2, 3]
            snapshot = list(values)
            ewma_series(values, 0.5)
            self.assertEqual(values, snapshot)

        def test_small_alpha_smooths_more(self):
            values = [0, 100]
            self.assertLess(ewma(values, 0.1), ewma(values, 0.9))

    unittest.main()
~~~

## 工程思考

半衰期的好处是单位和数据对齐：每分钟一个点、半衰期设 5，表示大约 5 分钟前的数据还占一半权重，10 分钟前只剩四分之一——调参数时不用猜 α=0.13 还是 0.2。告警阈值用 EWMA 平滑后的值可以减少「毛刺触发误报」，但代价是延迟响应：半衰期越长越稳，也越慢。

一个常见陷阱是**初始值**：本文把第一个样本当作初始平滑值，所以序列开头几个值会偏向第一个样本。做离线分析时可以用前 N 个值的简单平均做预热，或者丢弃前几个平滑值；做实时流式指标时，EWMA 只需要保存上一个平滑值，内存 O(1)，非常适合嵌入式监控或日志聚合。EWMA 与移动平均（SMA）的区别是它不需要保存整个窗口，对近期数据指数级加权。

## 升级方向

可以支持预热期（用前 N 个样本的均值初始化）、按时间戳加权的非等间隔 EWMA、双指数平滑（Holt 线性趋势）、把 EWMA 接入告警规则与趋势图，以及计算 EWMA 的置信带。

## 参考资料

- [Wikipedia: Moving average — Exponential moving average](https://en.wikipedia.org/wiki/Moving_average#Exponential_moving_average)
- [Wikipedia: Exponential smoothing](https://en.wikipedia.org/wiki/Exponential_smoothing)
- [Python math — Mathematical functions](https://docs.python.org/3/library/math.html)
- [Python unittest — Unit testing framework](https://docs.python.org/3/library/unittest.html)
