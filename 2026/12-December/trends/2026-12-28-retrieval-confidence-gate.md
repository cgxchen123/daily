---
title: "检索结果别只看最高分：用阈值与 top1-top2 间隔判断是否可信"
date: 2026-12-28
category: trends
tags: [trends, rag, retrieval, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 检索结果别只看最高分：用阈值与 top1-top2 间隔判断是否可信

> 补档说明：本文归档日期为 2026-12-28；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

RAG 检索返回 top-1 片段，余弦相似度 0.72——该不该把它交给模型？只设一个阈值很难调：阈值高了，语义相关但措辞不同的片段被丢掉；阈值低了，不相关的片段也被塞进上下文，模型照着无关内容编答案。更麻烦的是两个片段分数都在 0.8 附近，最高分和次高分只差 0.005，说明检索根本分不清哪个更相关，这时直接取 top-1 也是碰运气。

除了“最高分够不够高”，还需要看“最高分比第二名高多少”。用阈值判断是否达到最低相关性，用 top1 与 top2 的间隔（margin）判断是否明确胜出，把结果分成 `hit`、`ambiguous`、`miss` 三种，下游可以分别处理。

## 核心原理

- **余弦相似度**：`cosine(a, b)` 手写实现，检查维度一致且向量非零。
- **打分排序**：`decide()` 计算查询与每个文档的相似度，按分数降序、平局按索引升序排列，取 top-1 与 top-2。
- **三种状态**：
  - `best_score < threshold` → `miss`（最高分都不到阈值，应该拒答或换检索方式）；
  - 否则如果 `margin = best_score - second_score < min_margin` → `ambiguous`（有两个难分高下的候选）；
  - 否则 → `hit`（明确命中）。
- **返回值**：`Decision(status, best_index, best_score, second_score, margin)`，下游可以看到完整数字用于日志与调参；只有单个文档时 `second_score` 与 `margin` 为 `None`，按分数直接判 `hit` 或 `miss`；空文档列表返回 `miss`、`best_index=None`。
- **边界**：`best_score == threshold` 算通过，`margin == min_margin` 也算通过；`threshold` 必须在 `[0, 1]`，`min_margin >= 0`，否则抛 `ValueError`。

## 完整可运行代码

保存为 `retrieval_gate.py`，要求 Python 3.11+，只使用标准库。测试覆盖余弦基础、明确命中、低于阈值未命中、分数接近的模糊状态、单文档无 margin、空文档、平局取小索引、边界值与非法参数。

~~~bash
python -m unittest -v retrieval_gate
~~~

完整代码如下：

~~~python
from __future__ import annotations

import math
import unittest
from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class Decision:
    status: str
    best_index: int | None
    best_score: float
    second_score: float | None
    margin: float | None


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b):
        raise ValueError("vectors must have the same dimension")
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        raise ValueError("vectors must be non-zero")
    return dot / (norm_a * norm_b)


def decide(
    query: Sequence[float],
    docs: Sequence[Sequence[float]],
    *,
    threshold: float = 0.75,
    min_margin: float = 0.05,
) -> Decision:
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("threshold must be in [0, 1]")
    if min_margin < 0.0:
        raise ValueError("min_margin must be >= 0")
    if not docs:
        return Decision(status="miss", best_index=None, best_score=0.0, second_score=None, margin=None)
    scores = sorted(
        ((cosine(query, doc), index) for index, doc in enumerate(docs)),
        key=lambda item: (-item[0], item[1]),
    )
    best_score, best_index = scores[0]
    second_score = scores[1][0] if len(scores) > 1 else None
    margin = best_score - second_score if second_score is not None else None
    if best_score < threshold:
        return Decision(status="miss", best_index=best_index, best_score=best_score, second_score=second_score, margin=margin)
    if margin is not None and margin < min_margin:
        return Decision(status="ambiguous", best_index=best_index, best_score=best_score, second_score=second_score, margin=margin)
    return Decision(status="hit", best_index=best_index, best_score=best_score, second_score=second_score, margin=margin)


