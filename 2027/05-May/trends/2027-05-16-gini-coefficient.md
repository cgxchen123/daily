---
title: "使用量是不是太集中：Gini 系数与洛伦兹曲线"
date: 2027-05-16
category: trends
tags: [trends, inequality, gini, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 使用量是不是太集中：Gini 系数与洛伦兹曲线

## 真实痛点

「大部分调用量来自少数几个客户」「少数几个租户占了九成资源」——这类集中度描述除了用 HHI 看份额平方和，还可以用经济学里的 Gini 系数：把个体按数值从小到大排列，画累计人口占比对累计数值占比的洛伦兹曲线，曲线与对角线之间的面积占比就是 Gini 系数，0 表示完全均等、越接近 1 越集中。它能直观回答「使用量是不是被少数人垄断」，常与 HHI 搭配做客户集中度、资源分配公平性的体检。

## 核心原理

- **`gini(values)`**：
  - 校验非空、元素为非负数字（拒绝 `bool`）、总和为正，否则抛 `GiniError`；
  - 排序后按公式 `2·Σ(i·xᵢ) / (n·Σx) − (n+1)/n`（i 从 1 开始）计算，结果在 0 到 `(n−1)/n` 之间；
  - 全部相等为 0，`[0, 0, 0, 100]` 为 0.75，`[0, 100]` 为 0.5，单元素为 0；与输入顺序无关。
- **`lorenz_curve(values)`**：排序后返回 `[(人口累计占比, 数值累计占比), ...]`，从 `(0, 0)` 开始、以 `(1, 1)` 结束；均等分布时点落在对角线上，集中分布时曲线贴着横轴再突然升到 1。
- **`interpret_gini(value)`**：`< 0.2` → `low`；`< 0.4` → `moderate`；`< 0.6` → `high`；否则 `very_high`；非数字、`bool` 或不在 `[0, 1]` 抛 `GiniError`。

## 完整可运行代码

保存为 `gini_coefficient.py`，要求 Python 3.11+，只使用标准库。测试覆盖均等为 0、一人独占 0.75、`[0,100]` 为 0.5、`[0,0,100]` 为 2/3、单值 0、空列表/负值/全零/非数值报错、顺序无关、`[1,2,3,4,5]` 手算值、洛伦兹曲线均等与集中两种形态、曲线首尾端点、空列表报错、解释阈值边界、非法解释值报错、大数值、元组输入，以及不平等程度增大时 Gini 递增，共 20 个用例。

~~~bash
python -m unittest -v gini_coefficient
~~~

完整代码如下：

~~~python
"""Compute the Gini coefficient and Lorenz curve points."""

from __future__ import annotations


class GiniError(ValueError):
    pass


def _validate(values) -> list[float]:
    if not values:
        raise GiniError("values must not be empty")
    cleaned: list[float] = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise GiniError(f"value must be a number, got {value!r}")
        if value < 0:
            raise GiniError("values must be non-negative")
        cleaned.append(float(value))
    if sum(cleaned) <= 0:
        raise GiniError("sum of values must be positive")
    return cleaned


def gini(values) -> float:
    cleaned = _validate(values)
    ordered = sorted(cleaned)
    n = len(ordered)
    total = sum(ordered)
    weighted = sum((index + 1) * value for index, value in enumerate(ordered))
    return 2 * weighted / (n * total) - (n + 1) / n


def lorenz_curve(values) -> list[tuple[float, float]]:
    cleaned = _validate(values)
    ordered = sorted(cleaned)
    n = len(ordered)
    total = sum(ordered)
    points: list[tuple[float, float]] = [(0.0, 0.0)]
    cumulative = 0.0
    for index, value in enumerate(ordered, 1):
        cumulative += value
        points.append((index / n, cumulative / total))
    return points


def interpret_gini(value: float) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
        raise GiniError("gini must be between 0 and 1")
    if value < 0.2:
        return "low"
    if value < 0.4:
        return "moderate"
    if value < 0.6:
        return "high"
    return "very_high"


if __name__ == "__main__":
    import unittest

    class GiniCoefficientTests(unittest.TestCase):
        def test_equal_values_have_zero_gini(self):
            self.assertAlmostEqual(gini([5, 5, 5, 5]), 0.0)

        def test_one_holds_everything(self):
            self.assertAlmostEqual(gini([0, 0, 0, 100]), 0.75)

        def test_two_values_zero_and_hundred(self):
            self.assertAlmostEqual(gini([0, 100]), 0.5)

        def test_three_values_bottom_two_empty(self):
            self.assertAlmostEqual(gini([0, 0, 100]), 2 / 3)

        def test_single_value_has_zero_gini(self):
            self.assertAlmostEqual(gini([42]), 0.0)

        def test_empty_values_raise(self):
            with self.assertRaises(GiniError):
                gini([])

        def test_negative_value_raises(self):
            with self.assertRaises(GiniError):
                gini([1, -1, 2])

        def test_all_zero_raises(self):
            with self.assertRaises(GiniError):
                gini([0, 0, 0])

        def test_non_numeric_raises(self):
            for bad in ([1, "2"], [1, None], [True, 2]):
                with self.assertRaises(GiniError):
                    gini(bad)

        def test_order_does_not_matter(self):
            self.assertAlmostEqual(gini([3, 1, 4, 1, 5]), gini([5, 4, 3, 1, 1]))

        def test_known_distribution(self):
            self.assertAlmostEqual(gini([1, 2, 3, 4, 5]), 0.26666666666666666)

        def test_lorenz_curve_equal_values(self):
            curve = lorenz_curve([10, 10, 10, 10])
            self.assertEqual(len(curve), 5)
            self.assertEqual(curve[0], (0.0, 0.0))
            self.assertAlmostEqual(curve[1][0], 0.25)
            self.assertAlmostEqual(curve[1][1], 0.25)
            self.assertAlmostEqual(curve[-1][0], 1.0)
            self.assertAlmostEqual(curve[-1][1], 1.0)

        def test_lorenz_curve_concentrated(self):
            curve = lorenz_curve([0, 0, 0, 100])
            self.assertEqual(
                [(round(pop, 2), round(share, 2)) for pop, share in curve],
                [(0.0, 0.0), (0.25, 0.0), (0.5, 0.0), (0.75, 0.0), (1.0, 1.0)],
            )

        def test_lorenz_curve_endpoints(self):
            curve = lorenz_curve([3, 1, 2])
            self.assertEqual(curve[0], (0.0, 0.0))
            self.assertAlmostEqual(curve[-1][0], 1.0)
            self.assertAlmostEqual(curve[-1][1], 1.0)

        def test_lorenz_curve_empty_raises(self):
            with self.assertRaises(GiniError):
                lorenz_curve([])

        def test_interpret_thresholds(self):
            self.assertEqual(interpret_gini(0.1), "low")
            self.assertEqual(interpret_gini(0.199), "low")
            self.assertEqual(interpret_gini(0.2), "moderate")
            self.assertEqual(interpret_gini(0.39), "moderate")
            self.assertEqual(interpret_gini(0.4), "high")
            self.assertEqual(interpret_gini(0.59), "high")
            self.assertEqual(interpret_gini(0.6), "very_high")
            self.assertEqual(interpret_gini(1.0), "very_high")

        def test_interpret_invalid_raises(self):
            for bad in (-0.1, 1.1, True, "0.3"):
                with self.assertRaises(GiniError, msg=bad):
                    interpret_gini(bad)

        def test_large_values(self):
            self.assertAlmostEqual(gini([1_000_000, 1_000_000, 1_000_000]), 0.0)

        def test_tuple_input(self):
            self.assertAlmostEqual(gini((0, 100)), 0.5)

        def test_gini_increases_with_inequality(self):
            self.assertLess(gini([4, 4, 4, 4]), gini([3, 4, 4, 5]))
            self.assertLess(gini([3, 4, 4, 5]), gini([1, 1, 1, 9]))

    unittest.main()
~~~

## 工程思考

Gini 与 HHI 的区别：HHI 按**份额的平方和**衡量集中度，对大份额特别敏感，适合判断「是否垄断」；Gini 基于**累计分布**，衡量的是整体不平等程度，适合判断「分配是否均衡」。同样两家 50/50，HHI 是 5000（高度集中），Gini 是 0.5（高不平等）——但十家均分时 HHI 是 1000（低集中），Gini 却是 0；而一家占 90%、其余九家各 1.1% 时 HHI 很高，Gini 约 0.8。两个指标一起看能区分「参与者少」和「份额悬殊」两种不同的集中。

注意 Gini 对样本数量敏感：样本越多，最大值 `(n−1)/n` 越接近 1；比较不同规模样本时可以用 `gini × n / (n−1)` 做小样本修正。对「零值很多」的分布（如大多数客户没调用、少数大客户贡献全部），Gini 会偏高，这是符合直觉的——它衡量的就是「不均等」。`interpret_gini` 的阈值参考常见经验分档，用在自己业务里要结合基线调整。

## 升级方向

可以支持小样本修正 Gini、按时间窗口追踪 Gini 变化、与 HHI 和 CRn 一起输出集中度报告、对零值分布做专门解释，以及把洛伦兹曲线导出为图表数据。

## 参考资料

- [Wikipedia: Gini coefficient](https://en.wikipedia.org/wiki/Gini_coefficient)
- [Wikipedia: Lorenz curve](https://en.wikipedia.org/wiki/Lorenz_curve)
- [Our World in Data: Gini coefficient](https://ourworldindata.org/gini-coefficient)
- [Python unittest — Unit testing framework](https://docs.python.org/3/library/unittest.html)
