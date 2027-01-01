---
title: "P95 延迟到底怎么算：最近秩法与线性插值"
date: 2027-04-30
category: trends
tags: [trends, statistics, percentile, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# P95 延迟到底怎么算：最近秩法与线性插值

## 真实痛点

监控报表里的 P95 延迟，换个工具算出来的数可能不一样：10 个样本算 P95，一个工具给第 10 个值（最近秩法），另一个给第 9 到第 10 之间的插值（线性插值）。两种方法都叫「P95」，在小样本上差异明显，拿来对比或写进 SLO 就会吵架。本文把两种主流算法都实现出来，说明各自适用场景，并给出常用的延迟汇总函数。

## 核心原理

- **`percentile_nearest_rank(values, p)`**：排序后 `rank = ceil(p/100 × n)`（至少为 1），取第 `rank` 个（从 1 开始）——结果一定是样本里真实存在的值。`p=0` 取最小值，`p=100` 取最大值。
- **`percentile_linear(values, p)`**：排序后位置 `pos = (n - 1) × p/100`，在 `floor(pos)` 与 `ceil(pos)` 两个样本之间按小数部分线性插值（与 NumPy 默认 `linear`、Excel `PERCENTILE.INC` 一致）。单个样本或 `p=0/100` 直接返回端点。
- **`percentile(values, p, method="linear")`**：`method` 支持 `"linear"` 与 `"nearest_rank"`，其它值抛 `PercentileError`。
- **`summarize_latency(values)`**：用线性插值返回 `{"count", "min", "p50", "p90", "p95", "p99", "max"}`。
- 所有函数校验：空列表、`p` 不在 0–100、非数值元素（包括 `bool`）都抛 `PercentileError`；输入不要求预先排序。

## 完整可运行代码

保存为 `percentile_calc.py`，要求 Python 3.11+，只使用标准库。测试覆盖空列表与越界报错、最近秩法基本值、两种方法在 0/100 边界、线性插值基本值、单样本、小样本上两法差异（`[1,2,3,4]` 的 P50 分别是 2 与 2.5）、未排序输入、重复值、未知方法报错、非数值元素报错、`summarize_latency` 的字段与值、单值汇总、小数百分位 99.9、默认方法为线性、元组输入、大数、浮点值与单样本任意百分位。

~~~bash
python -m unittest -v percentile_calc
~~~

完整代码如下：

~~~python
"""Compute percentiles with nearest-rank and linear interpolation methods."""

from __future__ import annotations

import math


class PercentileError(ValueError):
    pass


def _validate(values, p: float) -> list[float]:
    if not values:
        raise PercentileError("values must not be empty")
    if isinstance(p, bool) or not isinstance(p, (int, float)) or not 0 <= p <= 100:
        raise PercentileError("percentile must be a number between 0 and 100")
    cleaned: list[float] = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise PercentileError(f"value must be a number, got {value!r}")
        cleaned.append(float(value))
    return cleaned


def percentile_nearest_rank(values, p: float) -> float:
    cleaned = _validate(values, p)
    ordered = sorted(cleaned)
    rank = max(1, math.ceil(p / 100 * len(ordered)))
    return ordered[rank - 1]


def percentile_linear(values, p: float) -> float:
    cleaned = _validate(values, p)
    ordered = sorted(cleaned)
    position = (len(ordered) - 1) * p / 100
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def percentile(values, p: float, method: str = "linear") -> float:
    if method == "linear":
        return percentile_linear(values, p)
    if method == "nearest_rank":
        return percentile_nearest_rank(values, p)
    raise PercentileError(f"unknown method: {method!r}")


def summarize_latency(values) -> dict:
    cleaned = _validate(values, 50)
    ordered = sorted(cleaned)
    return {
        "count": len(ordered),
        "min": ordered[0],
        "p50": percentile_linear(ordered, 50),
        "p90": percentile_linear(ordered, 90),
        "p95": percentile_linear(ordered, 95),
        "p99": percentile_linear(ordered, 99),
        "max": ordered[-1],
    }


if __name__ == "__main__":
    import unittest

    class PercentileCalcTests(unittest.TestCase):
        def test_empty_values_raise(self):
            with self.assertRaises(PercentileError):
                percentile([], 50)

        def test_percentile_out_of_range_raises(self):
            with self.assertRaises(PercentileError):
                percentile([1, 2, 3], -1)
            with self.assertRaises(PercentileError):
                percentile([1, 2, 3], 101)

        def test_nearest_rank_basic(self):
            values = list(range(1, 11))
            self.assertEqual(percentile_nearest_rank(values, 50), 5.0)
            self.assertEqual(percentile_nearest_rank(values, 90), 9.0)
            self.assertEqual(percentile_nearest_rank(values, 95), 10.0)

        def test_nearest_rank_boundaries(self):
            values = [7, 1, 9, 3]
            self.assertEqual(percentile_nearest_rank(values, 0), 1.0)
            self.assertEqual(percentile_nearest_rank(values, 100), 9.0)

        def test_linear_basic(self):
            values = list(range(1, 11))
            self.assertAlmostEqual(percentile_linear(values, 50), 5.5)
            self.assertAlmostEqual(percentile_linear(values, 95), 9.55)
            self.assertAlmostEqual(percentile_linear(values, 0), 1.0)
            self.assertAlmostEqual(percentile_linear(values, 100), 10.0)

        def test_single_value(self):
            self.assertEqual(percentile_linear([42], 95), 42.0)
            self.assertEqual(percentile_nearest_rank([42], 95), 42.0)

        def test_methods_differ_on_small_samples(self):
            values = [1, 2, 3, 4]
            self.assertEqual(percentile_nearest_rank(values, 50), 2.0)
            self.assertAlmostEqual(percentile_linear(values, 50), 2.5)

        def test_unsorted_input_is_sorted(self):
            values = [30, 10, 20]
            self.assertAlmostEqual(percentile_linear(values, 50), 20.0)
            self.assertEqual(percentile_nearest_rank(values, 50), 20.0)

        def test_duplicate_values(self):
            values = [5, 5, 5, 5]
            self.assertEqual(percentile_linear(values, 95), 5.0)
            self.assertEqual(percentile_nearest_rank(values, 95), 5.0)

        def test_unknown_method_raises(self):
            with self.assertRaises(PercentileError):
                percentile([1, 2, 3], 50, method="cubic")

        def test_non_numeric_values_raise(self):
            for bad in ([1, "2"], [1, None], [True, 2]):
                with self.assertRaises(PercentileError):
                    percentile(bad, 50)

        def test_summarize_latency(self):
            summary = summarize_latency([10, 20, 30, 40, 50])
            self.assertEqual(summary["count"], 5)
            self.assertEqual(summary["min"], 10.0)
            self.assertAlmostEqual(summary["p50"], 30.0)
            self.assertAlmostEqual(summary["p90"], 46.0)
            self.assertAlmostEqual(summary["p95"], 48.0)
            self.assertAlmostEqual(summary["p99"], 49.6)
            self.assertEqual(summary["max"], 50.0)

        def test_summarize_latency_single_value(self):
            summary = summarize_latency([12.5])
            for key in ("min", "p50", "p90", "p95", "p99", "max"):
                self.assertEqual(summary[key], 12.5)

        def test_fractional_percentile(self):
            values = [1, 2, 3, 4, 5]
            self.assertAlmostEqual(percentile_linear(values, 99.9), 4.996)

        def test_default_method_is_linear(self):
            values = [1, 2, 3, 4]
            self.assertAlmostEqual(percentile(values, 50), 2.5)

        def test_tuple_input_works(self):
            self.assertAlmostEqual(percentile_linear((1, 2, 3, 4), 50), 2.5)

        def test_large_values(self):
            values = [1_000_000, 2_000_000, 3_000_000]
            self.assertAlmostEqual(percentile_linear(values, 50), 2_000_000.0)

        def test_float_values(self):
            values = [0.1, 0.2, 0.3, 0.4]
            self.assertAlmostEqual(percentile_linear(values, 50), 0.25)

        def test_nearest_rank_single_item_any_percentile(self):
            for p in (0, 1, 50, 99, 100):
                self.assertEqual(percentile_nearest_rank([7], p), 7.0)

    unittest.main()
~~~

## 工程思考

怎么选？监控系统（如 Prometheus 的 histogram_quantile）通常用线性插值估计分位数，因为它假设桶内均匀分布；日志统计脚本常用最近秩法，因为「P95 就是第 95 百分位那个请求的耗时」，更直观。**样本量越小，两者差距越大**：只有 20 个请求时，P95 用最近秩法是第 19 个值，线性插值是第 18.05 个位置——不要用几十个样本的 P99 下结论。

另一个常见误区是「平均延迟」：少数慢请求会被平均值掩盖，看 P95/P99 才能发现长尾。但 P99 也不等于最大值，`summarize_latency` 同时给出 `max` 便于对照。分位数不可加：不能把两个时间段的 P95 平均成整体的 P95，要合并原始样本重新算（或使用可合并的 t-digest 等数据结构）。

## 升级方向

可以支持加权分位数、直方图桶估算（类似 Prometheus histogram_quantile）、t-digest 近似算法、滑动窗口分位数，以及把分位数接入告警规则。

## 参考资料

- [Wikipedia: Percentile](https://en.wikipedia.org/wiki/Percentile)
- [NIST/SEMATECH e-Handbook: Percentiles](https://www.itl.nist.gov/div898/handbook/prc/section2/prc262.htm)
- [Python statistics — Mathematical statistics functions](https://docs.python.org/3/library/statistics.html)
- [Python math — Mathematical functions](https://docs.python.org/3/library/math.html)
