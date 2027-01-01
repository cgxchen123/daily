---
title: "两个排名有多一致：Spearman 秩相关与并列处理"
date: 2027-06-09
category: trends
tags: [trends, statistics, correlation, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 两个排名有多一致：Spearman 秩相关与并列处理

## 真实痛点

两套评测给 20 个模型排了名次，想量化「这两个榜单有多一致」；或者比较两个检索器的排序结果，看它们是不是把同样的文档排在前面。直接算皮尔逊相关系数会被极端值带偏——一个模型分数从 90 掉到 10 就能把相关系数拉得很低，但它的名次可能只动了一位。Spearman 秩相关只看**名次**不看原始分数：对两组数据分别求秩（并列取平均秩），再对秩求皮尔逊相关。本文实现 `rank`（处理并列）和 `spearman` 两个函数，并说明为什么「单调变换不改变 Spearman 值」。

## 核心原理

- **`rank(values)`**：按值排序得到索引顺序；值相同的连续一组取它们位置的平均值作为秩（1-based）。例：`[10, 20, 20, 30]` → `[1.0, 2.5, 2.5, 4.0]`；全部相同 → 每个都是 `(n+1)/2`。
- **`pearson(x, y)`**：标准皮尔逊相关 `cov / sqrt(var_x * var_y)`；任一序列方差为 0（常数序列）时相关无定义，抛 `SpearmanError`。
- **`spearman(x, y)`**：长度不同、少于 2 对数据抛 `SpearmanError`；否则返回 `pearson(rank(x), rank(y))`。因为对秩做皮尔逊相关，并列数据也能正确处理——这是「`1 - 6Σd²/(n(n²-1))` 简化公式」做不到的（那个公式假设没有并列）。
- 性质：完全单调递增的两组数据（哪怕关系是三次方）Spearman 都是 `1.0`；完全反向是 `-1.0`；`spearman(x, y) == spearman(y, x)`；结果总在 `[-1, 1]`。

## 完整可运行代码

保存为 `spearman_correlation.py`，要求 Python 3.11+，只使用标准库。测试覆盖完全正相关、完全负相关、单调非线性仍为 1、已知值 0.8、并列取平均秩、全部并列、降序输入、带并列的 Spearman、长度不一致报错、过短报错、空列表报错、常数序列报错、对称性、结果范围、浮点输入、零相关例子，共 16 个用例。

~~~bash
python -m unittest -v spearman_correlation
~~~

完整代码如下：

~~~python
"""Spearman rank correlation with average ranks for ties."""

from __future__ import annotations

import math


class SpearmanError(ValueError):
    pass


def rank(values: list[float]) -> list[float]:
    n = len(values)
    order = sorted(range(n), key=lambda index: values[index])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and values[order[j + 1]] == values[order[i]]:
            j += 1
        average = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = average
        i = j + 1
    return ranks


def pearson(x: list[float], y: list[float]) -> float:
    n = len(x)
    mean_x = sum(x) / n
    mean_y = sum(y) / n
    cov = sum((a - mean_x) * (b - mean_y) for a, b in zip(x, y))
    var_x = sum((a - mean_x) ** 2 for a in x)
    var_y = sum((b - mean_y) ** 2 for b in y)
    if var_x == 0 or var_y == 0:
        raise SpearmanError("correlation is undefined for constant input")
    return cov / math.sqrt(var_x * var_y)


def spearman(x: list[float], y: list[float]) -> float:
    if len(x) != len(y):
        raise SpearmanError(f"length mismatch: {len(x)} != {len(y)}")
    if len(x) < 2:
        raise SpearmanError("at least two pairs are required")
    return pearson(rank(x), rank(y))


if __name__ == "__main__":
    import unittest

    class SpearmanCorrelationTests(unittest.TestCase):
        def test_perfect_positive(self):
            self.assertAlmostEqual(spearman([1, 2, 3, 4, 5], [10, 20, 30, 40, 50]), 1.0)

        def test_perfect_negative(self):
            self.assertAlmostEqual(spearman([1, 2, 3], [3, 2, 1]), -1.0)

        def test_monotonic_nonlinear_is_perfect(self):
            x = [1, 2, 3, 4, 5]
            y = [v ** 3 for v in x]
            self.assertAlmostEqual(spearman(x, y), 1.0)

        def test_known_value(self):
            self.assertAlmostEqual(spearman([1, 2, 3, 4], [1, 3, 2, 4]), 0.8)

        def test_rank_with_ties_uses_average(self):
            self.assertEqual(rank([10, 20, 20, 30]), [1.0, 2.5, 2.5, 4.0])

        def test_rank_all_tied(self):
            self.assertEqual(rank([5, 5, 5]), [2.0, 2.0, 2.0])

        def test_rank_descending_input(self):
            self.assertEqual(rank([30, 20, 10]), [3.0, 2.0, 1.0])

        def test_ties_handled_in_spearman(self):
            self.assertAlmostEqual(spearman([1, 2, 2, 3], [1, 2, 2, 3]), 1.0)

        def test_length_mismatch_raises(self):
            with self.assertRaises(SpearmanError):
                spearman([1, 2, 3], [1, 2])

        def test_too_short_raises(self):
            with self.assertRaises(SpearmanError):
                spearman([1], [1])

        def test_empty_raises(self):
            with self.assertRaises(SpearmanError):
                spearman([], [])

        def test_constant_series_raises(self):
            with self.assertRaises(SpearmanError):
                spearman([1, 1, 1], [1, 2, 3])

        def test_symmetry(self):
            x = [1, 2, 3, 4, 5]
            y = [2, 1, 4, 3, 5]
            self.assertAlmostEqual(spearman(x, y), spearman(y, x))

        def test_result_within_range(self):
            value = spearman([1, 3, 2, 5, 4], [2, 4, 1, 5, 3])
            self.assertTrue(-1.0 <= value <= 1.0)

        def test_float_values(self):
            self.assertAlmostEqual(spearman([0.1, 0.2, 0.3], [0.3, 0.2, 0.1]), -1.0)

        def test_no_linear_relationship(self):
            x = [1, 2, 3, 4]
            y = [2, 4, 1, 3]
            self.assertAlmostEqual(spearman(x, y), 0.0)

    unittest.main()
~~~

## 工程思考

为什么用「秩的皮尔逊」而不是简化公式？`1 - 6Σd²/(n(n²-1))` 只在**没有并列**时成立。评测分数里并列太常见了（两个模型都是 0.75 分），这时简化公式算出来会偏。先算平均秩再求皮尔逊相关是定义层面的做法，并列自动正确处理，也顺便解释了为什么它对异常值不敏感：异常值只影响自己的名次，不会像原始分数那样把均值方差拉偏。

为什么叫「单调」而不是「线性」相关？皮尔逊衡量线性关系，Spearman 衡量单调关系：`y = x³` 的皮尔逊系数不是 1（曲线不是直线），但 Spearman 是 1——因为名次完全一致。比较排名、评估排序质量时用 Spearman 更贴合直觉。

常数序列为什么抛错？如果所有值都相同，所有秩都相同，秩序列方差为 0，分母为零——相关系数没有定义。与其返回 `NaN` 让调用方后面出错，不如显式抛 `SpearmanError`。

## 升级方向

可以加上显著性检验（t 分布近似 p 值）、把并列修正的简化公式也实现出来做对照，或者支持两组排名 Top-K 的重叠率（Kendall's tau 已有另一篇文章）。

## 参考资料

- [Wikipedia — Spearman's rank correlation coefficient](https://en.wikipedia.org/wiki/Spearman%27s_rank_correlation_coefficient)
- [SciPy — scipy.stats.spearmanr](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.spearmanr.html)
- [Python math — Mathematical functions](https://docs.python.org/3/library/math.html)
