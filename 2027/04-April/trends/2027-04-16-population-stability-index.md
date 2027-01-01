---
title: "分布漂移怎么量化：PSI 群体稳定性指标"
date: 2027-04-16
category: trends
tags: [trends, statistics, drift, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 分布漂移怎么量化：PSI 群体稳定性指标

## 真实痛点

模型上线后，用户行为或输入数据会慢慢变化——训练时的评分分布和线上最近的分布对不上，这就是数据漂移。怎么量化「变了多少」？画直方图人眼看太主观。PSI（Population Stability Index）是风控与模型监控里的标准指标：把基准分布与当前分布按箱统计占比，逐箱算 `(实际占比 - 基准占比) * ln(实际占比 / 基准占比)` 再求和。经验阈值：小于 0.1 稳定，0.1–0.25 有中等变化需要关注，大于 0.25 明显漂移需要排查或重训。

## 核心原理

- **`psi(expected, actual, epsilon=1e-6)`**：
  - 两个列表长度必须相同（每个元素是一个箱的计数）；不能为空；计数不能为负；两边总和必须为正——否则抛 `PsiError`；
  - 先按各自总和归一化成占比（所以 `[1, 1]` 与 `[100, 100]` 的 PSI 为 0）；
  - 每箱占比下限用 `epsilon` 截断，避免 0 占比导致 `ln(0)` 或除零；
  - 累加 `(act_share - exp_share) * ln(act_share / exp_share)`。
- **`interpret_psi(value)`**：`< 0.1` → `stable`；`< 0.25` → `moderate`；否则 `shifted`。
- 公式对交换两个分布是对称的（每一项在 e/a 互换后值不变），结果恒非负。

## 完整可运行代码

保存为 `population_stability_index.py`，要求 Python 3.11+，只使用标准库。测试覆盖相同分布为 0、同比例不同总数为 0、小偏移稳定、大偏移被检出、阈值边界、长度不一致/空列表/总和为零/负计数抛错、零计数箱用 epsilon 处理、结果非负、交换分布对称，以及多箱中等偏移。

~~~bash
python -m unittest -v population_stability_index
~~~

完整代码如下：

~~~python
"""计算 PSI（Population Stability Index）比较两个分布的漂移程度。"""

import math


class PsiError(ValueError):
    """输入不合法。"""


def psi(expected, actual, epsilon=1e-6):
    if len(expected) != len(actual):
        raise PsiError("expected and actual need the same number of bins")
    if not expected:
        raise PsiError("need at least one bin")
    if any(count < 0 for count in expected) or any(count < 0 for count in actual):
        raise PsiError("counts must be non-negative")
    total_expected = sum(expected)
    total_actual = sum(actual)
    if total_expected <= 0 or total_actual <= 0:
        raise PsiError("counts must sum to positive values")
    value = 0.0
    for exp_count, act_count in zip(expected, actual):
        exp_share = max(exp_count / total_expected, epsilon)
        act_share = max(act_count / total_actual, epsilon)
        value += (act_share - exp_share) * math.log(act_share / exp_share)
    return value


def interpret_psi(value):
    if value < 0.1:
        return "stable"
    if value < 0.25:
        return "moderate"
    return "shifted"


if __name__ == "__main__":
    import unittest

    class PsiTest(unittest.TestCase):
        def test_identical_distribution_is_zero(self):
            self.assertAlmostEqual(psi([10, 20, 30, 40], [10, 20, 30, 40]), 0.0)

        def test_same_proportions_different_totals_is_zero(self):
            self.assertAlmostEqual(psi([1, 1], [100, 100]), 0.0)

        def test_small_shift_is_stable(self):
            value = psi([50, 50], [48, 52])
            self.assertLess(value, 0.1)
            self.assertEqual(interpret_psi(value), "stable")

        def test_large_shift_is_detected(self):
            value = psi([50, 50], [10, 90])
            self.assertGreater(value, 0.25)
            self.assertEqual(interpret_psi(value), "shifted")

        def test_interpret_boundaries(self):
            self.assertEqual(interpret_psi(0.05), "stable")
            self.assertEqual(interpret_psi(0.1), "moderate")
            self.assertEqual(interpret_psi(0.249), "moderate")
            self.assertEqual(interpret_psi(0.25), "shifted")

        def test_mismatched_lengths_raise(self):
            with self.assertRaises(PsiError):
                psi([1, 2], [1, 2, 3])

        def test_empty_bins_raise(self):
            with self.assertRaises(PsiError):
                psi([], [])

        def test_zero_totals_raise(self):
            with self.assertRaises(PsiError):
                psi([0, 0], [1, 1])
            with self.assertRaises(PsiError):
                psi([1, 1], [0, 0])

        def test_negative_counts_raise(self):
            with self.assertRaises(PsiError):
                psi([10, -5], [5, 5])

        def test_zero_bins_handled_with_epsilon(self):
            self.assertAlmostEqual(psi([100, 0], [100, 0]), 0.0)

        def test_non_negative_result(self):
            self.assertGreaterEqual(psi([90, 10], [10, 90]), 0.0)

        def test_symmetric_swapping_distributions(self):
            forward = psi([90, 10], [10, 90])
            backward = psi([10, 90], [90, 10])
            self.assertAlmostEqual(forward, backward)

        def test_multi_bin_moderate_shift(self):
            value = psi([40, 30, 20, 10], [30, 30, 25, 15])
            self.assertGreater(value, 0.0)
            self.assertLess(value, 0.25)

    unittest.main()
~~~

## 工程思考

PSI 与 KL 散度形式相近：`Σ (p - q) ln(p/q)` 对两个分布对称，且 `p - q` 的加权让它在两个方向上都非负；KL 散度 `Σ p ln(p/q)` 不对称。PSI 依赖**分箱**：数值特征按基准数据的分位数分箱（如 10 箱），类别特征按类别分箱；分箱边界应该固定在基准上，不能每次重算，否则漂移会被抹平。样本量太小时每箱计数波动大，PSI 会虚高——通常要求每箱至少几十个样本。

监控实践里对每个特征算 PSI，超过阈值告警；也可以对模型输出分数算 PSI 看整体漂移。PSI 只告诉你「分布变了」，不告诉你「变好还是变坏」——模型效果监控还要看准确率/召回率等指标（以及标签延迟场景下的代理指标）。

## 升级方向

可以加按分位数自动分箱、类别特征分箱、每箱最小样本量检查、按特征批量监控与告警、与 KL 散度/KS 检验的对比，以及输出各箱贡献定位漂移来源。

## 参考资料

- [Wikipedia: Population stability index](https://en.wikipedia.org/wiki/Population_stability_index)
- [Wikipedia: Kullback–Leibler divergence](https://en.wikipedia.org/wiki/Kullback%E2%80%93Leibler_divergence)
- [Python math — Mathematical functions](https://docs.python.org/3/library/math.html)
- [SciPy: scipy.stats.entropy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.entropy.html)
