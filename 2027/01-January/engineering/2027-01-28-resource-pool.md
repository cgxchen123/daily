---
title: "别每次都新建连接：用资源池限制数量、超时等待与归还复用"
date: 2027-01-28
category: engineering
tags: [engineering, 连接池, 并发, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 别每次都新建连接：用资源池限制数量、超时等待与归还复用

## 真实痛点

数据库连接、HTTP 客户端、SSH 会话这类资源创建成本高、远端还有连接数上限。每次用都新建，延迟高不说，并发一上来就把远端连接打满；提前建一堆又浪费内存。资源池解决三件事：最多创建 `max_size` 个资源、用完归还复用、没有可用资源时等待并设置超时——等不到就抛异常，而不是无限阻塞或无限新建。

## 核心原理

- **`ResourcePool(factory, max_size, wait_timeout)`**：`threading.Condition` 保护 `_available`（空闲资源列表）与 `_created`（已创建数量）；`max_size <= 0` 抛 `ValueError`。
- **`acquire(timeout)`**：在条件变量上循环检查：有可用资源就弹出返回；已创建数量没到上限就 `_created += 1`，出锁后调用 `factory()`（慢操作不占锁）；两者都不满足就按 `time.monotonic()` 算剩余时间等待，超时抛 `PoolExhausted`。`while` 循环防止虚假唤醒。
- **工厂失败回滚**：`factory()` 抛异常时把 `_created` 减回去并唤醒等待者，池不会被一次失败卡死。
- **`release(resource)`**：把资源放回 `_available` 并 `notify()` 一个等待者。
- **`stats()`**：返回 `created`、`available`、`in_use` 与 `max_size`，用来观察池是否长期打满。

## 完整可运行代码

保存为 `resource_pool.py`，要求 Python 3.11+，只使用标准库。测试覆盖首次创建、归还复用、创建上限、耗尽超时、等待线程拿到归还资源、工厂失败释放名额、统计值、非法容量、超时后恢复可用，以及 5 个线程并发借还最多创建 3 个资源。

~~~bash
python -m unittest -v resource_pool
~~~

完整代码如下：

~~~python
"""资源池：限制并发借出数量、等待超时与归还复用。"""

import threading
import time


class PoolExhausted(Exception):
    """等待可用资源超时。"""


class ResourcePool:
    def __init__(self, factory, max_size=5, wait_timeout=1.0):
        if max_size <= 0:
            raise ValueError("max_size must be positive")
        self._factory = factory
        self._max_size = max_size
        self._wait_timeout = wait_timeout
        self._lock = threading.Lock()
        self._condition = threading.Condition(self._lock)
        self._available = []
        self._created = 0

    def acquire(self, timeout=None):
        deadline = time.monotonic() + (self._wait_timeout if timeout is None else timeout)
        with self._condition:
            while not self._available and self._created >= self._max_size:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise PoolExhausted("no resource available within timeout")
                self._condition.wait(remaining)
            if self._available:
                return self._available.pop()
            self._created += 1
        try:
            return self._factory()
        except Exception:
            with self._condition:
                self._created -= 1
                self._condition.notify()
            raise

    def release(self, resource):
        with self._condition:
            self._available.append(resource)
            self._condition.notify()

    def stats(self):
        with self._lock:
            return {
                "created": self._created,
                "available": len(self._available),
                "in_use": self._created - len(self._available),
                "max_size": self._max_size,
            }


if __name__ == "__main__":
    import unittest

    class ResourcePoolTest(unittest.TestCase):
        def test_acquire_creates_resource(self):
            calls = []

            def factory():
                calls.append(1)
                return object()

            pool = ResourcePool(factory, max_size=2)
            resource = pool.acquire()
            self.assertIsNotNone(resource)
            self.assertEqual(len(calls), 1)
            self.assertEqual(pool.stats(), {"created": 1, "available": 0, "in_use": 1, "max_size": 2})

        def test_release_reuses_resource(self):
            calls = []

            def factory():
                calls.append(1)
                return object()

            pool = ResourcePool(factory, max_size=2)
            first = pool.acquire()
            pool.release(first)
            second = pool.acquire()
            self.assertIs(second, first)
            self.assertEqual(len(calls), 1)
            self.assertEqual(pool.stats()["created"], 1)

        def test_limits_created_resources(self):
            calls = []

            def factory():
                calls.append(1)
                return object()

            pool = ResourcePool(factory, max_size=2)
            pool.acquire()
            pool.acquire()
            self.assertEqual(len(calls), 2)
            self.assertEqual(pool.stats()["created"], 2)

        def test_acquire_times_out_when_exhausted(self):
            pool = ResourcePool(object, max_size=1)
            pool.acquire()
            with self.assertRaises(PoolExhausted):
                pool.acquire(timeout=0.05)

        def test_waiting_thread_gets_released_resource(self):
            pool = ResourcePool(object, max_size=1)
            first = pool.acquire()
            got = []

            def worker():
                got.append(pool.acquire(timeout=2))

            thread = threading.Thread(target=worker)
            thread.start()
            time.sleep(0.05)
            pool.release(first)
            thread.join(timeout=2)
            self.assertEqual(len(got), 1)
            self.assertIs(got[0], first)
            self.assertEqual(pool.stats()["created"], 1)

        def test_factory_failure_frees_slot(self):
            attempts = []

            def factory():
                attempts.append(1)
                if len(attempts) == 1:
                    raise RuntimeError("cannot connect")
                return "resource"

            pool = ResourcePool(factory, max_size=1)
            with self.assertRaises(RuntimeError):
                pool.acquire()
            self.assertEqual(pool.stats()["created"], 0)
            self.assertEqual(pool.acquire(), "resource")
            self.assertEqual(len(attempts), 2)

        def test_stats_reflect_usage(self):
            pool = ResourcePool(object, max_size=3)
            first = pool.acquire()
            pool.acquire()
            pool.release(first)
            stats = pool.stats()
            self.assertEqual(stats["created"], 2)
            self.assertEqual(stats["available"], 1)
            self.assertEqual(stats["in_use"], 1)

        def test_invalid_max_size_raises(self):
            with self.assertRaises(ValueError):
                ResourcePool(object, max_size=0)

        def test_pool_usable_after_exhaustion_timeout(self):
            pool = ResourcePool(object, max_size=1)
            first = pool.acquire()
            with self.assertRaises(PoolExhausted):
                pool.acquire(timeout=0.02)
            pool.release(first)
            self.assertIs(pool.acquire(timeout=0.02), first)

        def test_multiple_threads_share_pool(self):
            created = []

            def factory():
                resource = object()
                created.append(resource)
                return resource

            pool = ResourcePool(factory, max_size=3, wait_timeout=2)
            barrier = threading.Barrier(5)
            errors = []

            def worker():
                try:
                    barrier.wait(timeout=2)
                    resource = pool.acquire()
                    time.sleep(0.01)
                    pool.release(resource)
                except Exception as error:
                    errors.append(error)

            threads = [threading.Thread(target=worker) for _ in range(5)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=5)
            self.assertEqual(errors, [])
            self.assertLessEqual(len(created), 3)
            self.assertEqual(pool.stats()["in_use"], 0)

    unittest.main()
~~~

## 工程思考

生产中一定要用上下文管理器保证归还，漏还一次就少一个名额，多漏几次池就永久耗尽：`@contextmanager` 包装成 `with pool.borrow() as conn:`，`finally` 里 `release`。归还时还应检查资源是否健康——连接被对端关闭、超时失效就丢弃并 `_created -= 1`，不要让坏连接回到池里；空闲太久的资源也可以定时回收。`max_size` 不是越大越好，它应该小于等于下游能承受的并发连接数，否则池只是把压力更快地传给数据库。

这个实现没有区分资源是否同质（所有资源由同一个工厂创建），也没有借用时长限制——某个任务拿着连接不放，其他线程只能等超时。可以把 `stats()` 的 `in_use` 接到监控上，长期打满就该查慢查询或调大超时策略。

## 升级方向

可以加 `with` 上下文管理器、归还时的健康检查、空闲超时回收、等待队列公平性、最大借用时长，以及把 `stats()` 接到指标监控。

## 参考资料

- [Python threading.Condition](https://docs.python.org/3/library/threading.html#threading.Condition)
- [Python queue](https://docs.python.org/3/library/queue.html)
- [Python contextlib.contextmanager](https://docs.python.org/3/library/contextlib.html#contextlib.contextmanager)
- [Wikipedia: Object pool pattern](https://en.wikipedia.org/wiki/Object_pool_pattern)
