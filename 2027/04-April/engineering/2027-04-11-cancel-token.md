---
title: "协作式取消令牌：检查点、回调与取消原因"
date: 2027-04-11
category: engineering
tags: [engineering, cancellation, concurrency, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 协作式取消令牌：检查点、回调与取消原因

## 真实痛点

用户点了「取消」，但后台批量任务还在跑：直接杀线程不安全（可能写了一半文件），而检查一个全局布尔变量又没法告诉任务「为什么取消」、也没法在取消时清理资源。Go 的 `context.Context` 和 .NET 的 `CancellationToken` 给了标准模式：**协作式取消**——任务在安全点主动检查令牌，令牌携带取消原因并支持注册回调（关闭连接、删除临时文件）。写一个 `CancelToken`：`cancel(reason)` 幂等、`check()` 在检查点抛 `CancelError`、`on_cancel` 注册清理回调且取消后注册立即执行。

## 核心原理

- **状态**：`_cancelled`、`_reason`、`_callbacks`；`cancelled` 与 `reason` 是只读属性。
- **`cancel(reason="cancelled")`**：第一次调用返回 `True`，记录原因并依次调用所有已注册回调（用 `list(self._callbacks)` 拷贝，回调里再注册新回调也安全）；重复调用返回 `False`，原因不变、回调不重复执行。
- **`check()`**：已取消时抛 `CancelError(reason)`——任务在循环里每个安全点调用它。
- **`on_cancel(callback)`**：未取消时注册回调；已取消时立即用当前原因调用。
- 回调按注册顺序执行；回调里注册的回调在取消过程中也会被调用。

## 完整可运行代码

保存为 `cancel_token.py`，要求 Python 3.11+，只使用标准库。测试覆盖初始状态、取消状态与原因、重复取消返回 `False`、`check()` 抛错带原因、回调调用、取消后注册立即执行、回调顺序、回调内再注册、默认原因、回调不重复，以及协作式循环在检查点停止。

~~~bash
python -m unittest -v cancel_token
~~~

完整代码如下：

~~~python
"""协作式取消令牌：检查点、回调与取消原因。"""


class CancelError(RuntimeError):
    """任务已被取消。"""


class CancelToken:
    def __init__(self):
        self._cancelled = False
        self._reason = None
        self._callbacks = []

    def cancel(self, reason="cancelled"):
        if self._cancelled:
            return False
        self._cancelled = True
        self._reason = reason
        for callback in list(self._callbacks):
            callback(reason)
        return True

    @property
    def cancelled(self):
        return self._cancelled

    @property
    def reason(self):
        return self._reason

    def check(self):
        if self._cancelled:
            raise CancelError(self._reason)

    def on_cancel(self, callback):
        if self._cancelled:
            callback(self._reason)
        else:
            self._callbacks.append(callback)


if __name__ == "__main__":
    import unittest

    class CancelTokenTest(unittest.TestCase):
        def test_initial_state(self):
            token = CancelToken()
            self.assertFalse(token.cancelled)
            self.assertIsNone(token.reason)
            token.check()

        def test_cancel_sets_state_and_reason(self):
            token = CancelToken()
            self.assertTrue(token.cancel("user aborted"))
            self.assertTrue(token.cancelled)
            self.assertEqual(token.reason, "user aborted")

        def test_cancel_twice_returns_false(self):
            token = CancelToken()
            self.assertTrue(token.cancel("first"))
            self.assertFalse(token.cancel("second"))
            self.assertEqual(token.reason, "first")

        def test_check_raises_with_reason(self):
            token = CancelToken()
            token.cancel("timeout")
            with self.assertRaises(CancelError) as context:
                token.check()
            self.assertIn("timeout", str(context.exception))

        def test_callback_called_on_cancel(self):
            token = CancelToken()
            calls = []
            token.on_cancel(lambda reason: calls.append(reason))
            token.cancel("stop")
            self.assertEqual(calls, ["stop"])

        def test_callback_registered_after_cancel_runs_immediately(self):
            token = CancelToken()
            token.cancel("done")
            calls = []
            token.on_cancel(lambda reason: calls.append(reason))
            self.assertEqual(calls, ["done"])

        def test_callbacks_called_in_registration_order(self):
            token = CancelToken()
            order = []
            token.on_cancel(lambda reason: order.append(1))
            token.on_cancel(lambda reason: order.append(2))
            token.cancel()
            self.assertEqual(order, [1, 2])

        def test_callback_can_register_more_callbacks_safely(self):
            token = CancelToken()
            calls = []

            def first(reason):
                calls.append("first")
                token.on_cancel(lambda r: calls.append("nested"))

            token.on_cancel(first)
            token.cancel("x")
            self.assertEqual(calls, ["first", "nested"])

        def test_default_reason(self):
            token = CancelToken()
            token.cancel()
            self.assertEqual(token.reason, "cancelled")

        def test_callbacks_not_called_twice(self):
            token = CancelToken()
            calls = []
            token.on_cancel(lambda reason: calls.append(reason))
            token.cancel("a")
            token.cancel("b")
            self.assertEqual(calls, ["a"])

        def test_cooperative_loop_stops(self):
            token = CancelToken()
            processed = []
            for item in range(10):
                if item == 3:
                    token.cancel("limit reached")
                try:
                    token.check()
                except CancelError:
                    break
                processed.append(item)
            self.assertEqual(processed, [0, 1, 2])

    unittest.main()
~~~

## 工程思考

协作式取消的关键是**任务要经常检查令牌**：每处理完一个条目、每次网络请求前、每次写文件前调 `check()`；如果任务卡在阻塞 IO 上，取消不会生效——需要配合超时（`socket.settimeout`）或把取消令牌传给 IO 层。多线程场景里 `CancelToken` 的布尔赋值是原子的，但如果你需要「等待取消」的阻塞语义，可以内部加一个 `threading.Event`；异步场景则用 `asyncio.Task.cancel()`。

`on_cancel` 回调适合做清理：关闭数据库连接、删除临时目录、把进度写回检查点（前面写过 checkpoint）。注意回调里抛异常会中断后续回调——生产实现可以捕获并记录异常，本实现保持简单让异常暴露。取消是「请求」不是「强制」：任务应该在检查点主动退出并释放资源，而不是被强行终止。

## 升级方向

可以加 `threading.Event` 阻塞等待、超时取消（`cancel_after`）、父子令牌（父取消时子自动取消）、回调异常隔离与日志、异步版本，以及与检查点保存的集成。

## 参考资料

- [Go Package context](https://pkg.go.dev/context)
- [.NET: CancellationToken Struct](https://learn.microsoft.com/en-us/dotnet/api/system.threading.cancellationtoken)
- [Python threading — Thread-based parallelism](https://docs.python.org/3/library/threading.html)
- [Python asyncio: Task cancellation](https://docs.python.org/3/library/asyncio-task.html#task-cancellation)
