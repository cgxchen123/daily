---
title: "向量检索前先归一化：余弦相似度与 top-k 的几个坑"
date: 2027-01-02
category: ai-tools
tags: [ai-tools, embedding, 向量检索, python]
difficulty: intermediate
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 向量检索前先归一化：余弦相似度与 top-k 的几个坑

## 真实痛点

自己算 embedding 相似度时，常见三个坑：有的模型或库返回的是已归一化向量，有的没归一化，直接点积会把“向量长”当成“更相似”；空文本或模型调用失败返回零向量，余弦相似度除零变成 `NaN`，一排序全乱；两条文本 embedding 相同，余弦算出来是 `0.9999999999999998` 而不是 `1.0`，阈值比较时飘忽不定。top-k 还有个小坑：同分时顺序随机，分页或重复查询结果对不上。

把归一化、余弦相似度、阈值过滤和稳定排序封装成几个小函数，就能避开这些。

## 核心原理

- **`normalize_vector(vector)`**：用 `math.hypot(*vector)` 算 L2 范数再逐项相除；零向量直接返回同长度零向量，不做除零。
- **`dot(left, right)`**：先校验维度一致，不一致抛 `ValueError`，避免把不同模型的 embedding 混在一起算。
- **`cosine_similarity(left, right)`**：先各自归一化再点积。这样无论输入是否已归一化，结果都落在 `[-1, 1]`；零向量与任何向量的相似度返回 `0.0`，不产生 `NaN`。
- **`is_normalized(vector)`**：检查 L2 范数是否在 `1.0 ± 1e-9` 内，用来验证入库向量是否统一归一化。
- **`top_k(query, items, k, min_score)`**：对 `(id, vector)` 列表逐个算相似度，先按 `min_score` 过滤，再按分数降序、同分按 id 升序排序，最后截断前 `k` 个。排序键用 `(-score, item_id)`，保证同分时结果稳定。
- **`average_vector(vectors)`**：求类中心或聚类中心时先跳过零向量再取平均，最后归一化；全是零向量或维度不一致时抛 `ValueError`。

## 完整可运行代码

保存为 `vector_search.py`，要求 Python 3.11+，只使用标准库。测试覆盖归一化后单位长度、零向量保持零、同方向/正交/反方向的余弦、零向量相似度为 0、维度不一致报错、top-k 排序过滤截断、同分按 id 排序，以及平均向量忽略零向量。

~~~bash
python -m unittest -v vector_search
~~~

完整代码如下：

~~~python
"""向量相似度与 top-k 检索：归一化、余弦相似度与稳定排序。"""

import math


def normalize_vector(vector):
    norm = math.hypot(*vector)
    if norm == 0.0:
        return [0.0 for _ in vector]
    return [value / norm for value in vector]


def dot(left, right):
    if len(left) != len(right):
        raise ValueError(f"dimension mismatch: {len(left)} != {len(right)}")
    return sum(a * b for a, b in zip(left, right))


def cosine_similarity(left, right):
    if len(left) != len(right):
        raise ValueError(f"dimension mismatch: {len(left)} != {len(right)}")
    left_norm = normalize_vector(left)
    right_norm = normalize_vector(right)
    return dot(left_norm, right_norm)


def is_normalized(vector, tolerance=1e-9):
    return abs(math.hypot(*vector) - 1.0) <= tolerance


def top_k(query, items, k=3, min_score=0.0):
    scored = []
    for item_id, vector in items:
        score = cosine_similarity(query, vector)
        if score >= min_score:
            scored.append((item_id, score))
    scored.sort(key=lambda pair: (-pair[1], pair[0]))
    return scored[:k]


def average_vector(vectors):
    non_zero = [vector for vector in vectors if math.hypot(*vector) > 0.0]
    if not non_zero:
        raise ValueError("average_vector needs at least one non-zero vector")
    size = len(non_zero[0])
    for vector in non_zero:
        if len(vector) != size:
            raise ValueError("dimension mismatch in vectors")
    mean = [sum(values) / len(non_zero) for values in zip(*non_zero)]
    return normalize_vector(mean)


