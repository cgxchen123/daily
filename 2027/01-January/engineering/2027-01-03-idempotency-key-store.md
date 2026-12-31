---
title: "接口重试怕重复扣款：用幂等键缓存结果并检测请求冲突"
date: 2027-01-03
category: engineering
tags: [engineering, idempotency, api, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 接口重试怕重复扣款：用幂等键缓存结果并检测请求冲突

## 真实痛点

客户端调用“下单”“扣款”接口，网络超时后自动重试，服务端可能已经处理过一次——结果扣了两次款。给接口加幂等键是常见解法：客户端每次请求带同一个 `Idempotency-Key`，服务端第一次真正执行并缓存结果，后续相同 key 的请求直接返回缓存结果。

坑在于：同一个 key 被拿来做不同的请求（比如用户改了金额却复用了旧 key），这时不能返回旧结果，也不能再执行一次，而要报冲突。另外请求体的 JSON 键顺序、空格不同，看起来是两个请求，其实内容一样。把这些细节写进一个小存储里，逻辑就清楚了。

## 核心原理

- **请求指纹**：`_fingerprint(payload)` 用 `json.dumps(payload, sort_keys=True, separators=(",", ":"))` 做规范化，再取 SHA-256。键顺序、空白不同但语义相同的请求得到同一个指纹。
- **记录结构**：每条记录保存 `fingerprint`、`result` 和 `expires_at`，过期时间用可注入的时钟计算，方便测试。
- **`lookup(key, payload)`**：先清理过期记录；没有记录返回哨兵 `MISSING`（不用 `None`，因为缓存结果本身可能就是 `None`）；指纹不同抛 `IdempotencyConflict`；相同则返回缓存结果。
- **`save(key, payload, result)`**：清理过期记录后写入；如果已有记录且指纹不同，同样抛冲突，避免同一个 key 被悄悄改成另一次操作。
- **`execute(key, payload, action)`**：先查缓存，命中直接返回；未命中才调用 `action()`，成功后再保存结果。`action()` 抛异常时不保存，客户端下次重试还会真正执行。
- **过期**：`_evict_expired()` 在每次操作前惰性清理，`len(store)` 返回当前未过期记录数。

## 完整可运行代码

保存为 `idempotency.py`，要求 Python 3.11+，只使用标准库。测试覆盖重复执行只跑一次、未命中返回哨兵、同 key 不同请求体报冲突、键顺序无关、TTL 过期后可重新执行、先存后查、冲突写入报错、记录计数与过期清理、失败不缓存、冲突信息包含 key。

~~~bash
python -m unittest -v idempotency
~~~

完整代码如下：

~~~python
"""幂等键存储：相同 key 相同请求返回缓存结果，不同请求报冲突。"""

import hashlib
import json
import time

MISSING = object()


class IdempotencyConflict(Exception):
    """同一个 key 被用于不同的请求体。"""


class IdempotencyStore:
    def __init__(self, ttl_seconds=24 * 3600, clock=time.monotonic):
        self._ttl = ttl_seconds
        self._clock = clock
        self._records = {}

    def _fingerprint(self, payload):
        canonical = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _evict_expired(self):
        now = self._clock()
        expired = [key for key, record in self._records.items() if record["expires_at"] <= now]
        for key in expired:
            del self._records[key]

    def lookup(self, key, payload):
        self._evict_expired()
        record = self._records.get(key)
        if record is None:
            return MISSING
        if record["fingerprint"] != self._fingerprint(payload):
            raise IdempotencyConflict(f"idempotency key {key!r} reused with different payload")
        return record["result"]

    def save(self, key, payload, result):
        self._evict_expired()
        fingerprint = self._fingerprint(payload)
        record = self._records.get(key)
        if record is not None and record["fingerprint"] != fingerprint:
            raise IdempotencyConflict(f"idempotency key {key!r} reused with different payload")
        self._records[key] = {
            "fingerprint": fingerprint,
            "result": result,
            "expires_at": self._clock() + self._ttl,
        }

    def execute(self, key, payload, action):
        cached = self.lookup(key, payload)
        if cached is not MISSING:
            return cached
        result = action()
        self.save(key, payload, result)
        return result

    def __len__(self):
        self._evict_expired()
        return len(self._records)


if __name__ == "__main__":
    import unittest

    class FakeClock:
        def __init__(self):
            self.now = 1000.0

        def __call__(self):
            return self.now

        def advance(self, seconds):
            self.now += seconds

    class IdempotencyTest(unittest.TestCase):
        def test_execute_runs_once_and_caches(self):
            store = IdempotencyStore()
            calls = []

            def action():
                calls.append(1)
                return {"status": "charged", "amount": 100}

            first = store.execute("key-1", {"amount": 100}, action)
            second = store.execute("key-1", {"amount": 100}, action)
            self.assertEqual(first, {"status": "charged", "amount": 100})
            self.assertEqual(second, first)
            self.assertEqual(len(calls), 1)

        def test_lookup_missing_returns_sentinel(self):
            store = IdempotencyStore()
            self.assertIs(store.lookup("missing", {"a": 1}), MISSING)

        def test_same_key_different_payload_raises(self):
            store = IdempotencyStore()
            store.execute("key-1", {"amount": 10}, lambda: {"ok": True})
            with self.assertRaises(IdempotencyConflict):
                store.execute("key-1", {"amount": 20}, lambda: {"ok": True})

        def test_payload_key_order_does_not_matter(self):
            store = IdempotencyStore()
            store.save("key-1", {"a": 1, "b": 2}, {"ok": True})
            self.assertEqual(store.lookup("key-1", {"b": 2, "a": 1}), {"ok": True})

        def test_ttl_expiry_allows_new_execution(self):
            clock = FakeClock()
            store = IdempotencyStore(ttl_seconds=60, clock=clock)
            calls = []

            def action():
                calls.append(1)
                return {"run": len(calls)}

            self.assertEqual(store.execute("key-1", {"n": 1}, action), {"run": 1})
            clock.advance(61)
            self.assertEqual(len(store), 0)
            self.assertEqual(store.execute("key-1", {"n": 2}, action), {"run": 2})
            self.assertEqual(len(calls), 2)

        def test_save_then_lookup_returns_result(self):
            store = IdempotencyStore()
            store.save("key-1", {"id": 7}, {"status": "done"})
            self.assertEqual(store.lookup("key-1", {"id": 7}), {"status": "done"})

        def test_save_conflicting_payload_raises(self):
            store = IdempotencyStore()
            store.save("key-1", {"id": 7}, {"status": "done"})
            with self.assertRaises(IdempotencyConflict):
                store.save("key-1", {"id": 8}, {"status": "done"})

        def test_len_counts_live_records(self):
            clock = FakeClock()
            store = IdempotencyStore(ttl_seconds=30, clock=clock)
            store.save("a", {"x": 1}, 1)
            store.save("b", {"x": 2}, 2)
            self.assertEqual(len(store), 2)
            clock.advance(31)
            self.assertEqual(len(store), 0)

        def test_failed_action_is_not_cached(self):
            store = IdempotencyStore()
            calls = []

            def flaky():
                calls.append(1)
                if len(calls) == 1:
                    raise RuntimeError("downstream failed")
                return {"ok": True}

            with self.assertRaises(RuntimeError):
                store.execute("key-1", {"n": 1}, flaky)
            self.assertEqual(store.execute("key-1", {"n": 1}, flaky), {"ok": True})
            self.assertEqual(len(calls), 2)

        def test_conflict_message_contains_key(self):
            store = IdempotencyStore()
            store.save("order-42", {"amount": 10}, {"ok": True})
            with self.assertRaises(IdempotencyConflict) as ctx:
                store.lookup("order-42", {"amount": 99})
            self.assertIn("order-42", str(ctx.exception))

    unittest.main()
~~~

## 工程思考

这个内存版只适合单进程或演示。多实例部署时，两个并发请求可能同时查不到缓存、同时执行 `action()`，仍然会重复扣款。生产做法是用数据库唯一索引或 Redis 原子占位：先写入 `key + fingerprint + in-progress`，占位成功才执行，执行完把状态改成完成并写结果；占位失败则读取已有记录返回缓存或冲突。没有这一步，“幂等”只防得住顺序重试，防不住并发。

只缓存成功结果。失败的请求不写记录，客户端重试时重新执行；如果业务上失败也要固定返回同一个错误，就把错误结果也存下来，但要区分“可重试的失败”和“已确定的拒绝”。TTL 至少覆盖客户端重试窗口，支付类接口常见 24 小时；键由客户端生成（UUID），服务端校验长度和格式，不要自己帮客户端生成。响应状态码和响应体要一起存，重放时原样返回，通常首次返回 201、重放返回 200 并带同一个结果。

## 升级方向

可以加入原子占位与 `in-progress` 状态、Redis 或 SQLite 持久化、指纹包含请求方法与路径、后台定时清理过期记录、与 Web 框架集成统一返回 409/422，以及记录每个 key 的命中次数用于观察重试比例。

## 参考资料

- [Stripe API: Idempotent requests](https://docs.stripe.com/api/idempotent_requests)
- [IETF: The Idempotency-Key HTTP Header Field](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/)
- [Python hashlib](https://docs.python.org/3/library/hashlib.html)
- [Python json](https://docs.python.org/3/library/json.html)
