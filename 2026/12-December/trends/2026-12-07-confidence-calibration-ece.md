---
title: "模型说“90% 确定”真的准吗：用 ECE 衡量置信度校准"
date: 2026-12-07
category: trends
tags: [trends, evaluation, calibration, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 模型说“90% 确定”真的准吗：用 ECE 衡量置信度校准

> 补档说明：本文归档日期为 2026-12-07；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

分类模型或大模型输出的“置信度 0.9”，意思是它认为这类样本有九成概率答对。但很多模型过度自信：标着 0.9 的那批样本实际只对了 70%。只看准确率发现不了这个问题——准确率 85% 的模型可能校准得很好，也可能把所有答案都标成 99% 确定，导致下游按置信度做阈值、拒答或人工复核时全部失灵。

衡量“说 90% 时到底有多少真的对”，标准工具是可靠性图与 Expected Calibration Error（ECE）：把预测按置信度分桶，比较每桶的平均置信度和实际准确率，再按样本数加权平均差距。MCE 则取所有桶里最大的差距，用来发现最严重的过度自信区间。

## 核心原理

- **分桶**：`n_bins` 个等宽区间 `[0, 1/n), [1/n, 2/n), ..., [(n-1)/n, 1]`。`index = min(int(confidence * n_bins), n_bins - 1)`，所以 `0.0` 进第一桶、`1.0` 进最后一桶。
- **每桶统计**：`Bin(low, high, count, confidence, accuracy)`，其中 `confidence` 是桶内置信度平均值，`accuracy` 是桶内正确率；空桶直接跳过。
- **ECE**：`sum(count / total * abs(accuracy - confidence))`，样本多的桶权重更大。
- **MCE**：所有非空桶中 `abs(accuracy - confidence)` 的最大值，反映最坏区间的偏差。
- **输入校验**：置信度与结果列表长度必须一致且非空；`n_bins > 0`；置信度必须在 `[0, 1]`，否则抛 `ValueError`。整数 `0/1` 也可以作为结果传入。

## 完整可运行代码

保存为 `calibration.py`，要求 Python 3.11+，只使用标准库。测试用手算样例验证两个桶的置信度、准确率、ECE 与 MCE，并覆盖完美校准、过度自信、空桶跳过、边界值归属、整数结果、样本加权和非法输入。

~~~bash
python -m unittest -v calibration
~~~

完整代码如下：

~~~python
from __future__ import annotations

import unittest
from dataclasses import dataclass


@dataclass(frozen=True)
class Bin:
    low: float
    high: float
    count: int
    confidence: float
    accuracy: float


@dataclass(frozen=True)
class CalibrationReport:
    bins: tuple[Bin, ...]
    ece: float
    mce: float
    count: int


def calibration_report(confidences: list[float], correct: list[bool], *, n_bins: int = 10) -> CalibrationReport:
    if len(confidences) != len(correct):
        raise ValueError("confidences and correct must have the same length")
    if not confidences:
        raise ValueError("at least one sample is required")
    if n_bins <= 0:
        raise ValueError("n_bins must be > 0")
    for confidence in confidences:
        if not 0.0 <= confidence <= 1.0:
            raise ValueError("confidences must be in [0, 1]")
    buckets: list[list[tuple[float, bool]]] = [[] for _ in range(n_bins)]
    for confidence, ok in zip(confidences, correct):
        index = min(int(confidence * n_bins), n_bins - 1)
        buckets[index].append((confidence, bool(ok)))
    bins: list[Bin] = []
    ece = 0.0
    mce = 0.0
    total = len(confidences)
    for index, items in enumerate(buckets):
        if not items:
            continue
        average_confidence = sum(confidence for confidence, _ in items) / len(items)
        average_accuracy = sum(1 for _, ok in items if ok) / len(items)
        gap = abs(average_accuracy - average_confidence)
        bins.append(
            Bin(
                low=index / n_bins,
                high=(index + 1) / n_bins,
                count=len(items),
                confidence=average_confidence,
                accuracy=average_accuracy,
            )
        )
        ece += len(items) / total * gap
        mce = max(mce, gap)
    return CalibrationReport(bins=tuple(bins), ece=ece, mce=mce, count=total)


class CalibrationTests(unittest.TestCase):
    def test_hand_computed_two_bin_example(self) -> None:
        report = calibration_report([0.9, 0.8, 0.7, 0.2, 0.1], [True, True, False, False, True], n_bins=2)
        self.assertEqual(len(report.bins), 2)
        low, high = report.bins
        self.assertEqual((low.low, low.high, low.count), (0.0, 0.5, 2))
        self.assertAlmostEqual(low.confidence, 0.15)
        self.assertAlmostEqual(low.accuracy, 0.5)
        self.assertEqual((high.low, high.high, high.count), (0.5, 1.0, 3))
        self.assertAlmostEqual(high.confidence, 0.8)
        self.assertAlmostEqual(high.accuracy, 2 / 3)
        self.assertAlmostEqual(report.ece, 0.22)
        self.assertAlmostEqual(report.mce, 0.35)
        self.assertEqual(report.count, 5)

    def test_perfectly_calibrated_predictions_have_zero_error(self) -> None:
        report = calibration_report([0.5, 0.5, 0.5, 0.5], [True, False, True, False], n_bins=1)
        self.assertEqual(report.ece, 0.0)
        self.assertEqual(report.mce, 0.0)

    def test_confident_but_wrong_predictions_have_large_error(self) -> None:
        report = calibration_report([0.9, 0.9, 0.9, 0.9, 0.9], [False] * 5)
        self.assertAlmostEqual(report.ece, 0.9)
        self.assertAlmostEqual(report.mce, 0.9)

    def test_empty_bins_are_skipped(self) -> None:
        report = calibration_report([0.95, 0.99], [True, True], n_bins=10)
        self.assertEqual(len(report.bins), 1)
        self.assertEqual(report.bins[0].low, 0.9)
        self.assertEqual(report.bins[0].high, 1.0)
        self.assertEqual(report.bins[0].count, 2)

    def test_boundary_values_go_to_first_and_last_bin(self) -> None:
        report = calibration_report([0.0, 1.0], [False, True], n_bins=10)
        self.assertEqual([item.count for item in report.bins], [1, 1])
        self.assertEqual(report.bins[0].low, 0.0)
        self.assertEqual(report.bins[-1].high, 1.0)
        self.assertEqual(report.ece, 0.0)

    def test_integer_flags_are_accepted(self) -> None:
        report = calibration_report([0.8, 0.8], [1, 0], n_bins=2)
        self.assertEqual(report.bins[0].count, 2)
        self.assertAlmostEqual(report.bins[0].accuracy, 0.5)

    def test_ece_is_weighted_by_bin_size(self) -> None:
        small = calibration_report([0.9, 0.1], [False, True], n_bins=2)
        large = calibration_report([0.9] * 8 + [0.1, 0.1], [False] * 8 + [True, True], n_bins=2)
        self.assertAlmostEqual(small.ece, 0.9)
        self.assertAlmostEqual(large.ece, 0.9)

    def test_invalid_inputs_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            calibration_report([0.5], [True, False])
        with self.assertRaises(ValueError):
            calibration_report([], [])
        with self.assertRaises(ValueError):
            calibration_report([0.5], [True], n_bins=0)
        with self.assertRaises(ValueError):
            calibration_report([-0.1], [True])
        with self.assertRaises(ValueError):
            calibration_report([1.1], [True])


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

ECE 对分桶数敏感：10 个桶是常见默认值，但样本只有几百条时每桶可能只有几条，统计噪声大。样本少时可以改用更少的桶，或者同时看 MCE 和每桶样本数，样本数为个位数的桶不要过度解读。ECE 也只是一个标量摘要，真正排查问题要打印每个桶的 `confidence` 与 `accuracy`：如果低置信桶反而准确率高，说明模型排序和校准都乱了；如果高置信桶准确率明显低于置信度，就是典型的过度自信。

校准（calibration）与区分度（比如 AUC）是两回事：模型可以把正负样本排得很开但整体过度自信，温度缩放（temperature scaling）就是在不改变排序的前提下调整概率分布，让它更接近真实准确率。对 LLM 来说，“置信度”可能来自输出 token 的概率、自评分数或多次采样一致率，不同来源含义不同，校准结果不能直接混用。

评估校准要用和线上同分布的测试集：如果测试集太简单，模型全对且置信度 0.9，ECE 会显示“不够自信”，但这不代表线上也一样。

## 升级方向

可以增加可靠性图的文本输出（每桶一行 `范围 置信度 准确率 样本数`）、Brier score（均方误差）、温度缩放参数拟合、按类别或题型分组计算 ECE，以及用 bootstrap 给 ECE 加置信区间。

## 参考资料

- [On Calibration of Modern Neural Networks (Guo et al., 2017)](https://arxiv.org/abs/1706.04599)
- [scikit-learn: Probability calibration](https://scikit-learn.org/stable/modules/calibration.html)
- [Wikipedia: Calibration (statistics)](https://en.wikipedia.org/wiki/Calibration_(statistics))
- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
