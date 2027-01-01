---
title: "成绩排名别每次 sort：bisect 有序插入与分数段映射"
date: 2027-06-04
category: python
tags: [python, bisect, algorithms]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 成绩排名别每次 sort：bisect 有序插入与分数段映射

## 真实痛点

维护一个实时成绩榜：每来一个新分数就 `scores.append(x); scores.sort()`——数据量一大就白干了，列表本来已经有序，只差把新元素放到正确位置。另一个常见需求是「按分数段评等级」：`if score >= 90: A elif score >= 80: B ...` 写一长串分支，阈值一改就要动代码，而且边界写错一个 `>=` 和 `>` 就出事故。`bisect` 模块对有序列表做二分查找（O(log n)），`bisect_left` / `bisect_right` 在重复元素和边界上的行为也定义得很清楚。本文用它实现有序分数容器和可配置的等级映射。

## 核心原理

- **`SortedScores`**：内部维护有序列表。
  - `add(score)`：`bisect_right` 找到插入点（相同值排在已有值**右侧**，保持稳定），`list.insert` 后返回索引；
  - `count_below(score)`：`bisect_left`——严格小于的数量；
  - `count_at_or_below(score)`：`bisect_right`——小于等于的数量；
  - `contains(score)`：`bisect_left` 找到位置后比较该位置的值是否相等；
  - `percentile_rank(score)`：`count_below / n * 100`，保留两位小数，空列表返回 `0.0`；
  - `to_list()` 返回拷贝，避免调用方改坏内部状态。
- **`grade_for(score, cutoffs, labels, default="F")`**：`cutoffs` 严格升序（如 `[60, 70, 80, 90]`），`labels` 等长（如 `["D", "C", "B", "A"]`）。`bisect_right(cutoffs, score) - 1` 得到所在区间下标：分数恰好等于阈值算进该等级（`60` → `D`），低于最低阈值返回 `default`，高于最高阈值返回最后一个标签。长度不一致或阈值非严格升序抛 `ScoreError`。

## 完整可运行代码

保存为 `sorted_scores.py`，要求 Python 3.11+，只使用标准库。测试覆盖插入中间返回索引、乱序插入保持有序、重复值插右侧、`count_below` 不含等于、`count_at_or_below` 含等于、`contains` 存在与不存在与空列表、`percentile_rank` 与空列表、`to_list` 返回拷贝、负数与浮点分数、`len`、等级低于最低阈值、恰好等于阈值、各分数段、高于最高阈值、阈值未升序报错、长度不一致报错、空阈值返回默认值，共 19 个用例。

~~~bash
python -m unittest -v sorted_scores
~~~

完整代码如下：

~~~python
"""Maintain sorted scores with bisect and map scores to grade bands."""

from __future__ import annotations

import bisect


class ScoreError(ValueError):
    pass


class SortedScores:
    def __init__(self, values=None):
        self._values = sorted(values) if values else []

    def add(self, score: float) -> int:
        index = bisect.bisect_right(self._values, score)
        self._values.insert(index, score)
        return index

    def count_below(self, score: float) -> int:
        return bisect.bisect_left(self._values, score)

    def count_at_or_below(self, score: float) -> int:
        return bisect.bisect_right(self._values, score)

    def contains(self, score: float) -> bool:
        index = bisect.bisect_left(self._values, score)
        return index < len(self._values) and self._values[index] == score

    def percentile_rank(self, score: float) -> float:
        if not self._values:
            return 0.0
        return round(self.count_below(score) / len(self._values) * 100, 2)

    def to_list(self) -> list:
        return list(self._values)

    def __len__(self) -> int:
        return len(self._values)


def grade_for(score: float, cutoffs: list[float], labels: list[str], default: str = "F") -> str:
    if len(cutoffs) != len(labels):
        raise ScoreError("cutoffs and labels must have the same length")
    if any(cutoffs[i] >= cutoffs[i + 1] for i in range(len(cutoffs) - 1)):
        raise ScoreError("cutoffs must be strictly ascending")
    index = bisect.bisect_right(cutoffs, score) - 1
    if index < 0:
        return default
    return labels[index]


