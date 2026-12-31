---
title: "代码生成评测别只看一次通过率：用 pass@k 的无偏估计衡量多次采样"
date: 2026-12-24
category: trends
tags: [trends, evaluation, pass-at-k, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 代码生成评测别只看一次通过率：用 pass@k 的无偏估计衡量多次采样

> 补档说明：本文归档日期为 2026-12-24；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

评测代码生成模型时，常见做法是每道题采样一次、跑单元测试、算通过率（pass@1）。但模型有随机性：同一道题换一次采样可能就对了。只测一次会低估模型能力；而想测“多采样几次能不能做对”，又不能把每道题的所有样本都跑一遍——成本太高，而且“至少一次通过”的样本比例本身有偏：同一个问题的 n 个样本只来自一个模型，n 较小时噪声大。

OpenAI 在 Codex 论文里给出了无偏估计 `pass@k`：每题采样 n 个样本、其中 c 个通过测试，用组合数公式估计“从这 n 个样本里随机抽 k 个、至少有一个通过”的概率。它只需要一次采样 n 个样本，就能同时报告 k=1、10、100 的估计值。

## 核心原理

- **公式**：`pass@k = 1 - C(n - c, k) / C(n, k)`。分子是从 `n - c` 个错误样本里抽 `k` 个的组合数，除以从 `n` 个样本里抽 `k` 个的总组合数，得到“抽到的全是错误样本”的概率，用 1 减掉。
- **特例**：`k = 1` 时等于 `c / n`（单次通过率）；`c = 0` 返回 `0.0`；`c = n` 返回 `1.0`。
- **数值稳定**：当 `n - c < k` 时，`C(n - c, k)` 按 0 处理，直接返回 `1.0`（剩余错误样本不够抽 k 个，必然抽到正确样本）。
- **批量平均**：`mean_pass_at_k(results, k)` 对一组 `(n, c)` 取平均，空列表抛 `ValueError`。
- **参数校验**：`n > 0`、`k > 0`、`k <= n`、`0 <= c <= n`，否则抛 `ValueError`。

## 完整可运行代码

保存为 `pass_at_k.py`，要求 Python 3.11+，只使用标准库。测试覆盖 `k=1` 与单次通过率一致、手算值（`24/45`、`0.9`、`0.5`）、全错、全对、`k=n`、`n-c<k`、随 k 单调不减、小规模穷举结果都在 `[0, 1]`、批量平均和非法参数。

~~~bash
python -m unittest -v pass_at_k
~~~

完整代码如下：

~~~python
from __future__ import annotations

import math
import unittest


def pass_at_k(n: int, c: int, k: int) -> float:
    if n <= 0 or k <= 0:
        raise ValueError("n and k must be > 0")
    if k > n:
        raise ValueError("k must be <= n")
    if c < 0 or c > n:
        raise ValueError("c must be between 0 and n")
    if c == 0:
        return 0.0
    if n - c < k:
        return 1.0
    return 1.0 - math.comb(n - c, k) / math.comb(n, k)


def mean_pass_at_k(results: list[tuple[int, int]], k: int) -> float:
    if not results:
        raise ValueError("at least one result is required")
    return sum(pass_at_k(n, c, k) for n, c in results) / len(results)


class PassAtKTests(unittest.TestCase):
    def test_k_equals_one_matches_single_sample_rate(self) -> None:
        self.assertAlmostEqual(pass_at_k(10, 3, 1), 0.3)
        self.assertAlmostEqual(pass_at_k(8, 2, 1), 0.25)

    def test_hand_computed_values(self) -> None:
        self.assertAlmostEqual(pass_at_k(10, 3, 2), 24 / 45)
        self.assertAlmostEqual(pass_at_k(5, 2, 3), 0.9)
        self.assertAlmostEqual(pass_at_k(200, 1, 100), 0.5)

    def test_zero_correct_samples_never_pass(self) -> None:
        for k in (1, 5, 10):
            self.assertEqual(pass_at_k(10, 0, k), 0.0)

    def test_all_correct_samples_always_pass(self) -> None:
        self.assertEqual(pass_at_k(10, 10, 1), 1.0)
        self.assertEqual(pass_at_k(10, 10, 10), 1.0)

    def test_k_equal_to_n_passes_when_any_sample_is_correct(self) -> None:
        self.assertEqual(pass_at_k(10, 1, 10), 1.0)
        self.assertEqual(pass_at_k(4, 2, 4), 1.0)

    def test_more_remaining_failures_than_k_returns_one(self) -> None:
        self.assertEqual(pass_at_k(10, 5, 6), 1.0)
        self.assertAlmostEqual(pass_at_k(10, 5, 5), 1.0 - math.comb(5, 5) / math.comb(10, 5))

    def test_increases_with_k(self) -> None:
        values = [pass_at_k(20, 4, k) for k in (1, 5, 10, 20)]
        self.assertEqual(values, sorted(values))
        self.assertLess(values[0], values[1])
        self.assertLess(values[1], values[2])

    def test_never_exceeds_one(self) -> None:
        for n in range(1, 15):
            for c in range(0, n + 1):
                for k in range(1, n + 1):
                    value = pass_at_k(n, c, k)
                    self.assertGreaterEqual(value, 0.0)
                    self.assertLessEqual(value, 1.0)

    def test_mean_pass_at_k(self) -> None:
        self.assertAlmostEqual(mean_pass_at_k([(10, 3), (10, 6)], 1), 0.45)
        self.assertAlmostEqual(mean_pass_at_k([(10, 3)], 2), 24 / 45)

    def test_invalid_arguments_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            mean_pass_at_k([], 1)
        with self.assertRaises(ValueError):
            pass_at_k(0, 0, 1)
        with self.assertRaises(ValueError):
            pass_at_k(10, 3, 0)
        with self.assertRaises(ValueError):
            pass_at_k(10, 3, 11)
        with self.assertRaises(ValueError):
            pass_at_k(10, -1, 1)
        with self.assertRaises(ValueError):
            pass_at_k(10, 11, 1)


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

`n` 要足够大：Codex 论文用 n=200 报告 pass@1、pass@10、pass@100。n 太小时，pass@k 的估计方差很大，k 接近 n 时结果几乎必然接近 1，不同模型的区分度下降。采样时要让样本独立：温度大于 0、不要用贪心解码重复采样，否则 n 个样本几乎相同，pass@k 会低估多样性；完全重复的代码最好去重后再统计。

pass@k 高说明“多试几次能写对”，但不代表一次就对——线上体验更接近 pass@1。报告时把 pass@1 与 pass@k 一起给出，并说明采样参数（温度、top_p、最大长度）和评测集版本。pass@k 对 k 敏感，不同 k 的数值不能直接比较。

`mean_pass_at_k` 是题目级别的平均：每道题用同样的 n 和 k 计算后取平均。如果想看整体“随机抽 k 个样本”的估计，也可以在全部样本上合并计算，但题目间平均更常见，能避免样本多的题目权重过大。

## 升级方向

可以给 pass@k 加 bootstrap 置信区间、同时输出 pass@1 与不同 k 的曲线、按题型或难度分组统计、支持加权平均，以及和前面写的 Wilson 区间、McNemar 检验组合成完整的评测报告。

## 参考资料

- [Evaluating Large Language Models Trained on Code (Chen et al., 2021)](https://arxiv.org/abs/2107.03374)
- [HumanEval](https://github.com/openai/human-eval)
- [Python math.comb](https://docs.python.org/3/library/math.html#math.comb)
- [Python statistics](https://docs.python.org/3/library/statistics.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
