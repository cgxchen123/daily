---
title: "指标是在涨还是在抖：Mann-Kendall 趋势检验"
date: 2027-06-17
category: trends
tags: [trends, statistics, trend-test, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 指标是在涨还是在抖：Mann-Kendall 趋势检验

## 真实痛点

一周的延迟数据：`[120, 135, 128, 142, 139, 150, 148]`。肉眼觉得在涨，但每天上上下下，怎么用统计说「这是上升趋势，不是随机波动」？线性回归斜率假设数据线性、误差正态，遇到锯齿或异常值就不可靠。Mann-Kendall 检验是非参数方法：只看**每对点的相对大小**——后面的点比前面的点大就记 +1，小就记 -1，累加得到统计量 S。如果 S 明显偏离 0，就说明存在单调趋势。本文实现完整版：并列值修正方差、标准化 Z、正态近似 p 值，以及「上升/下降/无趋势」的判定。

## 核心原理

- **S 统计量**：对所有 `i < j`，`sign(x_j - x_i)` 累加——严格递增的 n 个点得到 `n(n-1)/2`，严格递减得到相反数。
- **方差与并列修正**：`Var(S) = [n(n-1)(2n+5) - Σ t_p(t_p-1)(2t_p+5)] / 18`，其中 `t_p` 是每个并列值组的个数。没有并列时第二项为 0。
- **Z 统计量**：`S > 0` 时 `(S - 1)/sqrt(Var)`，`S < 0` 时 `(S + 1)/sqrt(Var)`，`S = 0` 时为 0——±1 是连续性修正。
- **p 值**：双侧 `erfc(|Z| / sqrt(2))`（等价于 `2 * (1 - Φ(|Z|))`），用标准库 `math.erfc` 算，不需要 SciPy。
- **`mann_kendall(values, alpha=0.05)`**：返回 `{"s", "z", "p_value", "trend"}`；`p < alpha` 且 `z > 0` → `increasing`，`z < 0` → `decreasing`，否则 `no trend`。少于 3 个点或 `alpha` 不在 `(0, 1)` 抛 `TrendTestError`。

## 完整可运行代码

保存为 `mann_kendall.py`，要求 Python 3.11+，只使用标准库。测试覆盖严格递增与递减序列、常数序列、噪声序列无趋势、最小长度 3、过短与空列表报错、并列值改变 Z、p 值在 `[0, 1]` 内、`[1,2,3,4,5]` 的已知 Z 与 p 值、反转序列 Z 取反、更严格的 alpha 下不再显著、非法 alpha 报错、返回字段、长递增序列 p 值极小，共 16 个用例。

~~~bash
python -m unittest -v mann_kendall
~~~

完整代码如下：

~~~python
"""Mann-Kendall non-parametric monotonic trend test."""

from __future__ import annotations

import math


class TrendTestError(ValueError):
    pass


def _sign(value: float) -> int:
    if value > 0:
        return 1
    if value < 0:
        return -1
    return 0


def _tie_correction(values: list[float]) -> float:
    counts: dict[float, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    correction = 0.0
    for count in counts.values():
        if count > 1:
            correction += count * (count - 1) * (2 * count + 5)
    return correction


def mann_kendall(values: list[float], alpha: float = 0.05) -> dict:
    n = len(values)
    if n < 3:
        raise TrendTestError("at least three observations are required")
    if not 0 < alpha < 1:
        raise TrendTestError("alpha must be between 0 and 1")
    s = 0
    for i in range(n - 1):
        for j in range(i + 1, n):
            s += _sign(values[j] - values[i])
    variance = (n * (n - 1) * (2 * n + 5) - _tie_correction(values)) / 18.0
    if s > 0:
        z = (s - 1) / math.sqrt(variance)
    elif s < 0:
        z = (s + 1) / math.sqrt(variance)
    else:
        z = 0.0
    p_value = math.erfc(abs(z) / math.sqrt(2))
    if p_value < alpha and z > 0:
        trend = "increasing"
    elif p_value < alpha and z < 0:
        trend = "decreasing"
    else:
        trend = "no trend"
    return {"s": s, "z": round(z, 4), "p_value": round(p_value, 6), "trend": trend}


if __name__ == "__main__":
    import unittest

    class MannKendallTests(unittest.TestCase):
        def test_increasing_series(self):
            result = mann_kendall([1, 2, 3, 4, 5])
            self.assertEqual(result["s"], 10)
            self.assertEqual(result["trend"], "increasing")

        def test_decreasing_series(self):
            result = mann_kendall([5, 4, 3, 2, 1])
            self.assertEqual(result["s"], -10)
            self.assertEqual(result["trend"], "decreasing")

        def test_constant_series(self):
            result = mann_kendall([3, 3, 3, 3])
            self.assertEqual(result["s"], 0)
            self.assertEqual(result["z"], 0.0)
            self.assertEqual(result["p_value"], 1.0)
            self.assertEqual(result["trend"], "no trend")

        def test_noisy_series_no_trend(self):
            result = mann_kendall([1, 5, 2, 4, 3, 6, 2])
            self.assertEqual(result["trend"], "no trend")

        def test_minimum_length(self):
            result = mann_kendall([1, 2, 3])
            self.assertIn("z", result)

        def test_too_short_raises(self):
            with self.assertRaises(TrendTestError):
                mann_kendall([1, 2])

        def test_empty_raises(self):
            with self.assertRaises(TrendTestError):
                mann_kendall([])

        def test_ties_reduce_variance(self):
            with_ties = mann_kendall([1, 1, 2, 3, 4])
            without_ties = mann_kendall([1, 2, 3, 4, 5])
            self.assertNotEqual(with_ties["z"], without_ties["z"])

        def test_p_value_in_range(self):
            for series in ([1, 2, 3, 4, 5], [5, 4, 3, 2, 1], [1, 2, 1, 2, 1]):
                p = mann_kendall(series)["p_value"]
                self.assertTrue(0.0 <= p <= 1.0)

        def test_known_z_value(self):
            result = mann_kendall([1, 2, 3, 4, 5])
            self.assertAlmostEqual(result["z"], round(9 / math.sqrt(5 * 4 * 15 / 18), 4), places=4)

        def test_known_p_value_small(self):
            result = mann_kendall([1, 2, 3, 4, 5])
            self.assertLess(result["p_value"], 0.05)

        def test_reverse_series_flips_sign(self):
            forward = mann_kendall([1, 3, 2, 5, 4])
            backward = mann_kendall([4, 5, 2, 3, 1])
            self.assertEqual(forward["z"], -backward["z"])

        def test_alpha_strict(self):
            result = mann_kendall([1, 2, 3, 4, 5], alpha=0.0001)
            self.assertEqual(result["trend"], "no trend")

        def test_invalid_alpha_raises(self):
            with self.assertRaises(TrendTestError):
                mann_kendall([1, 2, 3], alpha=0)
            with self.assertRaises(TrendTestError):
                mann_kendall([1, 2, 3], alpha=1.5)

        def test_result_fields(self):
            result = mann_kendall([1, 2, 3, 4, 5])
            self.assertEqual(set(result), {"s", "z", "p_value", "trend"})

        def test_long_increasing_series(self):
            result = mann_kendall(list(range(30)))
            self.assertEqual(result["trend"], "increasing")
            self.assertLess(result["p_value"], 0.001)

    unittest.main()
~~~

## 工程思考

为什么用非参数方法而不是线性回归？回归斜率会受异常值影响，还假设残差分布；Mann-Kendall 只用「谁大谁小」，一个离群点最多贡献 n-1 对比较，不会把整体斜率拉飞。它也天然适合「单调但非线性」的趋势（指数增长、S 型曲线都算上升趋势）。代价是它只回答「有没有趋势」，不告诉你「趋势多快」——要斜率可以配 Sen's slope（中位数斜率）。

为什么并列值要修正方差？如果数据里有大量相同值（比如成功率长期 100%、延迟下限 0ms），S 的随机波动会变小，不修正方差会让 Z 偏小、p 值偏大——趋势更容易被漏掉。修正项把并列组的「不变性」从方差里扣掉，让检验保持正确的显著性水平。

为什么是 `erfc` 而不是查表？`p = 2 * (1 - Φ(|Z|))`，而 `1 - Φ(x) = 0.5 * erfc(x / sqrt(2))`，所以 `p = erfc(|Z| / sqrt(2))`。标准库 `math.erfc` 直接给出高精度结果，不用依赖 SciPy，也避免手写正态 CDF 近似。

小样本要注意：正态近似在 n < 10 左右不太准，临界值表才是精确做法。本文的实现适合日常监控的快速判断；论文级结论建议用精确表或 `scipy.stats.kendalltau` 交叉验证。

## 升级方向

可以加 Sen's slope 估算趋势幅度、支持季节性 Mann-Kendall（Seasonal MK 检验）、按窗口滚动做趋势检测，或者输出「趋势方向 + 斜率 + 置信区间」的组合报告。

## 参考资料

- [Wikipedia — Mann–Kendall trend test](https://en.wikipedia.org/wiki/Mann%E2%80%93Kendall_trend_test)
- [Python math — math.erfc](https://docs.python.org/3/library/math.html#math.erfc)
- [SciPy — scipy.stats.kendalltau](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.kendalltau.html)
