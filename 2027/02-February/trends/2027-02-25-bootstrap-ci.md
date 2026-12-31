---
title: "100 条样本涨了 2 分算不算提升：bootstrap 置信区间"
date: 2027-02-25
category: trends
tags: [trends, evaluation, statistics, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 100 条样本涨了 2 分算不算提升：bootstrap 置信区间

## 真实痛点

评测集只有 100 条样本，改了提示词后准确率从 78% 变成 80%，这 2 分是真实提升还是随机波动？只看均值很容易被小样本噪声骗到：换一批样本、或者模型输出稍微随机一点，分数就会上下浮动几个点。统计上可以给分数算一个置信区间——如果 95% 区间是 [0.70, 0.86]，那 78% 和 80% 的差别完全在噪声范围内。Bootstrap（自助法）不需要假设分布，只要对样本反复有放回重采样就能算出区间，特别适合准确率、nDCG 这类评测指标。

## 核心原理

- **`bootstrap_ci(scores, confidence=0.95, iterations=1000, seed=42)`**：
  - 用 `random.Random(seed)` 独立随机数生成器保证可复现；
  - 每次迭代从 `n` 条分数中有放回地抽 `n` 次（`rng.randrange(n)`），算一个重采样均值；
  - 重复 `iterations` 次后排序，取 `alpha = (1 - confidence) / 2` 与 `1 - alpha` 分位点作为区间上下界（`_percentile` 用线性插值）；
  - 返回 `{"mean", "low", "high", "iterations"}`；空分数或 `confidence` 不在 `(0, 1)` 抛 `ValueError`。
- **`paired_bootstrap(baseline, candidate, confidence=0.95, iterations=1000, seed=42)`**：配对比较——对每条样本算 `candidate - baseline` 的差值，对差值做同样的 bootstrap 得到差值均值的置信区间；区间不包含 0（`low > 0` 或 `high < 0`）则 `significant: True`，说明提升/下降在统计上站得住。长度不一致或空列表抛 `ValueError`。

## 完整可运行代码

保存为 `bootstrap_ci.py`，要求 Python 3.11+，只使用标准库。测试覆盖区间包含均值、全相同分数、可复现、更高置信度区间更宽、非法输入、配对显著提升、无差异、混合差异不显著、长度不一致、空列表、连续分数与迭代次数透传。

~~~bash
python -m unittest -v bootstrap_ci
~~~

完整代码如下：

~~~python
"""小样本评测结果不稳：用 bootstrap 重采样给分数算置信区间与配对差异区间。"""

import random


def _percentile(sorted_values, fraction):
    position = fraction * (len(sorted_values) - 1)
    lower = int(position)
    upper = min(lower + 1, len(sorted_values) - 1)
    weight = position - lower
    return sorted_values[lower] * (1 - weight) + sorted_values[upper] * weight


def bootstrap_ci(scores, confidence=0.95, iterations=1000, seed=42):
    scores = list(scores)
    if not scores:
        raise ValueError("scores must not be empty")
    if not (0 < confidence < 1):
        raise ValueError("confidence must be between 0 and 1")
    rng = random.Random(seed)
    means = []
    n = len(scores)
    for _ in range(iterations):
        total = 0.0
        for _ in range(n):
            total += scores[rng.randrange(n)]
        means.append(total / n)
    means.sort()
    alpha = (1 - confidence) / 2
    return {
        "mean": sum(scores) / n,
        "low": _percentile(means, alpha),
        "high": _percentile(means, 1 - alpha),
        "iterations": iterations,
    }


def paired_bootstrap(baseline, candidate, confidence=0.95, iterations=1000, seed=42):
    baseline = list(baseline)
    candidate = list(candidate)
    if len(baseline) != len(candidate):
        raise ValueError("baseline and candidate must have the same length")
    if not baseline:
        raise ValueError("samples must not be empty")
    diffs = [c - b for b, c in zip(baseline, candidate)]
    result = bootstrap_ci(diffs, confidence=confidence, iterations=iterations, seed=seed)
    result["significant"] = result["low"] > 0 or result["high"] < 0
    return result


if __name__ == "__main__":
    import unittest

    class BootstrapCiTest(unittest.TestCase):
        def test_bootstrap_ci_bounds_contain_mean(self):
            scores = [1, 0, 1, 1, 0, 1, 0, 1, 1, 0]
            result = bootstrap_ci(scores, iterations=500)
            self.assertAlmostEqual(result["mean"], 0.6)
            self.assertLessEqual(result["low"], result["mean"])
            self.assertGreaterEqual(result["high"], result["mean"])

        def test_bootstrap_ci_all_same_scores(self):
            result = bootstrap_ci([1, 1, 1], iterations=200)
            self.assertEqual((result["low"], result["high"]), (1.0, 1.0))

        def test_bootstrap_ci_reproducible(self):
            scores = [0.2, 0.9, 0.5, 0.7, 0.1]
            first = bootstrap_ci(scores, seed=7)
            second = bootstrap_ci(scores, seed=7)
            self.assertEqual(first, second)

        def test_bootstrap_ci_confidence_wider(self):
            scores = [1, 0, 1, 1, 0, 1, 0, 1, 1, 0]
            narrow = bootstrap_ci(scores, confidence=0.80, iterations=500)
            wide = bootstrap_ci(scores, confidence=0.99, iterations=500)
            self.assertGreaterEqual(wide["high"] - wide["low"], narrow["high"] - narrow["low"])

        def test_bootstrap_ci_invalid_inputs(self):
            with self.assertRaises(ValueError):
                bootstrap_ci([])
            with self.assertRaises(ValueError):
                bootstrap_ci([1, 0], confidence=0)
            with self.assertRaises(ValueError):
                bootstrap_ci([1, 0], confidence=1)

        def test_paired_bootstrap_significant_improvement(self):
            baseline = [0, 0, 0, 0, 0, 0]
            candidate = [1, 1, 1, 1, 1, 1]
            result = paired_bootstrap(baseline, candidate, iterations=300)
            self.assertTrue(result["significant"])
            self.assertEqual(result["low"], 1.0)

        def test_paired_bootstrap_no_difference(self):
            scores = [1, 0, 1, 0, 1]
            result = paired_bootstrap(scores, scores, iterations=300)
            self.assertFalse(result["significant"])
            self.assertEqual((result["low"], result["high"]), (0.0, 0.0))

        def test_paired_bootstrap_mixed_not_significant(self):
            baseline = [1, 0, 1, 0, 1, 0, 1, 0]
            candidate = [1, 0, 1, 0, 0, 1, 0, 1]
            result = paired_bootstrap(baseline, candidate, iterations=500)
            self.assertFalse(result["significant"])
            self.assertLessEqual(result["low"], 0)
            self.assertGreaterEqual(result["high"], 0)

        def test_paired_bootstrap_length_mismatch(self):
            with self.assertRaises(ValueError):
                paired_bootstrap([1, 0], [1])

        def test_paired_bootstrap_empty(self):
            with self.assertRaises(ValueError):
                paired_bootstrap([], [])

        def test_bootstrap_ci_with_continuous_scores(self):
            scores = [0.25, 0.5, 0.75, 1.0]
            result = bootstrap_ci(scores, iterations=400)
            self.assertAlmostEqual(result["mean"], 0.625)
            self.assertLessEqual(result["low"], 0.625)
            self.assertGreaterEqual(result["high"], 0.625)

        def test_bootstrap_ci_returns_iterations(self):
            result = bootstrap_ci([1, 0, 1], iterations=123)
            self.assertEqual(result["iterations"], 123)

    unittest.main()
~~~

## 工程思考

Bootstrap 的假设是「样本能代表总体」：评测集本身如果偏向简单题，置信区间再窄也说明不了真实场景的效果。另外 `iterations` 取 1000 通常够用，追求稳定可以到 5000；`seed` 固定后结果可复现，但换 seed 区间会略有不同，报告里最好注明。小样本（比如 20 条）时区间会很宽，这本身就是有价值的信号——提醒你别在小评测集上做微调决策。

配对 bootstrap 比两组独立 bootstrap 更灵敏，因为同一条样本上的两个模型输出共享难度差异，做差能消掉这部分方差。报告评测结果时建议同时给出均值、置信区间与样本数，而不是只写一个「提升了 2%」。bootstrap 只回答「差异是否可能由抽样噪声造成」，不回答「提升是否有实际意义」——0.5 分的提升统计显著，业务上可能并不值得上线。

## 升级方向

可以加 BCa 校正区间、按类别分层 bootstrap、输出区间图、对比多次运行结果，以及结合配对检验（McNemar）给出 p 值。

## 参考资料

- [Wikipedia: Bootstrapping (statistics)](https://en.wikipedia.org/wiki/Bootstrapping_(statistics))
- [scipy.stats.bootstrap](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.bootstrap.html)
- [Python random](https://docs.python.org/3/library/random.html)
- [Wikipedia: Percentile](https://en.wikipedia.org/wiki/Percentile)
