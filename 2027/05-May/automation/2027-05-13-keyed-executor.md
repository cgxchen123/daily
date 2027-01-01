---
title: "同一个 key 的任务别乱序：按 key 串行执行器"
date: 2027-05-13
category: automation
tags: [automation, concurrency, executor, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 同一个 key 的任务别乱序：按 key 串行执行器

## 真实痛点

自动化流程经常要并发处理一批任务，但**同一个对象**的任务必须按顺序执行：同一个用户的订单要先后更新、同一个文件的读写不能交错、同一个租户的配额扣减不能乱序。全串行太慢，全并发又会乱序甚至互相覆盖。解法是按 key 分组：不同 key 并行，同一个 key 的任务排成链依次执行。用 `concurrent.futures` 的 `Future.add_done_callback` 把链式调度串起来，不需要额外线程，也不会占着工作线程空等。

## 核心原理

- **`KeyedExecutor(max_workers=4)`**：包装一个 `ThreadPoolExecutor`、一把锁和一个 `_tails: dict[key, Future]` 记录每个 key 链上最后一个任务；`max_workers` 必须是正整数，否则抛 `KeyedExecutorError`。
- **`submit(key, func, *args, **kwargs)`**：
  - 校验 `key` 为非空字符串、`func` 可调用，否则抛 `KeyedExecutorError`；
  - 在锁内取出该 key 的上一个 `Future` 并把自己设为新的尾巴，然后**在锁外**注册完成回调与提交任务——这一点很关键：`add_done_callback` 对已完成的 `Future` 会立即在当前线程执行回调，如果在锁内注册回调，回调里的 `_cleanup` 再取同一把非重入锁就会死锁；
  - 该 key 没有前驱任务时直接 `pool.submit(run)`；有前驱时给前驱注册回调，前驱完成后才把当前任务提交给线程池；
  - `run` 通过 `future.set_running_or_notify_cancel()` 标记开始，执行 `func` 并把结果或异常写入自己的 `Future`；
  - 任务完成时 `_cleanup` 在锁内检查 `_tails[key]` 是否还是自己，是则删除，避免字典无限增长。
- **`shutdown(wait=True)`** 与上下文管理器：退出时关闭线程池。
- 同一个 key 的前一个任务抛异常不会影响后一个任务执行（异常只写进前一个 `Future`），因为链式推进只看「是否完成」而不看「是否成功」。

## 完整可运行代码

保存为 `keyed_executor.py`，要求 Python 3.11+，只使用标准库。测试覆盖不同 key 并发执行（用 `Barrier` 确认同时运行）、同 key 10 个任务严格按序、前一个任务失败不阻塞后续、返回值与异常传播、非法 key/函数/`max_workers` 报错、两个 key 交错时各自有序、任务内部再提交同一 key、关闭后提交抛 `RuntimeError`、上下文管理器自动关闭、结果按任务独立，以及完成后 `_tails` 被清理。

~~~bash
python -m unittest -v keyed_executor
~~~

完整代码如下：

~~~python
"""Run tasks with the same key serially while different keys run in parallel."""

from __future__ import annotations

import threading
from concurrent.futures import Future, ThreadPoolExecutor


class KeyedExecutorError(RuntimeError):
    pass


class KeyedExecutor:
    def __init__(self, max_workers: int = 4) -> None:
        if isinstance(max_workers, bool) or not isinstance(max_workers, int) or max_workers < 1:
            raise KeyedExecutorError("max_workers must be a positive integer")
        self._pool = ThreadPoolExecutor(max_workers=max_workers)
        self._lock = threading.Lock()
        self._tails: dict[str, Future] = {}

    def submit(self, key: str, func, *args, **kwargs) -> Future:
        if not isinstance(key, str) or not key:
            raise KeyedExecutorError("key must be a non-empty string")
        if not callable(func):
            raise KeyedExecutorError("func must be callable")
        future: Future = Future()

        def run() -> None:
            if not future.set_running_or_notify_cancel():
                return
            try:
                result = func(*args, **kwargs)
            except BaseException as exc:
                future.set_exception(exc)
            else:
                future.set_result(result)

        with self._lock:
            previous = self._tails.get(key)
            self._tails[key] = future
        future.add_done_callback(lambda _: self._cleanup(key, future))
        if previous is None:
            self._pool.submit(run)
        else:
            previous.add_done_callback(lambda _: self._pool.submit(run))
        return future

    def _cleanup(self, key: str, future: Future) -> None:
        with self._lock:
            if self._tails.get(key) is future:
                del self._tails[key]

    def shutdown(self, wait: bool = True) -> None:
        self._pool.shutdown(wait=wait)

    def __enter__(self) -> "KeyedExecutor":
        return self

    def __exit__(self, exc_type, exc, tb):
        self.shutdown(wait=True)
        return False


if __name__ == "__main__":
    import time
    import unittest

    class KeyedExecutorTests(unittest.TestCase):
        def test_different_keys_run_in_parallel(self):
            barrier = threading.Barrier(2)

            def task(value):
                barrier.wait(timeout=2)
                return value

            with KeyedExecutor(max_workers=2) as executor:
                first = executor.submit("a", task, "a")
                second = executor.submit("b", task, "b")
                self.assertEqual(first.result(timeout=2), "a")
                self.assertEqual(second.result(timeout=2), "b")

        def test_same_key_runs_in_order(self):
            events = []
            with KeyedExecutor(max_workers=4) as executor:
                futures = [executor.submit("k", lambda i=i: events.append(i)) for i in range(10)]
                for future in futures:
                    future.result(timeout=2)
            self.assertEqual(events, list(range(10)))

        def test_failure_does_not_block_next_task_for_key(self):
            events = []

            def boom():
                raise ValueError("boom")

            with KeyedExecutor(max_workers=2) as executor:
                failing = executor.submit("k", boom)
                following = executor.submit("k", lambda: events.append("after") or "ok")
                with self.assertRaises(ValueError):
                    failing.result(timeout=2)
                self.assertEqual(following.result(timeout=2), "ok")
            self.assertEqual(events, ["after"])

        def test_future_returns_function_result(self):
            with KeyedExecutor(max_workers=1) as executor:
                future = executor.submit("k", lambda x, y=0: x + y, 2, y=3)
                self.assertEqual(future.result(timeout=2), 5)

        def test_exception_propagates_to_future(self):
            with KeyedExecutor(max_workers=1) as executor:
                future = executor.submit("k", lambda: 1 / 0)
                with self.assertRaises(ZeroDivisionError):
                    future.result(timeout=2)

        def test_invalid_key_raises(self):
            with KeyedExecutor(max_workers=1) as executor:
                with self.assertRaises(KeyedExecutorError):
                    executor.submit("", lambda: None)
                with self.assertRaises(KeyedExecutorError):
                    executor.submit(123, lambda: None)

        def test_invalid_func_raises(self):
            with KeyedExecutor(max_workers=1) as executor:
                with self.assertRaises(KeyedExecutorError):
                    executor.submit("k", "not callable")

        def test_invalid_max_workers_raises(self):
            for bad in (0, -1, True, "4"):
                with self.assertRaises(KeyedExecutorError, msg=bad):
                    KeyedExecutor(max_workers=bad)

        def test_interleaved_keys_keep_per_key_order(self):
            events = []
            with KeyedExecutor(max_workers=4) as executor:
                futures = []
                for i in range(5):
                    futures.append(executor.submit("a", lambda i=i: events.append(("a", i))))
                    futures.append(executor.submit("b", lambda i=i: events.append(("b", i))))
                for future in futures:
                    future.result(timeout=2)
            a_events = [i for key, i in events if key == "a"]
            b_events = [i for key, i in events if key == "b"]
            self.assertEqual(a_events, list(range(5)))
            self.assertEqual(b_events, list(range(5)))

        def test_submit_from_inside_task(self):
            events = []
            with KeyedExecutor(max_workers=2) as executor:
                def first():
                    events.append("first")
                    executor.submit("k", lambda: events.append("second"))
                    return "done"

                future = executor.submit("k", first)
                self.assertEqual(future.result(timeout=2), "done")
                deadline = time.monotonic() + 2
                while "second" not in events and time.monotonic() < deadline:
                    time.sleep(0.01)
            self.assertEqual(events, ["first", "second"])

        def test_shutdown_then_submit_raises(self):
            executor = KeyedExecutor(max_workers=1)
            executor.shutdown(wait=True)
            with self.assertRaises(RuntimeError):
                executor.submit("k", lambda: None)

        def test_context_manager_shuts_down(self):
            executor = KeyedExecutor(max_workers=1)
            with executor:
                executor.submit("k", lambda: None).result(timeout=2)
            with self.assertRaises(RuntimeError):
                executor.submit("k", lambda: None)

        def test_results_are_independent_per_task(self):
            with KeyedExecutor(max_workers=2) as executor:
                futures = [executor.submit("k", lambda i=i: i * i) for i in range(5)]
                self.assertEqual([f.result(timeout=2) for f in futures], [0, 1, 4, 9, 16])

        def test_tails_cleaned_after_completion(self):
            with KeyedExecutor(max_workers=2) as executor:
                future = executor.submit("k", lambda: "ok")
                future.result(timeout=2)
                deadline = time.monotonic() + 2
                while executor._tails and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertEqual(executor._tails, {})

    unittest.main()
~~~

## 工程思考

锁外注册回调是本文最值得记住的细节：`Future.add_done_callback` 的语义是「已完成则立即同步调用」，在持锁时注册回调，回调里如果又要取同一把锁就会死锁——本地调试时表现为测试挂起不返回。另一个要点是链式推进用「完成回调」而不是让工作线程阻塞等待前驱：后者在 `max_workers` 较小时会占满线程池，极端情况下链头任务还在队列里没线程执行，造成饥饿甚至死锁。

这个执行器适合「同一 key 保序、跨 key 并行」的批处理与消息消费场景。它不保证跨进程顺序，也不处理任务重试——重试可以套在 `func` 内部或提交新任务到同一 key 的链尾。`shutdown(wait=True)` 会等待已提交任务完成，但不会自动取消排队中的后续链；需要可取消语义时可以在 `run` 里检查取消标志。

## 升级方向

可以支持按 key 返回聚合结果、给每个 key 设置最大排队长度与背压、任务超时取消、优先级队列，以及把 key 链状态导出为监控指标。

## 参考资料

- [Python concurrent.futures — Launching parallel tasks](https://docs.python.org/3/library/concurrent.futures.html)
- [Python concurrent.futures.Future.add_done_callback](https://docs.python.org/3/library/concurrent.futures.html#concurrent.futures.Future.add_done_callback)
- [Python threading — Thread-based parallelism](https://docs.python.org/3/library/threading.html)
- [Python unittest — Unit testing framework](https://docs.python.org/3/library/unittest.html)
