---
title: "别为同一段文本反复算向量：用内容寻址缓存 embedding 调用"
date: 2027-01-25
category: ai-tools
tags: [ai-tools, embedding, 缓存, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 别为同一段文本反复算向量：用内容寻址缓存 embedding 调用

## 真实痛点

RAG 入库任务重跑一遍，同样的几千个文本块又调一次 embedding 接口——按 token 计费，重复花钱还慢。线上查询也有大量重复问题，每次都要算一遍向量。缓存 embedding 很简单：以文本内容的 SHA-256 作为 key，第一次算完存起来，内容相同直接返回；批量调用时只把未缓存的、去重后的文本发给模型，再按原顺序拼回结果。

## 核心原理

- **内容寻址 key**：`_key(text)` 对文本做 SHA-256，内容相同即命中，与调用顺序无关；`"a"` 与 `"a "` 这种细微差异是不同的 key。
- **`EmbeddingCache(embed_batch, max_entries=1024)`**：`embed_batch(texts)` 是批量向量接口，接收文本列表返回等长向量列表。
- **`embed(texts)`**：
  - 逐个检查缓存，命中的计入 `hits`；
  - 未命中的文本在同一批内去重（重复文本只算一次），收集后一次调用 `embed_batch`；
  - 返回向量数量与请求不一致时抛 `ValueError`；
  - 结果按输入顺序返回，重复文本对应同一个向量；`misses` 记录实际请求模型的文本数。
- **`_store()` 容量控制**：缓存条数达到 `max_entries` 时删除最早插入的条目（简单 FIFO），防止内存无限增长。
- **`stats()`**：返回 `hits`、`misses`、`hit_rate` 与当前 `size`，用来观察缓存收益。

## 完整可运行代码

保存为 `embedding_cache.py`，要求 Python 3.11+，只使用标准库。测试覆盖首次调用与缓存、二次调用命中、部分命中只请求缺失文本、同批重复去重、空输入、结果顺序、容量淘汰、向量数量不符报错、命中率统计，以及不同文本得到不同 key。

~~~bash
python -m unittest -v embedding_cache
~~~

完整代码如下：

~~~python
"""Embedding 缓存：按文本内容哈希缓存向量，批量去重调用。"""

import hashlib


class EmbeddingCache:
    def __init__(self, embed_batch, max_entries=1024):
        self._embed_batch = embed_batch
        self._max_entries = max_entries
        self._cache = {}
        self.hits = 0
        self.misses = 0

    def _key(self, text):
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def _store(self, key, vector):
        if key not in self._cache and len(self._cache) >= self._max_entries:
            oldest = next(iter(self._cache))
            del self._cache[oldest]
        self._cache[key] = vector

    def embed(self, texts):
        keys = [self._key(text) for text in texts]
        missing_texts = []
        missing_keys = []
        seen = set()
        for text, key in zip(texts, keys):
            if key in self._cache:
                self.hits += 1
                continue
            if key in seen:
                continue
            seen.add(key)
            missing_texts.append(text)
            missing_keys.append(key)
        if missing_texts:
            vectors = self._embed_batch(missing_texts)
            if len(vectors) != len(missing_texts):
                raise ValueError("embed_batch returned wrong number of vectors")
            for key, vector in zip(missing_keys, vectors):
                self._store(key, vector)
        self.misses += len(missing_texts)
        return [self._cache[key] for key in keys]

    def stats(self):
        total = self.hits + self.misses
        return {
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": self.hits / total if total else 0.0,
            "size": len(self._cache),
        }


if __name__ == "__main__":
    import unittest

    VECTORS = {"a": [1.0, 0.0], "b": [0.0, 1.0], "c": [1.0, 1.0], "x": [2.0, 2.0], "y": [3.0, 3.0]}

    def make_embed(calls):
        def embed_batch(texts):
            calls.append(list(texts))
            return [VECTORS[text] for text in texts]

        return embed_batch

    class EmbeddingCacheTest(unittest.TestCase):
        def test_first_call_embeds_and_caches(self):
            calls = []
            cache = EmbeddingCache(make_embed(calls))
            result = cache.embed(["a", "b"])
            self.assertEqual(result, [[1.0, 0.0], [0.0, 1.0]])
            self.assertEqual(calls, [["a", "b"]])
            self.assertEqual(cache.stats(), {"hits": 0, "misses": 2, "hit_rate": 0.0, "size": 2})

        def test_second_call_uses_cache(self):
            calls = []
            cache = EmbeddingCache(make_embed(calls))
            cache.embed(["a", "b"])
            result = cache.embed(["a", "b"])
            self.assertEqual(result, [[1.0, 0.0], [0.0, 1.0]])
            self.assertEqual(len(calls), 1)
            self.assertEqual(cache.stats()["hits"], 2)
            self.assertEqual(cache.stats()["hit_rate"], 0.5)

        def test_partial_cache_hit_embeds_only_missing(self):
            calls = []
            cache = EmbeddingCache(make_embed(calls))
            cache.embed(["a", "b"])
            result = cache.embed(["a", "c"])
            self.assertEqual(calls[1], ["c"])
            self.assertEqual(result, [[1.0, 0.0], [1.0, 1.0]])

        def test_duplicate_texts_in_single_batch_deduplicated(self):
            calls = []
            cache = EmbeddingCache(make_embed(calls))
            result = cache.embed(["x", "x", "y"])
            self.assertEqual(calls, [["x", "y"]])
            self.assertEqual(result, [[2.0, 2.0], [2.0, 2.0], [3.0, 3.0]])

        def test_empty_input_returns_empty(self):
            calls = []
            cache = EmbeddingCache(make_embed(calls))
            self.assertEqual(cache.embed([]), [])
            self.assertEqual(calls, [])

        def test_result_order_matches_input(self):
            calls = []
            cache = EmbeddingCache(make_embed(calls))
            result = cache.embed(["b", "a", "b"])
            self.assertEqual(result, [[0.0, 1.0], [1.0, 0.0], [0.0, 1.0]])

        def test_max_entries_evicts_oldest(self):
            calls = []
            cache = EmbeddingCache(make_embed(calls), max_entries=2)
            cache.embed(["a", "b"])
            cache.embed(["c"])
            self.assertEqual(cache.stats()["size"], 2)
            cache.embed(["a"])
            self.assertEqual(calls[-1], ["a"])
            self.assertEqual(len(calls), 3)

        def test_wrong_vector_count_raises(self):
            cache = EmbeddingCache(lambda texts: [])
            with self.assertRaises(ValueError):
                cache.embed(["a", "b"])

        def test_stats_hit_rate(self):
            calls = []
            cache = EmbeddingCache(make_embed(calls))
            self.assertEqual(cache.stats()["hit_rate"], 0.0)
            cache.embed(["a", "b"])
            cache.embed(["a", "b"])
            stats = cache.stats()
            self.assertEqual(stats["hits"], 2)
            self.assertEqual(stats["misses"], 2)
            self.assertAlmostEqual(stats["hit_rate"], 0.5)

        def test_distinct_texts_get_distinct_keys(self):
            calls = []

            def embed_batch(texts):
                calls.append(list(texts))
                return [[float(len(text))] for text in texts]

            cache = EmbeddingCache(embed_batch)
            result = cache.embed(["a", "a ", "中文"])
            self.assertEqual(result, [[1.0], [2.0], [2.0]])
            self.assertEqual(len(calls), 1)
            self.assertEqual(len(calls[0]), 3)

    unittest.main()
~~~

## 工程思考

最需要注意的坑是模型版本：缓存 key 只包含文本内容，换了 embedding 模型后向量维度和语义都变了，旧缓存必须失效——把模型名与版本拼进 key（或换一个新的缓存实例/命名空间），否则会拿旧向量去和新的查询向量比较。容量方面，这个实现是简单 FIFO，生产里可以换成 `OrderedDict` 做 LRU 加 TTL，或者把缓存落到 SQLite、Redis 里跨进程共享；还要注意向量本身占内存，1536 维的 float 向量每条十几 KB，十万条就是 GB 级别。

批量大小也要控制：一次给模型几百上千条文本可能超过接口上限，`embed()` 外面可以再按批分块（前面写过惰性分块）。空文本或纯空白文本最好在调用前过滤掉，模型可能拒绝或返回零向量。

## 升级方向

可以把模型名与版本纳入缓存 key、实现 LRU 与 TTL 淘汰、持久化到 SQLite 或 Redis、限制单次批量大小、记录缓存节省的 token 与费用，以及缓存向量的归一化标记。

## 参考资料

- [OpenAI: Embeddings](https://platform.openai.com/docs/guides/embeddings)
- [Sentence Transformers](https://www.sbert.net/)
- [Python hashlib](https://docs.python.org/3/library/hashlib.html)
- [Python functools.lru_cache](https://docs.python.org/3/library/functools.html#functools.lru_cache)
