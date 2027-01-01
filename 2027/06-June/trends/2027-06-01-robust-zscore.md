---
title: "均值被一个异常值带偏：用中位数与 MAD 做稳健异常检测"
date: 2027-06-01
category: trends
tags: [trends, statistics, outlier, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 均值被一个异常值带偏：用中位数与 MAD 做稳健异常检测

## 真实痛点

用「均值 ± 3 倍标准差」找异常值有个经典缺陷：异常值本身会把均值和标准差一起拉大，结果真正的异常点反而「不够异常」。比如延迟数据 `[1, 2, 3, 4, 100]`，均值 22、标准差 43.6，100 的 z-score 只有 1.79——按 3σ 规则根本抓不出来。稳健统计的思路是换掉两个对异常敏感的量：用**中位数**代替均值衡量中心，用**中位数绝对偏差（MAD）**代替标准差衡量离散程度。本文实现 modified z-score：`0.6745 * (x - median) / MAD`，按 Iglewicz 和 Hoaglin 的经验阈值 `|z| > 3.5` 判异常。

## 核心原理

- **`median(values)`**：排序后奇数取中间，偶数取中间两个的平均；空列表抛 `RobustStatsError`；不修改输入列表。
- **`mad(values)`**：先算中位数，再取每个点到中位数的绝对偏差的中位数——`median(|x - median|)`。因为用的是中位数，一个极端值不会把 MAD 拉大。
- **`robust_zscore(values)`**：`0.6745 * (x - median) / MAD`。系数 0.6745 让 MAD 在正态分布下与标准差对齐（正态分布 MAD ≈ 0.6745σ，所以除以 MAD 乘 0.6745 就是「以 σ 为单位」）。MAD 为 0（多数值相同）时无法计算，抛 `RobustStatsError`；空列表同样抛错。
- **`find_outliers(values, threshold=3.5)`**：返回 `[{"index", "value", "zscore"}]`，只包含 `|z| > threshold` 的点（严格大于），`zscore` 保留 4 位小数；`threshold <= 0` 抛错。
- 对 `[1, 2, 3, 4, 100]`：中位数 3，MAD 1，100 的 modified z-score ≈ 65.4——异常一目了然。

## 完整可运行代码

保存为 `robust_zscore.py`，要求 Python 3.11+，只使用标准库。测试覆盖中位数奇数/偶数/单值/空列表/不修改输入、MAD 已知值/常量/空列表、modified z-score 已知值/长度一致/零 MAD 报错/空列表报错、异常值检测高端与低端/无异常/自定义阈值/边界值不触发/结果字段/多个异常按索引顺序/非正阈值报错，共 20 个用例。

~~~bash
python -m unittest -v robust_zscore
~~~

完整代码如下：

~~~python
"""Detect outliers with median and median absolute deviation (modified z-score)."""

from __future__ import annotations

SCALE = 0.6745


class RobustStatsError(ValueError):
    pass


def median(values: list[float]) -> float:
    if not values:
        raise RobustStatsError("median needs at least one value")
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2:
        return float(ordered[mid])
    return (ordered[mid - 1] + ordered[mid]) / 2


def mad(values: list[float]) -> float:
    if not values:
        raise RobustStatsError("mad needs at least one value")
    center = median(values)
    return median([abs(x - center) for x in values])


def robust_zscore(values: list[float]) -> list[float]:
    if not values:
        raise RobustStatsError("robust_zscore needs at least one value")
    center = median(values)
    spread = mad(values)
    if spread == 0:
        raise RobustStatsError("MAD is zero; robust z-score is undefined")
    return [SCALE * (x - center) / spread for x in values]


def find_outliers(values: list[float], threshold: float = 3.5) -> list[dict]:
    if threshold <= 0:
        raise RobustStatsError("threshold must be positive")
    scores = robust_zscore(values)
    return [
        {"index": index, "value": value, "zscore": round(score, 4)}
        for index, (value, score) in enumerate(zip(values, scores))
        if abs(score) > threshold
    ]


if __name__ == "__main__":
    import unittest

    class RobustZScoreTests(unittest.TestCase):
        def test_median_odd(self):
            self.assertEqual(median([5, 1, 3]), 3.0)

        def test_median_even(self):
            self.assertEqual(median([1, 2, 3, 4]), 2.5)

        def test_median_single(self):
            self.assertEqual(median([7]), 7.0)

        def test_median_empty_raises(self):
            with self.assertRaises(RobustStatsError):
                median([])

        def test_median_does_not_mutate_input(self):
            values = [3, 1, 2]
            median(values)
            self.assertEqual(values, [3, 1, 2])

        def test_mad_known_values(self):
            self.assertEqual(mad([1, 2, 3, 4, 100]), 1.0)

        def test_mad_constant_values(self):
            self.assertEqual(mad([5, 5, 5]), 0.0)

        def test_mad_empty_raises(self):
            with self.assertRaises(RobustStatsError):
                mad([])

        def test_robust_zscore_known_values(self):
            scores = robust_zscore([1, 2, 3, 4, 100])
            self.assertAlmostEqual(scores[4], 0.6745 * 97, places=6)
            self.assertAlmostEqual(scores[0], 0.6745 * -2, places=6)

        def test_robust_zscore_length_matches_input(self):
            self.assertEqual(len(robust_zscore([1, 2, 3, 4, 5])), 5)

        def test_robust_zscore_zero_mad_raises(self):
            with self.assertRaises(RobustStatsError):
                robust_zscore([1, 1, 1, 1, 100])

        def test_robust_zscore_empty_raises(self):
            with self.assertRaises(RobustStatsError):
                robust_zscore([])

        def test_find_outliers_high_outlier(self):
            outliers = find_outliers([1, 2, 3, 4, 100])
            self.assertEqual([item["index"] for item in outliers], [4])

        def test_find_outliers_none(self):
            self.assertEqual(find_outliers([1, 2, 3, 4, 5, 6, 7]), [])

        def test_find_outliers_custom_threshold(self):
            values = [1, 2, 3, 4, 100]
            self.assertEqual(len(find_outliers(values, threshold=100.0)), 0)

        def test_find_outliers_low_outlier(self):
            outliers = find_outliers([1, 97, 98, 99, 100])
            self.assertEqual([item["index"] for item in outliers], [0])

        def test_boundary_not_outlier(self):
            values = [1, 2, 3, 4, 100]
            exact = abs(SCALE * (100 - median(values)) / mad(values))
            self.assertEqual(find_outliers(values, threshold=exact), [])

        def test_outlier_fields(self):
            outlier = find_outliers([1, 2, 3, 4, 100])[0]
            self.assertEqual(set(outlier), {"index", "value", "zscore"})
            self.assertEqual(outlier["value"], 100)
            self.assertAlmostEqual(outlier["zscore"], round(SCALE * 97, 4), places=4)

        def test_multiple_outliers_in_index_order(self):
            values = [-100, 1, 2, 3, 4, 200]
            outliers = find_outliers(values)
            self.assertEqual([item["index"] for item in outliers], [0, 5])

        def test_non_positive_threshold_raises(self):
            with self.assertRaises(RobustStatsError):
                find_outliers([1, 2, 3], threshold=0)

    unittest.main()
~~~

## 工程思考

为什么乘 0.6745？标准差对异常敏感，但 MAD 在正态分布下和标准差有个固定比例：`MAD ≈ 0.6745 * σ`。乘上这个系数后，modified z-score 的尺度就和普通 z-score 一致了，3.5 这个阈值才有意义。这也是为什么它叫「modified z-score」而不是「z-score」。

为什么阈值是 3.5 而不是 3？Iglewicz 和 Hoaglin 在 1993 年的小样本研究里给出的经验值是 3.5——比 3σ 略宽，是为了在小样本（几十个点）下控制误报。实际使用时可以用 `threshold` 参数按场景调整：监控告警用 3.5 比较稳，数据清洗可以放宽到 2.5 抓更多候选。

MAD 为 0 怎么办？如果一半以上的值完全相同（比如大量 0 延迟、全部成功），MAD 就是 0，公式除零。这时可以改用均值绝对偏差（mean absolute deviation）或者直接把这些点当成「和众数不同」的候选。本文选择显式抛错，让调用方知道数据不适合用这个方法，而不是静默返回空结果。

## 升级方向

可以支持零 MAD 时退回到平均绝对偏差、把异常值标记后输出清洗后的序列，或者结合箱线图 IQR 规则（`Q1 - 1.5*IQR`、`Q3 + 1.5*IQR`）做交叉验证。

## 参考资料

- [NIST/SEMATECH e-Handbook of Statistical Methods — Median Absolute Deviation](https://www.itl.nist.gov/div898/handbook/eda/section3/eda356.htm)
- [Wikipedia — Median absolute deviation](https://en.wikipedia.org/wiki/Median_absolute_deviation)
- [Python statistics — Mathematical statistics functions](https://docs.python.org/3/library/statistics.html)
