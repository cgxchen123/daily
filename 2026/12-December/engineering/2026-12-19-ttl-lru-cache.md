---
title: "缓存别只存不管：用 TTL 与 LRU 控制过期和容量"
date: 2026-12-19
category: engineering
tags: [engineering, caching, lru, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 缓存别只存不管：用 TTL 与 LRU 控制过期和容量

> 补档说明：本文归档日期为 2026-12-19；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

用字典当缓存是最省事的写法：`cache[key] = value`。跑几天后问题全来了：键越存越多，内存一直涨；数据更新了但缓存里还是旧值，因为没人删；不知道缓存到底命中了多少次，值不值得留；`functools.lru_cache` 只按容量淘汰，没有过期时间，而且参数必须可哈希。

进程内缓存至少要管三件事：什么时候过期（TTL）、最多存多少条（LRU 淘汰）、命中情况如何（hits/misses 统计）。用标准库 `OrderedDict` 写一个 `TtlCache`，不到一百行就能把这三件事都做好，而且时钟可注入、测试不需要真的等待。

## 核心原理

- **存储**：`OrderedDict` 保存 `key -> (expires_at, value)`，`expires_at = 写入时的 clock() + ttl`。
- **读取 `get(key, default=None)`**：找不到或已过期（`clock() >= expires_at`，过期项删除）时 `misses += 1` 并返回默认值；命中时 `move_to_end(key)` 把该键标记为最近使用，`hits += 1` 并返回缓存值。
- **写入 `set(key, value)`**：覆盖已有键时先删除旧条目再写入，TTL 从当前时间重新计算；条目数超过 `max_items` 时 `popitem(last=False)` 淘汰最久未使用的键。
- **容量视图**：`__len__` 先清理已过期条目再返回数量，避免把过期数据算进去。
- **其他操作**：`delete(key)` 返回是否删除了条目；`clear()` 清空。
- **参数校验**：`max_items <= 0` 或 `ttl <= 0` 抛 `ValueError`；`clock` 默认 `time.monotonic`，测试传入假时钟。

## 完整可运行代码

保存为 `ttl_cache.py`，要求 Python 3.11+，只使用标准库。测试用假时钟覆盖读写往返、默认值与未命中计数、TTL 过期边界、LRU 淘汰最久未用、覆盖写重置 TTL、`len` 排除过期项、删除与清空、非法参数。

~~~bash
python -m unittest -v ttl_cache
~~~

完整代码如下：

~~~python
from __future__ import annotations

import time
import unittest
from collections import OrderedDict
from typing import Any


class TtlCache:
    def __init__(self, *, max_items: int, ttl: float, clock=time.monotonic) -> None:
        if max_items <= 0 or ttl <= 0:
            raise ValueError("max_items and ttl must be > 0")
        self.max_items = max_items
        self.ttl = ttl
        self.clock = clock
        self._items: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, key: str, default: Any = None) -> Any:
        entry = self._items.get(key)
        if entry is None:
            self.misses += 1
            return default
        expires_at, value = entry
        if self.clock() >= expires_at:
            del self._items[key]
            self.misses += 1
            return default
        self._items.move_to_end(key)
        self.hits += 1
        return value

    def set(self, key: str, value: Any) -> None:
        if key in self._items:
            del self._items[key]
        self._items[key] = (self.clock() + self.ttl, value)
        while len(self._items) > self.max_items:
            self._items.popitem(last=False)

    def delete(self, key: str) -> bool:
        return self._items.pop(key, None) is not None

    def clear(self) -> None:
        self._items.clear()

    def _purge_expired(self) -> None:
        now = self.clock()
        expired = [key for key, (expires_at, _) in self._items.items() if now >= expires_at]
        for key in expired:
            del self._items[key]

    def __len__(self) -> int:
        self._purge_expired()
        return len(self._items)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class TtlCacheTests(unittest.TestCase):
    def make_cache(self, max_items: int = 3, ttl: float = 10.0) -> tuple[TtlCache, FakeClock]:
        clock = FakeClock()
        return TtlCache(max_items=max_items, ttl=ttl, clock=clock), clock

    def test_set_and_get_round_trip(self) -> None:
        cache, _ = self.make_cache()
        cache.set("a", 1)
        cache.set("b", "two")
        self.assertEqual(cache.get("a"), 1)
        self.assertEqual(cache.get("b"), "two")
        self.assertEqual((cache.hits, cache.misses), (2, 0))

    def test_missing_key_returns_default_and_counts_miss(self) -> None:
        cache, _ = self.make_cache()
        self.assertIsNone(cache.get("missing"))
        self.assertEqual(cache.get("missing", "fallback"), "fallback")
        self.assertEqual((cache.hits, cache.misses), (0, 2))

    def test_entry_expires_after_ttl(self) -> None:
        cache, clock = self.make_cache(ttl=10.0)
        cache.set("a", 1)
        clock.advance(9.9)
        self.assertEqual(cache.get("a"), 1)
        clock.advance(0.1)
        self.assertIsNone(cache.get("a"))
        self.assertEqual((cache.hits, cache.misses), (1, 1))

    def test_lru_evicts_least_recently_used(self) -> None:
        cache, _ = self.make_cache(max_items=2)
        cache.set("a", 1)
        cache.set("b", 2)
        self.assertEqual(cache.get("a"), 1)
        cache.set("c", 3)
        self.assertEqual(cache.get("b"), None)
        self.assertEqual(cache.get("a"), 1)
        self.assertEqual(cache.get("c"), 3)

    def test_overwrite_resets_ttl_and_keeps_size(self) -> None:
        cache, clock = self.make_cache(max_items=2, ttl=10.0)
        cache.set("a", 1)
        clock.advance(5)
        cache.set("a", 2)
        clock.advance(7)
        self.assertEqual(cache.get("a"), 2)
        self.assertEqual(len(cache), 1)

    def test_len_excludes_expired_entries(self) -> None:
        cache, clock = self.make_cache(ttl=5.0)
        cache.set("a", 1)
        cache.set("b", 2)
        self.assertEqual(len(cache), 2)
        clock.advance(5)
        self.assertEqual(len(cache), 0)

    def test_delete_and_clear(self) -> None:
        cache, _ = self.make_cache()
        cache.set("a", 1)
        cache.set("b", 2)
        self.assertTrue(cache.delete("a"))
        self.assertFalse(cache.delete("a"))
        cache.clear()
        self.assertEqual(len(cache), 0)
        self.assertIsNone(cache.get("b"))

    def test_invalid_parameters_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            TtlCache(max_items=0, ttl=1.0)
        with self.assertRaises(ValueError):
            TtlCache(max_items=1, ttl=0)
        with self.assertRaises(ValueError):
            TtlCache(max_items=-1, ttl=1.0)


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