class RetrievalGateTests(unittest.TestCase):
    QUERY = [1.0, 0.0]

    def test_cosine_basics(self) -> None:
        self.assertAlmostEqual(cosine([1, 0], [1, 0]), 1.0)
        self.assertAlmostEqual(cosine([1, 0], [0, 1]), 0.0)
        self.assertAlmostEqual(cosine([1, 0], [-1, 0]), -1.0)

    def test_clear_hit(self) -> None:
        decision = decide(self.QUERY, [[1.0, 0.0], [0.0, 1.0]])
        self.assertEqual(decision.status, "hit")
        self.assertEqual(decision.best_index, 0)
        self.assertAlmostEqual(decision.best_score, 1.0)
        self.assertAlmostEqual(decision.second_score, 0.0)
        self.assertAlmostEqual(decision.margin, 1.0)

    def test_below_threshold_is_miss(self) -> None:
        decision = decide(self.QUERY, [[0.0, 1.0], [0.2, 0.98]])
        self.assertEqual(decision.status, "miss")
        self.assertEqual(decision.best_index, 1)
        self.assertAlmostEqual(decision.best_score, 0.2, places=3)
        self.assertAlmostEqual(decision.second_score, 0.0)

    def test_close_scores_are_ambiguous(self) -> None:
        decision = decide(self.QUERY, [[1.0, 0.0], [1.0, 0.0]])
        self.assertEqual(decision.status, "ambiguous")
        self.assertEqual(decision.best_index, 0)
        self.assertEqual(decision.margin, 0.0)

    def test_single_document_has_no_margin(self) -> None:
        hit = decide(self.QUERY, [[1.0, 0.0]])
        self.assertEqual(hit.status, "hit")
        self.assertIsNone(hit.second_score)
        self.assertIsNone(hit.margin)
        miss = decide(self.QUERY, [[0.0, 1.0]])
        self.assertEqual(miss.status, "miss")
        self.assertIsNone(miss.margin)

    def test_empty_documents_is_miss(self) -> None:
        decision = decide(self.QUERY, [])
        self.assertEqual(decision.status, "miss")
        self.assertIsNone(decision.best_index)
        self.assertEqual(decision.best_score, 0.0)
        self.assertIsNone(decision.second_score)

    def test_tie_prefers_lower_index(self) -> None:
        decision = decide(self.QUERY, [[1.0, 0.0], [1.0, 0.0]], min_margin=0.0)
        self.assertEqual(decision.status, "hit")
        self.assertEqual(decision.best_index, 0)

    def test_boundaries_are_inclusive(self) -> None:
        hit = decide(self.QUERY, [[0.0, 1.0]], threshold=0.0)
        self.assertEqual(hit.status, "hit")
        decision = decide(self.QUERY, [[1.0, 0.0], [0.0, 1.0]], min_margin=1.0)
        self.assertEqual(decision.status, "hit")

    def test_invalid_arguments_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            decide(self.QUERY, [[1.0, 0.0]], threshold=-0.1)
        with self.assertRaises(ValueError):
            decide(self.QUERY, [[1.0, 0.0]], threshold=1.1)
        with self.assertRaises(ValueError):
            decide(self.QUERY, [[1.0, 0.0]], min_margin=-0.01)
        with self.assertRaises(ValueError):
            decide(self.QUERY, [[1.0, 0.0, 0.0]])
        with self.assertRaises(ValueError):
            decide([0.0, 0.0], [[1.0, 0.0]])


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

三种状态对应不同策略：`hit` 可以直接把片段交给模型；`ambiguous` 可以把两个候选都放进上下文让模型自己选，或者向用户追问澄清；`miss` 应该拒答、提示没有找到资料，或者退回关键词检索。把 `Decision` 写进日志，能统计线上 `hit`/`ambiguous`/`miss` 的比例，`ambiguous` 过多说明索引里重复内容多（可以配合 MMR 去重），`miss` 过多说明阈值太高或知识库覆盖不足。

阈值与 margin 要在标注集上调：用一批问题与人工标注的相关片段，画出不同阈值下的召回与误检曲线，选一个平衡点。不同 embedding 模型的分数分布差异很大，阈值不能跨模型复用，换模型后必须重新校准。多路检索时，可以先用 RRF 融合 BM25 与向量的排名，再对融合后的候选算分数做判断，或直接让重排模型打分。

## 升级方向

可以按查询类型动态调整阈值、用 bootstrap 给分数加置信区间、结合交叉编码器重排分数、把 `Decision` 序列化为 JSON 写入检索日志，以及支持“多候选并列”时返回全部候选索引。

## 参考资料

- [Sentence Transformers: Semantic Search](https://www.sbert.net/examples/applications/semantic-search/README.html)
- [Pinecone: Rerankers and Two-Stage Retrieval](https://www.pinecone.io/learn/series/rag/rerankers/)
- [Python math](https://docs.python.org/3/library/math.html)
- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
