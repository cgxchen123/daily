---
title: "金额分摊别用浮点数：Decimal 均分与按权重分配"
date: 2027-03-09
category: python
tags: [python, decimal, money, precision]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 金额分摊别用浮点数：Decimal 均分与按权重分配

## 真实痛点

把 10 元均分给 3 个人，用 `round(10 / 3, 2)` 得到 3.33、3.33、3.33，加起来只有 9.99，少了 1 分钱；`0.1 + 0.2 != 0.3` 的浮点误差在对账时就是事故。财务场景要的是：分项之和**严格等于**总额，舍入规则明确，分到哪一位都有依据。用 `Decimal` 做精确计算，用「最大余数法」分配除不尽的零头：先向下取整到分，再把剩下的分依次给余数最大的项。

## 核心原理

- **`to_money(value, places=2)`**：把输入转成 `Decimal(str(value))`，按 `ROUND_HALF_UP`（四舍五入）量化到指定小数位。
- **`split_evenly(amount, parts)`**：均分。先 `ROUND_DOWN` 算出每份的基准值（如 10.00 / 3 → 3.33），用 `total - base * parts` 得到还剩多少分，再依次把 1 分钱加到前几份上：10.00 分 3 份 → `3.34, 3.33, 3.33`；0.05 分 2 份 → `0.03, 0.02`。
- **`allocate(amount, weights)`**：按权重分配。先算每项的精确份额 `total * weight / weight_sum`，向下取整到分；剩下的分按「余数从大到小、余数相同按下标靠前」的顺序每项加 1 分——这就是最大余数法，保证 `sum(shares) == total` 且分配尽可能均匀。
- 校验：份数必须为正；权重非空、非负、总和为正；金额不能为负，否则抛 `MoneySplitError`。

## 完整可运行代码

保存为 `money_split.py`，要求 Python 3.11+，只使用标准库。测试覆盖 `ROUND_HALF_UP` 舍入、0.05 分 2 份、10.00 分 3 份、单份、零份报错、等权重分配、按权重分配、0.10 分 3 份、零权重项、非法权重（空、全零、负值）、多组数据总和守恒、最大余数法、七份分配与负金额报错。

~~~bash
python -m unittest -v money_split
~~~

完整代码如下：

~~~python
"""用 Decimal 分摊金额：按份数或权重分配并保证分项之和等于总额。"""

from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP


class MoneySplitError(ValueError):
    """金额或权重不合法。"""


def to_money(value, places=2):
    quantum = Decimal(1).scaleb(-places)
    return Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP)


def split_evenly(amount, parts, places=2):
    if parts <= 0:
        raise MoneySplitError("parts must be positive")
    total = to_money(amount, places)
    if total < 0:
        raise MoneySplitError("amount must be non-negative")
    quantum = Decimal(1).scaleb(-places)
    base = (total / parts).quantize(quantum, rounding=ROUND_DOWN)
    remainder = total - base * parts
    units = int((remainder / quantum).to_integral_value())
    shares = [base] * parts
    for index in range(units):
        shares[index] += quantum
    return shares


def allocate(amount, weights, places=2):
    if not weights or any(weight < 0 for weight in weights):
        raise MoneySplitError("weights must be non-empty and non-negative")
    weight_sum = sum(weights)
    if weight_sum <= 0:
        raise MoneySplitError("weights must sum to a positive value")
    total = to_money(amount, places)
    if total < 0:
        raise MoneySplitError("amount must be non-negative")
    quantum = Decimal(1).scaleb(-places)
    raw = [total * Decimal(weight) / weight_sum for weight in weights]
    floored = [value.quantize(quantum, rounding=ROUND_DOWN) for value in raw]
    units = int(((total - sum(floored)) / quantum).to_integral_value())
    remainders = [value - floor for value, floor in zip(raw, floored)]
    order = sorted(range(len(weights)), key=lambda index: (-remainders[index], index))
    shares = list(floored)
    for index in order[:units]:
        shares[index] += quantum
    return shares


