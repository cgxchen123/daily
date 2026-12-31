---
title: "Ctrl+C 别让任务停在半路：优雅停止标志与安全点退出"
date: 2027-02-16
category: automation
tags: [automation, signals, shutdown, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# Ctrl+C 别让任务停在半路：优雅停止标志与安全点退出

## 真实痛点

批处理脚本正在逐条迁移数据，用户按了 Ctrl+C 或 CI 发了 SIGTERM。默认行为是进程立刻退出：当前这条处理到一半、进度没记录、临时文件没清理、已经完成到第几条也不知道。更糟的是如果在写数据库或写文件的中途被杀死，可能留下半截数据。正确做法是把信号转成「停止标志」，让循环在每项开始前的安全点检查标志：当前项处理完，后面的项跳过并记录下来，最后正常返回统计结果。

## 核心原理

- **`StopFlag`**：用 `threading.Event` 实现，`request(reason)` 设置事件并记录原因，`is_set()` 查询，`reason` 读取原因，`wait(timeout)` 阻塞等待直到被请求或超时——适合在循环里「等下一批任务或停止信号」。
- **`install_signal_handlers(flag, signals=(signal.SIGINT, signal.SIGTERM))`**：把每个信号的处理器换成 `flag.request(f"received signal {received}")`，保存原处理器并返回 `restore()` 函数用于恢复。信号处理器只做「设置标志」这一件小事，避免在信号上下文里做复杂操作。
- **`run_batch(items, process, flag, on_skipped=None)`**：逐项处理，每项开始前检查 `flag.is_set()`；已停止时把剩余项放进 `skipped` 并可回调 `on_skipped`；返回 `{"completed": [(item, result), ...], "skipped": [...], "stopped": bool}`。当前正在处理的项会完整做完再检查下一项；`process` 抛出的异常照常向上传播，不会被吞掉。

## 完整可运行代码

保存为 `graceful_shutdown.py`，要求 Python 3.11+，只使用标准库。测试覆盖标志初始状态、设置标志与原因、跨线程 `wait` 唤醒与超时、未停止时全部完成、处理中途请求后剩余项跳过、`on_skipped` 回调、空批次、信号触发标志并恢复原处理器，以及 `process` 异常向上传播。

~~~bash
python -m unittest -v graceful_shutdown
~~~

完整代码如下：

~~~python
"""长任务优雅停止：停止标志、信号转标志与批处理在安全点退出。"""

import signal
import threading


class StopFlag:
    def __init__(self):
        self._event = threading.Event()
        self._reason = None

    def request(self, reason="stop requested"):
        self._reason = reason
        self._event.set()

    def is_set(self):
        return self._event.is_set()

    @property
    def reason(self):
        return self._reason

    def wait(self, timeout=None):
        return self._event.wait(timeout)


def install_signal_handlers(flag, signals=(signal.SIGINT, signal.SIGTERM)):
    previous = {}
    for signum in signals:
        previous[signum] = signal.getsignal(signum)
        signal.signal(signum, lambda received, frame: flag.request(f"received signal {received}"))

    def restore():
        for signum, handler in previous.items():
            signal.signal(signum, handler)

    return restore


def run_batch(items, process, flag, on_skipped=None):
    completed = []
    skipped = []
    stopped = False
    for item in items:
        if flag.is_set():
            stopped = True
            skipped.append(item)
            if on_skipped is not None:
                on_skipped(item)
            continue
        result = process(item)
        completed.append((item, result))
    return {"completed": completed, "skipped": skipped, "stopped": stopped}


if __name__ == "__main__":
    import time
    import unittest

    class GracefulShutdownTest(unittest.TestCase):
        def test_stop_flag_starts_unset(self):
            flag = StopFlag()
            self.assertFalse(flag.is_set())
            self.assertIsNone(flag.reason)

        def test_request_sets_flag_and_reason(self):
            flag = StopFlag()
            flag.request("deploy requested")
            self.assertTrue(flag.is_set())
            self.assertEqual(flag.reason, "deploy requested")

        def test_wait_returns_when_requested(self):
            flag = StopFlag()

            def request_later():
                time.sleep(0.05)
                flag.request()

            thread = threading.Thread(target=request_later)
            thread.start()
            self.assertTrue(flag.wait(1.0))
            thread.join(timeout=1)

        def test_wait_times_out(self):
            flag = StopFlag()
            self.assertFalse(flag.wait(0.02))

        def test_run_batch_processes_all_when_not_stopped(self):
            flag = StopFlag()
            result = run_batch([1, 2, 3], lambda item: item * 10, flag)
            self.assertEqual(result["completed"], [(1, 10), (2, 20), (3, 30)])
            self.assertEqual(result["skipped"], [])
            self.assertFalse(result["stopped"])

        def test_run_batch_stops_after_flag_requested(self):
            flag = StopFlag()

            def process(item):
                if item == 2:
                    flag.request("user pressed Ctrl+C")
                return item * 10

            result = run_batch([1, 2, 3, 4], process, flag)
            self.assertEqual(result["completed"], [(1, 10), (2, 20)])
            self.assertEqual(result["skipped"], [3, 4])
            self.assertTrue(result["stopped"])

        def test_on_skipped_callback(self):
            flag = StopFlag()
            flag.request()
            seen = []
            result = run_batch(["a", "b"], lambda item: item, flag, on_skipped=seen.append)
            self.assertEqual(seen, ["a", "b"])
            self.assertEqual(result["completed"], [])
            self.assertEqual(result["skipped"], ["a", "b"])

        def test_empty_batch(self):
            flag = StopFlag()
            self.assertEqual(
                run_batch([], lambda item: item, flag),
                {"completed": [], "skipped": [], "stopped": False},
            )

        def test_signal_handler_requests_flag_and_restores(self):
            flag = StopFlag()
            original = signal.getsignal(signal.SIGINT)
            restore = install_signal_handlers(flag, signals=(signal.SIGINT,))
            try:
                signal.raise_signal(signal.SIGINT)
                self.assertTrue(flag.is_set())
                self.assertIn("received signal", flag.reason)
            finally:
                restore()
            self.assertEqual(signal.getsignal(signal.SIGINT), original)

        def test_process_exception_propagates(self):
            flag = StopFlag()

            def process(item):
                if item == 2:
                    raise RuntimeError("boom")
                return item

            with self.assertRaises(RuntimeError):
                run_batch([1, 2, 3], process, flag)

    unittest.main()
~~~

## 工程思考

优雅停止的关键是「安全点」选在哪里：放在每项任务开始前，保证不会打断正在进行的写操作；如果单项任务很长，可以在任务内部再检查 `flag` 并提前返回。`install_signal_handlers` 只在主线程有效（Python 的 `signal.signal` 限制），在子线程或测试里直接用 `flag.request()` 即可。

进程收到 SIGTERM 后通常只有几秒宽限期就会被强杀，所以停止逻辑要快：设置标志后不要做耗时清理，把「已完成的项」写入检查点文件，下次启动时跳过它们（配合幂等键）。`run_batch` 返回的 `completed` 与 `skipped` 正好可以写进运行报告，告诉用户「停在第 N 项，已完成 M 项」。

## 升级方向

可以加把 `completed` 与 `skipped` 写入 JSON 进度文件、支持第二次 Ctrl+C 强制退出、在 `process` 里传入 `flag` 以便长任务自查、记录停止原因到日志，以及结合检查点恢复。

## 参考资料

- [Python signal](https://docs.python.org/3/library/signal.html)
- [Python threading.Event](https://docs.python.org/3/library/threading.html#threading.Event)
- [Wikipedia: Signal (IPC)](https://en.wikipedia.org/wiki/Signal_(IPC))
- [Python Built-in Exceptions](https://docs.python.org/3/library/exceptions.html)
