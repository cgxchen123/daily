---
title: "供应商别只靠一家：HHI 集中度指数怎么算"
date: 2027-04-22
category: trends
tags: [trends, concentration, hhi, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 供应商别只靠一家：HHI 集中度指数怎么算

## 真实痛点

「我们 80% 的模型调用都走同一家 API」——这句话有多危险？靠感觉说不清。HHI（Herfindahl–Hirschman Index，赫芬达尔—赫希曼指数）是经济学里衡量市场集中度的标准工具：把每个参与者的份额平方后求和，乘以 10000 让数值落在 0 到 10000 之间。它可以用来量化模型供应商、云区域、流量来源、客户收入的集中风险。美国司法部与 FTC 的合并审查指南就用 HHI 阈值判断市场是否过度集中。

## 核心原理

- **`shares_from_counts(counts)`**：校验非空、元素为非负数字、总和为正，否则抛 `HHIError`；返回每个参与者的占比（总和为 1）。
- **`hhi(counts)`**：`Σ (占比 × 100)²`，范围 `10000/n`（n 家完全均分）到 `10000`（一家垄断）。只输入相对数量即可，不需要绝对规模。
- **`interpret_hhi(value)`**：`< 1500` → `competitive`（低集中）；`< 2500` → `moderate`（中等集中）；`>= 2500` → `concentrated`（高度集中）；负数或非数字抛 `HHIError`。
- **`normalized_hhi(counts)`**：把 HHI 线性映射到 0–1——`(HHI - 10000/n) / (10000 - 10000/n)`，0 表示在当前参与者数量下完全均分，1 表示完全垄断；只有一个参与者时返回 1.0。
- **`effective_number(counts)`**：`1 / Σ 占比²`，把 HHI 换算成「等效参与者数量」——比如 70/30 的两家相当于 1.72 个势均力敌的供应商。

## 完整可运行代码

保存为 `hhi_index.py`，要求 Python 3.11+，只使用标准库。测试覆盖四家均分、单一垄断、两家均分、计数与比例等价、空列表/负计数/总和为零/非数字报错、解读阈值边界、负数解读报错、归一化 HHI 的均分与垄断与两家情形、归一化非均匀分布、等效参与者数量的均分/垄断/非均匀情形、非均匀份额被判定为高度集中、占比求和为 1、零份额参与者不增加 HHI，以及 100 家均分时 HHI 与等效数量均为 100。

~~~bash
python -m unittest -v hhi_index
~~~

完整代码如下：

~~~python
"""Compute and interpret the Herfindahl-Hirschman Index (HHI)."""

from __future__ import annotations


class HHIError(ValueError):
    pass


def _validate(counts: list[float]) -> tuple[list[float], float]:
    if not counts:
        raise HHIError("counts must not be empty")
    values: list[float] = []
    for count in counts:
        if isinstance(count, bool) or not isinstance(count, (int, float)):
            raise HHIError("counts must be numbers")
        if count < 0:
            raise HHIError("counts must be non-negative")
        values.append(float(count))
    total = sum(values)
    if total <= 0:
        raise HHIError("total must be positive")
    return values, total


def shares_from_counts(counts: list[float]) -> list[float]:
    values, total = _validate(counts)
    return [value / total for value in values]


def hhi(counts: list[float]) -> float:
    shares = shares_from_counts(counts)
    return sum((share * 100) ** 2 for share in shares)


def normalized_hhi(counts: list[float]) -> float:
    shares = shares_from_counts(counts)
    n = len(shares)
    if n == 1:
        return 1.0
    value = sum((share * 100) ** 2 for share in shares)
    minimum = 10000 / n
    return (value - minimum) / (10000 - minimum)


def effective_number(counts: list[float]) -> float:
    shares = shares_from_counts(counts)
    return 1.0 / sum(share ** 2 for share in shares)


def interpret_hhi(value: float) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise HHIError("HHI must be a non-negative number")
    if value < 1500:
        return "competitive"
    if value < 2500:
        return "moderate"
    return "concentrated"


if __name__ == "__main__":
    import unittest

    class HHIIndexTests(unittest.TestCase):
        def test_four_equal_players(self):
            self.assertAlmostEqual(hhi([1, 1, 1, 1]), 2500.0)

        def test_single_player_is_monopoly(self):
            self.assertAlmostEqual(hhi([42]), 10000.0)

        def test_two_equal_players(self):
            self.assertAlmostEqual(hhi([5, 5]), 5000.0)

        def test_counts_and_shares_are_equivalent(self):
            self.assertAlmostEqual(hhi([1, 1, 1, 1]), hhi([10, 10, 10, 10]))

        def test_empty_counts_raise(self):
            with self.assertRaises(HHIError):
                hhi([])

        def test_negative_counts_raise(self):
            with self.assertRaises(HHIError):
                hhi([3, -1])

        def test_zero_total_raises(self):
            with self.assertRaises(HHIError):
                hhi([0, 0])

        def test_non_numeric_counts_raise(self):
            with self.assertRaises(HHIError):
                hhi([1, "2"])

        def test_interpret_thresholds(self):
            self.assertEqual(interpret_hhi(1000), "competitive")
            self.assertEqual(interpret_hhi(1499.9), "competitive")
            self.assertEqual(interpret_hhi(1500), "moderate")
            self.assertEqual(interpret_hhi(2499.9), "moderate")
            self.assertEqual(interpret_hhi(2500), "concentrated")
            self.assertEqual(interpret_hhi(10000), "concentrated")

        def test_interpret_negative_raises(self):
            with self.assertRaises(HHIError):
                interpret_hhi(-1)

        def test_normalized_hhi_equal_players_is_zero(self):
            self.assertAlmostEqual(normalized_hhi([1, 1, 1, 1]), 0.0)

        def test_normalized_hhi_monopoly_is_one(self):
            self.assertAlmostEqual(normalized_hhi([1]), 1.0)

        def test_normalized_hhi_two_equal_players_is_zero(self):
            self.assertAlmostEqual(normalized_hhi([5, 5]), 0.0)

        def test_normalized_hhi_uneven(self):
            shares = [0.7, 0.3]
            value = sum((s * 100) ** 2 for s in shares)
            expected = (value - 5000) / (10000 - 5000)
            self.assertAlmostEqual(normalized_hhi([7, 3]), expected)

        def test_effective_number_equal_players(self):
            self.assertAlmostEqual(effective_number([1, 1, 1, 1]), 4.0)

        def test_effective_number_monopoly(self):
            self.assertAlmostEqual(effective_number([42]), 1.0)

        def test_effective_number_uneven(self):
            self.assertAlmostEqual(effective_number([7, 3]), 1 / (0.49 + 0.09))

        def test_uneven_shares_are_concentrated(self):
            value = hhi([6, 2, 2])
            self.assertAlmostEqual(value, 4400.0)
            self.assertEqual(interpret_hhi(value), "concentrated")

        def test_shares_from_counts_sum_to_one(self):
            shares = shares_from_counts([2, 3, 5])
            self.assertAlmostEqual(sum(shares), 1.0)
            self.assertAlmostEqual(shares[2], 0.5)

        def test_zero_count_players_do_not_add_to_hhi(self):
            self.assertAlmostEqual(hhi([10, 0, 0]), 10000.0)

        def test_effective_number_large(self):
            counts = [1] * 100
            self.assertAlmostEqual(effective_number(counts), 100.0)
            self.assertAlmostEqual(hhi(counts), 100.0)

    unittest.main()
~~~

## 工程思考

HHI 的好处是同时反映参与者数量和份额不均：两家 50/50 的 HHI 是 5000（高度集中），四家 25/25/25/25 是 2500（刚过高集中线），十家均分只有 1000（低集中）。哪怕数量不少，只要有一家占了大头，HHI 也会迅速上升——这正是「别只靠一家」的量化表达。

实践里可以按季度给模型调用量、云资源用量、营收来源算一次 HHI，超过 2500 就制定备选方案或迁移计划。注意 HHI 依赖参与者划分粒度：把同一集团的多条产品线拆开算会低估集中度，按集团合并才准确。`interpret_hhi` 的 1500/2500 阈值来自美国并购审查实践，用在自己的场景里可以按风险偏好调整。

## 升级方向

可以支持按时间段追踪 HHI 变化趋势、与「前 N 大占比（CRn）」一起报告、对多维度（供应商 × 区域）做交叉集中度分析、生成告警阈值配置，以及把 `effective_number` 接入仪表盘展示。

## 参考资料

- [Wikipedia: Herfindahl–Hirschman index](https://en.wikipedia.org/wiki/Herfindahl%E2%80%93Hirschman_index)
- [U.S. DOJ: Herfindahl-Hirschman Index](https://www.justice.gov/atr/herfindahl-hirschman-index)
- [Wikipedia: Effective number of parties](https://en.wikipedia.org/wiki/Effective_number_of_parties)
- [Python math — Mathematical functions](https://docs.python.org/3/library/math.html)
