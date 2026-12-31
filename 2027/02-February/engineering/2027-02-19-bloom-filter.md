---
title: "缓存穿透别全打到数据库：布隆过滤器"
date: 2027-02-19
category: engineering
tags: [engineering, bloom-filter, cache, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 缓存穿透别全打到数据库：布隆过滤器

## 真实痛点

接口按 ID 查数据：先查缓存，缓存没有就查数据库，数据库没有就返回空。如果攻击者用大量不存在的 ID 刷接口，每次缓存都不命中、每次都查数据库——这就是缓存穿透。缓存空值能挡住一部分，但 ID 空间太大、空值过期后又会重复穿透。布隆过滤器用很小的内存回答「这个 ID 存在吗」：它说「不存在」就**一定不存在**，可以直接返回；它说「存在」则**可能存在**（有小概率误判），这时再查缓存和数据库。

## 核心原理

- **参数计算**：给定预期容量 `capacity` 与目标误判率 `error_rate`，位数组长度 `m = ceil(-n ln p / (ln 2)^2)`，哈希函数个数 `k = round((m/n) ln 2)`；`capacity <= 0` 或 `error_rate` 不在 `(0, 1)` 抛 `ValueError`。
- **双重哈希**：`_positions(item)` 对 `str(item)` 的 UTF-8 字节做一次 SHA-256，取前 16 字节拆成两个 64 位整数 `h1`、`h2`（`h2` 为 0 时取 1），第 i 个位置是 `(h1 + i * h2) % m`。一次哈希生成多个独立位置，比做 k 次哈希快。
- **`add(item)`**：把 k 个位置置 1，`count += 1`；**`item in bloom`**：k 个位置全为 1 才返回 True（无假阴性：加过的元素一定返回 True）。
- **`estimated_error_rate()`**：按公式 `(1 - e^(-k·n/m))^k` 估算当前误判率，插入越多越大；可以用来监控过滤器是否该扩容重建。

## 完整可运行代码

保存为 `bloom_filter.py`，要求 Python 3.11+，只使用标准库。测试覆盖位数组长度与哈希个数（1000 容量、1% 误判率 → 7 个哈希）、无假阴性、1000 个未插入元素误判少于 50 个、估算误判率随插入增长、非法参数报错、空过滤器、字符串与整数元素、最小参数、重复插入与位置确定性。

~~~bash
python -m unittest -v bloom_filter
~~~

完整代码如下：

~~~python
"""布隆过滤器：用少量内存判断元素「一定不存在」或「可能存在」。"""

import hashlib
import math


class BloomFilter:
    def __init__(self, capacity, error_rate=0.01):
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        if not (0 < error_rate < 1):
            raise ValueError("error_rate must be between 0 and 1")
        self.capacity = capacity
        self.error_rate = error_rate
        self.size = max(1, int(math.ceil(-capacity * math.log(error_rate) / (math.log(2) ** 2))))
        self.hash_count = max(1, int(round((self.size / capacity) * math.log(2))))
        self._bits = bytearray(self.size)
        self.count = 0

    def _positions(self, item):
        data = str(item).encode("utf-8")
        digest = hashlib.sha256(data).digest()
        h1 = int.from_bytes(digest[:8], "big")
        h2 = int.from_bytes(digest[8:16], "big") or 1
        for index in range(self.hash_count):
            yield (h1 + index * h2) % self.size

    def add(self, item):
        for position in self._positions(item):
            self._bits[position] = 1
        self.count += 1

    def __contains__(self, item):
        return all(self._bits[position] for position in self._positions(item))

    def estimated_error_rate(self):
        k = self.hash_count
        m = self.size
        n = self.count
        return (1 - math.exp(-k * n / m)) ** k


if __name__ == "__main__":
    import unittest

    class BloomFilterTest(unittest.TestCase):
        def test_size_and_hash_count(self):
            bloom = BloomFilter(1000, 0.01)
            self.assertGreater(bloom.size, 9000)
            self.assertEqual(bloom.hash_count, 7)

        def test_no_false_negatives(self):
            bloom = BloomFilter(1000, 0.01)
            items = [f"user-{index}" for index in range(100)]
            for item in items:
                bloom.add(item)
            for item in items:
                self.assertIn(item, bloom)

        def test_absent_items_mostly_false(self):
            bloom = BloomFilter(1000, 0.01)
            for index in range(100):
                bloom.add(f"present-{index}")
            false_positives = sum(1 for index in range(1000) if f"absent-{index}" in bloom)
            self.assertLess(false_positives, 50)

        def test_estimated_error_rate_grows_with_inserts(self):
            bloom = BloomFilter(1000, 0.01)
            for index in range(10):
                bloom.add(f"item-{index}")
            early = bloom.estimated_error_rate()
            for index in range(10, 500):
                bloom.add(f"item-{index}")
            late = bloom.estimated_error_rate()
            self.assertLess(early, late)
            self.assertGreater(late, 0.0001)

        def test_invalid_arguments(self):
            with self.assertRaises(ValueError):
                BloomFilter(0)
            with self.assertRaises(ValueError):
                BloomFilter(100, 0)
            with self.assertRaises(ValueError):
                BloomFilter(100, 1)

        def test_empty_filter_contains_nothing(self):
            bloom = BloomFilter(100)
            self.assertNotIn("anything", bloom)
            self.assertEqual(bloom.count, 0)

        def test_string_and_int_items(self):
            bloom = BloomFilter(100)
            bloom.add("abc")
            bloom.add(42)
            self.assertIn("abc", bloom)
            self.assertIn(42, bloom)

        def test_hash_count_at_least_one(self):
            bloom = BloomFilter(1, 0.5)
            self.assertGreaterEqual(bloom.hash_count, 1)
            self.assertGreaterEqual(bloom.size, 1)

        def test_duplicate_add_keeps_membership(self):
            bloom = BloomFilter(100)
            bloom.add("dup")
            bloom.add("dup")
            self.assertIn("dup", bloom)
            self.assertEqual(bloom.count, 2)

        def test_positions_deterministic(self):
            bloom = BloomFilter(100)
            first = list(bloom._positions("stable"))
            second = list(bloom._positions("stable"))
            self.assertEqual(first, second)
            self.assertEqual(len(first), bloom.hash_count)

    unittest.main()
~~~

## 工程思考

布隆过滤器**不支持删除**：把某一位清 0 会影响其他元素。需要删除时用计数布隆过滤器（每位一个计数器）或定期重建。误判率与内存的权衡：100 万元素、1% 误判率大约需要 1.2 MB 位数组；放到 0.1% 大约 1.8 MB。实际使用时 `capacity` 要按「预计总量」留余量，插入量超过容量后误判率会明显上升，`estimated_error_rate()` 超过阈值时就该扩容重建。

它适合放在缓存之前当「不存在拦截层」：用户注册查重、短链是否存在、爬虫 URL 去重。误判的后果是「少量不存在的 ID 被放行去查数据库」，不会返回错误数据——所以它只能用来证明「不存在」，不能用来证明「存在」。重启后需要从数据源重新填充，或者把位数组持久化。

## 升级方向

可以加序列化/反序列化位数组、从数据源批量填充、计数布隆过滤器支持删除、动态扩容（分层布隆过滤器），以及误判率监控告警。

## 参考资料

- [Wikipedia: Bloom filter](https://en.wikipedia.org/wiki/Bloom_filter)
- [Python hashlib](https://docs.python.org/3/library/hashlib.html)
- [Python math](https://docs.python.org/3/library/math.html)
- [Bloom (1970): Space/Time Trade-offs in Hash Coding with Allowable Errors](https://dl.acm.org/doi/10.1145/362686.362692)
