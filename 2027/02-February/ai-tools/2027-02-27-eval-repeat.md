---
title: "评测跑三次分数不一样：找出不稳定的样本"
date: 2027-02-27
category: ai-tools
tags: [ai-tools, evaluation, statistics, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 评测跑三次分数不一样：找出不稳定的样本

## 真实痛点

同一套提示词、同一个模型、同一份评测集，跑三次总分分别是 76%、79%、77%。除了总分波动，更值得看的是「哪些样本时对时错」：有的样本三次都对（稳定通过），有的三次都错（稳定失败），还有的样本一次对两次错——这些 flaky 样本才是分数不稳定的来源，也是提示词最需要补强的地方。只报一个总分平均值，会把「稳定的 78%」和「一半靠运气」混为一谈。

## 核心原理

- **`aggregate_runs(runs)`**：`runs` 是多次运行的列表，每次运行是 `{样本 ID: 分数}` 字典。对每个样本收集各次运行的分数，算：
  - `mean`：平均分（`sum / n`）；
  - `std`：总体标准差（`sqrt(sum((x - mean)^2) / n)`）；
  - `pass_rate`：分数 ≥ 1 的次数占比（0/1 评测里就是通过率，连续分数则看满分比例）；
  - `runs`：该样本实际参与了几次运行（某次运行缺样本时不会错位）。
  - 结果保留 6 位小数；空 `runs` 抛 `ValueError`。
- **`find_flaky(summary, low=0.2, high=0.8)`**：`pass_rate` 严格落在 `(low, high)` 之间的样本 ID（按字典序）——全对（1.0）与全错（0.0）不算不稳定，0.2 与 0.8 边界也不算。
- **`overall_scores(runs)`**：每次运行的平均分列表，用来观察总分波动；空运行记 0.0。

## 完整可运行代码

保存为 `eval_repeat.py`，要求 Python 3.11+，只使用标准库。测试覆盖单次运行、多次运行聚合、缺失样本不错位、标准差、空运行列表报错、flaky 识别（含边界）、自定义阈值、每次运行总分、空运行、连续分数的通过率，以及小数保留。

~~~bash
python -m unittest -v eval_repeat
~~~

完整代码如下：

~~~python
"""同一评测多次运行：聚合每个样本的通过率、平均分与标准差，找出不稳定的 flaky 样本。"""

import math


def aggregate_runs(runs):
    if not runs:
        raise ValueError("runs must not be empty")
    sample_ids = sorted({key for run in runs for key in run})
    result = {}
    for sample_id in sample_ids:
        scores = [run[sample_id] for run in runs if sample_id in run]
        mean = sum(scores) / len(scores)
        variance = sum((score - mean) ** 2 for score in scores) / len(scores)
        result[sample_id] = {
            "mean": round(mean, 6),
            "std": round(math.sqrt(variance), 6),
            "pass_rate": round(sum(1 for score in scores if score >= 1) / len(scores), 6),
            "runs": len(scores),
        }
    return result


def find_flaky(summary, low=0.2, high=0.8):
    flaky = []
    for sample_id in sorted(summary):
        rate = summary[sample_id]["pass_rate"]
        if low < rate < high:
            flaky.append(sample_id)
    return flaky


def overall_scores(runs):
    totals = []
    for run in runs:
        if not run:
            totals.append(0.0)
            continue
        totals.append(round(sum(run.values()) / len(run), 6))
    return totals


if __name__ == "__main__":
    import unittest

    class EvalRepeatTest(unittest.TestCase):
        def test_aggregate_single_run(self):
            summary = aggregate_runs([{"a": 1, "b": 0}])
            self.assertEqual(summary["a"], {"mean": 1.0, "std": 0.0, "pass_rate": 1.0, "runs": 1})
            self.assertEqual(summary["b"], {"mean": 0.0, "std": 0.0, "pass_rate": 0.0, "runs": 1})

        def test_aggregate_multiple_runs(self):
            runs = [{"a": 1, "b": 0}, {"a": 1, "b": 1}, {"a": 0, "b": 0}]
            summary = aggregate_runs(runs)
            self.assertAlmostEqual(summary["a"]["mean"], 2 / 3, places=5)
            self.assertAlmostEqual(summary["a"]["pass_rate"], 2 / 3, places=5)
            self.assertAlmostEqual(summary["b"]["mean"], 1 / 3, places=5)
            self.assertAlmostEqual(summary["b"]["pass_rate"], 1 / 3, places=5)
            self.assertEqual(summary["a"]["runs"], 3)

        def test_aggregate_handles_missing_samples(self):
            runs = [{"a": 1}, {"a": 0, "b": 1}]
            summary = aggregate_runs(runs)
            self.assertEqual(summary["a"]["runs"], 2)
            self.assertEqual(summary["b"]["runs"], 1)

        def test_aggregate_std(self):
            summary = aggregate_runs([{"a": 1}, {"a": 0}, {"a": 1}, {"a": 0}])
            self.assertEqual(summary["a"]["mean"], 0.5)
            self.assertEqual(summary["a"]["std"], 0.5)

        def test_empty_runs_rejected(self):
            with self.assertRaises(ValueError):
                aggregate_runs([])

        def test_find_flaky(self):
            runs = [
                {"always": 1, "never": 0, "flaky": 1, "border": 1},
                {"always": 1, "never": 0, "flaky": 1, "border": 0},
                {"always": 1, "never": 0, "flaky": 1, "border": 0},
                {"always": 1, "never": 0, "flaky": 0, "border": 0},
                {"always": 1, "never": 0, "flaky": 0, "border": 0},
            ]
            summary = aggregate_runs(runs)
            self.assertEqual(find_flaky(summary), ["flaky"])

        def test_find_flaky_custom_bounds(self):
            runs = [{"half": 1}, {"half": 0}]
            summary = aggregate_runs(runs)
            self.assertEqual(find_flaky(summary, low=0.4, high=0.6), ["half"])
            self.assertEqual(find_flaky(summary, low=0.2, high=0.8), ["half"])
            self.assertEqual(find_flaky(summary, low=0.6, high=0.8), [])

        def test_overall_scores(self):
            runs = [{"a": 1, "b": 0}, {"a": 1, "b": 1}, {"a": 0, "b": 0}]
            self.assertEqual(overall_scores(runs), [0.5, 1.0, 0.0])

        def test_overall_scores_empty_run(self):
            self.assertEqual(overall_scores([{}, {"a": 1}]), [0.0, 1.0])

        def test_continuous_scores_pass_rate(self):
            summary = aggregate_runs([{"a": 0.9}, {"a": 0.7}])
            self.assertEqual(summary["a"]["pass_rate"], 0.0)
            self.assertEqual(summary["a"]["mean"], 0.8)

        def test_aggregate_rounding(self):
            summary = aggregate_runs([{"a": 1}, {"a": 0}, {"a": 0}])
            self.assertEqual(summary["a"]["mean"], 0.333333)
            self.assertEqual(summary["a"]["pass_rate"], 0.333333)

    unittest.main()
~~~

## 工程思考

要让「跑三次」有意义，评测时需要放开采样随机性（`temperature > 0`）或多次采样，固定 `temperature=0` 的重复运行可能每次都一样，看不出波动。`runs` 建议 3–5 次：太少估不准通过率，太多成本高。`pass_rate` 在 0.2–0.8 之间的样本值得逐条看——通常是提示词有歧义、评分规则不清晰，或者模型对某类输入本身就不稳定。

flaky 样本有两种处理方式：一是改提示词或加示例让它稳定；二是如果确实有多种合理答案，就改进评分规则（用 LLM 裁判或人工标注都行），而不是硬要求输出唯一答案。报告评测结果时把「稳定通过率」（pass_rate 全为 1 的比例）和「平均通过率」一起给出，比只报平均分更能反映真实质量。

## 升级方向

可以加按类别汇总 flaky 比例、输出每条 flaky 样本的多次输出对比、按分数而非 0/1 计算方差、置信区间结合，以及把 flaky 样本导出为新的回归测试集。

## 参考资料

- [Python math](https://docs.python.org/3/library/math.html)
- [Python statistics](https://docs.python.org/3/library/statistics.html)
- [Wikipedia: Variance](https://en.wikipedia.org/wiki/Variance)
- [Wikipedia: Flaky test](https://en.wikipedia.org/wiki/Flaky_test)