if __name__ == "__main__":
    import unittest

    class VectorSearchTest(unittest.TestCase):
        def test_normalize_vector_unit_length(self):
            vector = normalize_vector([3.0, 4.0])
            self.assertAlmostEqual(vector[0], 0.6)
            self.assertAlmostEqual(vector[1], 0.8)
            self.assertTrue(is_normalized(vector))

        def test_normalize_zero_vector_stays_zero(self):
            self.assertEqual(normalize_vector([0.0, 0.0]), [0.0, 0.0])
            self.assertFalse(is_normalized([0.0, 0.0]))

        def test_cosine_same_direction(self):
            self.assertAlmostEqual(cosine_similarity([1.0, 2.0], [2.0, 4.0]), 1.0)

        def test_cosine_orthogonal(self):
            self.assertAlmostEqual(cosine_similarity([1.0, 0.0], [0.0, 1.0]), 0.0)

        def test_cosine_opposite(self):
            self.assertAlmostEqual(cosine_similarity([1.0, 2.0], [-1.0, -2.0]), -1.0)

        def test_zero_vector_similarity_is_zero(self):
            self.assertEqual(cosine_similarity([0.0, 0.0], [1.0, 2.0]), 0.0)

        def test_dimension_mismatch_raises(self):
            with self.assertRaises(ValueError):
                cosine_similarity([1.0, 2.0], [1.0])
            with self.assertRaises(ValueError):
                dot([1.0], [1.0, 2.0])

        def test_top_k_sorted_filtered_and_limited(self):
            query = [1.0, 0.0]
            items = [
                ("c", [0.0, 1.0]),
                ("a", [2.0, 0.0]),
                ("b", [1.0, 1.0]),
                ("d", [-1.0, 0.0]),
            ]
            result = top_k(query, items, k=2, min_score=0.1)
            self.assertEqual([item_id for item_id, _ in result], ["a", "b"])
            self.assertAlmostEqual(result[0][1], 1.0)
            self.assertAlmostEqual(result[1][1], 1.0 / math.sqrt(2))

        def test_top_k_ties_break_by_id(self):
            query = [1.0, 0.0]
            items = [("b", [1.0, 1.0]), ("a", [1.0, 1.0]), ("c", [1.0, 0.0])]
            result = top_k(query, items, k=3, min_score=0.0)
            self.assertEqual([item_id for item_id, _ in result], ["c", "a", "b"])

        def test_average_vector_ignores_zero_and_normalizes(self):
            mean = average_vector([[1.0, 0.0], [0.0, 0.0], [1.0, 0.0]])
            self.assertAlmostEqual(mean[0], 1.0)
            self.assertAlmostEqual(mean[1], 0.0)
            self.assertTrue(is_normalized(mean))
            with self.assertRaises(ValueError):
                average_vector([[0.0, 0.0]])

    unittest.main()
~~~

## 工程思考

如果入库前所有向量都已 L2 归一化，余弦相似度就等于点积，可以直接用矩阵乘法或向量索引的 inner product 模式，速度更快；但前提是入库和查询用同一套归一化流程，并且记录 embedding 模型版本——换模型后维度和模长分布都可能变，混算结果没有意义。

阈值不要卡在某个精确边界。浮点误差让相同文本的余弦可能是 `0.9999999999999998`，判断“是否重复”时给 `1e-6` 的容差，或者在展示前 `round(score, 4)`；用 `min_score` 过滤低分结果，比只取 top-k 更稳，能避免“全是低分也硬塞 k 条”。

数据量到十万级以上时，自己算全量余弦会变慢，可以换 FAISS、hnswlib 或 sqlite-vec 这类向量索引；但它们通常只负责近似最近邻，归一化、零向量过滤、同分排序和阈值这些语义还是要自己在入库与查询两侧统一。

## 升级方向

可以支持批量矩阵运算、按 `min_score` 与 `max_results` 组合分页、带容差的重复检测、把向量与模型版本、归一化标记一起存进索引，以及在查询时校验维度与模型版本是否一致。

## 参考资料

- [Python math.hypot](https://docs.python.org/3/library/math.html#math.hypot)
- [Wikipedia: Cosine similarity](https://en.wikipedia.org/wiki/Cosine_similarity)
- [NumPy linalg.norm](https://numpy.org/doc/stable/reference/generated/numpy.linalg.norm.html)
- [Sentence Transformers: Semantic Search](https://www.sbert.net/)
