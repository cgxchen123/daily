---
title: "低优先级任务别饿死：优先级队列加等待老化"
date: 2027-06-11
category: engineering
tags: [engineering, scheduling, priority-queue, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 低优先级任务别饿死：优先级队列加等待老化

## 真实痛点

任务队列按优先级调度：高优先级的请求（比如付费用户、实时任务）永远先跑。听起来很合理，直到低优先级任务被源源不断的高优先级任务压住——等了几小时还没轮到，这就是「饿死（starvation）」。解决办法是**老化（aging）**：任务每等待一秒，它的有效优先级就涨一点，等得越久涨得越多，最终一定会超过新来的高优先级任务。本文实现一个带老化的优先级调度器：`submit` 入队、`pop(now)` 取当前最该执行的任务，有效优先级 = 原始优先级 + `aging_rate * 等待秒数`。

## 核心原理

- **`PriorityScheduler(aging_rate=0.1)`**：`aging_rate` 必须非负（负数抛 `SchedulerError`）；`0` 表示纯优先级、不老化。
- **`submit(name, priority, now)`**：把 `{"name", "priority", "submitted_at"}` 放进列表；同名任务允许多次提交。
- **`pop(now)`**：
  - 空队列返回 `None`；
  - 对每个任务算有效优先级 `effective = priority + aging_rate * max(0, now - submitted_at)`；
  - 选 `effective` 最大的；`effective` 相同时选提交时间更早的（FIFO 保证），再相同选先入队的；
  - 弹出后返回 `{"name", "priority", "wait_s", "effective"}`——保留原始优先级和等待秒数，方便记录和排查。
- **`pending()`**：返回当前队列里的任务名列表（按入队顺序）。
- 例：`aging_rate=1.0`，`low`（优先级 0，t=0 提交）与 `high`（优先级 5，t=10 提交）在 `t=20` 时有效优先级分别是 20 和 15，`low` 先执行。

## 完整可运行代码

保存为 `priority_aging_scheduler.py`，要求 Python 3.11+，只使用标准库。测试覆盖空队列返回 `None`、高优先级先出、同优先级 FIFO、老化让低优先级反超、老化不够时保持优先级顺序、`pop` 移除任务、`pending` 列表、`wait_s` 计算、`effective` 舍入、负 `aging_rate` 报错、零老化退化为纯优先级、`now` 早于提交时间等待为 0、三个任务排序、有效优先级相同取早提交、同名任务允许、`pop` 返回原始优先级，共 16 个用例。

~~~bash
python -m unittest -v priority_aging_scheduler
~~~

完整代码如下：

~~~python
"""A priority scheduler with aging so low-priority tasks do not starve."""

from __future__ import annotations


class SchedulerError(ValueError):
    pass


class PriorityScheduler:
    def __init__(self, aging_rate: float = 0.1):
        if aging_rate < 0:
            raise SchedulerError("aging_rate must be non-negative")
        self.aging_rate = float(aging_rate)
        self._tasks: list[dict] = []

    def submit(self, name: str, priority: float, now: float) -> None:
        self._tasks.append({"name": name, "priority": priority, "submitted_at": now})

    def pending(self) -> list[str]:
        return [task["name"] for task in self._tasks]

    def _effective(self, task: dict, now: float) -> float:
        wait = max(0.0, now - task["submitted_at"])
        return task["priority"] + self.aging_rate * wait

    def pop(self, now: float):
        if not self._tasks:
            return None
        best_index = 0
        best_key = None
        for index, task in enumerate(self._tasks):
            key = (self._effective(task, now), -task["submitted_at"], -index)
            if best_key is None or key > best_key:
                best_key = key
                best_index = index
        task = self._tasks.pop(best_index)
        wait = max(0.0, now - task["submitted_at"])
        return {
            "name": task["name"],
            "priority": task["priority"],
            "wait_s": wait,
            "effective": round(task["priority"] + self.aging_rate * wait, 6),
        }


if __name__ == "__main__":
    import unittest

    class PrioritySchedulerTests(unittest.TestCase):
        def test_pop_empty_returns_none(self):
            self.assertIsNone(PriorityScheduler().pop(0))

        def test_higher_priority_first(self):
            scheduler = PriorityScheduler(aging_rate=0)
            scheduler.submit("low", 1, 0)
            scheduler.submit("high", 5, 0)
            self.assertEqual(scheduler.pop(0)["name"], "high")

        def test_same_priority_fifo(self):
            scheduler = PriorityScheduler(aging_rate=0)
            scheduler.submit("first", 1, 0)
            scheduler.submit("second", 1, 1)
            self.assertEqual(scheduler.pop(5)["name"], "first")

        def test_aging_lets_old_low_priority_win(self):
            scheduler = PriorityScheduler(aging_rate=1.0)
            scheduler.submit("low", 0, 0)
            scheduler.submit("high", 5, 10)
            result = scheduler.pop(20)
            self.assertEqual(result["name"], "low")
            self.assertEqual(result["effective"], 20.0)

        def test_aging_not_enough_keeps_priority_order(self):
            scheduler = PriorityScheduler(aging_rate=0.1)
            scheduler.submit("low", 0, 0)
            scheduler.submit("high", 5, 10)
            self.assertEqual(scheduler.pop(12)["name"], "high")

        def test_pop_removes_task(self):
            scheduler = PriorityScheduler()
            scheduler.submit("a", 1, 0)
            scheduler.pop(0)
            self.assertEqual(scheduler.pending(), [])

        def test_pending_lists_names(self):
            scheduler = PriorityScheduler()
            scheduler.submit("a", 1, 0)
            scheduler.submit("b", 2, 0)
            self.assertEqual(scheduler.pending(), ["a", "b"])

        def test_wait_s_computed(self):
            scheduler = PriorityScheduler(aging_rate=0)
            scheduler.submit("a", 1, 10)
            result = scheduler.pop(15)
            self.assertEqual(result["wait_s"], 5.0)

        def test_effective_field_rounded(self):
            scheduler = PriorityScheduler(aging_rate=0.5)
            scheduler.submit("a", 2, 0)
            self.assertEqual(scheduler.pop(3)["effective"], 3.5)

        def test_negative_aging_rate_raises(self):
            with self.assertRaises(SchedulerError):
                PriorityScheduler(aging_rate=-0.1)

        def test_zero_aging_is_pure_priority(self):
            scheduler = PriorityScheduler(aging_rate=0)
            scheduler.submit("low", 0, 0)
            scheduler.submit("high", 1, 100)
            self.assertEqual(scheduler.pop(1000)["name"], "high")

        def test_now_before_submission_wait_zero(self):
            scheduler = PriorityScheduler(aging_rate=0)
            scheduler.submit("a", 1, 10)
            result = scheduler.pop(5)
            self.assertEqual(result["wait_s"], 0.0)
            self.assertEqual(result["effective"], 1)

        def test_three_task_ordering(self):
            scheduler = PriorityScheduler(aging_rate=0)
            scheduler.submit("a", 1, 0)
            scheduler.submit("b", 3, 0)
            scheduler.submit("c", 2, 0)
            self.assertEqual([scheduler.pop(0)["name"] for _ in range(3)], ["b", "c", "a"])

        def test_tie_effective_prefers_earlier_submission(self):
            scheduler = PriorityScheduler(aging_rate=0)
            scheduler.submit("late", 5, 10)
            scheduler.submit("early", 5, 0)
            self.assertEqual(scheduler.pop(20)["name"], "early")

        def test_duplicate_names_allowed(self):
            scheduler = PriorityScheduler(aging_rate=0)
            scheduler.submit("job", 1, 0)
            scheduler.submit("job", 2, 0)
            self.assertEqual(scheduler.pop(0)["priority"], 2)
            self.assertEqual(scheduler.pop(0)["priority"], 1)

        def test_pop_returns_original_priority(self):
            scheduler = PriorityScheduler(aging_rate=1.0)
            scheduler.submit("low", 0, 0)
            result = scheduler.pop(100)
            self.assertEqual(result["priority"], 0)
            self.assertEqual(result["wait_s"], 100.0)

    unittest.main()
~~~

## 工程思考

为什么用 `effective = priority + rate * wait` 这种线性老化？线性增长最简单：等待时间每多一秒，优先级就多涨固定量。`aging_rate` 可以按「希望低优先级任务最多等多久」来反推：如果高优先级和低优先级的差值最多 10，`rate=0.1` 意味着低优先级任务最多等 100 秒就能反超。想要更激进可以调大 `rate`，想保守就调小。

为什么有效优先级相同时取「提交更早」的？如果只按有效优先级排序，两个任务恰好同分时选谁取决于列表遍历顺序——通常是先入队的先出，但显式把 `-submitted_at` 放进排序键更清晰、不会因为 `pop` 后列表顺序变化而抖动。

为什么返回里保留原始 `priority` 和 `wait_s`？调度器可以算有效优先级，但日志里应该能看到「这个任务原本是低优先级、等了 30 秒才被选中」——这样排查「为什么低优先级任务先跑了」时一眼就能看出来是老化机制在起作用，而不是调度器出 bug。

本文的实现每次 `pop` 线性扫描整个队列（O(n)），队列几百个任务完全够用；任务量大时可以用堆，但老化让优先级随时间变化，堆的键会失效——常见的折中是分桶或者定期重算。

## 升级方向

可以加最大等待时间告警（等待超过阈值就输出警告）、按任务类型分组的老化速率，或者把线性老化换成「等待超过阈值后直接提升到最高优先级」的阶梯策略。

## 参考资料

- [Wikipedia — Priority queue](https://en.wikipedia.org/wiki/Priority_queue)
- [Wikipedia — Starvation (computer science)](https://en.wikipedia.org/wiki/Starvation_(computer_science))
- [Python heapq — Heap queue algorithm](https://docs.python.org/3/library/heapq.html)
