---
title: "整点任务别一起冲：按哈希错峰分配调度偏移"
date: 2027-06-06
category: automation
tags: [automation, scheduling, hashing, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 整点任务别一起冲：按哈希错峰分配调度偏移

## 真实痛点

几十个定时任务都写 `0 * * * *`（每小时整点）——到了整点，所有任务同时启动，数据库连接、外部 API、CPU 瞬间被拉满，然后接下来 50 分钟又闲着。解决办法是错峰：把每个任务的触发时间在窗口内错开。但「随机偏移」每次重启调度器都可能变，任务时间漂移不定；「按任务名哈希取模」又可能让两个任务撞到同一个偏移。本文做一个确定性、无碰撞的错峰分配：把任务按名字哈希排序，然后在窗口内均匀分配槽位，再给出带偏移的下一次运行时间。

## 核心原理

- **`stable_hash_int(key)`**：`hashlib.sha256(key.encode()).digest()` 取前 8 字节按大端转整数——不用 Python 内置 `hash()`，因为字符串哈希带随机盐，每次进程启动结果不同。
- **`stagger_offset_ms(key, window_ms)`**：`stable_hash_int(key) % window_ms`，把单个 key 映射到窗口内的毫秒偏移；`window_ms <= 0` 抛 `StaggerError`。
- **`assign_slots(jobs, window_ms)`**：先把任务去重，按 `(stable_hash_int(job), job)` 排序，然后第 `i` 个任务的槽位是 `i * window_ms // count`——这样同一组任务在窗口内**均匀分布、互不碰撞**，且和输入顺序无关；`len(jobs) > window_ms` 时槽位不够分，抛 `StaggerError`。
- **`next_run_ts(base_ts_ms, job, jobs, interval_ms, jitter_window_ms)`**：`base_ts_ms + assign_slots(jobs, jitter_window_ms)[job]`；`jitter_window_ms` 必须在 `(0, interval_ms]` 内（超过间隔会让两次运行乱序），`job` 不在列表里抛错。
- 例：3 个任务、窗口 90 毫秒 → 槽位恰好是 `0、30、60`。

## 完整可运行代码

保存为 `stagger_schedule.py`，要求 Python 3.11+，只使用标准库。测试覆盖哈希确定性、不同 key 哈希不同、偏移在窗口内、非正窗口报错、偏移确定性、槽位覆盖全部任务、槽位在窗口内、槽位互不相同、槽位均匀分布、单任务从 0 开始、空列表、输入顺序无关、分配确定性、重复任务去重、窗口过小报错、`next_run_ts` 计算、窗口大于间隔报错、非正窗口报错、未知任务报错、多任务运行时间互不相同且落在窗口内，共 20 个用例。

~~~bash
python -m unittest -v stagger_schedule
~~~

完整代码如下：

~~~python
"""Spread scheduled jobs across a time window with deterministic hash slots."""

from __future__ import annotations

import hashlib


class StaggerError(ValueError):
    pass


def stable_hash_int(key: str) -> int:
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def stagger_offset_ms(key: str, window_ms: int) -> int:
    if window_ms <= 0:
        raise StaggerError("window_ms must be positive")
    return stable_hash_int(key) % window_ms


def assign_slots(jobs: list[str], window_ms: int) -> dict[str, int]:
    if window_ms <= 0:
        raise StaggerError("window_ms must be positive")
    if len(jobs) > window_ms:
        raise StaggerError("window_ms is too small to give every job a distinct slot")
    ordered = sorted(set(jobs), key=lambda job: (stable_hash_int(job), job))
    count = len(ordered)
    return {job: (index * window_ms) // count for index, job in enumerate(ordered)}


def next_run_ts(base_ts_ms: int, job: str, jobs: list[str], interval_ms: int, jitter_window_ms: int) -> int:
    if interval_ms <= 0:
        raise StaggerError("interval_ms must be positive")
    if jitter_window_ms <= 0 or jitter_window_ms > interval_ms:
        raise StaggerError("jitter_window_ms must be in (0, interval_ms]")
    slots = assign_slots(jobs, jitter_window_ms)
    if job not in slots:
        raise StaggerError(f"job {job!r} is not in the job list")
    return base_ts_ms + slots[job]


if __name__ == "__main__":
    import unittest

    class StaggerScheduleTests(unittest.TestCase):
        def test_stable_hash_is_deterministic(self):
            self.assertEqual(stable_hash_int("sync-users"), stable_hash_int("sync-users"))

        def test_stable_hash_differs_for_different_keys(self):
            self.assertNotEqual(stable_hash_int("job-a"), stable_hash_int("job-b"))

        def test_offset_within_window(self):
            for job in ("a", "b", "c", "long-job-name"):
                self.assertTrue(0 <= stagger_offset_ms(job, 60_000) < 60_000)

        def test_offset_non_positive_window_raises(self):
            with self.assertRaises(StaggerError):
                stagger_offset_ms("a", 0)

        def test_offset_is_deterministic(self):
            self.assertEqual(stagger_offset_ms("sync", 3600_000), stagger_offset_ms("sync", 3600_000))

        def test_assign_slots_covers_every_job(self):
            jobs = ["a", "b", "c", "d"]
            slots = assign_slots(jobs, 60_000)
            self.assertEqual(set(slots), set(jobs))

        def test_slots_within_window(self):
            slots = assign_slots(["a", "b", "c"], 1000)
            self.assertTrue(all(0 <= value < 1000 for value in slots.values()))

        def test_slots_are_distinct(self):
            slots = assign_slots(["a", "b", "c", "d", "e"], 60_000)
            self.assertEqual(len(set(slots.values())), 5)

        def test_slots_evenly_spaced(self):
            slots = assign_slots(["a", "b", "c"], 90)
            self.assertEqual(sorted(slots.values()), [0, 30, 60])

        def test_single_job_starts_at_zero(self):
            self.assertEqual(assign_slots(["only"], 5000), {"only": 0})

        def test_empty_jobs(self):
            self.assertEqual(assign_slots([], 5000), {})

        def test_order_independent(self):
            first = assign_slots(["a", "b", "c"], 60_000)
            second = assign_slots(["c", "a", "b"], 60_000)
            self.assertEqual(first, second)

        def test_deterministic_assignment(self):
            self.assertEqual(assign_slots(["x", "y"], 1000), assign_slots(["x", "y"], 1000))

        def test_duplicate_jobs_collapsed(self):
            self.assertEqual(assign_slots(["a", "a"], 1000), assign_slots(["a"], 1000))

        def test_window_too_small_raises(self):
            with self.assertRaises(StaggerError):
                assign_slots(["a", "b", "c"], 2)

        def test_next_run_adds_slot_offset(self):
            jobs = ["a", "b", "c"]
            base = 1_800_000_000_000
            result = next_run_ts(base, "b", jobs, 3_600_000, 600_000)
            self.assertEqual(result, base + assign_slots(jobs, 600_000)["b"])

        def test_next_run_window_larger_than_interval_raises(self):
            with self.assertRaises(StaggerError):
                next_run_ts(0, "a", ["a"], 1000, 2000)

        def test_next_run_non_positive_window_raises(self):
            with self.assertRaises(StaggerError):
                next_run_ts(0, "a", ["a"], 1000, 0)

        def test_next_run_unknown_job_raises(self):
            with self.assertRaises(StaggerError):
                next_run_ts(0, "z", ["a", "b"], 1000, 100)

        def test_jobs_run_at_different_times(self):
            jobs = ["a", "b", "c", "d"]
            base = 1_000_000
            times = [next_run_ts(base, job, jobs, 60_000, 30_000) for job in jobs]
            self.assertEqual(len(set(times)), 4)
            self.assertTrue(all(base <= value < base + 30_000 for value in times))

    unittest.main()
~~~

## 工程思考

为什么不用 `random`？调度偏移要「一次分配、长期稳定」：任务 `sync-users` 这次算出来偏移 17 分钟，下次重启调度器、换台机器跑，还得是 17 分钟——否则监控曲线、依赖关系全乱。哈希函数天然满足确定性，`random` 每次调用结果不同，除非把种子固定成任务名（那本质上也是哈希）。

为什么不是简单的 `hash % window`？两个任务有 `1/window` 的概率撞到同一个槽位，窗口小、任务多时碰撞概率不低。排序后均匀分配把槽位变成 `0, window/n, 2*window/n, ...`——不仅保证不撞，还保证间隔均匀，负载天然平滑。代价是任务新增/删除时其他任务的槽位会变（因为 `n` 变了），所以适合「任务集合稳定、定期重算」的场景。

为什么要限制 `jitter_window_ms <= interval_ms`？如果偏移窗口比调度间隔还长，任务 A 这次在 `base+50s` 跑、下次在 `base+interval+10s` 跑——中间只隔了 `interval-40s`，错峰就失去了意义甚至可能重叠。窗口最多等于间隔，让「错开」始终发生在相邻两次运行之间。

## 升级方向

可以把偏移按任务依赖分组（同组共享偏移），从 cron 表达式解析出 `interval_ms` 后直接算下一次运行时间，或者给任务集合变化时的槽位变化加日志提示。

## 参考资料

- [Python hashlib — Secure hashes and message digests](https://docs.python.org/3/library/hashlib.html)
- [AWS Architecture Blog — Exponential Backoff And Jitter](https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/)
- [Wikipedia — Hash function](https://en.wikipedia.org/wiki/Hash_function)
