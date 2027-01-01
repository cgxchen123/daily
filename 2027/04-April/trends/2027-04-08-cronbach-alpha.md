---
title: "Cronbach's alpha：多题项评测的一致性信度"
date: 2027-04-08
category: trends
tags: [trends, statistics, reliability, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# Cronbach's alpha：多题项评测的一致性信度

## 真实痛点

用 5 个评分维度（准确性、完整性、可读性……）评估模型回答，怎么知道这 5 个维度是不是在测同一件事？如果几个维度彼此毫不相关，总分就没有意义。Cronbach's alpha 是量表信度的标准指标：它比较「各题项方差之和」与「总分方差」——如果题项之间高度一致，总分方差会远大于各题项方差之和，alpha 接近 1；如果题项各测各的，alpha 接近 0 甚至为负。它还能帮你发现「反向计分」的题项——一个与其他题项反向的维度会把 alpha 拉低。

## 核心原理

- **输入**：`items` 是二维列表，每一行是一个受试者（一条评测样本），每一列是一个题项（一个评分维度）。
- **校验**：至少 1 行 1 列；至少 2 个题项、2 个受试者；所有行列数一致；总分方差为 0（所有人总分相同）时 alpha 无定义——都抛 `AlphaError`。
- **方差**：样本方差（除以 `n - 1`）分别算每个题项的方差 `σ²_i` 与总分的方差 `σ²_total`。
- **公式**：`α = k/(k-1) * (1 - Σσ²_i / σ²_total)`，其中 `k` 是题项数。完美一致时所有题项同向变化 → alpha = 1；题项反向（总和恒定）→ 总分方差为 0 抛错；不一致时 alpha 可小于 0。

## 完整可运行代码

保存为 `cronbach_alpha.py`，要求 Python 3.11+，只使用标准库。测试覆盖完美一致 alpha=1、不一致题项得到负 alpha、中等一致性介于 0 与 1、单题项/单受试者/空输入/行列不齐/总分方差为零抛错、alpha 不超过 1、反向题项拉低 alpha、三题项与浮点分数。

~~~bash
python -m unittest -v cronbach_alpha
~~~

完整代码如下：

~~~python
"""计算 Cronbach's alpha：多题项量表的内部一致性信度。"""


class AlphaError(ValueError):
    """输入不合法。"""


def _variance(values):
    mean = sum(values) / len(values)
    return sum((value - mean) ** 2 for value in values) / (len(values) - 1)


def cronbach_alpha(items):
    if not items or not items[0]:
        raise AlphaError("need at least one item")
    n = len(items)
    k = len(items[0])
    if k < 2:
        raise AlphaError("need at least two items")
    if n < 2:
        raise AlphaError("need at least two responses")
    if any(len(row) != k for row in items):
        raise AlphaError("all rows must have the same number of items")
    item_variances = []
    for column in range(k):
        item_variances.append(_variance([row[column] for row in items]))
    total_variance = _variance([sum(row) for row in items])
    if total_variance == 0:
        raise AlphaError("total variance is zero")
    return (k / (k - 1)) * (1 - sum(item_variances) / total_variance)


if __name__ == "__main__":
    import unittest

    class CronbachAlphaTest(unittest.TestCase):
        def test_perfect_consistency(self):
            items = [[1, 1, 1], [2, 2, 2], [3, 3, 3], [4, 4, 4]]
            self.assertAlmostEqual(cronbach_alpha(items), 1.0)

        def test_negative_alpha_for_inconsistent_items(self):
            items = [[1, 5], [2, 4], [3, 3], [4, 2], [5, 1], [3, 4]]
            self.assertLess(cronbach_alpha(items), 0.0)

        def test_moderate_consistency(self):
            items = [[1, 2], [2, 2], [3, 4], [4, 4], [5, 6]]
            alpha = cronbach_alpha(items)
            self.assertGreater(alpha, 0.0)
            self.assertLess(alpha, 1.0)

        def test_single_item_raises(self):
            with self.assertRaises(AlphaError):
                cronbach_alpha([[1], [2], [3]])

        def test_single_response_raises(self):
            with self.assertRaises(AlphaError):
                cronbach_alpha([[1, 2, 3]])

        def test_empty_raises(self):
            with self.assertRaises(AlphaError):
                cronbach_alpha([])
            with self.assertRaises(AlphaError):
                cronbach_alpha([[]])

        def test_ragged_rows_raise(self):
            with self.assertRaises(AlphaError):
                cronbach_alpha([[1, 2], [3, 4, 5]])

        def test_zero_total_variance_raises(self):
            with self.assertRaises(AlphaError):
                cronbach_alpha([[1, 4], [2, 3], [3, 2], [4, 1]])

        def test_alpha_never_exceeds_one(self):
            items = [[1, 1], [2, 3], [3, 3], [4, 5], [5, 5]]
            self.assertLessEqual(cronbach_alpha(items), 1.0)

        def test_reversed_item_lowers_alpha(self):
            consistent = [[1, 1], [2, 2], [3, 3], [4, 4], [5, 5]]
            reversed_item = [[1, 5], [2, 4], [3, 3], [4, 2], [5, 2]]
            self.assertGreater(cronbach_alpha(consistent), cronbach_alpha(reversed_item))

        def test_three_items(self):
            items = [[2, 2, 3], [3, 3, 3], [4, 4, 5], [5, 5, 5], [6, 6, 6]]
            alpha = cronbach_alpha(items)
            self.assertGreater(alpha, 0.9)
            self.assertLessEqual(alpha, 1.0)

        def test_float_scores(self):
            items = [[1.0, 1.5], [2.0, 2.5], [3.0, 3.0], [4.0, 4.5]]
            alpha = cronbach_alpha(items)
            self.assertGreater(alpha, 0.9)

    unittest.main()
~~~

## 工程思考

alpha 的经验阈值：0.7 以上通常认为可接受，0.9 以上优秀——但它不是越高越好，太高（> 0.95）可能意味着题项冗余重复。alpha 的局限：它假设所有题项等权且同质（tau-equivalent），对多维量表会低估信度；更现代的替代是 McDonald's omega 或分半信度。反向题项在计算前要先反向计分（如 6 分制 `x -> 7 - x`），否则 alpha 会被拉低——本实现的测试演示了这一点。

评测场景的用法：把多个评审维度或多次重复评分当作题项，alpha 低说明评分不稳定（需要更多样本或澄清评分标准）；也可以对每个题项算「删除该题项后的 alpha」，找出拖后腿的维度。

## 升级方向

可以加删除题项后的 alpha、标准化 alpha、McDonald's omega、分半信度（split-half）、置信区间（bootstrap），以及反向题项自动检测。

## 参考资料

- [Cronbach, L. J. (1951): Coefficient alpha and the internal structure of tests](https://doi.org/10.1007/BF02310555)
- [Wikipedia: Cronbach's alpha](https://en.wikipedia.org/wiki/Cronbach%27s_alpha)
- [Python statistics — Mathematical statistics functions](https://docs.python.org/3/library/statistics.html)
- [CRAN: psych package](https://cran.r-project.org/web/packages/psych/index.html)
