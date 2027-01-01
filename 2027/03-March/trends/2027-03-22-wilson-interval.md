---
title: "二项比例的置信区间：Wilson 公式与小样本"
date: 2027-03-22
category: trends
tags: [trends, statistics, confidence-interval, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 二项比例的置信区间：Wilson 公式与小样本

## 真实痛点

评测集只有 10 条，模型通过了 10 条，通过率写 100% 还是 90%？点击率 50/100 和 5/10 都是 50%，但可信程度完全不同。用正态近似 `p ± z * sqrt(p(1-p)/n)` 在 p 接近 0 或 1 时会给出负数或超过 1 的区间，小样本下还很窄——比如 0/10 的通过率，正态近似算出区间是 0±0，看起来「确定是 0」，实际上 95% 置信上限约 0.28。Wilson 区间是二项比例的解析解，在边界和小样本下都表现良好。

## 核心原理

- **`wilson_interval(successes, trials, z=1.96)`**：
  - 校验 `trials > 0`、`0 <= successes <= trials`、`z > 0`，否则抛 `IntervalError`；
  - `p = successes / trials`，`z² = z * z`；
  - 分母 `1 + z² / n`；中心 `(p + z²/(2n)) / 分母`；半宽 `z * sqrt((p(1-p) + z²/(4n)) / n) / 分母`；
  - 区间 `[max(0, 中心 - 半宽), min(1, 中心 + 半宽)]`，返回 `{"low", "high", "center", "margin"}`。
- `z=1.96` 对应约 95% 置信水平，`z=2.576` 对应 99%；样本量越大区间越窄，比例越靠近 0.5 区间越宽；`0/n` 时下界为 0、上界仍大于 0，`n/n` 时上界为 1、下界小于 1——不会出现「零宽度」的假确定。

## 完整可运行代码

保存为 `wilson_interval.py`，要求 Python 3.11+，只使用标准库。测试覆盖 50/100 的区间数值、0/10 与 10/10 的边界、非法 trials/successes/z、更宽的 z 给出更宽的区间、区间始终包含样本比例、不超出 [0,1]、小样本区间更宽，以及半宽为正。

~~~bash
python -m unittest -v wilson_interval
~~~

完整代码如下：

~~~python
"""计算二项比例的 Wilson 置信区间。"""

import math


class IntervalError(ValueError):
    """输入不合法。"""


def wilson_interval(successes, trials, z=1.96):
    if trials <= 0:
        raise IntervalError("trials must be positive")
    if successes < 0 or successes > trials:
        raise IntervalError("successes must be between 0 and trials")
    if z <= 0:
        raise IntervalError("z must be positive")
    p = successes / trials
    z2 = z * z
    denominator = 1 + z2 / trials
    center = (p + z2 / (2 * trials)) / denominator
    margin = (z * math.sqrt((p * (1 - p) + z2 / (4 * trials)) / trials)) / denominator
    low = max(0.0, center - margin)
    high = min(1.0, center + margin)
    return {"low": low, "high": high, "center": center, "margin": margin}


if __name__ == "__main__":
    import unittest

    class WilsonIntervalTest(unittest.TestCase):
        def test_half_of_hundred(self):
            result = wilson_interval(50, 100)
            self.assertAlmostEqual(result["low"], 0.4038, places=3)
            self.assertAlmostEqual(result["high"], 0.5962, places=3)

        def test_zero_successes_low_is_zero(self):
            result = wilson_interval(0, 10)
            self.assertEqual(result["low"], 0.0)
            self.assertGreater(result["high"], 0.0)
            self.assertLess(result["high"], 0.3)

        def test_all_successes_high_is_one(self):
            result = wilson_interval(10, 10)
            self.assertEqual(result["high"], 1.0)
            self.assertLess(result["low"], 1.0)
            self.assertGreater(result["low"], 0.7)

        def test_invalid_trials_raise(self):
            with self.assertRaises(IntervalError):
                wilson_interval(0, 0)

        def test_invalid_successes_raise(self):
            with self.assertRaises(IntervalError):
                wilson_interval(-1, 10)
            with self.assertRaises(IntervalError):
                wilson_interval(11, 10)

        def test_invalid_z_raises(self):
            with self.assertRaises(IntervalError):
                wilson_interval(1, 10, z=0)

        def test_wider_z_gives_wider_interval(self):
            narrow = wilson_interval(50, 100, z=1.96)
            wide = wilson_interval(50, 100, z=2.576)
            self.assertGreater(narrow["low"], wide["low"])
            self.assertLess(narrow["high"], wide["high"])

        def test_interval_contains_proportion(self):
            for successes, trials in ((1, 10), (3, 7), (99, 100), (0, 5), (5, 5)):
                result = wilson_interval(successes, trials)
                p = successes / trials
                self.assertLessEqual(result["low"], p)
                self.assertGreaterEqual(result["high"], p)

        def test_interval_within_unit_range(self):
            for successes, trials in ((0, 3), (3, 3), (1, 2)):
                result = wilson_interval(successes, trials)
                self.assertGreaterEqual(result["low"], 0.0)
                self.assertLessEqual(result["high"], 1.0)

        def test_small_sample_is_wider(self):
            small = wilson_interval(5, 10)
            large = wilson_interval(50, 100)
            self.assertGreater(small["high"] - small["low"], large["high"] - large["low"])

        def test_margin_positive(self):
            self.assertGreater(wilson_interval(5, 10)["margin"], 0.0)

    unittest.main()
~~~

## 工程思考

Wilson 区间（也叫 Wilson score interval）比正态近似（Wald 区间）更适合小样本和极端比例；另一种常见选择是 Clopper-Pearson 精确区间，更保守（区间更宽）。报告比例型指标时应该同时给出样本量或置信区间：「通过率 100%（10/10，95% CI 72%–100%）」比「通过率 100%」诚实得多。评测场景里，两个模型 50/100 与 55/100 的区间大幅重叠，就不能说后者更好——需要配对检验（前面写过 bootstrap CI 与配对检验）。

`z` 值来自标准正态分布的分位数，1.96 是 97.5% 分位点（双侧 95%）；不要用它去做多组比较（多重比较要校正，如 Bonferroni 把 α 除以比较次数，对应更大的 z）。

## 升级方向

可以加 Clopper-Pearson 精确区间做对照、双比例差异的置信区间、多重比较校正、根据目标误差范围计算所需样本量，以及与 SciPy/statsmodels 的结果核对。

## 参考资料

- [Wilson, E. B. (1927): Probable Inference, the Law of Succession, and Statistical Inference](https://doi.org/10.1080/01621459.1927.10502953)
- [Wikipedia: Binomial proportion confidence interval](https://en.wikipedia.org/wiki/Binomial_proportion_confidence_interval)
- [statsmodels: proportion_confint](https://www.statsmodels.org/stable/generated/statsmodels.stats.proportion.proportion_confint.html)
- [SciPy: scipy.stats.binomtest](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.binomtest.html)
