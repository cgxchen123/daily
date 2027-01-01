---
title: "Webhook 投递失败别马上重试：按退避时间排队的重试队列"
date: 2027-06-14
category: automation
tags: [automation, webhook, retry, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# Webhook 投递失败别马上重试：按退避时间排队的重试队列

## 真实痛点

给下游推 webhook，对方偶尔 500 或者超时。最简单的做法是失败立刻重试三次——但对方可能正处在重启或过载中，立刻重试只会火上浇油。正确做法是**退避重试**：第 1 次失败等 1 秒，第 2 次等 2 秒，第 3 次等 4 秒……指数增长并封顶；如果响应带了 `Retry-After` 头（429 限流、503 维护），就听对方的。本文实现一个纯内存的重试队列：`enqueue` 计算下次尝试时间、`due` 取到期的投递、`next_wakeup` 告诉调度器下一次该什么时候醒、`ack` 成功后移除——全部是纯函数，状态是普通列表，方便持久化和测试。

## 核心原理

- **队列条目**：`{"delivery_id", "attempt", "next_attempt_at"}`；队列本身是一个 list，每个函数返回新的 list（不修改原队列）。
- **`enqueue(queue, delivery_id, now, attempt, retry_after=None, base_delay=1.0, max_delay=3600.0)`**：
  - `attempt` 必须 `>= 1`，`base_delay`/`max_delay` 必须为正；
  - 有 `retry_after`（非 `None`）时用它，但负数抛 `RetryQueueError`、超过 `max_delay` 按 `max_delay` 封顶；
  - 否则退避 `min(max_delay, base_delay * 2**(attempt - 1))`——第 1 次等 `base`、第 2 次等 `2*base`、第 3 次等 `4*base`；
  - 同一 `delivery_id` 再次入队会**替换**旧条目（更新 attempt 和下次时间），不会出现重复投递。
- **`due(queue, now)`**：返回 `next_attempt_at <= now` 的条目，按下次时间升序、同时间按 `delivery_id` 排序。
- **`next_wakeup(queue)`**：最早的下次尝试时间，空队列返回 `None`——调度器可以用它决定 `sleep` 多久。
- **`ack(queue, delivery_id)`**：移除已成功的投递；不存在的 id 是无操作。

## 完整可运行代码

保存为 `webhook_retry_queue.py`，要求 Python 3.11+，只使用标准库。测试覆盖首次/第二次/第三次失败的退避时间、封顶 `max_delay`、`retry_after` 优先与封顶、`retry_after=0` 立即到期、重复投递更新条目、`due` 到期判断与排序与空队列、`next_wakeup` 最早时间与空队列、`ack` 移除与未知 id、非法 `attempt`/`retry_after`/`base_delay` 报错、原队列不被修改，共 19 个用例。

~~~bash
python -m unittest -v webhook_retry_queue
~~~

完整代码如下：

~~~python
"""A small in-memory retry queue for failed webhook deliveries."""

from __future__ import annotations


class RetryQueueError(ValueError):
    pass


def _delay_for(attempt: int, retry_after, base_delay: float, max_delay: float) -> float:
    if retry_after is not None:
        if retry_after < 0:
            raise RetryQueueError("retry_after must be non-negative")
        return min(float(retry_after), max_delay)
    return min(max_delay, base_delay * (2 ** (attempt - 1)))


def enqueue(queue: list[dict], delivery_id: str, now: float, attempt: int, retry_after=None, base_delay: float = 1.0, max_delay: float = 3600.0) -> list[dict]:
    if attempt < 1:
        raise RetryQueueError("attempt must be at least 1")
    if base_delay <= 0 or max_delay <= 0:
        raise RetryQueueError("delays must be positive")
    delay = _delay_for(attempt, retry_after, base_delay, max_delay)
    entry = {"delivery_id": delivery_id, "attempt": attempt, "next_attempt_at": now + delay}
    updated = [item for item in queue if item["delivery_id"] != delivery_id]
    updated.append(entry)
    return updated


def due(queue: list[dict], now: float) -> list[dict]:
    ready = [item for item in queue if item["next_attempt_at"] <= now]
    ready.sort(key=lambda item: (item["next_attempt_at"], item["delivery_id"]))
    return ready


def next_wakeup(queue: list[dict]):
    if not queue:
        return None
    return min(item["next_attempt_at"] for item in queue)


def ack(queue: list[dict], delivery_id: str) -> list[dict]:
    return [item for item in queue if item["delivery_id"] != delivery_id]


if __name__ == "__main__":
    import unittest

    class WebhookRetryQueueTests(unittest.TestCase):
        def test_first_failure_uses_base_delay(self):
            queue = enqueue([], "d1", now=100.0, attempt=1, base_delay=5.0)
            self.assertEqual(queue[0]["next_attempt_at"], 105.0)

        def test_second_failure_doubles_delay(self):
            queue = enqueue([], "d1", now=100.0, attempt=2, base_delay=5.0)
            self.assertEqual(queue[0]["next_attempt_at"], 110.0)

        def test_third_failure_doubles_again(self):
            queue = enqueue([], "d1", now=100.0, attempt=3, base_delay=5.0)
            self.assertEqual(queue[0]["next_attempt_at"], 120.0)

        def test_delay_capped_at_max(self):
            queue = enqueue([], "d1", now=0.0, attempt=20, base_delay=1.0, max_delay=300.0)
            self.assertEqual(queue[0]["next_attempt_at"], 300.0)

        def test_retry_after_takes_priority(self):
            queue = enqueue([], "d1", now=100.0, attempt=3, retry_after=7, base_delay=5.0)
            self.assertEqual(queue[0]["next_attempt_at"], 107.0)

        def test_retry_after_zero_is_due_immediately(self):
            queue = enqueue([], "d1", now=100.0, attempt=1, retry_after=0)
            self.assertEqual(len(due(queue, 100.0)), 1)

        def test_retry_after_capped_at_max(self):
            queue = enqueue([], "d1", now=0.0, attempt=1, retry_after=99999, max_delay=600.0)
            self.assertEqual(queue[0]["next_attempt_at"], 600.0)

        def test_duplicate_delivery_updates_entry(self):
            queue = enqueue([], "d1", now=100.0, attempt=1, base_delay=5.0)
            queue = enqueue(queue, "d1", now=105.0, attempt=2, base_delay=5.0)
            self.assertEqual(len(queue), 1)
            self.assertEqual(queue[0]["attempt"], 2)
            self.assertEqual(queue[0]["next_attempt_at"], 115.0)

        def test_due_returns_ready_entries(self):
            queue = enqueue([], "d1", now=100.0, attempt=1, base_delay=5.0)
            self.assertEqual(due(queue, 104.9), [])
            self.assertEqual(len(due(queue, 105.0)), 1)

        def test_due_sorted_by_time(self):
            queue = enqueue([], "late", now=100.0, attempt=2, base_delay=5.0)
            queue = enqueue(queue, "early", now=100.0, attempt=1, base_delay=5.0)
            self.assertEqual([item["delivery_id"] for item in due(queue, 200.0)], ["early", "late"])

        def test_due_on_empty(self):
            self.assertEqual(due([], 100.0), [])

        def test_next_wakeup_returns_earliest(self):
            queue = enqueue([], "late", now=100.0, attempt=2, base_delay=5.0)
            queue = enqueue(queue, "early", now=100.0, attempt=1, base_delay=5.0)
            self.assertEqual(next_wakeup(queue), 105.0)

        def test_next_wakeup_empty(self):
            self.assertIsNone(next_wakeup([]))

        def test_ack_removes_entry(self):
            queue = enqueue([], "d1", now=100.0, attempt=1)
            self.assertEqual(ack(queue, "d1"), [])

        def test_ack_unknown_is_noop(self):
            queue = enqueue([], "d1", now=100.0, attempt=1)
            self.assertEqual(len(ack(queue, "d2")), 1)

        def test_zero_attempt_raises(self):
            with self.assertRaises(RetryQueueError):
                enqueue([], "d1", now=0.0, attempt=0)

        def test_negative_retry_after_raises(self):
            with self.assertRaises(RetryQueueError):
                enqueue([], "d1", now=0.0, attempt=1, retry_after=-1)

        def test_non_positive_base_delay_raises(self):
            with self.assertRaises(RetryQueueError):
                enqueue([], "d1", now=0.0, attempt=1, base_delay=0)

        def test_original_queue_not_mutated(self):
            queue = enqueue([], "d1", now=100.0, attempt=1)
            enqueue(queue, "d2", now=100.0, attempt=1)
            self.assertEqual(len(queue), 1)

    unittest.main()
~~~

## 工程思考

为什么队列函数都返回新列表？「不修改输入」让状态变化可追踪：调度器拿到旧队列和新队列可以对比、落盘、回滚；测试里也不用担心一个用例污染另一个。真实系统里这个队列通常持久化到数据库或 JSON 文件，每次循环「取 due → 投递 → 成功 ack / 失败 enqueue」，中间任何一步崩溃，重启后从持久化状态继续，不会丢也不会重复算错时间。

为什么 `Retry-After` 也要封顶？对方可能返回一个很大的值（比如 `Retry-After: 86400`），照单全收会让这条投递一天后才重试——队列看起来卡住了。`max_delay` 封顶把等待控制在可接受范围；如果业务要求严格尊重 `Retry-After`，可以把 `max_delay` 调大或者单独处理。

为什么同 `delivery_id` 要替换而不是追加？如果失败重试的入队逻辑被重复调用（比如处理超时的回调跑了两次），追加会出现两条相同投递，`due` 一次返回两条就会重复发送。按 id 去重 + 更新 attempt，保证每个投递在队列里最多一条。

注意 `retry_after=0` 是合法值（「立即重试」），所以判断用的是 `is not None` 而不是真值判断——`0` 在 Python 里是假值，写成 `if retry_after:` 会把它当成没传，悄悄走指数退避。

## 升级方向

可以加上最大尝试次数（超过后移入死信队列并告警）、按 `next_attempt_at` 维护最小堆优化 `due` 查询，或者把队列持久化成 JSONL 以便重启恢复。

## 参考资料

- [GitHub Docs — Handling failed webhook deliveries](https://docs.github.com/en/webhooks/using-webhooks/handling-failed-webhook-deliveries)
- [Stripe Docs — Webhooks best practices](https://docs.stripe.com/webhooks#best-practices)
- [RFC 9110 — Retry-After](https://www.rfc-editor.org/rfc/rfc9110.html#name-retry-after)
