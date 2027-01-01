---
title: "多个资源要清理别写层层嵌套 with：ExitStack 动态管理"
date: 2027-05-03
category: python
tags: [python, contextlib, exit-stack, resource-management]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 多个资源要清理别写层层嵌套 with：ExitStack 动态管理

## 真实痛点

一次要打开一组文件、或者一个流程里每一步都要登记「失败时回滚」操作时，`with` 的写法很快失控：文件数量不固定没法写死嵌套，`try/finally` 里要手动维护一堆状态。标准库 `contextlib.ExitStack` 就是为动态数量的上下文管理器设计的：把资源逐个 `enter_context` 或 `callback` 压栈，退出时按后进先出（LIFO）顺序统一清理。本文封装两个实用工具：批量打开文件的 `open_all` 与支持「提交则跳过回滚」的事务式清理栈 `CleanupStack`。

## 核心原理

- **`open_all(paths, mode="r", encoding="utf-8")`**：`@contextmanager`；在 `ExitStack` 里逐个打开路径并 `enter_context`，二进制模式（`"b" in mode`）不传 `encoding`；yield 文件对象列表，退出时自动关闭全部句柄；中途某个文件打开失败时，已打开的句柄由 `ExitStack` 自动关闭，异常原样传播。
- **`CleanupStack`**：包装一个 `ExitStack` 与一个 `_committed` 标志：
  - `register(func, *args, **kwargs)`：注册退出时要执行的清理函数；退出时回调只做一件事——如果还没 `commit()` 就执行 `func(*args, **kwargs)`；
  - `commit()`：标记成功，之后退出时所有已注册清理都不执行；
  - `commit()` 之后再 `register`、退出之后 `register`/`commit`、重复进入同一个实例、`register` 非可调用对象都抛 `CleanupError`；
  - 退出时按 LIFO 顺序执行；某个清理函数抛异常时其余清理仍会执行，异常继续传播。

## 完整可运行代码

保存为 `exit_stack_utils.py`，要求 Python 3.11+，只使用标准库。测试用 `tempfile` 创建临时文件，覆盖 `open_all` 读取多个文件、退出后句柄已关闭、二进制模式、空列表、打开失败传播异常；`CleanupStack` 未提交时按 LIFO 清理、提交后跳过清理、参数与关键字参数传递、with 块抛异常时仍清理、提交后注册报错、退出后注册报错、退出后提交报错、不可重用、非可调用对象报错、某个清理抛异常时其余清理仍执行，以及提交后全部清理跳过。

~~~bash
python -m unittest -v exit_stack_utils
~~~

完整代码如下：

~~~python
"""Dynamic resource management with contextlib.ExitStack."""

from __future__ import annotations

from contextlib import ExitStack, contextmanager
from pathlib import Path


class CleanupError(RuntimeError):
    pass


@contextmanager
def open_all(paths, mode="r", encoding="utf-8"):
    with ExitStack() as stack:
        handles = []
        for path in paths:
            if "b" in mode:
                handles.append(stack.enter_context(open(path, mode)))
            else:
                handles.append(stack.enter_context(open(path, mode, encoding=encoding)))
        yield handles


class CleanupStack:
    def __init__(self) -> None:
        self._stack = ExitStack()
        self._committed = False
        self._closed = False

    def __enter__(self) -> "CleanupStack":
        if self._closed:
            raise CleanupError("cleanup stack cannot be reused")
        self._stack.__enter__()
        return self

    def __exit__(self, exc_type, exc, tb):
        self._closed = True
        return self._stack.__exit__(exc_type, exc, tb)

    def register(self, func, *args, **kwargs) -> None:
        if self._closed:
            raise CleanupError("cleanup stack is already closed")
        if self._committed:
            raise CleanupError("cannot register cleanup after commit")
        if not callable(func):
            raise CleanupError("cleanup must be callable")

        def run() -> None:
            if not self._committed:
                func(*args, **kwargs)

        self._stack.callback(run)

    def commit(self) -> None:
        if self._closed:
            raise CleanupError("cleanup stack is already closed")
        self._committed = True


