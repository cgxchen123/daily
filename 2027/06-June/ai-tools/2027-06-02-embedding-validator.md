---
title: "向量维度不齐别等检索报错：embedding 数据体检与余弦相似度"
date: 2027-06-02
category: ai-tools
tags: [ai-tools, embeddings, validation, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 向量维度不齐别等检索报错：embedding 数据体检与余弦相似度

## 真实痛点

把一批 embedding 写进向量库之前，很少有人逐条检查：换了模型导致新向量 1536 维、旧数据 768 维混在一起；某次请求返回了 `NaN` 或空向量；列表里混进一条字符串；或者某条向量全是 0——余弦相似度算出来是 `0/0`。这些问题在写入时不会报错，等到检索时才出现「维度不匹配」或分数全是 `NaN`，排查起来要翻半天。本文写一个写入前的体检函数，外加余弦相似度与 top-k 检索的实现，把问题拦在入库之前。

## 核心原理

- **`validate_embeddings(vectors, expected_dim=None)`**：返回问题字符串列表，不抛异常，一次跑完所有向量：
  - 输入为空 → `no vectors provided`；
  - 每条必须是 list/tuple，空向量记 `empty`；
  - 第一条的长度作为基准维度（或使用 `expected_dim`），后续长度不一致记 `dimension X does not match Y` 并跳过该条的数值检查；
  - 元素必须是 `int`/`float` 且不能是 `bool`，`math.isfinite` 拒绝 `NaN` 与 `Inf`；
  - 所有元素都是 0 的向量记 `all zeros`。
- **`cosine_similarity(a, b)`**：`dot / (norm_a * norm_b)`；维度不同、空向量、零向量抛 `EmbeddingError`。
- **`top_k_similar(query, candidates, k=3)`**：对每个候选算余弦相似度并保留 6 位小数，按分数降序、同分按原索引升序排序，返回 `[{"index", "score"}]` 前 `k` 条；`k` 为负抛错，`k` 大于候选数时返回全部。

## 完整可运行代码

保存为 `embedding_validator.py`，要求 Python 3.11+，只使用标准库。测试覆盖合法向量、`expected_dim` 匹配与不匹配、维度不一致、空向量、非列表、非数字元素、布尔元素、NaN、Inf、全零向量、空输入、余弦相同/正交/相反、维度不匹配报错、零向量报错、top-k 排序、k 大于候选数、k 为 0、负 k 报错，共 21 个用例。

~~~bash
python -m unittest -v embedding_validator
~~~

完整代码如下：

~~~python
"""Validate embedding vectors and compute cosine similarity / top-k matches."""

from __future__ import annotations

import math


class EmbeddingError(ValueError):
    pass


def validate_embeddings(vectors, expected_dim: int | None = None) -> list[str]:
    issues: list[str] = []
    if not isinstance(vectors, (list, tuple)) or len(vectors) == 0:
        return ["no vectors provided"]
    dim = expected_dim
    for index, vector in enumerate(vectors):
        if not isinstance(vector, (list, tuple)):
            issues.append(f"vector {index}: expected a list, got {type(vector).__name__}")
            continue
        if len(vector) == 0:
            issues.append(f"vector {index}: empty")
            continue
        if dim is None:
            dim = len(vector)
        elif len(vector) != dim:
            issues.append(f"vector {index}: dimension {len(vector)} does not match {dim}")
            continue
        bad_value = False
        for value in vector:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                issues.append(f"vector {index}: non-numeric value {value!r}")
                bad_value = True
                break
            if not math.isfinite(value):
                issues.append(f"vector {index}: non-finite value {value!r}")
                bad_value = True
                break
        if not bad_value and all(float(value) == 0.0 for value in vector):
            issues.append(f"vector {index}: all zeros")
    return issues


def cosine_similarity(a, b) -> float:
    if len(a) != len(b):
        raise EmbeddingError(f"dimension mismatch: {len(a)} != {len(b)}")
    if len(a) == 0:
        raise EmbeddingError("vectors must not be empty")
    dot = sum(float(x) * float(y) for x, y in zip(a, b))
    norm_a = math.sqrt(sum(float(x) ** 2 for x in a))
    norm_b = math.sqrt(sum(float(y) ** 2 for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        raise EmbeddingError("zero vector has no cosine similarity")
    return dot / (norm_a * norm_b)


def top_k_similar(query, candidates, k: int = 3) -> list[dict]:
    if k < 0:
        raise EmbeddingError("k must be non-negative")
    scored = [
        {"index": index, "score": round(cosine_similarity(query, candidate), 6)}
        for index, candidate in enumerate(candidates)
    ]
    scored.sort(key=lambda item: (-item["score"], item["index"]))
    return scored[:k]


if __name__ == "__main__":
    import unittest

    class EmbeddingValidatorTests(unittest.TestCase):
        def test_valid_vectors(self):
            self.assertEqual(validate_embeddings([[1.0, 0.0], [0.0, 1.0]]), [])

        def test_expected_dim_matches(self):
            self.assertEqual(validate_embeddings([[1, 2, 3]], expected_dim=3), [])

        def test_expected_dim_mismatch(self):
            issues = validate_embeddings([[1, 2, 3]], expected_dim=4)
            self.assertTrue(any("does not match 4" in issue for issue in issues))

        def test_inconsistent_dimensions(self):
            issues = validate_embeddings([[1.0, 2.0], [1.0, 2.0, 3.0]])
            self.assertEqual(len(issues), 1)
            self.assertIn("vector 1", issues[0])

        def test_empty_vector(self):
            self.assertIn("empty", validate_embeddings([[]])[0])

        def test_non_list_vector(self):
            issues = validate_embeddings(["not a vector"])
            self.assertIn("expected a list", issues[0])

        def test_non_numeric_element(self):
            issues = validate_embeddings([["1.0", 2.0]])
            self.assertIn("non-numeric", issues[0])

        def test_bool_element_rejected(self):
            issues = validate_embeddings([[True, 1.0]])
            self.assertIn("non-numeric", issues[0])

        def test_nan_rejected(self):
            issues = validate_embeddings([[float("nan"), 1.0]])
            self.assertIn("non-finite", issues[0])

        def test_inf_rejected(self):
            issues = validate_embeddings([[float("inf"), 1.0]])
            self.assertIn("non-finite", issues[0])

        def test_all_zero_vector_flagged(self):
            issues = validate_embeddings([[0.0, 0.0]])
            self.assertIn("all zeros", issues[0])

        def test_no_vectors(self):
            self.assertEqual(validate_embeddings([]), ["no vectors provided"])

        def test_cosine_identical(self):
            self.assertAlmostEqual(cosine_similarity([1.0, 2.0], [1.0, 2.0]), 1.0)

        def test_cosine_orthogonal(self):
            self.assertAlmostEqual(cosine_similarity([1.0, 0.0], [0.0, 1.0]), 0.0)

        def test_cosine_opposite(self):
            self.assertAlmostEqual(cosine_similarity([1.0, 0.0], [-1.0, 0.0]), -1.0)

        def test_cosine_dimension_mismatch_raises(self):
            with self.assertRaises(EmbeddingError):
                cosine_similarity([1.0, 2.0], [1.0])

        def test_cosine_zero_vector_raises(self):
            with self.assertRaises(EmbeddingError):
                cosine_similarity([0.0, 0.0], [1.0, 0.0])

        def test_top_k_order(self):
            query = [1.0, 0.0]
            candidates = [[0.0, 1.0], [1.0, 0.0], [0.6, 0.8]]
            result = top_k_similar(query, candidates, k=2)
            self.assertEqual([item["index"] for item in result], [1, 2])
            self.assertAlmostEqual(result[0]["score"], 1.0)
            self.assertAlmostEqual(result[1]["score"], 0.6)

        def test_top_k_larger_than_candidates(self):
            result = top_k_similar([1.0, 0.0], [[1.0, 0.0], [0.0, 1.0]], k=5)
            self.assertEqual(len(result), 2)

        def test_top_k_zero(self):
            self.assertEqual(top_k_similar([1.0, 0.0], [[1.0, 0.0]], k=0), [])

        def test_top_k_negative_raises(self):
            with self.assertRaises(EmbeddingError):
                top_k_similar([1.0, 0.0], [], k=-1)

    unittest.main()
~~~

## 工程思考

为什么 `validate_embeddings` 返回列表而不是抛异常？入库前的数据往往成百上千条，一次列出所有问题比遇到第一条就中断更有用；调用方可以按问题类型决定是全部拒绝还是过滤掉坏数据。而 `cosine_similarity` 这种单次计算的函数，非法输入直接抛错更合适——算不出就是算不出，静默返回 `0` 会让排序结果悄悄出错。

为什么 `bool` 要单独排除？Python 里 `isinstance(True, int)` 是 `True`，`True` 会被当成 1.0 混进向量——`[True, False]` 变成 `[1.0, 0.0]` 是一个合法的单位向量。JSON 里 `true` 出现在向量数组中通常说明数据源写错了，应该在体检时抓出来。

为什么全零向量要报警？余弦相似度对零向量无定义（除以 0），而且全零向量和任何查询的相似度都无法排序。它常见于「文本为空时 embedding 接口返回的默认值」，如果不拦截，这条数据在检索里永远是 NaN 或者被排到最前/最后，行为不确定。

## 升级方向

可以把体检结果接进批量入库流程（发现问题就跳过该批）、支持把向量归一化后再存（省掉每次检索时的除法）、按 `expected_dim` 从模型配置读取期望维度，或者增加 L2 范数分布统计来发现异常缩放。

## 参考资料

- [Python math — math.isfinite](https://docs.python.org/3/library/math.html#math.isfinite)
- [Wikipedia — Cosine similarity](https://en.wikipedia.org/wiki/Cosine_similarity)
- [Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks (arXiv:1908.10084)](https://arxiv.org/abs/1908.10084)
