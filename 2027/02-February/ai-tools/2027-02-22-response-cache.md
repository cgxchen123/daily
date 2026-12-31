---
title: "相同的模型请求别重复花钱：响应缓存"
date: 2027-02-22
category: ai-tools
tags: [ai-tools, caching, llm, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 相同的模型请求别重复花钱：响应缓存

## 真实痛点

评测脚本重跑、回归测试、文档里固定的问答示例，都会反复发出完全相同的模型请求：同样的 model、同样的 messages、同样的参数。每次都真调 API 既慢又花钱，结果还可能因为采样随机性而不同，导致测试不稳定。响应缓存把「确定性请求」（`temperature=0`）的结果按请求内容缓存起来，相同请求直接返回上次结果；非确定性请求（`temperature>0`）不缓存，避免把随机输出当成固定答案。缓存还要有 TTL 与容量上限，否则内存无限增长、旧答案过期还在用。

## 核心原理

- **`is_cacheable(request)`**：只有 `temperature` 是数字且等于 0（`0` 或 `0.0`）才可缓存；`temperature > 0`、缺失、`False`（布尔不是数字）都不可缓存。
- **`cache_key(request)`**：用 `json.dumps(request, sort_keys=True, ensure_ascii=False, separators=(",", ":"))` 规范化（键排序、紧凑分隔符）后做 SHA-256，得到十六进制键——字典键顺序不同但内容相同的请求得到同一个键。
- **`ResponseCache(max_entries=128, ttl_seconds=300.0, clock=time.monotonic)`**：`OrderedDict` 保存 `{key: {"value": 响应, "expires_at": 过期时间}}`。
  - `get(request)`：不可缓存或未命中 → `misses += 1` 返回 `None`；命中但 `expires_at <= clock()` → 删除并算未命中；命中则 `move_to_end` 刷新 LRU 并 `hits += 1`。
  - `set(request, response)`：不可缓存返回 `False` 不保存；否则写入并刷新过期时间，超出 `max_entries` 时 `popitem(last=False)` 淘汰最久未使用的条目。
  - `clear()`、`stats()`（hits/misses/entries）；`max_entries` 或 `ttl_seconds` 非正数抛 `ValueError`。`clock` 可注入，测试用假时钟控制过期。

## 完整可运行代码

保存为 `response_cache.py`，要求 Python 3.11+，只使用标准库。测试覆盖键的稳定性与键顺序无关、模型不同键不同、可缓存判断（含 `False` 与缺失）、存取往返、非确定性请求不保存、TTL 过期边界、LRU 淘汰与访问刷新、统计、清空、非法参数报错，以及覆盖写入刷新过期时间。

~~~bash
python -m unittest -v response_cache
~~~

完整代码如下：

~~~python
"""LLM 响应缓存：只缓存确定性请求（temperature=0），按规范化请求哈希做键，支持 TTL 与 LRU。"""

import hashlib
import json
import time
from collections import OrderedDict


def is_cacheable(request):
    temperature = request.get("temperature")
    if isinstance(temperature, bool):
        return False
    return isinstance(temperature, (int, float)) and temperature == 0


def cache_key(request):
    payload = json.dumps(request, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class ResponseCache:
    def __init__(self, max_entries=128, ttl_seconds=300.0, clock=time.monotonic):
        if max_entries <= 0:
            raise ValueError("max_entries must be positive")
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        self.max_entries = max_entries
        self.ttl_seconds = ttl_seconds
        self.clock = clock
        self._entries = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, request):
        if not is_cacheable(request):
            self.misses += 1
            return None
        key = cache_key(request)
        entry = self._entries.get(key)
        if entry is None:
            self.misses += 1
            return None
        if entry["expires_at"] <= self.clock():
            del self._entries[key]
            self.misses += 1
            return None
        self._entries.move_to_end(key)
        self.hits += 1
        return entry["value"]

    def set(self, request, response):
        if not is_cacheable(request):
            return False
        key = cache_key(request)
        self._entries[key] = {"value": response, "expires_at": self.clock() + self.ttl_seconds}
        self._entries.move_to_end(key)
        while len(self._entries) > self.max_entries:
            self._entries.popitem(last=False)
        return True

    def clear(self):
        self._entries.clear()

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "entries": len(self._entries)}


