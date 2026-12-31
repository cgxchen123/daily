---
title: "评测分数差 2% 别急着换模型：用置信区间与配对检验判断差异是否可信"
date: 2026-11-29
category: trends
tags: [trends, evaluation, statistics, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 评测分数差 2% 别急着换模型：用置信区间与配对检验判断差异是否可信

> 补档说明：本文归档日期为 2026-11-29；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

评测集 100 道题，模型 A 答对 95 题，模型 B 答对 92 题。直觉上 A 更好，但差的 3 题可能只是换一批题就反过来。只报一个百分比，既看不出这个分数的波动范围，也说不清两个模型的差距是不是噪声；于是团队可能因为 1%～2% 的波动就换模型、改提示词，甚至把随机差异当成优化成果。

统计上要回答两个问题：**单个分数有多不确定**，以及**两个模型在同一批题上的差异是否显著**。前者用 Wilson 置信区间（比例接近 0 或 1、样本量小时比正态近似更稳），后者用配对样本的 McNemar 精确检验——只看“A 对 B 错”和“B 对 A 错”的题，因为两道都对的题对区分模型没有帮助。

## 核心原理

- **Wilson 区间**：给定通过数 `passed` 和总数 `total`，`wilson_interval()` 返回 95% 置信下的 `[low, high]`。它把样本量考虑进去：`0/10` 的区间约为 `[0, 0.278]`，而不是荒谬的 `[0, 0]`；样本越多区间越窄。
- **McNemar 精确检验**：对同一批题，统计两个不一致格子的数量 `a_only`（A 对 B 错）和 `b_only`（B 对 A 错）。原假设是两者各占一半，在 `n = a_only + b_only` 次不一致中，较小一方出现的次数服从 `Binomial(n, 0.5)`；把 `k <= min(a_only, b_only)` 的尾部概率乘以 2 得到双侧 p 值。
- **配对比较**：`paired_comparison(a, b)` 接收两个等长的布尔列表，返回 `PairedResult`：各自通过数、两个不一致计数、p 值和是否在 `alpha` 下显著。
- **边界处理**：`a_only = b_only = 0` 时没有差异，p 值为 1；样本量不同、空样本、负数计数直接抛 `ValueError`，避免悄悄给出错误结论。

## 完整可运行代码

保存为 `eval_stats.py`，要求 Python 3.11+，只使用标准库。测试覆盖区间边界、对称性与样本量效应、非法计数、McNemar 小样本结果、显著与不显著的配对比较、`alpha` 阈值、重叠区间和输入校验。

~~~bash
python -m unittest -v eval_stats
~~~

完整代码如下：

~~~python
from __future__ import annotations

import math
import unittest
from dataclasses import dataclass


@dataclass(frozen=True)
class Interval:
    low: float
    high: float


@dataclass(frozen=True)
class PairedResult:
    a_passed: int
    b_passed: int
    a_only: int
    b_only: int
    p_value: float
    significant: bool


def wilson_interval(passed: int, total: int, *, z: float = 1.96) -> Interval:
    if total <= 0 or passed < 0 or passed > total:
        raise ValueError("require total > 0 and 0 <= passed <= total")
    p = passed / total
    z2 = z * z
    denominator = 1 + z2 / total
    center = (p + z2 / (2 * total)) / denominator
    margin = z * math.sqrt((p * (1 - p) + z2 / (4 * total)) / total) / denominator
    return Interval(max(0.0, center - margin), min(1.0, center + margin))


def mcnemar_exact(a_only: int, b_only: int) -> float:
    if a_only < 0 or b_only < 0:
        raise ValueError("counts must be >= 0")
    n = a_only + b_only
    if n == 0:
        return 1.0
    k = min(a_only, b_only)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return min(1.0, 2 * tail)


def paired_comparison(a: list[bool], b: list[bool], *, alpha: float = 0.05) -> PairedResult:
    if len(a) != len(b):
        raise ValueError("a and b must have the same number of samples")
    if not a:
        raise ValueError("at least one sample is required")
    a_only = sum(1 for x, y in zip(a, b) if x and not y)
    b_only = sum(1 for x, y in zip(a, b) if y and not x)
    p_value = mcnemar_exact(a_only, b_only)
    return PairedResult(
        a_passed=sum(a),
        b_passed=sum(b),
        a_only=a_only,
        b_only=b_only,
        p_value=p_value,
        significant=p_value < alpha,
    )


class EvalStatsTests(unittest.TestCase):
    def test_wilson_interval_at_boundaries(self) -> None:
        low = wilson_interval(0, 10)
        self.assertEqual(low.low, 0.0)
        self.assertAlmostEqual(low.high, 0.2775, places=4)
        high = wilson_interval(10, 10)
        self.assertAlmostEqual(high.low, 0.7225, places=4)
        self.assertEqual(high.high, 1.0)

    def test_wilson_interval_is_centered_and_symmetric(self) -> None:
        interval = wilson_interval(50, 100)
        self.assertAlmostEqual((interval.low + interval.high) / 2, 0.5, places=6)
        self.assertAlmostEqual(0.5 - interval.low, interval.high - 0.5, places=6)

    def test_wilson_interval_narrows_with_more_samples(self) -> None:
        small = wilson_interval(5, 10)
        large = wilson_interval(50, 100)
        self.assertGreater(small.high - small.low, large.high - large.low)

    def test_wilson_interval_rejects_invalid_counts(self) -> None:
        for passed, total in ((0, 0), (-1, 10), (11, 10)):
            with self.subTest(passed=passed, total=total):
                with self.assertRaises(ValueError):
                    wilson_interval(passed, total)

    def test_mcnemar_exact_small_cases(self) -> None:
        self.assertEqual(mcnemar_exact(0, 0), 1.0)
        self.assertEqual(mcnemar_exact(5, 5), 1.0)
        self.assertAlmostEqual(mcnemar_exact(10, 0), 0.001953125)
        self.assertAlmostEqual(mcnemar_exact(3, 0), 0.25)
        self.assertAlmostEqual(mcnemar_exact(0, 3), 0.25)

    def test_mcnemar_exact_rejects_negative_counts(self) -> None:
        with self.assertRaises(ValueError):
            mcnemar_exact(-1, 2)
        with self.assertRaises(ValueError):
            mcnemar_exact(2, -1)

    def test_clear_winner_is_significant(self) -> None:
        result = paired_comparison([True] * 10, [False] * 10)
        self.assertEqual(result.a_passed, 10)
        self.assertEqual(result.b_passed, 0)
        self.assertEqual(result.a_only, 10)
        self.assertEqual(result.b_only, 0)
        self.assertAlmostEqual(result.p_value, 0.001953125)
        self.assertTrue(result.significant)

    def test_small_difference_is_not_significant(self) -> None:
        a = [True, True, True, False, False, True, True, False, True, False]
        b = [False, False, False, True, True, True, True, False, True, False]
        result = paired_comparison(a, b)
        self.assertEqual(result.a_only, 3)
        self.assertEqual(result.b_only, 2)
        self.assertEqual(result.p_value, 1.0)
        self.assertFalse(result.significant)

    def test_alpha_threshold_is_respected(self) -> None:
        a = [True] * 6 + [False] * 4
        b = [False] * 6 + [False] * 4
        strict = paired_comparison(a, b, alpha=0.01)
        relaxed = paired_comparison(a, b, alpha=0.05)
        self.assertAlmostEqual(strict.p_value, 0.03125)
        self.assertFalse(strict.significant)
        self.assertTrue(relaxed.significant)

    def test_overlapping_intervals_suggest_no_clear_difference(self) -> None:
        a = wilson_interval(95, 100)
        b = wilson_interval(92, 100)
        self.assertLess(b.low, a.high)

    def test_paired_comparison_validates_inputs(self) -> None:
        with self.assertRaises(ValueError):
            paired_comparison([True], [True, False])
        with self.assertRaises(ValueError):
            paired_comparison([], [])


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

报告评测结果时，把“点估计 + 区间”一起写出来，比只写一个百分比诚实得多：`95/100` 的 Wilson 区间约是 `[0.888, 0.979]`，和 `92/100` 的 `[0.850, 0.959]` 大量重叠，单看这个就足以提醒读者“别急着下结论”。如果评测集只有 30 题，区间会更宽，唯一诚实的结论往往是“样本不够”。

两个模型跑在同一批题上时，一定要用配对检验，而不是把两个比例当成独立样本比较。配对检验只看不一致的题，等价于把“两题都错”的噪声排除掉，对同一模型的小改动（换提示词、换解码参数）尤其敏感。需要注意：McNemar 精确检验要求题目之间相互独立，如果评测集里同一道题有多个变体或同一篇文章拆出的多道题，结论要保守解读。

`alpha` 不是越高越好。做大量对比时（比如同时比 10 个模型），按 `0.05` 判断会有更高的假阳性概率，可以改用更严格的阈值或做多重比较校正。工具本身只给出数字，最终决策还要结合错误样本的具体内容：多错的 3 道题是不是同一类任务、是不是评测集本身的标注问题。

## 升级方向

可以加入配对 bootstrap 置信区间（对题目重采样，不依赖二项分布假设）、按题型分组的显著性检验、样本量估算（“想检测 3% 的差异需要多少题”），以及把 `PairedResult` 格式化成 Markdown 表格直接贴进评测报告。若需要连续指标（如 BLEU、延迟），配对检验可以换成配对 t 检验或 Wilcoxon 符号秩检验。

## 参考资料

- [Wilson score interval](https://en.wikipedia.org/wiki/Binomial_proportion_confidence_interval#Wilson_score_interval)
- [McNemar's test](https://en.wikipedia.org/wiki/McNemar%27s_test)
- [Python math.comb](https://docs.python.org/3/library/math.html#math.comb)
- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
