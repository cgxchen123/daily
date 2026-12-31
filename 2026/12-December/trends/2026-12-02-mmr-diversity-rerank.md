---
title: "RAG 检索别把相似片段都塞进去：用 MMR 做多样性重排"
date: 2026-12-02
category: trends
tags: [trends, rag, retrieval, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# RAG 检索别把相似片段都塞进去：用 MMR 做多样性重排

> 补档说明：本文归档日期为 2026-12-02；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

向量检索按相似度取 top-k，返回的片段经常高度重复：同一篇文章的相邻段落、同一份文档里换了个说法的句子。k=5 里可能有 4 条在讲同一件事，真正的第二、第三个要点被挤掉。把这些片段都塞进上下文窗口，既浪费 token，又让模型只看到一个角度的信息。

单纯调大 k 不解决问题，重复片段只会更多。需要一种在“相关”和“不重复”之间折中的重排方法——Maximal Marginal Relevance（MMR）：每次从候选里挑一个与查询相关、同时与已选片段差异最大的文档。

## 核心原理

MMR 用一条打分公式决定下一轮选谁：

~~~text
score(d) = lambda * sim(query, d) - (1 - lambda) * max(sim(d, s) for s in selected)
~~~

- **第一轮**没有已选文档，冗余项为 0，等价于选最相关的文档；
- **λ 控制偏好**：`lambda_=1.0` 退化为纯相关性排序，`lambda_=0.0` 只追求多样性，常用范围是 `0.5～0.7`；
- **冗余度**取与所有已选文档相似度的最大值，只要和其中一条很像就会被扣分；
- **余弦相似度**手写实现，检查维度一致且向量非零；`similarity` 参数可注入自定义函数（比如内积或重叠度）；
- **平局处理**：分数相同时选索引更小的，保证结果可复现；
- **边界**：`k <= 0`、`lambda_` 超出 `[0, 1]`、文档维度与查询不一致都抛 `ValueError`；空文档列表返回 `[]`。

## 完整可运行代码

保存为 `mmr.py`，要求 Python 3.11+，只使用标准库。测试用三维小向量验证：重复片段在低 λ 下被跳过、高 λ 下保留、λ=1 纯相关性、λ=0 纯多样性、首轮选最相关、k 大于文档数、空列表、非法参数和自定义相似度函数。

~~~bash
python -m unittest -v mmr
~~~

完整代码如下：

~~~python
from __future__ import annotations

import math
import unittest
from typing import Callable, Sequence


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b):
        raise ValueError("vectors must have the same dimension")
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        raise ValueError("vectors must be non-zero")
    return dot / (norm_a * norm_b)


def mmr_rerank(
    query: Sequence[float],
    docs: Sequence[Sequence[float]],
    *,
    k: int,
    lambda_: float = 0.7,
    similarity: Callable[[Sequence[float], Sequence[float]], float] = cosine,
) -> list[int]:
    if not 0.0 <= lambda_ <= 1.0:
        raise ValueError("lambda_ must be between 0 and 1")
    if k <= 0:
        raise ValueError("k must be > 0")
    if not docs:
        return []
    for doc in docs:
        if len(doc) != len(query):
            raise ValueError("all vectors must have the same dimension")
    relevance = [similarity(query, doc) for doc in docs]
    selected: list[int] = []
    remaining = list(range(len(docs)))
    while remaining and len(selected) < k:
        def score(index: int) -> float:
            redundancy = max((similarity(docs[index], docs[chosen]) for chosen in selected), default=0.0)
            return lambda_ * relevance[index] - (1 - lambda_) * redundancy

        best = max(remaining, key=lambda index: (score(index), -index))
        selected.append(best)
        remaining.remove(best)
    return selected


