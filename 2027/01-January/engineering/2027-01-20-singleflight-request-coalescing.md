---
title: "相同请求别重复打下游：用 singleflight 合并并发调用"
date: 2027-01-20
category: engineering
tags: [engineering, singleflight, 并发, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 相同请求别重复打下游：用 singleflight 合并并发调用

## 真实痛点

缓存刚过期的那一瞬间，100 个并发请求同时查同一个 key，全部没命中，全部去查数据库或调下游接口——这就是缓存击穿（惊群）。下游被打满，响应变慢，更多请求超时重试，雪崩就来了。singleflight 的思路很简单：同一个 key 同时只有一个请求真正执行，其他并发请求等它完成，共享同一个结果（或同一个错误）。实现只需要一个互斥锁、一张进行中的调用表和一个 `threading.Event`。

## 核心原理

- **`_Call`**：一次进行中的调用，包含 `event`（通知等待者）、`result` 与 `error`。
- **`Group.do(key, fn)`**：在锁内查 `_calls`。没有对应 key 的调用时，当前线程成为 leader：创建 `_Call` 放进表里，执行 `fn()`，把结果或异常写入 `_Call`，在 `finally` 里 `event.set()` 唤醒所有等待者并从表里移除 key。已有进行中调用时，当前线程等待 `event`，然后返回共享结果，或抛出同一个异常。
- **并发合并、顺序不合并**：只有同时进行中的调用才会合并；一次调用结束后 key 立即移除，下一次调用会重新执行 `fn()`。测试用 4 个线程并发调用验证 `fn` 只执行一次，用连续两次调用验证执行两次。
- **错误共享与重试**：leader 抛异常时，等待者收到同一个异常对象；key 同样被清理，下一次调用会重新尝试，失败不会被永久缓存。
- **`active_keys()`**：返回当前进行中的 key 列表，用于观察和测试（leader 运行期间能看到 key，完成后为空）。

## 完整可运行代码

保存为 `singleflight.py`，要求 Python 3.11+，只使用标准库。测试覆盖顺序调用各自执行、4 线程并发只执行一次、不同 key 独立、错误共享给等待者、完成后 key 移除、运行中 key 可见、失败后下一次重试、多 key 并发、leader 返回结果，以及全部完成后可继续使用。

~~~bash
python -m unittest -v singleflight
~~~

完整代码如下：

~~~python
"""请求合并：并发相同 key 只执行一次，其余调用等待共享结果。"""

import threading


class _Call:
    def __init__(self):
        self.event = threading.Event()
        self.result = None
        self.error = None


class Group:
    def __init__(self):
        self._lock = threading.Lock()
        self._calls = {}

    def do(self, key, fn):
        with self._lock:
            call = self._calls.get(key)
            leader = call is None
            if leader:
                call = _Call()
                self._calls[key] = call
        if not leader:
            call.event.wait()
            if call.error is not None:
                raise call.error
            return call.result
        try:
            call.result = fn()
        except Exception as error:
            call.error = error
            raise
        finally:
            call.event.set()
            with self._lock:
                self._calls.pop(key, None)
        return call.result

    def active_keys(self):
        with self._lock:
            return sorted(self._calls)


if __name__ == "__main__":
    import time
    import unittest

    class SingleflightTest(unittest.TestCase):
        def test_sequential_calls_run_each_time(self):
            group = Group()
            calls = []

            def fn():
                calls.append(1)
                return "value"

            self.assertEqual(group.do("k", fn), "value")
            self.assertEqual(group.do("k", fn), "value")
            self.assertEqual(len(calls), 2)

        def test_concurrent_calls_share_one_execution(self):
            group = Group()
            calls = []
            started = threading.Event()
            release = threading.Event()

            def slow():
                calls.append(1)
                started.set()
                release.wait(timeout=5)
                return "shared"

            results = []

            def worker():
                results.append(group.do("k", slow))

            threads = [threading.Thread(target=worker) for _ in range(4)]
            for thread in threads:
                thread.start()
            started.wait(timeout=5)
            time.sleep(0.05)
            release.set()
            for thread in threads:
                thread.join(timeout=5)
            self.assertEqual(results, ["shared"] * 4)
            self.assertEqual(len(calls), 1)

        def test_different_keys_run_independently(self):
            group = Group()
            calls = []

            def fn_for(value):
                def fn():
                    calls.append(value)
                    return value

                return fn

            self.assertEqual(group.do("a", fn_for("a")), "a")
            self.assertEqual(group.do("b", fn_for("b")), "b")
            self.assertEqual(calls, ["a", "b"])

        def test_error_is_shared_with_waiters(self):
            group = Group()
            started = threading.Event()
            release = threading.Event()
            errors = []

            def failing():
                started.set()
                release.wait(timeout=5)
                raise RuntimeError("boom")

            def worker():
                try:
                    group.do("k", failing)
                except RuntimeError as error:
                    errors.append(str(error))

            threads = [threading.Thread(target=worker) for _ in range(3)]
            for thread in threads:
                thread.start()
            started.wait(timeout=5)
            time.sleep(0.05)
            release.set()
            for thread in threads:
                thread.join(timeout=5)
            self.assertEqual(errors, ["boom"] * 3)

        def test_key_removed_after_completion(self):
            group = Group()
            self.assertEqual(group.do("k", lambda: 1), 1)
            self.assertEqual(group.active_keys(), [])

        def test_key_visible_while_running(self):
            group = Group()
            started = threading.Event()
            release = threading.Event()

            def slow():
                started.set()
                release.wait(timeout=5)
                return "done"

            thread = threading.Thread(target=lambda: group.do("busy", slow))
            thread.start()
            started.wait(timeout=5)
            self.assertEqual(group.active_keys(), ["busy"])
            release.set()
            thread.join(timeout=5)
            self.assertEqual(group.active_keys(), [])

        def test_after_error_next_call_retries(self):
            group = Group()
            attempts = []

            def flaky():
                attempts.append(1)
                if len(attempts) == 1:
                    raise ValueError("first fails")
                return "ok"

            with self.assertRaises(ValueError):
                group.do("k", flaky)
            self.assertEqual(group.do("k", flaky), "ok")
            self.assertEqual(len(attempts), 2)

        def test_different_keys_concurrent(self):
            group = Group()
            results = {}

            def worker(key):
                results[key] = group.do(key, lambda: key.upper())

            threads = [threading.Thread(target=worker, args=(k,)) for k in ("a", "b", "c")]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=5)
            self.assertEqual(results, {"a": "A", "b": "B", "c": "C"})

        def test_leader_returns_result(self):
            group = Group()
            self.assertEqual(group.do("k", lambda: 42), 42)

        def test_group_usable_after_all_calls_finish(self):
            group = Group()
            for i in range(3):
                self.assertEqual(group.do("k", lambda i=i: i), i)
            self.assertEqual(group.active_keys(), [])

    unittest.main()
