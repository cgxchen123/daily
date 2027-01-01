---
title: "两模型评分差异显著吗：置换检验与 p 值"
date: 2027-03-29
category: trends
tags: [trends, statistics, hypothesis-testing, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 两模型评分差异显著吗：置换检验与 p 值

## 真实痛点

模型 A 在 20 条评测样本上平均 4.2 分，模型 B 平均 3.9 分——这 0.3 分的差距是真差异还是抽样噪声？看平均分直接下结论，常常把随机波动当成了改进。置换检验（permutation test）不需要假设正态分布：把两组分数合并，随机打乱后重新分组，看「均值差至少和观测值一样大」的比例有多少，这个比例就是 p 值。实现简单、对小样本友好，适合评测分数、延迟、点击率这类不确定分布的数据。

## 核心原理

- **观测统计量**：`observed = |mean(a) - mean(b)|`，即两组均值差的绝对值。
- **置换分布**：把 `a` 和 `b` 合并成一个列表，每次用固定种子的随机数生成器打乱，取前 `len(a)` 个当第一组、其余当第二组，计算打乱后的均值差绝对值；重复 `iterations` 次。
- **p 值**：`(extreme + 1) / (iterations + 1)`，其中 `extreme` 是打乱后差值 ≥ 观测差值的次数——分子分母各加 1 保证 p 值永不为 0（Phipson & Smyth 的建议），也避免「2000 次没出现就算 p=0」的假精确。
- **`permutation_test(a, b, iterations=2000, seed=0)`**：每组至少 2 个值、`iterations >= 1`，否则抛 `PermutationError`；返回 `{"observed", "p_value", "iterations"}`；`seed` 固定时结果可复现。

## 完整可运行代码

保存为 `permutation_test.py`，要求 Python 3.11+，只使用标准库。测试覆盖样本不足、零迭代抛错、相同样本 p 值为 1、明显差异显著、相似分布不显著、种子确定性、p 值范围、观测差值、不等样本量、负数与浮点值，以及迭代次数增加后结果稳定。

~~~bash
python -m unittest -v permutation_test
~~~

完整代码如下：

~~~python
"""两样本置换检验：用重排标签估计均值差的显著性。"""

import random


class PermutationError(ValueError):
    """输入不合法。"""


def mean(values):
    return sum(values) / len(values)


def permutation_test(a, b, iterations=2000, seed=0):
    if len(a) < 2 or len(b) < 2:
        raise PermutationError("each sample needs at least two values")
    if iterations < 1:
        raise PermutationError("iterations must be positive")
    observed = abs(mean(a) - mean(b))
    combined = list(a) + list(b)
    n_a = len(a)
    rng = random.Random(seed)
    extreme = 0
    for _ in range(iterations):
        rng.shuffle(combined)
        diff = abs(mean(combined[:n_a]) - mean(combined[n_a:]))
        if diff >= observed:
            extreme += 1
    p_value = (extreme + 1) / (iterations + 1)
    return {"observed": observed, "p_value": p_value, "iterations": iterations}


if __name__ == "__main__":
    import unittest

    class PermutationTestTest(unittest.TestCase):
        def test_small_sample_raises(self):
            with self.assertRaises(PermutationError):
                permutation_test([1], [2, 3])

        def test_zero_iterations_raises(self):
            with self.assertRaises(PermutationError):
                permutation_test([1, 2], [3, 4], iterations=0)

        def test_identical_samples_have_p_one(self):
            result = permutation_test([1, 2, 3], [1, 2, 3], iterations=200, seed=1)
            self.assertEqual(result["observed"], 0.0)
            self.assertEqual(result["p_value"], 1.0)

        def test_clear_difference_is_significant(self):
            result = permutation_test([10, 11, 12, 13, 14], [1, 2, 3, 4, 5], iterations=1000, seed=2)
            self.assertLess(result["p_value"], 0.05)

        def test_similar_samples_are_not_significant(self):
            result = permutation_test([1, 2, 3, 4, 5], [2, 3, 4, 5, 6], iterations=1000, seed=3)
            self.assertGreater(result["p_value"], 0.05)

        def test_seed_is_deterministic(self):
            first = permutation_test([1, 2, 3, 4], [2, 4, 6, 8], iterations=500, seed=7)
            second = permutation_test([1, 2, 3, 4], [2, 4, 6, 8], iterations=500, seed=7)
            self.assertEqual(first, second)

        def test_p_value_within_bounds(self):
            result = permutation_test([1, 2, 3, 4], [5, 6, 7, 8], iterations=300, seed=0)
            self.assertGreater(result["p_value"], 0.0)
            self.assertLessEqual(result["p_value"], 1.0)

        def test_observed_is_absolute_mean_difference(self):
            result = permutation_test([1, 2, 3], [6, 7, 8], iterations=100, seed=0)
            self.assertAlmostEqual(result["observed"], 5.0)

        def test_unequal_sample_sizes(self):
            result = permutation_test([1, 2, 3, 4, 5], [6, 7, 8], iterations=500, seed=4)
            self.assertEqual(result["iterations"], 500)
            self.assertLess(result["p_value"], 0.1)

        def test_negative_and_float_values(self):
            result = permutation_test([-1.5, -0.5, 0.0], [-10.0, -9.0, -8.0], iterations=500, seed=5)
            self.assertAlmostEqual(result["observed"], 25 / 3)
            self.assertLess(result["p_value"], 0.2)

        def test_more_iterations_keeps_result_stable(self):
            small = permutation_test([1, 2, 3, 4], [3, 4, 5, 6], iterations=200, seed=9)
            large = permutation_test([1, 2, 3, 4], [3, 4, 5, 6], iterations=2000, seed=9)
            self.assertAlmostEqual(small["p_value"], large["p_value"], delta=0.1)

    unittest.main()
~~~

## 工程思考

置换检验的零假设是「两组来自同一分布」；p < 0.05 只说明「如果两组没有差异，看到这么大差距的概率很低」，不等于差异一定重要——样本量足够大时 0.01 分的差距也能显著。报告结果时应该同时给出效应量（均值差）和置信区间（bootstrap CI 或均值差的区间）。样本很小（每组 3–5 个）时随机置换的 p 值分辨率有限（最小约 `1 / C(n, k)`），应该做精确枚举置换（全排列）而不是随机抽样。

评测场景里两组分数往往来自同一批题目（配对数据），这时应该用**配对**置换检验（对每条样本随机交换 A/B 标签再算平均差），比独立两样本检验更敏感；本实现假设两组独立。`seed` 固定是为了测试可复现，生产报告里可以换多个 seed 确认 p 值稳定。

## 升级方向

可以加配对置换检验、精确枚举版本（样本小的时候）、效应量与置信区间、多组比较的校正（Bonferroni/Holm）、双侧/单侧选项，以及与 SciPy `permutation_test` 的结果对照。

## 参考资料

- [Wikipedia: Permutation test](https://en.wikipedia.org/wiki/Permutation_test)
- [SciPy: scipy.stats.permutation_test](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.permutation_test.html)
- [Phipson, B. & Smyth, G. K. (2010): Permutation P-values Should Never Be Zero](https://doi.org/10.2202/1544-6115.1585)
- [Python random — Generate pseudo-random numbers](https://docs.python.org/3/library/random.html)
