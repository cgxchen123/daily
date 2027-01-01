---
title: "停机后错过一堆定时触发：补跑计划与上限"
date: 2027-04-19
category: automation
tags: [automation, scheduling, catch-up, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 停机后错过一堆定时触发：补跑计划与上限

## 真实痛点

定时任务停机两小时，恢复后该补跑哪些触发点？全补可能一口气跑几十次，把下游打爆；只跑最新一次又可能丢数据。正确做法是：先算出 `上次运行时间 < 触发时刻 <= 当前时间` 的漏掉触发点，再按上限截断——只补最近的 `max_runs` 个，并记录丢弃了多少个。写一个纯函数把这件事算清楚，调度器只管照着执行。

## 核心原理

- **`missed_triggers(triggers, now, last_run=None)`**：
  - 触发时刻列表必须严格递增，否则抛 `CatchUpError`（乱序或重复都算配置错误）；
  - 禁止把 naive 和带时区的 datetime 混在一起比较，混用抛 `CatchUpError`；
  - 没有 `last_run` 时返回所有 `<= now` 的触发点；有 `last_run` 时只返回 `last_run < t <= now` 的触发点（等于 `last_run` 的视为已跑过）。
- **`plan_catch_up(triggers, now, last_run=None, max_runs=10)`**：
  - `max_runs` 必须是正整数，否则抛 `CatchUpError`；
  - 漏掉的数量不超过上限时全部补跑、`dropped=0`；超过时保留**最新**的 `max_runs` 个（`due[-max_runs:]`），`dropped` 为被丢弃的数量。
  - 返回 `{"run": [...], "dropped": n}`。
- **`regular_triggers(start, end, interval)`**：生成从 `start` 到 `end`（含两端）每隔 `interval` 的触发时刻；`interval <= 0` 抛 `CatchUpError`，`start > end` 返回空列表。配合 `plan_catch_up` 使用。

## 完整可运行代码

保存为 `catch_up_plan.py`，要求 Python 3.11+，只使用标准库。测试覆盖无 `last_run` 时全部过去触发点都算漏掉、只补 `last_run` 之后、等于 `last_run` 不补、等于 `now` 要补、未来触发点不补、全部已跑为空、超过上限保留最新并计数、未超上限、空列表、乱序/重复触发点报错、`max_runs` 非正报错、naive 与 aware 混用报错、固定间隔生成、非正间隔报错、起始晚于结束为空，以及带时区时间的补跑计划。

~~~bash
python -m unittest -v catch_up_plan
~~~

完整代码如下：

~~~python
"""Plan catch-up runs for triggers missed while a scheduler was down."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone


class CatchUpError(ValueError):
    pass


def _check_tz_consistency(values: list[datetime]) -> None:
    flags = {value.tzinfo is None for value in values}
    if len(flags) > 1:
        raise CatchUpError("cannot mix naive and timezone-aware datetimes")


def missed_triggers(
    triggers: list[datetime],
    now: datetime,
    last_run: datetime | None = None,
) -> list[datetime]:
    _check_tz_consistency(triggers + [now] + ([last_run] if last_run is not None else []))
    for previous, current in zip(triggers, triggers[1:]):
        if current <= previous:
            raise CatchUpError("triggers must be strictly increasing")
    due: list[datetime] = []
    for trigger in triggers:
        if trigger > now:
            continue
        if last_run is not None and trigger <= last_run:
            continue
        due.append(trigger)
    return due


def plan_catch_up(
    triggers: list[datetime],
    now: datetime,
    last_run: datetime | None = None,
    max_runs: int = 10,
) -> dict:
    if not isinstance(max_runs, int) or max_runs < 1:
        raise CatchUpError("max_runs must be a positive integer")
    due = missed_triggers(triggers, now, last_run)
    if len(due) <= max_runs:
        return {"run": due, "dropped": 0}
    kept = due[-max_runs:]
    return {"run": kept, "dropped": len(due) - len(kept)}


def regular_triggers(start: datetime, end: datetime, interval: timedelta) -> list[datetime]:
    if interval <= timedelta(0):
        raise CatchUpError("interval must be positive")
    _check_tz_consistency([start, end])
    if start > end:
        return []
    result: list[datetime] = []
    current = start
    while current <= end:
        result.append(current)
        current += interval
    return result


if __name__ == "__main__":
    import unittest

    def at(hour: int, minute: int = 0) -> datetime:
        return datetime(2027, 4, 19, hour, minute)

    class CatchUpPlanTests(unittest.TestCase):
        def test_without_last_run_all_past_triggers_are_due(self):
            triggers = [at(9), at(10), at(11)]
            due = missed_triggers(triggers, now=at(10, 30))
            self.assertEqual(due, [at(9), at(10)])

        def test_only_triggers_after_last_run(self):
            triggers = [at(9), at(10), at(11)]
            due = missed_triggers(triggers, now=at(12), last_run=at(10))
            self.assertEqual(due, [at(11)])

        def test_trigger_equal_to_last_run_is_not_due(self):
            due = missed_triggers([at(9), at(10)], now=at(12), last_run=at(10))
            self.assertEqual(due, [])

        def test_trigger_equal_to_now_is_due(self):
            due = missed_triggers([at(9), at(10)], now=at(10), last_run=at(9))
            self.assertEqual(due, [at(10)])

        def test_future_triggers_are_not_due(self):
            due = missed_triggers([at(9), at(10), at(11)], now=at(10))
            self.assertEqual(due, [at(9), at(10)])

        def test_everything_already_ran(self):
            due = missed_triggers([at(9), at(10)], now=at(12), last_run=at(11))
            self.assertEqual(due, [])

        def test_catch_up_keeps_latest_runs_and_counts_dropped(self):
            triggers = [at(1), at(2), at(3), at(4), at(5)]
            plan = plan_catch_up(triggers, now=at(6), last_run=None, max_runs=2)
            self.assertEqual(plan["run"], [at(4), at(5)])
            self.assertEqual(plan["dropped"], 3)

        def test_catch_up_within_limit(self):
            triggers = [at(1), at(2)]
            plan = plan_catch_up(triggers, now=at(3), max_runs=5)
            self.assertEqual(plan["run"], [at(1), at(2)])
            self.assertEqual(plan["dropped"], 0)

        def test_empty_triggers(self):
            plan = plan_catch_up([], now=at(12), last_run=at(9), max_runs=3)
            self.assertEqual(plan, {"run": [], "dropped": 0})

        def test_unsorted_triggers_raise(self):
            with self.assertRaises(CatchUpError):
                missed_triggers([at(10), at(9)], now=at(12))

        def test_duplicate_triggers_raise(self):
            with self.assertRaises(CatchUpError):
                missed_triggers([at(9), at(9)], now=at(12))

        def test_max_runs_must_be_positive(self):
            with self.assertRaises(CatchUpError):
                plan_catch_up([at(9)], now=at(12), max_runs=0)

        def test_mixing_naive_and_aware_raises(self):
            aware_now = datetime(2027, 4, 19, 12, tzinfo=timezone.utc)
            with self.assertRaises(CatchUpError):
                missed_triggers([at(9)], now=aware_now)

        def test_regular_triggers_generation(self):
            result = regular_triggers(at(9), at(10), timedelta(minutes=30))
            self.assertEqual(result, [at(9), at(9, 30), at(10)])

        def test_regular_triggers_rejects_non_positive_interval(self):
            with self.assertRaises(CatchUpError):
                regular_triggers(at(9), at(10), timedelta(0))

        def test_regular_triggers_empty_when_start_after_end(self):
            self.assertEqual(regular_triggers(at(11), at(10), timedelta(minutes=5)), [])

        def test_timezone_aware_triggers(self):
            utc = timezone.utc
            start = datetime(2027, 4, 19, 9, tzinfo=utc)
            triggers = regular_triggers(start, start + timedelta(hours=1), timedelta(minutes=30))
            plan = plan_catch_up(triggers, now=start + timedelta(minutes=45), max_runs=10)
            self.assertEqual(plan["run"], [start, start + timedelta(minutes=30)])
            self.assertEqual(plan["dropped"], 0)

    unittest.main()
~~~

## 工程思考

为什么保留最新的而不是最旧的？对周期同步类任务（拉数据、发日报），最新一次通常覆盖了最旧的业务价值；对必须逐条处理的事件类任务，应该改成把漏掉的触发点写进待办队列而不是丢弃。`dropped > 0` 时务必记录日志或告警，不能静默吞掉。

`last_run` 应该持久化在任务状态文件或数据库里，而不是靠进程内存。systemd timer 的 `Persistent=true` 就是类似的补跑语义，但它默认只补一次；自己控制时把 `max_runs` 设成你能接受的上限，比如 3 到 10。

## 升级方向

可以按任务配置不同丢弃策略（保留最新 / 保留最旧 / 全部入队）、把补跑计划写入检查点文件、对 `dropped > 0` 发告警、支持 cron 表达式生成触发点列表，以及按节假日日历跳过特定日期。

## 参考资料

- [Python datetime — Basic date and time types](https://docs.python.org/3/library/datetime.html)
- [systemd.timer — Persistent=](https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html)
- [Python unittest — Unit testing framework](https://docs.python.org/3/library/unittest.html)
