---
title: "评测集太大跑不完：分层抽样与固定种子"
date: 2027-02-15
category: ai-tools
tags: [ai-tools, evaluation, sampling, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 评测集太大跑不完：分层抽样与固定种子

## 真实痛点

评测集有 2000 条样本、每次改提示词都要全量跑一遍太慢太贵，于是随手 `random.sample(items, 100)` 抽一个子集。问题有两个：第一，随机抽样可能让某个类别（比如「拒答」或「多轮」）一条都没抽到，或者比例严重偏离整体，评测结论就偏了；第二，每次用不同的随机结果，改了提示词分数变了，分不清是提示词变好还是这次抽到的题更简单。正确做法是**按类别分层抽样**，并且**固定随机种子**让每次抽到的子集完全一样。

## 核心原理

- **`allocate_quotas(counts, sample_size)`**：按各类别占比分配名额。用整数运算避免浮点误差：`numerator = sample_size * count`，基础名额 `numerator // total`，余数 `numerator % total`；剩余名额按「余数从大到小、余量从大到小、类别名」排序依次补给还有余量的类别（最大余数法）。`sample_size` 小于 0 或大于总数抛 `ValueError`。
- **`stratified_sample(items, sample_size, seed=42, category_key="category")`**：按 `category_key` 分组并记录原始索引；调用 `allocate_quotas` 得到每类名额；对类别名排序后依次用同一个 `random.Random(seed)` 调用 `rng.sample(indices, quota)`；最后把选中的索引排序，按原输入顺序返回样本。
- **`summarize_sample(sample, category_key="category")`**：统计抽样结果里各类别数量，用来核对分层比例。

## 完整可运行代码

保存为 `stratified_sample.py`，要求 Python 3.11+，只使用标准库。测试覆盖按比例分配（50/30/20 抽 10 → 5/3/2）、余数相同时按类别名分配、全量抽样、名额回补（1/2/7 抽 8 → 1/1/6）、抽 0 条与全抽、非法样本数报错、同种子可复现、保持输入顺序、分层名额与汇总统计。

~~~bash
python -m unittest -v stratified_sample
~~~

完整代码如下：

~~~python
"""评测集太大跑不完：按类别分层抽样，固定随机种子保证可复现。"""

import random


def allocate_quotas(counts, sample_size):
    total = sum(counts.values())
    if sample_size < 0 or sample_size > total:
        raise ValueError(f"sample_size must be between 0 and {total}")
    if total == 0 or sample_size == 0:
        return {key: 0 for key in counts}
    quotas = {}
    remainders = []
    for key, count in counts.items():
        numerator = sample_size * count
        base = numerator // total
        remainder = numerator % total
        quotas[key] = min(base, count)
        remainders.append((remainder, count - quotas[key], key))
    remaining = sample_size - sum(quotas.values())
    remainders.sort(key=lambda item: (-item[0], -item[1], item[2]))
    while remaining > 0:
        progressed = False
        for _, _, key in remainders:
            if remaining == 0:
                break
            if quotas[key] < counts[key]:
                quotas[key] += 1
                remaining -= 1
                progressed = True
        if not progressed:
            break
    return quotas


def stratified_sample(items, sample_size, seed=42, category_key="category"):
    groups = {}
    for index, item in enumerate(items):
        groups.setdefault(item.get(category_key), []).append(index)
    counts = {key: len(indices) for key, indices in groups.items()}
    quotas = allocate_quotas(counts, sample_size)
    rng = random.Random(seed)
    chosen = []
    for key in sorted(groups, key=lambda value: str(value)):
        quota = quotas[key]
        if quota:
            chosen.extend(rng.sample(groups[key], quota))
    chosen.sort()
    return [items[index] for index in chosen]


def summarize_sample(sample, category_key="category"):
    counts = {}
    for item in sample:
        key = item.get(category_key)
        counts[key] = counts.get(key, 0) + 1
    return counts


if __name__ == "__main__":
    import unittest

    def make_items():
        items = []
        for index in range(50):
            items.append({"id": f"a{index}", "category": "alpha"})
        for index in range(30):
            items.append({"id": f"b{index}", "category": "beta"})
        for index in range(20):
            items.append({"id": f"c{index}", "category": "gamma"})
        return items

    class StratifiedSampleTest(unittest.TestCase):
        def test_allocate_quotas_proportional(self):
            quotas = allocate_quotas({"alpha": 50, "beta": 30, "gamma": 20}, 10)
            self.assertEqual(quotas, {"alpha": 5, "beta": 3, "gamma": 2})

        def test_allocate_quotas_largest_remainder(self):
            quotas = allocate_quotas({"a": 1, "b": 1, "c": 1}, 2)
            self.assertEqual(quotas, {"a": 1, "b": 1, "c": 0})

        def test_allocate_quotas_full_sample(self):
            counts = {"a": 1, "b": 99}
            self.assertEqual(allocate_quotas(counts, 100), {"a": 1, "b": 99})

        def test_allocate_quotas_redistributes_when_capped(self):
            quotas = allocate_quotas({"a": 1, "b": 2, "c": 7}, 8)
            self.assertEqual(quotas, {"a": 1, "b": 1, "c": 6})
            self.assertEqual(sum(quotas.values()), 8)

        def test_sample_size_zero_and_full(self):
            items = make_items()
            self.assertEqual(stratified_sample(items, 0), [])
            self.assertEqual(len(stratified_sample(items, len(items))), len(items))

        def test_invalid_sample_size_raises(self):
            items = make_items()
            with self.assertRaises(ValueError):
                stratified_sample(items, -1)
            with self.assertRaises(ValueError):
                stratified_sample(items, len(items) + 1)

        def test_sample_is_reproducible_with_seed(self):
            items = make_items()
            first = stratified_sample(items, 10, seed=7)
            second = stratified_sample(items, 10, seed=7)
            self.assertEqual([item["id"] for item in first], [item["id"] for item in second])

        def test_sample_preserves_input_order(self):
            items = make_items()
            sample = stratified_sample(items, 10, seed=1)
            positions = [items.index(item) for item in sample]
            self.assertEqual(positions, sorted(positions))

        def test_sample_respects_quotas(self):
            items = make_items()
            sample = stratified_sample(items, 10, seed=3)
            self.assertEqual(summarize_sample(sample), {"alpha": 5, "beta": 3, "gamma": 2})

        def test_summarize_sample(self):
            sample = [
                {"id": "1", "category": "alpha"},
                {"id": "2", "category": "alpha"},
                {"id": "3", "category": "beta"},
            ]
            self.assertEqual(summarize_sample(sample), {"alpha": 2, "beta": 1})

    unittest.main()
~~~

## 工程思考

抽样结果要能复现，所以「种子 + 抽样脚本版本 + 评测集版本」都应该记录下来；如果评测集增删了样本，同样的种子也会抽到不同内容，所以评测集变更时抽样结果会变，需要在报告里注明。`random.Random(seed)` 用独立的随机数生成器实例，不会影响全局 `random` 状态，适合在测试与脚本里使用。

分层抽样解决的是「类别覆盖」，不是「难度覆盖」：如果每个类别里都有简单题和难题，可以再按难度或来源做二级分层（复合键）。另外抽样会带来统计误差，小样本上的分数差异需要配合置信区间或配对检验来看，别把 100 条样本上 1 分的波动当成真实提升。

## 升级方向

可以加复合分层键（类别 + 难度）、按比例保留类别权重、导出抽样清单与种子到 JSON、支持从大文件流式读取时蓄水池抽样，以及与置信区间计算结合输出误差范围。

## 参考资料

- [Python random](https://docs.python.org/3/library/random.html)
- [Wikipedia: Stratified sampling](https://en.wikipedia.org/wiki/Stratified_sampling)
- [Wikipedia: Largest remainder method](https://en.wikipedia.org/wiki/Largest_remainder_method)
- [scikit-learn: StratifiedShuffleSplit](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.StratifiedShuffleSplit.html)
