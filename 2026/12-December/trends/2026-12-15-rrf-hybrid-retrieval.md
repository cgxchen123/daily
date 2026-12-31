---
title: "关键词和向量分数不能直接相加：用 RRF 融合两路检索结果"
date: 2026-12-15
category: trends
tags: [trends, rag, retrieval, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 关键词和向量分数不能直接相加：用 RRF 融合两路检索结果

> 补档说明：本文归档日期为 2026-12-15；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

混合检索（hybrid search）同时跑关键词检索（BM25）和向量检索，常见融合写法是 `0.5 * bm25_score + 0.5 * vector_score`。问题在于两路分数量纲完全不同：BM25 分数没有上限、随语料变化，余弦相似度落在 `[-1, 1]`；min-max 归一化又会被离群值影响，换一批数据权重就要重调。

Reciprocal Rank Fusion（RRF）绕开了分数：只看每个文档在各路结果里的排名，把 `1 / (k + rank)` 加起来。不同检索器的分数含义无关紧要，只要有排名就能融合，实现只有十几行，效果却很稳。

## 核心原理

- **公式**：`score(d) = Σ weight_s / (k + rank_s(d))`，其中 `rank` 从 1 开始，`k` 默认 60，用来平滑头部与尾部的排名差异。
- **输入**：`rankings` 是 `{来源名: [文档 ID, ...]}` 的映射，例如 `{"bm25": [...], "vector": [...]}`；每个来源的列表按相关性从高到低排列。
- **权重**：`weights` 可选，给某一路更高权重（比如向量 2.0）；权重来源必须在 `rankings` 里且大于 0。
- **结果**：`Ranked(doc_id, score, ranks)`，`ranks` 记录该文档在每个来源里的排名，方便排查“它为什么排在前面”；按分数降序、分数相同按 `doc_id` 字典序，保证结果确定。
- **校验**：`k <= 0`、`limit <= 0`、同一来源里重复出现同一文档、权重为未知来源或非正数，都抛 `ValueError`。
- **截断**：`limit` 在融合排序之后截断，不影响其他文档的分数计算。

## 完整可运行代码

保存为 `rrf.py`，要求 Python 3.11+，只使用标准库。测试覆盖单路排序、两路分数相加、两路都命中的文档胜出、平局字典序、权重倾斜、`k` 对分差的影响、`limit` 截断、重复文档、非法参数和空输入。

~~~bash
python -m unittest -v rrf
~~~

完整代码如下：

~~~python
from __future__ import annotations

import unittest
from dataclasses import dataclass
from typing import Mapping, Sequence


@dataclass(frozen=True)
class Ranked:
    doc_id: str
    score: float
    ranks: tuple[tuple[str, int], ...]


def reciprocal_rank_fusion(
    rankings: Mapping[str, Sequence[str]],
    *,
    k: int = 60,
    weights: Mapping[str, float] | None = None,
    limit: int | None = None,
) -> list[Ranked]:
    if k <= 0:
        raise ValueError("k must be > 0")
    if limit is not None and limit <= 0:
        raise ValueError("limit must be > 0 or None")
    weights = {} if weights is None else dict(weights)
    for name in weights:
        if name not in rankings:
            raise ValueError(f"weight for unknown ranking: {name}")
    for name, weight in weights.items():
        if weight <= 0:
            raise ValueError(f"weight for {name} must be > 0")
    scores: dict[str, float] = {}
    ranks: dict[str, list[tuple[str, int]]] = {}
    for source, docs in rankings.items():
        weight = weights.get(source, 1.0)
        seen: set[str] = set()
        for position, doc_id in enumerate(docs, start=1):
            if doc_id in seen:
                raise ValueError(f"duplicate document {doc_id!r} in ranking {source!r}")
            seen.add(doc_id)
            scores[doc_id] = scores.get(doc_id, 0.0) + weight / (k + position)
            ranks.setdefault(doc_id, []).append((source, position))
    ordered = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    results = [Ranked(doc_id=doc_id, score=score, ranks=tuple(ranks[doc_id])) for doc_id, score in ordered]
    if limit is not None:
        results = results[:limit]
    return results


class RrfTests(unittest.TestCase):
    def test_single_ranking_keeps_order(self) -> None:
        results = reciprocal_rank_fusion({"bm25": ["a", "b", "c"]})
        self.assertEqual([item.doc_id for item in results], ["a", "b", "c"])
        self.assertAlmostEqual(results[0].score, 1 / 61)
        self.assertAlmostEqual(results[2].score, 1 / 63)
        self.assertEqual(results[0].ranks, (("bm25", 1),))

    def test_scores_are_summed_across_rankings(self) -> None:
        results = reciprocal_rank_fusion({"bm25": ["a", "b"], "vector": ["b", "a"]})
        self.assertEqual([item.doc_id for item in results], ["a", "b"])
        self.assertAlmostEqual(results[0].score, 1 / 61 + 1 / 62)
        self.assertEqual(results[0].ranks, (("bm25", 1), ("vector", 2)))

    def test_document_found_by_both_rankings_wins(self) -> None:
        results = reciprocal_rank_fusion({"bm25": ["a", "b", "c"], "vector": ["c", "d"]})
        self.assertEqual([item.doc_id for item in results], ["c", "a", "b", "d"])
        self.assertAlmostEqual(results[0].score, 1 / 63 + 1 / 61)

    def test_ties_are_broken_alphabetically(self) -> None:
        results = reciprocal_rank_fusion({"left": ["b", "a"], "right": ["a", "b"]})
        self.assertEqual([item.doc_id for item in results], ["a", "b"])

    def test_weights_shift_the_balance(self) -> None:
        rankings = {"bm25": ["a", "b"], "vector": ["b", "a"]}
        unweighted = reciprocal_rank_fusion(rankings)
        weighted = reciprocal_rank_fusion(rankings, weights={"vector": 3.0})
        self.assertEqual(unweighted[0].doc_id, "a")
        self.assertEqual(weighted[0].doc_id, "b")
        self.assertAlmostEqual(weighted[0].score, 1 / 62 + 3 / 61)

    def test_k_changes_score_gaps(self) -> None:
        small_k = reciprocal_rank_fusion({"bm25": ["a", "b"]}, k=1)
        large_k = reciprocal_rank_fusion({"bm25": ["a", "b"]}, k=100)
        self.assertGreater(small_k[0].score - small_k[1].score, large_k[0].score - large_k[1].score)

    def test_limit_truncates_results(self) -> None:
        results = reciprocal_rank_fusion({"bm25": ["a", "b", "c"]}, limit=2)
        self.assertEqual([item.doc_id for item in results], ["a", "b"])
        all_results = reciprocal_rank_fusion({"bm25": ["a", "b"]}, limit=10)
        self.assertEqual(len(all_results), 2)

    def test_duplicate_documents_in_one_ranking_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            reciprocal_rank_fusion({"bm25": ["a", "a"]})

    def test_invalid_arguments_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            reciprocal_rank_fusion({"bm25": ["a"]}, k=0)
        with self.assertRaises(ValueError):
            reciprocal_rank_fusion({"bm25": ["a"]}, limit=0)
        with self.assertRaises(ValueError):
            reciprocal_rank_fusion({"bm25": ["a"]}, weights={"vector": 2.0})
        with self.assertRaises(ValueError):
            reciprocal_rank_fusion({"bm25": ["a"]}, weights={"bm25": 0})

    def test_empty_rankings(self) -> None:
        self.assertEqual(reciprocal_rank_fusion({}), [])
        self.assertEqual(reciprocal_rank_fusion({"bm25": []}), [])


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

`k=60` 来自 RRF 原论文的经验值，排名第 1 与第 2 的分数差是 `1/61 - 1/62 ≈ 0.00026`，排名靠后的差异更小——这样单个检索器的“第一名”不会压倒另一个检索器的一致推荐。想让头部差异更明显可以调小 `k`（比如 10），想让融合更平滑可以调大。

权重是调优的主要旋钮：如果语料里专有名词、编号很多，关键词检索更可靠，可以把 `bm25` 权重调高；语义问答类查询则偏向 `vector`。调参时固定评测集，用 Recall@K、MRR 或人工评分比较纯 BM25、纯向量和不同权重的融合结果，不要只看一两个查询。

`ranks` 字段在调试时很有用：某个文档排第一是因为两路都进了前三，还是因为 BM25 排第一而向量没召回，一眼就能看出来。RRF 只利用排名、不利用分数置信度；如果某一路检索器能给出可靠的分数，可以考虑分数加权融合或训练一个重排模型。

## 升级方向

可以支持按查询类型动态调整权重、把 RRF 结果再交给交叉编码器重排、结合 MMR 去重、把 `Ranked` 序列化为 JSON 写入检索日志，以及用评测集自动搜索 `k` 与权重组合。

## 参考资料

- [Cormack, Clarke & Buettcher (2009): Reciprocal Rank Fusion outperforms Condorcet and individual Rank Learning Methods](https://dl.acm.org/doi/10.1145/1571941.1572114)
- [Elasticsearch: Reciprocal rank fusion](https://www.elastic.co/guide/en/elasticsearch/reference/current/rrf.html)
- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [Python typing](https://docs.python.org/3/library/typing.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