TTL 从写入时间开始计算，而不是从最后一次访问开始——否则热点数据永远不会过期，反而最容易拿到旧值。覆盖写会重置 TTL，适合“数据更新后重新缓存”的场景。读操作也会更新 LRU 顺序，所以高频读取的热点键不容易被淘汰。

单线程脚本用这个类就够了；多线程共享同一个缓存时需要加锁（`threading.Lock`），否则 `OrderedDict` 的移动与删除可能冲突。`functools.lru_cache` 适合无过期需求的纯函数缓存；需要 TTL 时标准库没有现成实现，可以用本文的类或第三方库 `cachetools.TTLCache`。

进程内缓存不跨进程：多实例部署时每个实例各存一份，数据更新后其他实例仍可能返回旧值，对一致性要求高的数据应该用 Redis 等集中缓存。不要缓存失败结果（或者给失败结果很短的 TTL），否则一次临时故障会被放大成持续几分钟的错误。命中率统计 `hits / (hits + misses)` 应该接入指标，长期低于预期说明缓存键设计或 TTL 有问题。

## 升级方向

可以加 `get_or_set(key, factory)` 工厂函数、按 key 单独设置 TTL、后台清理线程、线程安全锁、命中率指标导出，以及用 `dataclass` 包装配置项。

## 参考资料

- [Python functools.lru_cache](https://docs.python.org/3/library/functools.html#functools.lru_cache)
- [Python collections.OrderedDict](https://docs.python.org/3/library/collections.html#collections.OrderedDict)
- [Python time.monotonic](https://docs.python.org/3/library/time.html#time.monotonic)
- [cachetools documentation](https://cachetools.readthedocs.io/en/latest/)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