~~~

## 工程思考

singleflight 只合并“进行中”的请求，不存结果，所以通常和缓存配合：先查缓存，未命中时用 `group.do(key, fetch_and_cache)` 去查下游并写缓存。这样缓存过期瞬间只有一个请求打到下游，其余请求等它返回后拿到同样的结果。如果 leader 失败，等待者也会收到异常，但 key 已被清理，下一次请求会重新尝试，不会卡在失败状态。

这个实现是进程内的，多实例部署时每个实例各合并各的，要跨实例合并就得靠分布式锁或在缓存层做互斥；另外等待者没有超时，如果 leader 卡住，等待者也会一直等——生产里可以给 `event.wait(timeout=...)` 加超时并返回降级结果。Go 的 `golang.org/x/sync/singleflight` 就是同一套思路，Python 里自己写一个也只需要几十行。

## 升级方向

可以给等待加超时与取消、支持 asyncio 版本（用 Future 替代 Event）、统计合并次数与等待时长、与 TTL 缓存组合成“缓存 + 合并”工具，以及多实例场景下用分布式锁或缓存层互斥。

## 参考资料

- [Go: golang.org/x/sync/singleflight](https://pkg.go.dev/golang.org/x/sync/singleflight)
- [Wikipedia: Thundering herd problem](https://en.wikipedia.org/wiki/Thundering_herd_problem)
- [Python threading](https://docs.python.org/3/library/threading.html)
- [Python concurrent.futures](https://docs.python.org/3/library/concurrent.futures.html)
