---
title: "日志里缺请求 ID？用 contextvars 在线程和协程间传递上下文"
date: 2026-12-04
category: python
tags: [python, contextvars, logging, concurrency]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 日志里缺请求 ID？用 contextvars 在线程和协程间传递上下文

> 补档说明：本文归档日期为 2026-12-04；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

线上排查问题时，日志里没有请求 ID，只能靠时间戳猜哪几行属于同一次请求。想加 request_id，常见做法有两种：每个函数多传一个参数，或者放到模块级全局变量。前者侵入所有函数签名，后者在多线程或并发协程下会串号——A 请求的日志带上了 B 请求的 ID，比没有还糟。

Python 3.7+ 标准库的 `contextvars` 就是为这种场景设计的：它保存的值在同一个执行上下文内可见，不同线程、不同协程任务各自独立；`set()` 返回 token，`reset(token)` 精确恢复，配合上下文管理器就能做到“进入请求设置、退出请求清理”，业务函数不需要多传参数。

## 核心原理

- **`ContextVar`**：`ContextVar("request_id", default=None)` 创建一个带默认值的上下文变量，`current_request_id()` 直接读取当前上下文的值。
- **`request_scope(request_id)`**：`@contextmanager` 包装，进入时 `set()` 并拿到 token，`finally` 里 `reset(token)`。即使业务代码抛异常，退出时也会恢复原值；嵌套调用时内层退出后外层值仍然有效。
- **输入校验**：空字符串、纯空白、带首尾空白的 request_id 直接抛 `ValueError`，避免脏值进入日志。
- **日志注入**：`RequestIdFilter(logging.Filter)` 在 `filter()` 里把 `current_request_id() or "-"` 写到 `record.request_id`，formatter 用 `%(request_id)s` 即可输出。
- **隔离与复制**：新线程默认不继承上下文（读到 `None`）；需要传递时用 `contextvars.copy_context()` 拿到快照，再用 `snapshot.run(...)` 执行。

## 完整可运行代码

保存为 `request_context.py`，要求 Python 3.11+，只使用标准库。测试覆盖默认值、进入与退出恢复、嵌套作用域、异常时恢复、非法 ID 拒绝、日志过滤器注入与默认短横线、线程隔离、`copy_context` 快照以及作用域重复使用。

~~~bash
python -m unittest -v request_context
~~~

完整代码如下：

~~~python
from __future__ import annotations

import contextvars
import logging
import threading
import unittest
from contextlib import contextmanager
from typing import Iterator

_request_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)


def current_request_id() -> str | None:
    return _request_id.get()


@contextmanager
def request_scope(request_id: str) -> Iterator[None]:
    if not request_id or request_id.strip() != request_id:
        raise ValueError("request_id must be non-empty without surrounding whitespace")
    token = _request_id.set(request_id)
    try:
        yield
    finally:
        _request_id.reset(token)


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = _request_id.get() or "-"
        return True


class RequestContextTests(unittest.TestCase):
    def make_record(self) -> logging.LogRecord:
        return logging.LogRecord("test", logging.INFO, __file__, 1, "hello", None, None)

    def test_default_is_none(self) -> None:
        self.assertIsNone(current_request_id())

    def test_scope_sets_and_restores_request_id(self) -> None:
        with request_scope("req-1"):
            self.assertEqual(current_request_id(), "req-1")
        self.assertIsNone(current_request_id())

    def test_nested_scopes_restore_outer_value(self) -> None:
        with request_scope("outer"):
            with request_scope("inner"):
                self.assertEqual(current_request_id(), "inner")
            self.assertEqual(current_request_id(), "outer")
        self.assertIsNone(current_request_id())

    def test_scope_restores_on_exception(self) -> None:
        with self.assertRaises(RuntimeError):
            with request_scope("req-boom"):
                raise RuntimeError("boom")
        self.assertIsNone(current_request_id())

    def test_invalid_request_id_is_rejected(self) -> None:
        for bad in ("", " ", " req-1", "req-1 ", "\t"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    with request_scope(bad):
                        pass
        self.assertIsNone(current_request_id())

    def test_filter_injects_request_id_into_record(self) -> None:
        log_filter = RequestIdFilter()
        record = self.make_record()
        with request_scope("req-42"):
            self.assertTrue(log_filter.filter(record))
        self.assertEqual(record.request_id, "req-42")

    def test_filter_uses_dash_outside_scope(self) -> None:
        log_filter = RequestIdFilter()
        record = self.make_record()
        self.assertTrue(log_filter.filter(record))
        self.assertEqual(record.request_id, "-")

    def test_threads_do_not_inherit_request_id(self) -> None:
        results: list[str | None] = []

        def worker() -> None:
            results.append(current_request_id())

        with request_scope("req-thread"):
            thread = threading.Thread(target=worker)
            thread.start()
            thread.join()
        self.assertEqual(results, [None])

    def test_copy_context_keeps_snapshot(self) -> None:
        with request_scope("req-copy"):
            snapshot = contextvars.copy_context()
        self.assertEqual(snapshot.run(current_request_id), "req-copy")
        self.assertIsNone(current_request_id())

    def test_scope_can_be_reused_after_exit(self) -> None:
        with request_scope("first"):
            first = current_request_id()
        with request_scope("second"):
            second = current_request_id()
        self.assertEqual((first, second), ("first", "second"))
        self.assertIsNone(current_request_id())


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

Web 框架里通常在一个中间件或依赖里进入 `request_scope`：从请求头 `X-Request-Id` 读取（校验格式）或生成 UUID，进入作用域后调用业务逻辑，退出时自动清理，并把同一个 ID 写回响应头，方便用户报障时提供。日志 formatter 加上 `%(request_id)s` 后，所有 `logger.info(...)` 自动带上请求 ID，不需要改业务代码。

`ContextVar.set()` 一定要和 `reset(token)` 配对。直接 `set` 不 `reset` 会让值泄漏到后续请求（同一个线程或任务复用的情况下）；用上下文管理器是最省心的做法。异步代码中每个 `asyncio.Task` 在创建时会复制当前上下文，所以任务里能看到创建时的 request_id，任务之间互不影响；但线程不会自动复制，需要用 `copy_context().run(...)` 显式传递。

request_id 不要直接用用户提供的任意字符串：包含换行、制表符会破坏日志格式（日志注入），建议只允许 `[A-Za-z0-9._-]` 或统一生成 UUID。过滤器里 `or "-"` 保证作用域外也有可读的占位符，方便 formatter 统一。

## 升级方向

可以扩展成 `trace_id` / `span_id` / `user_id` 多个 `ContextVar`，配合一个统一的过滤器写入日志；在 `request_scope` 里记录进入时间用于计算请求耗时；把 `copy_context` 封装成 `run_in_thread(fn)` 工具函数，让线程池任务自动带上当前请求上下文。

## 参考资料

- [Python contextvars](https://docs.python.org/3/library/contextvars.html)
- [PEP 567 – Context Variables](https://peps.python.org/pep-0567/)
- [Python logging](https://docs.python.org/3/library/logging.html)
- [Python logging.Filter](https://docs.python.org/3/library/logging.html#logging.Filter)
- [Python threading](https://docs.python.org/3/library/threading.html)