class MmrTests(unittest.TestCase):
    QUERY = [1.0, 0.0]
    DOCS = [[1.0, 0.0], [1.0, 0.0], [0.2, 0.98]]

    def test_cosine_similarity_basics(self) -> None:
        self.assertAlmostEqual(cosine([1, 0], [1, 0]), 1.0)
        self.assertAlmostEqual(cosine([1, 0], [0, 1]), 0.0)
        self.assertAlmostEqual(cosine([1, 0], [-1, 0]), -1.0)
        self.assertAlmostEqual(cosine([1, 0], [1, 1]), 0.70710678, places=6)
        self.assertAlmostEqual(cosine([1, 2], [2, 4]), 1.0)

    def test_cosine_rejects_bad_vectors(self) -> None:
        with self.assertRaises(ValueError):
            cosine([1, 0], [1, 0, 0])
        with self.assertRaises(ValueError):
            cosine([0, 0], [1, 0])

    def test_diversity_prefers_new_direction(self) -> None:
        result = mmr_rerank(self.QUERY, self.DOCS, k=2, lambda_=0.3)
        self.assertEqual(result, [0, 2])

    def test_relevance_prefers_near_duplicate(self) -> None:
        result = mmr_rerank(self.QUERY, self.DOCS, k=2, lambda_=0.7)
        self.assertEqual(result, [0, 1])

    def test_lambda_one_is_pure_relevance(self) -> None:
        result = mmr_rerank(self.QUERY, self.DOCS, k=3, lambda_=1.0)
        self.assertEqual(result, [0, 1, 2])

    def test_lambda_zero_is_pure_diversity(self) -> None:
        result = mmr_rerank(self.QUERY, self.DOCS, k=2, lambda_=0.0)
        self.assertEqual(result, [0, 2])

    def test_first_pick_is_most_relevant(self) -> None:
        docs = [[0.1, 0.99], [1.0, 0.0], [0.5, 0.5]]
        result = mmr_rerank(self.QUERY, docs, k=1, lambda_=0.5)
        self.assertEqual(result, [1])

    def test_k_larger_than_documents_returns_all_without_duplicates(self) -> None:
        docs = [[1.0, 0.0], [0.0, 1.0], [0.7, 0.7]]
        result = mmr_rerank(self.QUERY, docs, k=10, lambda_=0.5)
        self.assertEqual(sorted(result), [0, 1, 2])
        self.assertEqual(len(result), len(set(result)))

    def test_empty_documents_returns_empty_list(self) -> None:
        self.assertEqual(mmr_rerank(self.QUERY, [], k=3), [])

    def test_invalid_arguments_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            mmr_rerank(self.QUERY, self.DOCS, k=0)
        with self.assertRaises(ValueError):
            mmr_rerank(self.QUERY, self.DOCS, k=2, lambda_=-0.1)
        with self.assertRaises(ValueError):
            mmr_rerank(self.QUERY, self.DOCS, k=2, lambda_=1.1)
        with self.assertRaises(ValueError):
            mmr_rerank(self.QUERY, [[1.0, 0.0, 0.0]], k=1)

    def test_custom_similarity_function_is_used(self) -> None:
        def overlap(a: Sequence[float], b: Sequence[float]) -> float:
            return float(sum(1 for x, y in zip(a, b) if x == y))

        query = [1.0, 0.0]
        docs = [[1.0, 0.0], [0.0, 0.0], [1.0, 1.0]]
        result = mmr_rerank(query, docs, k=2, lambda_=0.5, similarity=overlap)
        self.assertEqual(result[0], 0)
        self.assertEqual(sorted(result), [0, 1])


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

MMR 是贪心算法：每一步只看当前已选集合，不保证全局最优，但实现简单、效果稳定。复杂度是 `O(k · n · d)`（n 个候选、每次比较 k 个已选、向量维度 d），候选多时可以先按相关性截到 3～5 倍的 k 再做重排，或者把向量预先归一化后用内积代替余弦。

实际接入时，向量库通常先返回 `top_k=20` 的候选及其向量，再调用 `mmr_rerank(query_vec, doc_vecs, k=5, lambda_=0.6)` 得到索引，按索引重新取片段。如果片段带有来源文档 ID，可以先按来源去重（每个来源只留最相关的一条）再做 MMR，两层去重对长文档效果更明显。

λ 没有通用最优值：问答类任务偏重相关性（0.7 左右），需要覆盖多个方面的总结或调研任务可以调低（0.5 左右）。调参时固定同一批查询和评测指标（比如要点覆盖率或人工评分），不要凭单次输出下结论。

## 升级方向

可以支持加权 MMR（给不同来源或时间新的片段加权）、用 numpy 向量化加速、结合交叉编码器重排模型的分数作为相关性项，以及把“来源去重”做成前置过滤器。对超长候选列表，还可以先用聚类选出代表，再在代表之间做 MMR。

## 参考资料

- [The Use of MMR, Diversity-Based Reranking for Reordering Documents (Carbonell & Goldstein, 1998)](https://dl.acm.org/doi/10.1145/290941.291025)
- [Python math](https://docs.python.org/3/library/math.html)
- [Python typing](https://docs.python.org/3/library/typing.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
- [Sentence Transformers: Semantic Search](https://www.sbert.net/examples/applications/semantic-search/README.html)
