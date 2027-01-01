---
title: "stale-while-revalidate 缓存：过期了也能先返回旧值"
date: 2027-04-03
category: engineering
tags: [engineering, caching, http, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# stale-while-revalidate 缓存：过期了也能先返回旧值

## 真实痛点

缓存条目一到 TTL 就失效，下一个请求必须等回源——如果回源慢，用户就要卡几百毫秒甚至超时。`stale-while-revalidate`（RFC 5861 提出的 HTTP 缓存扩展）给了第三种状态：**过期但还能用**。新鲜期（`ttl`）内直接返回；超过新鲜期但还在「陈旧可返回期」（`stale_ttl`）内，先把旧值返回给用户（标记 `stale`），同时后台异步刷新；再超过就真正过期删除。写一个显式传入时间的缓存类，把三种状态的边界固定下来。

## 核心原理

- **`StaleCache(ttl, stale_ttl)`**：`ttl` 必须为正，`stale_ttl` 不能为负，否则抛 `CacheError`；每个条目记录 `value`、`fresh_until = now + ttl`、`stale_until = now + ttl + stale_ttl`。
- **`set(key, value, now)`**：写入或覆盖条目，刷新两个时间点。
- **`get(key, now)`** 返回 `{"status", "value"}`：
  - 没有条目 → `{"status": "miss", "value": None}`；
  - `now < fresh_until` → `fresh` + 值；
  - `now < stale_until` → `stale` + 旧值（调用方据此触发后台刷新）；
  - 否则删除条目并返回 `miss`。
  - 边界规则：`now == fresh_until` 算 stale；`now == stale_until` 算 miss。
- **`invalidate(key)`** 手动删除并返回是否存在；**`size()`** 返回当前条目数。

## 完整可运行代码

保存为 `stale_cache.py`，要求 Python 3.11+，只使用标准库。测试覆盖非法参数、新鲜命中、`fresh_until` 边界为 stale、陈旧窗口返回旧值、`stale_until` 边界为 miss、过期条目被删除、未知 key、`stale_ttl=0` 立即过期、`invalidate`、覆盖写入刷新窗口、`size` 统计，以及 fresh 与 stale 返回同一个值。

~~~bash
python -m unittest -v stale_cache
~~~

完整代码如下：

~~~python
"""stale-while-revalidate 缓存：新鲜期、陈旧可返回期与过期。"""


class CacheError(ValueError):
    """缓存参数不合法。"""


class StaleCache:
    def __init__(self, ttl, stale_ttl):
        if ttl <= 0 or stale_ttl < 0:
            raise CacheError("ttl must be positive and stale_ttl non-negative")
        self.ttl = ttl
        self.stale_ttl = stale_ttl
        self._entries = {}

    def set(self, key, value, now):
        self._entries[key] = {
            "value": value,
            "fresh_until": now + self.ttl,
            "stale_until": now + self.ttl + self.stale_ttl,
        }

    def get(self, key, now):
        entry = self._entries.get(key)
        if entry is None:
            return {"status": "miss", "value": None}
        if now < entry["fresh_until"]:
            return {"status": "fresh", "value": entry["value"]}
        if now < entry["stale_until"]:
            return {"status": "stale", "value": entry["value"]}
        del self._entries[key]
        return {"status": "miss", "value": None}

    def invalidate(self, key):
        return self._entries.pop(key, None) is not None

    def size(self):
        return len(self._entries)


if __name__ == "__main__":
    import unittest

    class StaleCacheTest(unittest.TestCase):
        def test_invalid_parameters_raise(self):
            with self.assertRaises(CacheError):
                StaleCache(0, 10)
            with self.assertRaises(CacheError):
                StaleCache(10, -1)

        def test_fresh_hit(self):
            cache = StaleCache(10, 30)
            cache.set("k", "v", now=0)
            self.assertEqual(cache.get("k", 5), {"status": "fresh", "value": "v"})

        def test_boundary_fresh_until_is_stale(self):
            cache = StaleCache(10, 30)
            cache.set("k", "v", now=0)
            self.assertEqual(cache.get("k", 10)["status"], "stale")

        def test_stale_window_returns_old_value(self):
            cache = StaleCache(10, 30)
            cache.set("k", "v", now=0)
            self.assertEqual(cache.get("k", 20), {"status": "stale", "value": "v"})

        def test_boundary_stale_until_is_miss(self):
            cache = StaleCache(10, 30)
            cache.set("k", "v", now=0)
            self.assertEqual(cache.get("k", 40), {"status": "miss", "value": None})

        def test_expired_entry_removed(self):
            cache = StaleCache(10, 30)
            cache.set("k", "v", now=0)
            cache.get("k", 100)
            self.assertEqual(cache.size(), 0)

        def test_unknown_key_miss(self):
            cache = StaleCache(10, 30)
            self.assertEqual(cache.get("missing", 0), {"status": "miss", "value": None})

        def test_zero_stale_ttl_expires_immediately(self):
            cache = StaleCache(10, 0)
            cache.set("k", "v", now=0)
            self.assertEqual(cache.get("k", 10)["status"], "miss")

        def test_invalidate(self):
            cache = StaleCache(10, 30)
            cache.set("k", "v", now=0)
            self.assertTrue(cache.invalidate("k"))
            self.assertFalse(cache.invalidate("k"))
            self.assertEqual(cache.get("k", 0)["status"], "miss")

        def test_overwrite_refreshes_window(self):
            cache = StaleCache(10, 30)
            cache.set("k", "old", now=0)
            cache.set("k", "new", now=35)
            self.assertEqual(cache.get("k", 36), {"status": "fresh", "value": "new"})

        def test_size_tracks_entries(self):
            cache = StaleCache(10, 30)
            self.assertEqual(cache.size(), 0)
            cache.set("a", 1, now=0)
            cache.set("b", 2, now=0)
            self.assertEqual(cache.size(), 2)

        def test_stale_value_matches_fresh_value(self):
            cache = StaleCache(10, 30)
            cache.set("k", {"n": 1}, now=0)
            self.assertEqual(cache.get("k", 1)["value"], cache.get("k", 15)["value"])

    unittest.main()
~~~

## 工程思考

`get` 返回 `stale` 时，调用方应该「立即返回旧值 + 触发一次异步刷新」——用后台线程、队列或 singleflight（前面写过请求合并）保证同一 key 只有一个刷新在跑，避免缓存过期瞬间打爆回源。HTTP 层的 `Cache-Control: max-age=60, stale-while-revalidate=300` 是同一套语义，CDN 和浏览器都支持；服务端缓存也可以照这个思路实现。

注意 stale 窗口不能太长：旧数据可能是错的（价格、库存），`stale_ttl` 应该按业务能容忍的陈旧程度设定，而不是越长越好。时间用调用方传入的整数秒，方便测试也避免时钟漂移；生产里用 `time.monotonic()` 计算相对时间比 `time.time()` 更稳（不受系统时间调整影响）。

## 升级方向

可以加后台刷新回调、singleflight 去重、最大条目数与淘汰策略（LRU）、指标统计（fresh/stale/miss 命中率）、`Cache-Control` 头解析，以及多级缓存（内存 + Redis）。

## 参考资料

- [RFC 5861: HTTP Cache-Control Extensions for Stale Content](https://www.rfc-editor.org/rfc/rfc5861)
- [MDN: Cache-Control](https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Cache-Control)
- [web.dev: Keeping things fresh with stale-while-revalidate](https://web.dev/articles/stale-while-revalidate)
- [Python Tutorial: Dictionaries](https://docs.python.org/3/tutorial/datastructures.html#dictionaries)
