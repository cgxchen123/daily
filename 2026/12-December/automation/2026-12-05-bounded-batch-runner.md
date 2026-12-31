---
title: "批处理别一次开一百个线程：用有界线程池收集每个任务的成败"
date: 2026-12-05
category: automation
tags: [automation, concurrency, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 批处理别一次开一百个线程：用有界线程池收集每个任务的成败

> 补档说明：本文归档日期为 2026-12-05；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

批量处理 500 个文件或调用 500 次接口时，`for` 循环串行太慢，于是有人写：

~~~python
with ThreadPoolExecutor(max_workers=100) as pool:
    results = list(pool.map(process, files))
~~~

问题接踵而来：第 37 个任务抛异常，`list(pool.map(...))` 直接中断，前面 36 个结果拿不到，后面 463 个也没跑；一百个线程同时打下游，把对方限流打满；某个请求卡住，整个批次一直等；跑完之后也说不清哪些成功、哪些失败、失败原因是什么。

需要的是一个有界、可控、不因单个失败而中断的批处理执行器：限制并发数，按输入顺序返回每个任务的状态（成功值 / 错误信息 / 超时），超时后不再等待并取消排队的任务。

## 核心原理

- **有界并发**：`ThreadPoolExecutor(max_workers=max_workers)` 最多同时运行 `max_workers` 个任务，其余排队。
- **提交与整体等待**：为每个任务 `submit()` 一个 future，用 `concurrent.futures.wait(futures, timeout=timeout)` 一次性等待；超时后仍未完成的 future 标记为 `timeout`。
- **逐个检查结果**：已完成的 future 用 `future.exception()` 区分成功与失败：异常记为 `error`，信息格式为 `ValueError: bad input`；成功则取 `future.result()`。单个任务失败不影响其他任务。
- **结果与输入对齐**：`TaskResult(index, status, value, error)` 按输入顺序放进列表，即使任务完成顺序不同，调用方也能用 `index` 对应回原任务。
- **清理**：`finally` 里 `executor.shutdown(wait=False, cancel_futures=True)`，取消尚未开始的任务，不阻塞调用方返回。
- **参数校验**：`max_workers <= 0`、`timeout <= 0` 抛 `ValueError`；空任务列表返回 `[]`。

## 完整可运行代码

保存为 `batch_pool.py`，要求 Python 3.11+，只使用标准库。测试覆盖全部成功、单个失败不中断、并发上限、完成顺序与输入顺序不一致、整体超时、排队任务超时、空列表和非法参数。

~~~bash
python -m unittest -v batch_pool
~~~

完整代码如下：

~~~python
from __future__ import annotations

import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from typing import Any, Callable, Iterable


@dataclass(frozen=True)
class TaskResult:
    index: int
    status: str
    value: Any = None
    error: str | None = None


def run_batch(
    tasks: Iterable[Callable[[], Any]],
    *,
    max_workers: int = 4,
    timeout: float | None = None,
) -> list[TaskResult]:
    if max_workers <= 0:
        raise ValueError("max_workers must be > 0")
    if timeout is not None and timeout <= 0:
        raise ValueError("timeout must be > 0 or None")
    items = list(tasks)
    if not items:
        return []
    results: list[TaskResult | None] = [None] * len(items)
    executor = ThreadPoolExecutor(max_workers=max_workers)
    try:
        futures = [executor.submit(task) for task in items]
        done, not_done = wait(futures, timeout=timeout)
        for index, future in enumerate(futures):
            if future in not_done:
                results[index] = TaskResult(index=index, status="timeout", error="task did not finish in time")
                continue
            exc = future.exception()
            if exc is not None:
                results[index] = TaskResult(index=index, status="error", error=f"{type(exc).__name__}: {exc}")
            else:
                results[index] = TaskResult(index=index, status="ok", value=future.result())
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
    return [result for result in results if result is not None]


class BatchPoolTests(unittest.TestCase):
    def test_all_tasks_succeed_in_input_order(self) -> None:
        tasks = [lambda value=value: value * 2 for value in range(5)]
        results = run_batch(tasks, max_workers=2)
        self.assertEqual([result.index for result in results], [0, 1, 2, 3, 4])
        self.assertEqual([result.status for result in results], ["ok"] * 5)
        self.assertEqual([result.value for result in results], [0, 2, 4, 6, 8])
        self.assertTrue(all(result.error is None for result in results))

    def test_single_failure_does_not_stop_other_tasks(self) -> None:
        def boom() -> None:
            raise ValueError("bad input")

        tasks = [lambda: "a", boom, lambda: "c"]
        results = run_batch(tasks, max_workers=2)
        self.assertEqual([result.status for result in results], ["ok", "error", "ok"])
        self.assertEqual(results[0].value, "a")
        self.assertEqual(results[1].value, None)
        self.assertEqual(results[1].error, "ValueError: bad input")
        self.assertEqual(results[2].value, "c")

    def test_concurrency_is_bounded_by_max_workers(self) -> None:
        lock = threading.Lock()
        active = 0
        peak = 0

        def task() -> None:
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
            time.sleep(0.02)
            with lock:
                active -= 1

        run_batch([task] * 6, max_workers=2)
        self.assertLessEqual(peak, 2)
        self.assertGreaterEqual(peak, 1)

    def test_results_keep_input_order_when_tasks_finish_out_of_order(self) -> None:
        tasks = [lambda: (time.sleep(0.05), "slow")[1], lambda: "fast"]
        results = run_batch(tasks, max_workers=2)
        self.assertEqual([result.value for result in results], ["slow", "fast"])

    def test_overall_timeout_marks_unfinished_tasks(self) -> None:
        release = threading.Event()

        def slow() -> str:
            release.wait(1.0)
            return "late"

        try:
            results = run_batch([lambda: "quick", slow], max_workers=2, timeout=0.05)
        finally:
            release.set()
        self.assertEqual(results[0].status, "ok")
        self.assertEqual(results[0].value, "quick")
        self.assertEqual(results[1].status, "timeout")
        self.assertEqual(results[1].value, None)
        self.assertEqual(results[1].error, "task did not finish in time")

    def test_queued_tasks_are_marked_timeout_when_workers_are_busy(self) -> None:
        release = threading.Event()

        def slow() -> str:
            release.wait(1.0)
            return "late"

        try:
            results = run_batch([slow, lambda: "never-started"], max_workers=1, timeout=0.05)
        finally:
            release.set()
        self.assertEqual([result.status for result in results], ["timeout", "timeout"])

    def test_empty_task_list_returns_empty_results(self) -> None:
        self.assertEqual(run_batch([], max_workers=2), [])

    def test_invalid_arguments_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            run_batch([lambda: 1], max_workers=0)
        with self.assertRaises(ValueError):
            run_batch([lambda: 1], timeout=0)
        with self.assertRaises(ValueError):
            run_batch([lambda: 1], timeout=-0.5)


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

`shutdown(wait=False)` 只是不再等待，并不能杀掉已经在运行的线程——Python 线程无法被强制终止。所以“超时”之后，卡住的任务仍会在后台继续跑直到它自己结束。任务内部要配合超时：HTTP 请求设置连接与读取超时，等待事件用 `Event.wait(timeout)`，循环里检查截止时间。超时任务返回后，调用方最好记录一条告警，并确保后续批处理不会重复提交同一个任务。

`timeout` 是整个批次的总预算，不是单个任务的超时。需要单任务超时，可以在任务内部处理，或者对每个 future 调用 `future.result(timeout=...)`，但那样会串行等待。并发数要根据下游承受能力设置：调用第三方 API 时 2～4 个并发通常足够，配合重试与退避比盲目加线程更有效。

CPU 密集任务不适合线程池（GIL），应换 `ProcessPoolExecutor`，接口与 `TaskResult` 思路相同。线程池里的任务不要共享可变状态，需要汇总时用返回值，或在任务内部加锁。

## 升级方向

可以加入失败自动重试（结合指数退避）、单任务超时、进度回调、把结果写成 JSON 报告，以及 `asyncio` 版本（`asyncio.gather(..., return_exceptions=True)` 配合 `Semaphore` 限并发）。任务数量很大时，用生成器分批提交，避免一次创建几万个 future。

## 参考资料

- [Python concurrent.futures](https://docs.python.org/3/library/concurrent.futures.html)
- [Python threading](https://docs.python.org/3/library/threading.html)
- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
- [Python Queue](https://docs.python.org/3/library/queue.html)