if __name__ == "__main__":
    import unittest

    class SortedScoresTests(unittest.TestCase):
        def test_add_into_middle_returns_index(self):
            scores = SortedScores([10, 30, 50])
            self.assertEqual(scores.add(25), 1)
            self.assertEqual(scores.to_list(), [10, 25, 30, 50])

        def test_add_keeps_sorted_order(self):
            scores = SortedScores()
            for value in (5, 1, 9, 3, 7):
                scores.add(value)
            self.assertEqual(scores.to_list(), [1, 3, 5, 7, 9])

        def test_add_duplicate_inserts_to_the_right(self):
            scores = SortedScores([10, 20, 20, 30])
            self.assertEqual(scores.add(20), 3)
            self.assertEqual(scores.to_list(), [10, 20, 20, 20, 30])

        def test_count_below_excludes_equal(self):
            scores = SortedScores([10, 20, 20, 30])
            self.assertEqual(scores.count_below(20), 1)

        def test_count_at_or_below_includes_equal(self):
            scores = SortedScores([10, 20, 20, 30])
            self.assertEqual(scores.count_at_or_below(20), 3)

        def test_contains(self):
            scores = SortedScores([10, 20, 30])
            self.assertTrue(scores.contains(20))
            self.assertFalse(scores.contains(25))

        def test_contains_on_empty(self):
            self.assertFalse(SortedScores().contains(1))

        def test_percentile_rank(self):
            scores = SortedScores([10, 20, 30, 40])
            self.assertEqual(scores.percentile_rank(30), 50.0)

        def test_percentile_rank_empty(self):
            self.assertEqual(SortedScores().percentile_rank(30), 0.0)

        def test_to_list_returns_copy(self):
            scores = SortedScores([1, 2])
            copy = scores.to_list()
            copy.append(99)
            self.assertEqual(scores.to_list(), [1, 2])

        def test_negative_and_float_scores(self):
            scores = SortedScores([-1.5, 0.0, 2.25])
            self.assertEqual(scores.add(-0.5), 1)
            self.assertEqual(scores.to_list(), [-1.5, -0.5, 0.0, 2.25])

        def test_len(self):
            scores = SortedScores([1, 2, 3])
            scores.add(4)
            self.assertEqual(len(scores), 4)

        def test_grade_below_lowest_returns_default(self):
            self.assertEqual(grade_for(59, [60, 70, 80, 90], ["D", "C", "B", "A"]), "F")

        def test_grade_exactly_on_cutoff(self):
            self.assertEqual(grade_for(60, [60, 70, 80, 90], ["D", "C", "B", "A"]), "D")

        def test_grade_each_band(self):
            cutoffs = [60, 70, 80, 90]
            labels = ["D", "C", "B", "A"]
            self.assertEqual([grade_for(s, cutoffs, labels) for s in (65, 75, 85, 95)], ["D", "C", "B", "A"])

        def test_grade_above_highest_cutoff(self):
            self.assertEqual(grade_for(100, [60, 90], ["pass", "great"]), "great")

        def test_grade_unsorted_cutoffs_raises(self):
            with self.assertRaises(ScoreError):
                grade_for(50, [90, 60], ["A", "B"])

        def test_grade_length_mismatch_raises(self):
            with self.assertRaises(ScoreError):
                grade_for(50, [60, 70], ["A"])

        def test_grade_empty_cutoffs_returns_default(self):
            self.assertEqual(grade_for(50, [], [], default="N/A"), "N/A")

    unittest.main()
~~~

## 工程思考

`bisect_left` 和 `bisect_right` 的区别是什么？对 `[10, 20, 20, 30]` 查 `20`：`bisect_left` 返回 1（第一个 20 的位置），`bisect_right` 返回 3（最后一个 20 之后）。所以「严格小于的个数」用 `left`，「小于等于的个数」用 `right`；插入时用 `right` 让相同值按到达顺序排在后面。搞混这两个函数是 bisect 最常见的 bug。

为什么 `grade_for` 用 `bisect_right(cutoffs, score) - 1`？分数恰好是 60 时，`bisect_right([60, 70, 80, 90], 60)` 返回 1（插在 60 之后），减一得 0，对应 `labels[0] = "D"`——刚好满足「60 分算 D」。如果误用 `bisect_left`，60 会落到 `-1` 变成默认值 F，边界就错了。

为什么 `list.insert` 可以接受？插入本身是 O(n) 的（要移动元素），二分只省了「找位置」的 O(n) 比较。对几百到几万条的榜单，这个开销可以忽略；数据量再大就该换 `heapq`、平衡树或者直接用数据库索引了。本文的重点是把「查找、边界、区间」的语义写对，而不是追求理论最优复杂度。

## 升级方向

可以支持 `bisect` 的 `key=` 参数（Python 3.10+）按对象属性查找、给 `SortedScores` 加 `remove(score)`（用 `bisect_left` 找到后删一个）、或者把等级配置从 YAML/JSON 读进来。

## 参考资料

- [Python bisect — Array bisection algorithm](https://docs.python.org/3/library/bisect.html)
- [Python Tutorial — Data Structures](https://docs.python.org/3/tutorial/datastructures.html)