if __name__ == "__main__":
    import unittest

    class FakeClock:
        def __init__(self):
            self.now = 0.0

        def __call__(self):
            return self.now

    def request(temperature=0, prompt="hello", model="standard"):
        return {
            "model": model,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
        }

    class ResponseCacheTest(unittest.TestCase):
        def test_cache_key_is_stable_and_order_independent(self):
            first = {"model": "m", "temperature": 0, "messages": [{"role": "user", "content": "hi"}]}
            second = {"messages": [{"content": "hi", "role": "user"}], "temperature": 0, "model": "m"}
            self.assertEqual(cache_key(first), cache_key(second))

        def test_cache_key_changes_with_model(self):
            self.assertNotEqual(cache_key(request(model="a")), cache_key(request(model="b")))

        def test_zero_temperature_is_cacheable(self):
            self.assertTrue(is_cacheable({"temperature": 0}))
            self.assertTrue(is_cacheable({"temperature": 0.0}))
            self.assertFalse(is_cacheable({"temperature": 0.7}))
            self.assertFalse(is_cacheable({"temperature": False}))
            self.assertFalse(is_cacheable({}))

        def test_set_and_get_roundtrip(self):
            cache = ResponseCache()
            req = request()
            self.assertTrue(cache.set(req, {"text": "world"}))
            self.assertEqual(cache.get(req), {"text": "world"})

        def test_non_cacheable_request_not_stored(self):
            cache = ResponseCache()
            req = request(temperature=0.7)
            self.assertFalse(cache.set(req, {"text": "x"}))
            self.assertIsNone(cache.get(req))
            self.assertEqual(cache.stats()["entries"], 0)

        def test_ttl_expiry(self):
            clock = FakeClock()
            cache = ResponseCache(ttl_seconds=10, clock=clock)
            req = request()
            cache.set(req, "value")
            clock.now = 9.9
            self.assertEqual(cache.get(req), "value")
            clock.now = 10.0
            self.assertIsNone(cache.get(req))
            self.assertEqual(cache.stats()["entries"], 0)

        def test_lru_eviction(self):
            clock = FakeClock()
            cache = ResponseCache(max_entries=2, clock=clock)
            first, second, third = request(prompt="1"), request(prompt="2"), request(prompt="3")
            cache.set(first, "a")
            cache.set(second, "b")
            self.assertEqual(cache.get(first), "a")
            cache.set(third, "c")
            self.assertIsNone(cache.get(second))
            self.assertEqual(cache.get(first), "a")
            self.assertEqual(cache.get(third), "c")

        def test_stats_hits_and_misses(self):
            cache = ResponseCache()
            req = request()
            cache.get(req)
            cache.set(req, "value")
            cache.get(req)
            cache.get(request(prompt="other"))
            self.assertEqual(cache.stats(), {"hits": 1, "misses": 2, "entries": 1})

        def test_clear(self):
            cache = ResponseCache()
            req = request()
            cache.set(req, "value")
            cache.clear()
            self.assertIsNone(cache.get(req))
            self.assertEqual(cache.stats()["entries"], 0)

        def test_invalid_limits(self):
            with self.assertRaises(ValueError):
                ResponseCache(max_entries=0)
            with self.assertRaises(ValueError):
                ResponseCache(ttl_seconds=0)

        def test_overwrite_refreshes_value_and_expiry(self):
            clock = FakeClock()
            cache = ResponseCache(ttl_seconds=10, clock=clock)
            req = request()
            cache.set(req, "old")
            clock.now = 5
            cache.set(req, "new")
            clock.now = 12
            self.assertEqual(cache.get(req), "new")

    unittest.main()
~~~

## 工程思考

键里应该包含**所有影响输出的参数**：model、messages、temperature、top_p、max_tokens、tools、response_format 等。如果请求字典里漏了某个参数，两个本该不同的请求会命中同一条缓存——最稳妥的做法是把整个请求体（去掉 API key 等无关字段）作为键的输入，而不是挑几个字段拼。`temperature=0` 也不是绝对确定（服务端可能仍带随机性），所以缓存适合「省重复请求」而不是「保证一致」。

生产环境可以把缓存放到 Redis 等共享存储，键名加前缀与版本号（提示词模板升级时换版本号让旧缓存失效）。还要注意隐私：响应里可能包含用户输入的内容，多用户共享缓存时必须把用户/租户 ID 加入键，避免 A 用户看到 B 用户的结果。`stats()` 的命中率是判断缓存是否值得的好指标。

## 升级方向

可以加共享存储后端、按租户分键、请求体白名单字段过滤、提示词模板版本号进键、命中率与节省费用统计，以及缓存预热。

## 参考资料

- [Python hashlib](https://docs.python.org/3/library/hashlib.html)
- [Python json](https://docs.python.org/3/library/json.html)
- [Python collections.OrderedDict](https://docs.python.org/3/library/collections.html#collections.OrderedDict)
- [OpenAI: Prompt caching](https://platform.openai.com/docs/guides/prompt-caching)
