---
title: "模型一次要调多个工具：并发执行、保序与超时隔离"
date: 2027-02-01
category: ai-tools
tags: [ai-tools, tool-calling, concurrency, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 模型一次要调多个工具：并发执行、保序与超时隔离

## 真实痛点

模型一次回复里可能给出多个工具调用：查天气、查汇率、查库存。串行执行时总耗时是各自耗时之和；一个工具卡住或报错，后面的调用全被拖住；如果直接用 `as_completed` 并发，结果顺序又和调用顺序不一致，模型可能对不上号。更麻烦的是，工具名不存在、参数不匹配这类错误会直接抛异常，把整轮对话打断。正确的做法是：并发执行、按输入顺序返回结果、单个失败或超时只影响自己。

## 核心原理

- **`run_tool_calls(calls, handlers, max_workers=4, timeout=5.0)`**：`calls` 是 `[{"id", "name", "arguments"}]` 列表，`handlers` 是 `{工具名: 可调用对象}`。用 `ThreadPoolExecutor(max_workers=min(max_workers, len(calls)))` 并发执行，按输入顺序遍历 `futures`，用 `future.result(timeout=timeout)` 取结果，因此输出顺序与输入完全一致。
- **`_run_one(call, handlers)`**：每个调用独立包装。工具不存在返回 `status: "unknown_tool"`；参数不匹配抛 `TypeError` 返回 `status: "error"` 且消息以 `invalid arguments:` 开头；其他异常返回 `status: "error"` 并带异常类型；成功返回 `status: "ok"` 与 `result`。
- **超时不等待慢线程**：`future.result(timeout)` 抛 `TimeoutError` 时把该调用标记为 `status: "timeout"`；`finally` 里 `executor.shutdown(wait=False, cancel_futures=True)` 让函数立刻返回，不等待卡住的工具线程（Python 无法强杀线程，它会在后台自然结束）。
- **`summarize(results)`**：统计 `ok`、`error`、`timeout`、`unknown_tool` 数量，方便记录日志或判断是否需要告知模型重试。

## 完整可运行代码

保存为 `tool_fanout.py`，要求 Python 3.11+，只使用标准库。测试覆盖输入顺序保持、单个失败不影响其他、未知工具、参数不匹配、超时标记且提前返回、超时不阻塞其他调用、并发上限、空调用列表、参数原样传递与默认值，以及结果汇总计数。

~~~bash
python -m unittest -v tool_fanout
~~~

完整代码如下：

~~~python
"""并发执行模型给出的多个工具调用：保持输入顺序、限制并发、隔离单个失败与超时。"""

from concurrent.futures import ThreadPoolExecutor


def _run_one(call, handlers):
    call_id = call.get("id")
    name = call.get("name")
    arguments = call.get("arguments") or {}
    handler = handlers.get(name)
    if handler is None:
        return {
            "id": call_id,
            "name": name,
            "status": "unknown_tool",
            "error": f"unknown tool: {name}",
        }
    try:
        result = handler(**arguments)
    except TypeError as error:
        return {
            "id": call_id,
            "name": name,
            "status": "error",
            "error": f"invalid arguments: {error}",
        }
    except Exception as error:
        return {
            "id": call_id,
            "name": name,
            "status": "error",
            "error": f"{type(error).__name__}: {error}",
        }
    return {"id": call_id, "name": name, "status": "ok", "result": result}


def run_tool_calls(calls, handlers, max_workers=4, timeout=5.0):
    calls = list(calls)
    if not calls:
        return []
    workers = max(1, min(max_workers, len(calls)))
    results = [None] * len(calls)
    executor = ThreadPoolExecutor(max_workers=workers)
    try:
        futures = [executor.submit(_run_one, call, handlers) for call in calls]
        for index, future in enumerate(futures):
            try:
                results[index] = future.result(timeout=timeout)
            except TimeoutError:
                call = calls[index]
                results[index] = {
                    "id": call.get("id"),
                    "name": call.get("name"),
                    "status": "timeout",
                    "error": f"timed out after {timeout}s",
                }
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
    return results


def summarize(results):
    counts = {"ok": 0, "error": 0, "timeout": 0, "unknown_tool": 0}
    for item in results:
        status = item.get("status")
        if status in counts:
            counts[status] += 1
    return counts


if __name__ == "__main__":
    import threading
    import time
    import unittest

    class ToolFanoutTest(unittest.TestCase):
        def test_results_keep_input_order(self):
            def slow(query):
                time.sleep(0.08)
                return f"slow:{query}"

            def fast(query):
                return f"fast:{query}"

            def medium(query):
                time.sleep(0.03)
                return f"medium:{query}"

            calls = [
                {"id": "1", "name": "slow", "arguments": {"query": "a"}},
                {"id": "2", "name": "fast", "arguments": {"query": "b"}},
                {"id": "3", "name": "medium", "arguments": {"query": "c"}},
            ]
            handlers = {"slow": slow, "fast": fast, "medium": medium}
            results = run_tool_calls(calls, handlers, max_workers=3, timeout=2)
            self.assertEqual([item["id"] for item in results], ["1", "2", "3"])
            self.assertEqual([item["status"] for item in results], ["ok", "ok", "ok"])
            self.assertEqual(
                [item["result"] for item in results],
                ["slow:a", "fast:b", "medium:c"],
            )

        def test_single_failure_does_not_stop_others(self):
            def boom(query):
                raise RuntimeError("upstream down")

            def ok(query):
                return f"ok:{query}"

            calls = [
                {"id": "1", "name": "boom", "arguments": {"query": "a"}},
                {"id": "2", "name": "ok", "arguments": {"query": "b"}},
            ]
            results = run_tool_calls(calls, {"boom": boom, "ok": ok}, timeout=2)
            self.assertEqual(results[0]["status"], "error")
            self.assertIn("RuntimeError: upstream down", results[0]["error"])
            self.assertEqual(results[1]["status"], "ok")
            self.assertEqual(results[1]["result"], "ok:b")

        def test_unknown_tool_reported(self):
            calls = [{"id": "1", "name": "missing", "arguments": {}}]
            results = run_tool_calls(calls, {"known": lambda: 1}, timeout=2)
            self.assertEqual(results[0]["status"], "unknown_tool")
            self.assertIn("missing", results[0]["error"])

        def test_invalid_arguments_reported(self):
            def search(query):
                return query

            calls = [{"id": "1", "name": "search", "arguments": {"q": "x"}}]
            results = run_tool_calls(calls, {"search": search}, timeout=2)
            self.assertEqual(results[0]["status"], "error")
            self.assertTrue(results[0]["error"].startswith("invalid arguments:"))

        def test_timeout_marks_call_and_returns_early(self):
            def slow():
                time.sleep(0.4)
                return "late"

            calls = [{"id": "1", "name": "slow", "arguments": {}}]
            started = time.monotonic()
            results = run_tool_calls(calls, {"slow": slow}, timeout=0.05)
            elapsed = time.monotonic() - started
            self.assertEqual(results[0]["status"], "timeout")
            self.assertLess(elapsed, 0.3)

        def test_timeout_does_not_block_other_calls(self):
            def slow():
                time.sleep(0.4)
                return "late"

            def fast():
                return "quick"

            calls = [
                {"id": "1", "name": "slow", "arguments": {}},
                {"id": "2", "name": "fast", "arguments": {}},
            ]
            results = run_tool_calls(calls, {"slow": slow, "fast": fast}, timeout=0.05)
            self.assertEqual(results[0]["status"], "timeout")
            self.assertEqual(results[1]["status"], "ok")
            self.assertEqual(results[1]["result"], "quick")

        def test_concurrency_limit(self):
            lock = threading.Lock()
            state = {"current": 0, "max": 0}

            def work(index):
                with lock:
                    state["current"] += 1
                    state["max"] = max(state["max"], state["current"])
                time.sleep(0.05)
                with lock:
                    state["current"] -= 1
                return index

            calls = [{"id": str(i), "name": "work", "arguments": {"index": i}} for i in range(6)]
            results = run_tool_calls(calls, {"work": work}, max_workers=2, timeout=2)
            self.assertEqual([item["status"] for item in results], ["ok"] * 6)
            self.assertEqual([item["result"] for item in results], list(range(6)))
            self.assertLessEqual(state["max"], 2)

        def test_empty_calls(self):
            self.assertEqual(run_tool_calls([], {}), [])

        def test_arguments_passed_to_handler(self):
            received = []

            def search(query, limit=3):
                received.append((query, limit))
                return {"query": query, "limit": limit}

            calls = [
                {"id": "1", "name": "search", "arguments": {"query": "python", "limit": 5}},
                {"id": "2", "name": "search", "arguments": {"query": "git"}},
            ]
            results = run_tool_calls(calls, {"search": search}, timeout=2)
            self.assertEqual(received, [("python", 5), ("git", 3)])
            self.assertEqual(results[1]["result"], {"query": "git", "limit": 3})

        def test_summarize_counts(self):
            results = [
                {"status": "ok"},
                {"status": "ok"},
                {"status": "error"},
                {"status": "timeout"},
                {"status": "unknown_tool"},
            ]
            self.assertEqual(
                summarize(results),
                {"ok": 2, "error": 1, "timeout": 1, "unknown_tool": 1},
            )

    unittest.main()
~~~

## 工程思考

并发工具调用有两个容易忽略的边界。第一，每个 `future.result(timeout)` 的计时是独立的，不是整批的总时限；如果模型给出 20 个慢调用，最坏情况下总耗时仍会接近 `timeout` 乘以批次数，需要整体预算时应在调用方再包一层总超时。第二，工具线程无法被强制终止，超时只是不再等它——所以工具函数本身最好也带超时（例如 HTTP 请求设置 `timeout`），否则后台线程会一直占着资源。

`status` 为 `error` 或 `timeout` 的结果应该回传给模型，让它决定重试还是换方案；不要把异常直接抛给上层导致整轮对话失败。工具数量多时，`max_workers` 要小于下游服务的并发承受能力，避免并发查库把数据库打满。

## 升级方向

可以加整批总时限、按工具名单独设置超时、失败重试与退避、结果截断（防止超长工具输出占满上下文），以及把同步工具放进 `asyncio` 事件循环。

## 参考资料

- [Python concurrent.futures — ThreadPoolExecutor](https://docs.python.org/3/library/concurrent.futures.html)
- [Python threading](https://docs.python.org/3/library/threading.html)
- [OpenAI: Function calling](https://platform.openai.com/docs/guides/function-calling)
- [Python TimeoutError](https://docs.python.org/3/library/exceptions.html#TimeoutError)