if __name__ == "__main__":
    import unittest
    from decimal import Decimal

    class MoneySplitTest(unittest.TestCase):
        def test_to_money_rounds_half_up(self):
            self.assertEqual(to_money("1.005"), Decimal("1.01"))
            self.assertEqual(to_money(2), Decimal("2.00"))

        def test_split_evenly_five_cents_in_two(self):
            self.assertEqual(split_evenly("0.05", 2), [Decimal("0.03"), Decimal("0.02")])

        def test_split_evenly_ten_in_three(self):
            self.assertEqual(
                split_evenly("10.00", 3),
                [Decimal("3.34"), Decimal("3.33"), Decimal("3.33")],
            )

        def test_split_evenly_single_part(self):
            self.assertEqual(split_evenly("0.01", 1), [Decimal("0.01")])

        def test_split_evenly_rejects_zero_parts(self):
            with self.assertRaises(MoneySplitError):
                split_evenly("1.00", 0)

        def test_allocate_equal_weights(self):
            self.assertEqual(
                allocate("100.00", [1, 1, 1]),
                [Decimal("33.34"), Decimal("33.33"), Decimal("33.33")],
            )

        def test_allocate_weighted(self):
            self.assertEqual(
                allocate("10.00", [1, 2, 1]),
                [Decimal("2.50"), Decimal("5.00"), Decimal("2.50")],
            )

        def test_allocate_ten_cents_in_three(self):
            shares = allocate("0.10", [1, 1, 1])
            self.assertEqual(shares, [Decimal("0.04"), Decimal("0.03"), Decimal("0.03")])

        def test_allocate_zero_weight_gets_zero(self):
            self.assertEqual(allocate("10.00", [1, 0]), [Decimal("10.00"), Decimal("0.00")])

        def test_allocate_rejects_bad_weights(self):
            for weights in ([], [0, 0], [1, -1]):
                with self.assertRaises(MoneySplitError):
                    allocate("1.00", weights)

        def test_allocate_sums_back_to_total(self):
            cases = [("1.00", [1, 1, 1, 1, 1, 1, 1]), ("0.99", [5, 3, 2]), ("123.45", [7, 11, 13])]
            for amount, weights in cases:
                self.assertEqual(sum(allocate(amount, weights)), Decimal(amount))

        def test_allocate_largest_remainder_wins(self):
            self.assertEqual(allocate("1.00", [2, 1]), [Decimal("0.67"), Decimal("0.33")])

        def test_allocate_seven_way_split(self):
            shares = allocate("1.00", [1] * 7)
            self.assertEqual(sum(shares), Decimal("1.00"))
            self.assertEqual(shares[:2], [Decimal("0.15"), Decimal("0.15")])

        def test_negative_amount_rejected(self):
            with self.assertRaises(MoneySplitError):
                split_evenly("-1.00", 2)
            with self.assertRaises(MoneySplitError):
                allocate("-1.00", [1, 1])

    unittest.main()
~~~

## 工程思考

浮点数不是不能用，而是不能用来表示金额：`Decimal("0.1") + Decimal("0.2") == Decimal("0.3")` 是精确的，而 `0.1 + 0.2` 是 `0.30000000000000004`。构造 `Decimal` 时用字符串（`Decimal("1.005")`）而不是浮点数，否则 `Decimal(1.005)` 会把浮点误差原样带进去。`ROUND_HALF_UP` 是常见的财务舍入；银行家舍入（`ROUND_HALF_EVEN`）在统计上更无偏，但对账时和用户预期不一致，要按业务约定选。

最大余数法只保证「每项与精确值的偏差小于 1 个最小单位」和「总和守恒」，不保证每项都按同一个方向舍入——这正是分摊想要的性质。注意负金额（退款）不能直接套用这套逻辑，应该先分摊绝对值再加负号，或者单独实现借项分摊。

## 升级方向

可以支持多币种的小数位（日元 0 位、美元 2 位）、负金额分摊、按比例分摊税费、把结果格式化成带千分位的字符串，以及与发票系统的对账检查。

## 参考资料

- [Python decimal — Decimal fixed point and floating point arithmetic](https://docs.python.org/3/library/decimal.html)
- [Python Tutorial: Floating-Point Arithmetic](https://docs.python.org/3/tutorial/floatingpoint.html)
- [General Decimal Arithmetic Specification](https://speleotrove.com/decimal/)
- [PEP 327 – Decimal Data Type](https://peps.python.org/pep-0327/)
