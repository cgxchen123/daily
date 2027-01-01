---
title: "任务进度与 ETA：滑动窗口估算剩余时间"
date: 2027-04-06
category: automation
tags: [automation, progress, eta, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 任务进度与 ETA：滑动窗口估算剩余时间

## 真实痛点

批量任务跑了半小时，进度条只显示「1234/5000」——还要多久？用「总耗时 / 已完成数」算平均速度，会把启动阶段的冷启动慢速一直带到最后，ETA 长期偏高；只取最近一次完成的间隔，又会被单次抖动带偏。用**滑动窗口**保留最近 N 个时间点，用窗口内「完成数 / 时间跨度」估算速率：既跟得上速度变化，又不至于被一次抖动打乱。再配上进度比例与完成判断，就是批量脚本的进度反馈核心。

## 核心原理

- **`EtaTracker(total, window=20)`**：`total` 与 `window` 必须为正，否则抛 `EtaError`；内部用 `collections.deque(maxlen=window)` 存时间点，`done` 记录完成数。
- **`start(now)`**：记录开始时间点（窗口里的第一个点）。
- **`complete(now)`**：全部完成后继续调用抛 `EtaError`；没调 `start` 先调 `complete` 也抛错；追加时间点并把 `done` 加 1。
- **`rate()`**：窗口内不足 2 个时间点、时间跨度为 0 或为负（时钟倒退）都返回 `0.0`；否则返回 `(时间点数 - 1) / (最后时间 - 最早时间)`，即每秒完成数。
- **`eta()`**：全部完成返回 `0.0`；速率为 0 返回 `None`（无法估算）；否则 `剩余任务数 / 速率`。
- **`progress()`**：`done / total`。

## 完整可运行代码

保存为 `eta_tracker.py`，要求 Python 3.11+，只使用标准库。测试覆盖非法参数、初始状态、首次完成后的速率与 ETA、全部完成、超额完成抛错、未 start 抛错、多次完成的速率、窗口限制历史、零耗时、时间倒退、进度小数，以及部分进度下的 ETA。

~~~bash
python -m unittest -v eta_tracker
~~~

完整代码如下：

~~~python
"""任务进度与 ETA：按滑动窗口估算剩余时间。"""

from collections import deque


class EtaError(ValueError):
    """参数不合法。"""


class EtaTracker:
    def __init__(self, total, window=20):
        if total <= 0:
            raise EtaError("total must be positive")
        if window <= 0:
            raise EtaError("window must be positive")
        self.total = total
        self.window = window
        self._timestamps = deque(maxlen=window)
        self.done = 0

    def start(self, now):
        self._timestamps.append(now)

    def complete(self, now):
        if self.done >= self.total:
            raise EtaError("all tasks already completed")
        if not self._timestamps:
            raise EtaError("start() must be called first")
        self._timestamps.append(now)
        self.done += 1

    def rate(self):
        if len(self._timestamps) < 2:
            return 0.0
        elapsed = self._timestamps[-1] - self._timestamps[0]
        if elapsed <= 0:
            return 0.0
        completed = len(self._timestamps) - 1
        return completed / elapsed

    def eta(self):
        if self.done >= self.total:
            return 0.0
        rate = self.rate()
        if rate <= 0:
            return None
        return (self.total - self.done) / rate

    def progress(self):
        return self.done / self.total


if __name__ == "__main__":
    import unittest

    class EtaTrackerTest(unittest.TestCase):
        def test_invalid_parameters_raise(self):
            with self.assertRaises(EtaError):
                EtaTracker(0)
            with self.assertRaises(EtaError):
                EtaTracker(10, window=0)

        def test_initial_state(self):
            tracker = EtaTracker(10)
            self.assertEqual(tracker.rate(), 0.0)
            self.assertIsNone(tracker.eta())
            self.assertEqual(tracker.progress(), 0.0)

        def test_rate_after_first_completion(self):
            tracker = EtaTracker(10)
            tracker.start(0)
            tracker.complete(10)
            self.assertAlmostEqual(tracker.rate(), 0.1)
            self.assertAlmostEqual(tracker.eta(), 90.0)

        def test_all_completed(self):
            tracker = EtaTracker(2)
            tracker.start(0)
            tracker.complete(5)
            tracker.complete(10)
            self.assertEqual(tracker.eta(), 0.0)
            self.assertEqual(tracker.progress(), 1.0)

        def test_complete_beyond_total_raises(self):
            tracker = EtaTracker(1)
            tracker.start(0)
            tracker.complete(1)
            with self.assertRaises(EtaError):
                tracker.complete(2)

        def test_complete_without_start_raises(self):
            with self.assertRaises(EtaError):
                EtaTracker(5).complete(1)

        def test_rate_over_multiple_completions(self):
            tracker = EtaTracker(10)
            tracker.start(0)
            for timestamp in (5, 10, 15):
                tracker.complete(timestamp)
            self.assertAlmostEqual(tracker.rate(), 0.2)
            self.assertAlmostEqual(tracker.eta(), 35.0)

        def test_window_limits_history(self):
            tracker = EtaTracker(10, window=3)
            tracker.start(0)
            for timestamp in (10, 20, 30, 40):
                tracker.complete(timestamp)
            self.assertAlmostEqual(tracker.rate(), 0.1)

        def test_zero_elapsed_time(self):
            tracker = EtaTracker(5)
            tracker.start(100)
            tracker.complete(100)
            self.assertEqual(tracker.rate(), 0.0)
            self.assertIsNone(tracker.eta())

        def test_time_going_backwards(self):
            tracker = EtaTracker(5)
            tracker.start(100)
            tracker.complete(90)
            self.assertEqual(tracker.rate(), 0.0)

        def test_progress_fraction(self):
            tracker = EtaTracker(4)
            tracker.start(0)
            tracker.complete(1)
            self.assertAlmostEqual(tracker.progress(), 0.25)

        def test_eta_with_partial_progress(self):
            tracker = EtaTracker(20)
            tracker.start(0)
            for timestamp in range(10, 101, 10):
                tracker.complete(timestamp)
            self.assertAlmostEqual(tracker.rate(), 0.1)
            self.assertAlmostEqual(tracker.eta(), 100.0)

    unittest.main()
~~~

## 工程思考

窗口大小是平滑度与响应速度的权衡：`window=20` 适合几百个任务、单个耗时稳定的场景；任务耗时不均匀时用时间窗口（只保留最近 60 秒的时间点）比固定个数更合理。真实脚本里 `now` 用 `time.monotonic()`，不受系统时间调整影响；打印 ETA 时应该格式化（`1h 20m`）并在长时间没有新完成时提示「可能卡住」。

滑动窗口平均对「速度突然变化」的反应有滞后——如果任务从慢变快，窗口里还留着旧的慢时间点，ETA 会短暂偏高。可以同时显示「瞬时速率」与「窗口速率」，或者用指数加权移动平均（EWMA）。`rate()` 返回 0 时 ETA 为 `None`，进度条应该显示「计算中」而不是「0 秒」。

## 升级方向

可以加时间窗口（按秒数裁剪）、EWMA 速率、格式化 ETA 输出、停滞检测（超过 N 秒没有完成就告警）、多阶段任务的阶段权重，以及与 `tqdm` 的 `postfix` 集成。

## 参考资料

- [Python collections — deque](https://docs.python.org/3/library/collections.html#collections.deque)
- [Python time — Time access and conversions](https://docs.python.org/3/library/time.html)
- [tqdm documentation](https://tqdm.github.io/)
- [Wikipedia: Moving average](https://en.wikipedia.org/wiki/Moving_average)
