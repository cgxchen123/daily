---
title: "海量定时任务别一个任务一个线程：时间轮定时器"
date: 2027-05-02
category: engineering
tags: [engineering, timer, timing-wheel, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 海量定时任务别一个任务一个线程：时间轮定时器

## 真实痛点

需要管理几万个定时任务（连接超时、会话过期、重试退避）时，最直接的做法是每个任务开一个 `threading.Timer` 线程——几万个线程光栈内存就吃不消。另一个思路是用最小堆按到期时间排序，但每次添加/取消都是 `O(log n)`。时间轮（timing wheel）是第三种方案：把时间划分成固定大小的槽位（slot）循环使用，任务按到期 tick 对槽数取模放进对应桶里，指针每 tick 前进一格，处理该桶里到期的任务。调度与取消接近 `O(1)`，一个线程或事件循环就能驱动。

## 核心原理

- **`TimingWheel(tick_ms=1000, slots=60)`**：`tick_ms` 与 `slots` 必须是正整数，否则抛 `TimingWheelError`；内部是 `slots` 个桶、当前 tick 计数与自增任务 id。
- **`schedule(delay_ticks, callback)`**：`delay_ticks` 为正整数、`callback` 可调用；到期 tick 为 `current_tick + delay_ticks`，放进 `due_tick % slots` 号桶，返回任务 id。
- **`advance(ticks=1)`**：每前进一个 tick，取出当前槽的桶清空后逐个处理：
  - 已取消（在 `_cancelled` 集合里）→ 丢弃；
  - `due_tick <= current_tick` → 触发回调并记录 id；
  - 否则说明延迟超过一圈，任务还没到期 → 放回同一个桶，等下一圈再检查。
  - 返回本次触发的任务 id 列表。
- **`cancel(task_id)`**：只对仍在等待中的任务有效，返回 `True` 并加入取消集合；已触发或未知 id 返回 `False`。
- 只读属性：`tick_ms`、`slots`、`current_tick`、`pending_count`。回调里可以继续 `schedule` 新任务。

## 完整可运行代码

保存为 `timing_wheel.py`，要求 Python 3.11+，只使用标准库。测试覆盖非法构造参数、任务 id 递增、延迟 1 tick 触发、不会提前触发、`advance` 一次推进多个 tick、同槽多任务、延迟超过槽数轮转一圈、延迟恰好为槽数整数倍、取消等待中任务、重复取消返回假、触发后取消返回假、未知 id 返回假、`pending_count` 跟踪调度/触发/取消、`current_tick` 递增、回调内再调度、取消后重新调度同一回调、非法 `schedule` 与 `advance` 参数，以及混合延迟按 tick 顺序触发。

~~~bash
python -m unittest -v timing_wheel
~~~

完整代码如下：

~~~python
"""A hashed timing wheel for scheduling many timers with a single structure."""

from __future__ import annotations


class TimingWheelError(ValueError):
    pass


class TimingWheel:
    def __init__(self, tick_ms: int = 1000, slots: int = 60) -> None:
        if isinstance(tick_ms, bool) or not isinstance(tick_ms, int) or tick_ms <= 0:
            raise TimingWheelError("tick_ms must be a positive integer")
        if isinstance(slots, bool) or not isinstance(slots, int) or slots <= 0:
            raise TimingWheelError("slots must be a positive integer")
        self._tick_ms = tick_ms
        self._slots = slots
        self._buckets: list[list[dict]] = [[] for _ in range(slots)]
        self._current_tick = 0
        self._next_id = 1
        self._active: set[int] = set()
        self._cancelled: set[int] = set()

    @property
    def tick_ms(self) -> int:
        return self._tick_ms

    @property
    def slots(self) -> int:
        return self._slots

    @property
    def current_tick(self) -> int:
        return self._current_tick

    @property
    def pending_count(self) -> int:
        return len(self._active)

    def schedule(self, delay_ticks: int, callback) -> int:
        if isinstance(delay_ticks, bool) or not isinstance(delay_ticks, int) or delay_ticks <= 0:
            raise TimingWheelError("delay_ticks must be a positive integer")
        if not callable(callback):
            raise TimingWheelError("callback must be callable")
        task_id = self._next_id
        self._next_id += 1
        due_tick = self._current_tick + delay_ticks
        self._buckets[due_tick % self._slots].append(
            {"id": task_id, "due_tick": due_tick, "callback": callback}
        )
        self._active.add(task_id)
        return task_id

    def cancel(self, task_id: int) -> bool:
        if task_id not in self._active:
            return False
        self._active.discard(task_id)
        self._cancelled.add(task_id)
        return True

    def advance(self, ticks: int = 1) -> list[int]:
        if isinstance(ticks, bool) or not isinstance(ticks, int) or ticks < 0:
            raise TimingWheelError("ticks must be a non-negative integer")
        fired: list[int] = []
        for _ in range(ticks):
            self._current_tick += 1
            slot = self._current_tick % self._slots
            bucket = self._buckets[slot]
            self._buckets[slot] = []
            for entry in bucket:
                if entry["id"] in self._cancelled:
                    self._cancelled.discard(entry["id"])
                    continue
                if entry["due_tick"] <= self._current_tick:
                    self._active.discard(entry["id"])
                    entry["callback"]()
                    fired.append(entry["id"])
                else:
                    self._buckets[slot].append(entry)
        return fired


if __name__ == "__main__":
    import unittest

    class TimingWheelTests(unittest.TestCase):
        def test_invalid_constructor_arguments(self):
            with self.assertRaises(TimingWheelError):
                TimingWheel(tick_ms=0)
            with self.assertRaises(TimingWheelError):
                TimingWheel(slots=0)
            with self.assertRaises(TimingWheelError):
                TimingWheel(tick_ms=True)

        def test_schedule_returns_increasing_ids(self):
            wheel = TimingWheel()
            first = wheel.schedule(1, lambda: None)
            second = wheel.schedule(2, lambda: None)
            self.assertEqual((first, second), (1, 2))

        def test_fires_after_one_tick(self):
            wheel = TimingWheel()
            events = []
            task_id = wheel.schedule(1, lambda: events.append("now"))
            self.assertEqual(events, [])
            fired = wheel.advance()
            self.assertEqual(fired, [task_id])
            self.assertEqual(events, ["now"])

        def test_does_not_fire_early(self):
            wheel = TimingWheel()
            events = []
            wheel.schedule(3, lambda: events.append("late"))
            wheel.advance(2)
            self.assertEqual(events, [])
            wheel.advance(1)
            self.assertEqual(events, ["late"])

        def test_advance_multiple_ticks_fires_due_tasks(self):
            wheel = TimingWheel()
            events = []
            wheel.schedule(1, lambda: events.append("a"))
            wheel.schedule(3, lambda: events.append("b"))
            fired = wheel.advance(5)
            self.assertEqual(len(fired), 2)
            self.assertEqual(events, ["a", "b"])

        def test_multiple_tasks_in_same_slot(self):
            wheel = TimingWheel(slots=4)
            events = []
            wheel.schedule(1, lambda: events.append("first"))
            wheel.schedule(1, lambda: events.append("second"))
            wheel.advance(1)
            self.assertEqual(events, ["first", "second"])

        def test_delay_larger_than_slots_wraps_around(self):
            wheel = TimingWheel(slots=4)
            events = []
            wheel.schedule(6, lambda: events.append("wrapped"))
            wheel.advance(5)
            self.assertEqual(events, [])
            wheel.advance(1)
            self.assertEqual(events, ["wrapped"])

        def test_delay_exact_multiple_of_slots(self):
            wheel = TimingWheel(slots=4)
            events = []
            wheel.schedule(4, lambda: events.append("x"))
            wheel.advance(3)
            self.assertEqual(events, [])
            wheel.advance(1)
            self.assertEqual(events, ["x"])

        def test_cancel_pending_task(self):
            wheel = TimingWheel()
            events = []
            task_id = wheel.schedule(2, lambda: events.append("cancelled"))
            self.assertTrue(wheel.cancel(task_id))
            wheel.advance(5)
            self.assertEqual(events, [])
            self.assertEqual(wheel.pending_count, 0)

        def test_cancel_twice_returns_false(self):
            wheel = TimingWheel()
            task_id = wheel.schedule(2, lambda: None)
            self.assertTrue(wheel.cancel(task_id))
            self.assertFalse(wheel.cancel(task_id))

        def test_cancel_after_fired_returns_false(self):
            wheel = TimingWheel()
            task_id = wheel.schedule(1, lambda: None)
            wheel.advance(1)
            self.assertFalse(wheel.cancel(task_id))

        def test_cancel_unknown_id_returns_false(self):
            wheel = TimingWheel()
            self.assertFalse(wheel.cancel(999))

        def test_pending_count_tracks_schedule_fire_and_cancel(self):
            wheel = TimingWheel()
            first = wheel.schedule(1, lambda: None)
            wheel.schedule(3, lambda: None)
            self.assertEqual(wheel.pending_count, 2)
            wheel.advance(1)
            self.assertEqual(wheel.pending_count, 1)
            self.assertTrue(wheel.cancel(2))
            self.assertEqual(wheel.pending_count, 0)
            self.assertFalse(wheel.cancel(first))

        def test_current_tick_advances(self):
            wheel = TimingWheel()
            self.assertEqual(wheel.current_tick, 0)
            wheel.advance(3)
            self.assertEqual(wheel.current_tick, 3)

        def test_schedule_from_inside_callback(self):
            wheel = TimingWheel()
            events = []

            def first():
                events.append("first")
                wheel.schedule(1, lambda: events.append("second"))

            wheel.schedule(1, first)
            wheel.advance(1)
            self.assertEqual(events, ["first"])
            wheel.advance(1)
            self.assertEqual(events, ["first", "second"])

        def test_same_callback_can_be_scheduled_again_after_cancel(self):
            wheel = TimingWheel()
            events = []
            callback = lambda: events.append("x")
            first = wheel.schedule(2, callback)
            wheel.cancel(first)
            second = wheel.schedule(1, callback)
            self.assertNotEqual(first, second)
            wheel.advance(2)
            self.assertEqual(events, ["x"])

        def test_invalid_schedule_arguments(self):
            wheel = TimingWheel()
            with self.assertRaises(TimingWheelError):
                wheel.schedule(0, lambda: None)
            with self.assertRaises(TimingWheelError):
                wheel.schedule(-1, lambda: None)
            with self.assertRaises(TimingWheelError):
                wheel.schedule(1, "not callable")

        def test_invalid_advance_argument(self):
            wheel = TimingWheel()
            with self.assertRaises(TimingWheelError):
                wheel.advance(-1)

        def test_mixed_delays_fire_in_tick_order(self):
            wheel = TimingWheel(slots=8)
            events = []
            wheel.schedule(5, lambda: events.append("t5"))
            wheel.schedule(2, lambda: events.append("t2"))
            wheel.schedule(7, lambda: events.append("t7"))
            wheel.advance(7)
            self.assertEqual(events, ["t2", "t5", "t7"])

    unittest.main()
~~~

## 工程思考

时间轮的核心是「用空间换时间」：`slots` 个桶循环使用，内存固定，添加与取消不需要维护有序结构。本文是单层时间轮，延迟超过一圈时会多等几圈（每圈 `slots` 个 tick 才检查一次），因此**精度会随延迟变粗**——延迟 6 tick、槽数 4 时，任务在第 6 tick 触发没问题；但如果延迟 5 tick，它会在第 5 tick 被检查时到期，也在第 5 tick 触发。真正的层级时间轮（hierarchical timing wheel）用多个不同粒度的轮子解决超大延迟的精度问题，Linux 内核的定时器就是这种思路。

驱动方式：真实系统里由事件循环（`asyncio`、`select`）或后台线程按 `tick_ms` 周期调用 `advance`；测试里手动 `advance` 就能确定性地验证。回调里抛异常会中断本次 `advance`——生产环境应在回调外层捕获并记录日志，或者用 `try/except` 包装后再 `schedule`。相比 `heapq` 方案，时间轮在「大量任务、频繁添加取消」的场景更有优势；任务很少时直接用堆更简单。

## 升级方向

可以支持多级时间轮、线程安全版本（加锁或用队列把 `schedule`/`cancel` 投递给驱动线程）、回调异常隔离与统计、按任务类型分桶，以及把 `advance` 接到真实时钟循环里。

## 参考资料

- [Python heapq — Heap queue algorithm](https://docs.python.org/3/library/heapq.html)
- [Python time — Time access and conversions](https://docs.python.org/3/library/time.html)
- [Linux kernel documentation: Timers](https://docs.kernel.org/timers/howto.html)
- [Python unittest — Unit testing framework](https://docs.python.org/3/library/unittest.html)
