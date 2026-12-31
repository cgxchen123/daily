---
title: "一致率 90% 不代表标注靠谱：用 Cohen's kappa 扣除随机一致"
date: 2027-01-08
category: trends
tags: [trends, 标注质量, 统计, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 一致率 90% 不代表标注靠谱：用 Cohen's kappa 扣除随机一致

## 真实痛点

评测集由两个人（或模型与人工）各标一遍，算一下“一致率 90%”，看起来不错。但如果 90% 的样本本来就是同一个类别（比如大多数回答都“通过”），两个标注者哪怕都无脑标“通过”，一致率也能到 90%。原始一致率会被类别分布骗，不能说明标注者真的在认真判断。要衡量“扣除随机一致之后还剩多少一致”，用 Cohen's kappa。

## 核心原理

- **观察一致率 `po`**：`agreement_rate()` 统计两个标签序列逐位相同的比例。
- **期望一致率 `pe`**：按两位标注者各自的标签边际分布，假设独立随机标注时的一致概率：`pe = Σ P_a(标签) × P_b(标签)`。
- **Cohen's kappa**：`κ = (po - pe) / (1 - pe)`。`po = 1` 时 `κ = 1`；`po = pe` 时 `κ = 0`，表示和随机猜一样；`κ < 0` 表示比随机还差。
- **退化情形**：双方都只用了同一个标签且完全一致时 `pe = 1.0`，公式分母为 0，`cohen_kappa()` 直接返回 `1.0`，并在报告里说明这是没有类别变化的退化样本。
- **解释分级**：`interpret_kappa()` 按 Landis & Koch 的经验区间返回 `poor`（<0）、`slight`（≤0.20）、`fair`（≤0.40）、`moderate`（≤0.60）、`substantial`（≤0.80）、`almost perfect`（>0.80）。这是经验参考，不是硬标准。
- **输入校验**：两个列表长度不一致或为空时抛 `ValueError`。

## 完整可运行代码

保存为 `cohen_kappa.py`，要求 Python 3.11+，只使用标准库。测试覆盖完全一致、经典 2×2 例子、单一标签退化情形、随机水平 kappa 为 0、完全相反 kappa 为 -1、一致率、长度不一致报错、空列表报错、解释分级，以及类别不平衡时 90% 一致率但 kappa 为 0 的反例。

~~~bash
python -m unittest -v cohen_kappa
~~~

完整代码如下：

~~~python
"""标注一致性：Cohen's kappa 与解释分级。"""

from collections import Counter


def agreement_rate(labels_a, labels_b):
    if len(labels_a) != len(labels_b):
        raise ValueError("label lists must have the same length")
    if not labels_a:
        raise ValueError("label lists must not be empty")
    same = sum(1 for a, b in zip(labels_a, labels_b) if a == b)
    return same / len(labels_a)


def cohen_kappa(labels_a, labels_b):
    if len(labels_a) != len(labels_b):
        raise ValueError("label lists must have the same length")
    if not labels_a:
        raise ValueError("label lists must not be empty")
    total = len(labels_a)
    po = sum(1 for a, b in zip(labels_a, labels_b) if a == b) / total
    count_a = Counter(labels_a)
    count_b = Counter(labels_b)
    labels = set(count_a) | set(count_b)
    pe = sum((count_a[label] / total) * (count_b[label] / total) for label in labels)
    if pe == 1.0:
        return 1.0
    return (po - pe) / (1.0 - pe)


def interpret_kappa(value):
    if value < 0:
        return "poor"
    if value <= 0.20:
        return "slight"
    if value <= 0.40:
        return "fair"
    if value <= 0.60:
        return "moderate"
    if value <= 0.80:
        return "substantial"
    return "almost perfect"


if __name__ == "__main__":
    import unittest

    class CohenKappaTest(unittest.TestCase):
        def test_perfect_agreement(self):
            labels = ["pass", "fail", "pass", "pass"]
            self.assertEqual(agreement_rate(labels, labels), 1.0)
            self.assertEqual(cohen_kappa(labels, labels), 1.0)

        def test_known_example(self):
            labels_a = ["a"] * 60 + ["b"] * 40
            labels_b = ["a"] * 50 + ["b"] * 10 + ["a"] * 5 + ["b"] * 35
            self.assertAlmostEqual(agreement_rate(labels_a, labels_b), 0.85)
            self.assertAlmostEqual(cohen_kappa(labels_a, labels_b), 0.34 / 0.49, places=6)

        def test_all_same_label_returns_one(self):
            labels = ["pass"] * 10
            self.assertEqual(cohen_kappa(labels, labels), 1.0)

        def test_chance_level_agreement_is_zero(self):
            labels_a = ["yes"] * 50 + ["no"] * 50
            labels_b = ["yes", "no"] * 25 + ["yes", "no"] * 25
            self.assertAlmostEqual(cohen_kappa(labels_a, labels_b), 0.0)

        def test_negative_kappa_for_worse_than_chance(self):
            labels_a = ["yes"] * 50 + ["no"] * 50
            labels_b = ["no"] * 50 + ["yes"] * 50
            self.assertAlmostEqual(cohen_kappa(labels_a, labels_b), -1.0)

        def test_agreement_rate(self):
            self.assertAlmostEqual(
                agreement_rate(["a", "b", "a"], ["a", "b", "b"]), 2 / 3
            )

        def test_length_mismatch_raises(self):
            with self.assertRaises(ValueError):
                agreement_rate(["a"], ["a", "b"])
            with self.assertRaises(ValueError):
                cohen_kappa(["a"], ["a", "b"])

        def test_empty_labels_raises(self):
            with self.assertRaises(ValueError):
                agreement_rate([], [])
            with self.assertRaises(ValueError):
                cohen_kappa([], [])

        def test_interpret_kappa(self):
            self.assertEqual(interpret_kappa(-0.1), "poor")
            self.assertEqual(interpret_kappa(0.1), "slight")
            self.assertEqual(interpret_kappa(0.3), "fair")
            self.assertEqual(interpret_kappa(0.5), "moderate")
            self.assertEqual(interpret_kappa(0.65), "substantial")
            self.assertEqual(interpret_kappa(0.82), "almost perfect")

        def test_imbalanced_labels_raw_agreement_misleading(self):
            labels_a = ["pass"] * 100
            labels_b = ["pass"] * 90 + ["fail"] * 10
            self.assertAlmostEqual(agreement_rate(labels_a, labels_b), 0.9)
            self.assertAlmostEqual(cohen_kappa(labels_a, labels_b), 0.0)

    unittest.main()
~~~

## 工程思考

报告一致性时要把原始一致率、kappa、样本数和类别分布一起给出。只看 kappa 也有陷阱：类别极度不平衡时会出现“kappa 悖论”——一致率很高但 kappa 很低，因为期望一致率 `pe` 被大类别拉高了；反过来样本很少时 kappa 波动很大。所以最好同时看混淆矩阵（哪两个类别最常被混淆），必要时用加权 kappa 或 Krippendorff's alpha 处理多标注者和有序标签。

这个函数适合两类场景：抽检两位标注者的标注质量，以及在上线“模型自动标注”之前，用一批人工标注对照模型的 kappa——如果模型与人工只有 `slight` 级别的一致，就不该直接拿它替代人工。它只适用于两个标注者、名义类别；有序标签（如 1–5 分）要换加权版本。

## 升级方向

可以实现线性/二次加权 kappa、多标注者的 Krippendorff's alpha、输出混淆矩阵与按类别的 kappa、PABAK 校正，以及用 bootstrap 给 kappa 加置信区间。

## 参考资料

- [Wikipedia: Cohen's kappa](https://en.wikipedia.org/wiki/Cohen%27s_kappa)
- [scikit-learn: cohen_kappa_score](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.cohen_kappa_score.html)
- [scikit-learn: Metrics and scoring](https://scikit-learn.org/stable/modules/model_evaluation.html)
- [Landis & Koch (1977), The Measurement of Observer Agreement for Categorical Data](https://www.jstor.org/stable/2529310)