if __name__ == "__main__":
    import tempfile
    import unittest

    class ExitStackUtilsTests(unittest.TestCase):
        def make_dir(self):
            temp = tempfile.TemporaryDirectory()
            self.addCleanup(temp.cleanup)
            return Path(temp.name)

        def test_open_all_reads_every_file(self):
            base = self.make_dir()
            first = base / "a.txt"
            second = base / "b.txt"
            first.write_text("alpha", encoding="utf-8")
            second.write_text("beta", encoding="utf-8")
            with open_all([first, second]) as handles:
                self.assertEqual([handle.read() for handle in handles], ["alpha", "beta"])

        def test_open_all_closes_handles_on_exit(self):
            base = self.make_dir()
            path = base / "a.txt"
            path.write_text("x", encoding="utf-8")
            with open_all([path]) as handles:
                handle = handles[0]
            self.assertTrue(handle.closed)

        def test_open_all_binary_mode(self):
            base = self.make_dir()
            path = base / "data.bin"
            path.write_bytes(b"\x00\x01\x02")
            with open_all([path], mode="rb") as handles:
                self.assertEqual(handles[0].read(), b"\x00\x01\x02")

        def test_open_all_empty_list(self):
            with open_all([]) as handles:
                self.assertEqual(handles, [])

        def test_open_all_propagates_error(self):
            base = self.make_dir()
            good = base / "good.txt"
            good.write_text("ok", encoding="utf-8")
            with self.assertRaises(FileNotFoundError):
                with open_all([good, base / "missing.txt"]):
                    pass

        def test_cleanup_runs_in_lifo_order_when_not_committed(self):
            events = []
            with CleanupStack() as stack:
                stack.register(events.append, "a")
                stack.register(events.append, "b")
                stack.register(events.append, "c")
            self.assertEqual(events, ["c", "b", "a"])

        def test_cleanup_skipped_after_commit(self):
            events = []
            with CleanupStack() as stack:
                stack.register(events.append, "rollback")
                stack.commit()
            self.assertEqual(events, [])

        def test_cleanup_receives_args_and_kwargs(self):
            calls = []

            def cleanup(a, b=None):
                calls.append((a, b))

            with CleanupStack() as stack:
                stack.register(cleanup, 1, b="two")
            self.assertEqual(calls, [(1, "two")])

        def test_cleanup_runs_when_block_raises(self):
            events = []
            with self.assertRaises(ValueError):
                with CleanupStack() as stack:
                    stack.register(events.append, "cleanup")
                    raise ValueError("boom")
            self.assertEqual(events, ["cleanup"])

        def test_register_after_commit_raises(self):
            with CleanupStack() as stack:
                stack.commit()
                with self.assertRaises(CleanupError):
                    stack.register(lambda: None)

        def test_register_after_exit_raises(self):
            with CleanupStack() as stack:
                pass
            with self.assertRaises(CleanupError):
                stack.register(lambda: None)

        def test_commit_after_exit_raises(self):
            with CleanupStack() as stack:
                pass
            with self.assertRaises(CleanupError):
                stack.commit()

        def test_reuse_after_exit_raises(self):
            stack = CleanupStack()
            with stack:
                pass
            with self.assertRaises(CleanupError):
                with stack:
                    pass

        def test_non_callable_register_raises(self):
            with CleanupStack() as stack:
                with self.assertRaises(CleanupError):
                    stack.register("not callable")

        def test_remaining_cleanups_run_after_one_raises(self):
            events = []

            def failing():
                events.append("failing")
                raise RuntimeError("cleanup failed")

            with self.assertRaises(RuntimeError):
                with CleanupStack() as stack:
                    stack.register(events.append, "first")
                    stack.register(failing)
                    stack.register(events.append, "last")
            self.assertEqual(events, ["last", "failing", "first"])

        def test_commit_only_skips_remaining_cleanups(self):
            events = []
            with CleanupStack() as stack:
                stack.register(events.append, "a")
                stack.register(events.append, "b")
                stack.register(events.append, "c")
                stack.commit()
            self.assertEqual(events, [])

    unittest.main()
~~~

## 工程思考

`ExitStack` 的价值在于把「数量在运行时才知道」的资源纳入统一的 `with` 语义。`open_all` 是一个直接例子；更常见的是「读入多个输入文件、写多个输出文件，中途失败时关闭所有句柄」。`CleanupStack` 则是事务脚本的骨架：每一步完成就 `register` 对应的补偿动作（删临时文件、恢复备份、回滚数据库事务），全部成功调用 `commit()`，任何异常发生时不提交，退出时自动逆序回滚。

注意 `ExitStack` 的回调**只负责清理，不吞异常**：with 块里的异常会正常向外传播。清理函数自己抛异常时，`ExitStack` 会继续执行剩余回调，最后把异常抛出（多个异常通过 `__context__` 链关联）。`CleanupStack` 不是线程安全的，每个流程实例各建一个即可。如果资源是「上下文管理器」而不是普通函数，用 `stack.enter_context(cm)`；普通清理函数用 `stack.callback(func, *args, **kwargs)`——本文的 `register` 就是在 callback 外包了一层提交判断。

## 升级方向

可以支持注册异步清理函数（`AsyncExitStack`）、为清理动作命名以便日志追踪、记录每个清理的执行耗时、在回滚失败时汇总报告，以及把事务栈与任务检查点结合实现可恢复流程。

## 参考资料

- [Python contextlib.ExitStack](https://docs.python.org/3/library/contextlib.html#contextlib.ExitStack)
- [Python contextlib — Utilities for with-statement contexts](https://docs.python.org/3/library/contextlib.html)
- [PEP 343: The "with" Statement](https://peps.python.org/pep-0343/)
- [Python unittest — Unit testing framework](https://docs.python.org/3/library/unittest.html)
