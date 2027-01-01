---
title: "两个排名有多一致：Kendall's tau-b 与并列处理"
date: 2027-03-15
category: trends
tags: [trends, statistics, ranking, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 两个排名有多一致：Kendall's tau-b 与并列处理

## 真实痛点

评审模型给 20 个回答排了名，人工基准也排了名，怎么量化「两个排名有多一致」？看前几名是否重合（重叠率）会丢掉中间顺序；算 Pearson 相关系数对异常值敏感、还假设线性关系。Kendall's tau 直接看**配对**：两个排名里同向的配对多还是反向的多，取值 -1（完全相反）到 +1（完全一致），直观且对异常值稳健。有并列名次时用 tau-b 版本修正分母，避免并列把一致性算高。

## 核心原理

- **配对比较**：对每一对条目 `(i, j)`，比较 `xs[i] - xs[j]` 与 `ys[i] - ys[j]` 的符号：
  - 符号相同 → 一致配对 `C`；符号相反 → 不一致配对 `D`；
  - 在 x 上并列但 y 上不并列 → `T_x`；在 y 上并列但 x 上不并列 → `T_y`；
  - 两边都并列 → 跳过（不计入任何一方）。
- **tau-b 公式**：`τ = (C - D) / sqrt((C + D + T_x) * (C + D + T_y))`；没有并列时退化为 `(C - D) / (C + D)`。
- **`kendall_tau(xs, ys)`**：输入两个等长序列（可以是分数或名次，只比较大小），长度不一致或少于 2 项抛 `ValueError`；分母为 0（一方完全常量、所有值相同）时 tau 无定义，也抛 `ValueError`。
- 复杂度 O(n²)，几十到几千个条目足够用；单调变换不改变结果（分数换成排名不影响 tau）。

## 完整可运行代码

保存为 `kendall_tau.py`，要求 Python 3.11+，只使用标准库。测试覆盖长度不一致、少于两项、完全一致、完全相反、一次交换、x 并列的 tau-b、双向并列的 tau-b、全并列抛错、常量排名抛错、对称性、取值范围，以及单调变换不变性。

~~~bash
python -m unittest -v kendall_tau
~~~

完整代码如下：

~~~python
"""计算 Kendall's tau-b：衡量两个排名的一致性（支持并列）。"""


def _sign(value):
    return (value > 0) - (value < 0)


def kendall_tau(xs, ys):
    if len(xs) != len(ys):
        raise ValueError("xs and ys must have the same length")
    n = len(xs)
    if n < 2:
        raise ValueError("need at least two items")
    concordant = discordant = ties_x = ties_y = 0
    for i in range(n):
        for j in range(i + 1, n):
            sx = _sign(xs[i] - xs[j])
            sy = _sign(ys[i] - ys[j])
            if sx == 0 and sy == 0:
                continue
            if sx == 0:
                ties_x += 1
            elif sy == 0:
                ties_y += 1
            elif sx == sy:
                concordant += 1
            else:
                discordant += 1
    denominator = ((concordant + discordant + ties_x) * (concordant + discordant + ties_y)) ** 0.5
    if denominator == 0:
        raise ValueError("tau is undefined when one ranking is constant")
    return (concordant - discordant) / denominator


if __name__ == "__main__":
    import unittest

    class KendallTauTest(unittest.TestCase):
        def test_mismatched_lengths_raise(self):
            with self.assertRaises(ValueError):
                kendall_tau([1, 2], [1, 2, 3])

        def test_too_few_items_raise(self):
            with self.assertRaises(ValueError):
                kendall_tau([1], [1])

        def test_identical_rankings(self):
            self.assertAlmostEqual(kendall_tau([1, 2, 3], [1, 2, 3]), 1.0)

        def test_reversed_rankings(self):
            self.assertAlmostEqual(kendall_tau([1, 2, 3], [3, 2, 1]), -1.0)

        def test_one_swap(self):
            self.assertAlmostEqual(kendall_tau([1, 2, 3, 4], [1, 2, 4, 3]), 4 / 6)

        def test_tau_b_with_x_ties(self):
            self.assertAlmostEqual(kendall_tau([1, 1, 2], [1, 2, 3]), 2 / (6 ** 0.5))

        def test_tau_b_with_both_ties(self):
            self.assertAlmostEqual(kendall_tau([1, 1, 2, 2], [1, 2, 2, 3]), 3 / (20 ** 0.5))

        def test_all_tied_raises(self):
            with self.assertRaises(ValueError):
                kendall_tau([1, 1, 1], [1, 1, 1])

        def test_constant_ranking_raises(self):
            with self.assertRaises(ValueError):
                kendall_tau([1, 1, 1], [1, 2, 3])

        def test_symmetry(self):
            xs = [1, 3, 2, 4, 5]
            ys = [2, 1, 3, 5, 4]
            self.assertAlmostEqual(kendall_tau(xs, ys), kendall_tau(ys, xs))

        def test_result_within_bounds(self):
            value = kendall_tau([5, 3, 4, 1, 2], [2, 1, 4, 5, 3])
            self.assertLessEqual(value, 1.0)
            self.assertGreaterEqual(value, -1.0)

        def test_monotonic_transform_preserves_tau(self):
            xs = [3, 1, 4, 2]
            ys = [30, 10, 40, 20]
            self.assertAlmostEqual(kendall_tau(xs, ys), 1.0)

    unittest.main()
~~~

## 工程思考

tau-b 是带并列时的默认选择；如果并列很多、想按「并列也算一半一致」处理，可以看 tau-c 或 Goodman-Kruskal gamma。统计显著性可以用 SciPy 的 `kendalltau` 拿到 p 值，或者用 bootstrap 重采样估计置信区间（前面写过 bootstrap CI）。LLM 评审场景里，tau 适合回答「评审排名和人工排名整体方向是否一致」，但不告诉你「哪几个条目分歧最大」——后者可以逐条算「与多少其他条目的相对顺序不一致」来定位。

注意 tau 对「把第一名换到第二名」和「把倒数第一换到倒数第二」权重相同——它只看配对，不看名次差距；如果关心头部排名，可以只用前 k 名计算 tau，或使用加权版本。

## 升级方向

可以加 p 值（渐近正态近似）、bootstrap 置信区间、只取前 k 名的加权 tau、输出分歧最大的条目，以及和 Spearman 相关系数的对比。

## 参考资料

- [Kendall, M. G. (1938): A New Measure of Rank Correlation](https://doi.org/10.1093/biomet/30.1-2.81)
- [Wikipedia: Kendall rank correlation coefficient](https://en.wikipedia.org/wiki/Kendall_rank_correlation_coefficient)
- [SciPy: scipy.stats.kendalltau](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.kendalltau.html)
- [Wikipedia: Spearman's rank correlation coefficient](https://en.wikipedia.org/wiki/Spearman%27s_rank_correlation_coefficient)
