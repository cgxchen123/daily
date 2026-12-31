---
title: "同一错误刷屏会淹没日志：用去重计数与时间窗口保留信号"
date: 2026-11-10
category: engineering
tags: [engineering, logging, observability, python, deduplication]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 同一错误刷屏会淹没日志：用去重计数与时间窗口保留信号

> 补档说明：本文归档日期为 2026-11-10；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

服务一旦出故障，最常见的现象不是“没有日志”，而是“日志被同一条错误刷屏”：磁盘满、数据库连接失败、下游超时，每秒打印几百行完全相同的内容。结果是磁盘和日志配额很快被写满，真正的新错误被淹没，值班的人只能看到满屏重复。

直接把日志级别调高或关闭某个 logger 又会丢掉信号：你不知道错误持续了多久、发生了多少次、什么时候恢复的。我们需要的是“同一错误在一个时间窗口内只输出一次，但把被压掉的次数记下来”，窗口结束后再输出一次并带上计数。

## 核心原理

用 `(level, message)` 作为去重键，为每个键保存两项状态：上次输出的时间与窗口内被抑制的次数。

- 第一次见到某个键：立即输出，记录时间。
- 同一键在 `window` 秒内再次出现：不输出，抑制计数加一。
- 距上次输出达到 `window` 秒：重新输出，并附上 `[suppressed N]` 说明这段时间里有多少次重复被压掉，然后重置计数。
- 程序退出或定时调用 `flush`：把还没到窗口、但已经被抑制的计数补输出，避免丢数据。
- 不同级别、不同消息各自独立计数，互不影响。

时间由调用方传入（而不是在函数里直接读系统时钟），这样单元测试可以用固定的时间序列验证窗口边界，不依赖 `sleep`，也不会出现偶发失败。真实使用时再把 `time.monotonic()` 传给 `log()`。

## 完整可运行代码

保存为 `log_dedup.py`，要求 Python 3.11+，只使用标准库。直接运行会演示一段重复错误的输出效果；测试用假时间覆盖窗口内抑制、窗口外恢复、多键独立与 `flush` 补输出。

~~~bash
python log_dedup.py
python -m unittest -v log_dedup
~~~

完整代码如下：

~~~python
from __future__ import annotations

import logging
import unittest
from dataclasses import dataclass
from typing import Callable

DEFAULT_WINDOW = 60.0


@dataclass
class _Entry:
    last_emitted: float
    suppressed: int = 0


class DeduplicatingLog:
    def __init__(self, window: float = DEFAULT_WINDOW, sink: Callable[[str], None] = print) -> None:
        if window <= 0:
            raise ValueError("window must be positive")
        self.window = window
        self.sink = sink
        self._entries: dict[tuple[int, str], _Entry] = {}

    def log(self, level: int, message: str, now: float) -> str | None:
        key = (level, message)
        entry = self._entries.get(key)
        if entry is None:
            self._entries[key] = _Entry(last_emitted=now)
            line = self._format(level, message)
            self.sink(line)
            return line
        if now - entry.last_emitted >= self.window:
            suppressed = entry.suppressed
            entry.last_emitted = now
            entry.suppressed = 0
            line = self._format(level, message, suppressed)
            self.sink(line)
            return line
        entry.suppressed += 1
        return None

    def flush(self) -> list[str]:
        lines: list[str] = []
        for (level, message), entry in self._entries.items():
            if entry.suppressed:
                line = self._format(level, message, entry.suppressed)
                self.sink(line)
                lines.append(line)
        self._entries.clear()
        return lines

    @staticmethod
    def _format(level: int, message: str, suppressed: int = 0) -> str:
        name = logging.getLevelName(level)
        suffix = f" [suppressed {suppressed}]" if suppressed else ""
        return f"{name} {message}{suffix}"


class DeduplicatingLogTests(unittest.TestCase):
    def setUp(self) -> None:
        self.lines: list[str] = []
        self.log = DeduplicatingLog(window=60, sink=self.lines.append)

    def test_first_message_is_emitted(self) -> None:
        self.assertEqual(self.log.log(logging.ERROR, "disk full", 0), "ERROR disk full")
        self.assertEqual(self.lines, ["ERROR disk full"])

    def test_repeats_inside_window_are_suppressed(self) -> None:
        self.log.log(logging.ERROR, "disk full", 0)
        for timestamp in (1, 2, 59):
            self.assertIsNone(self.log.log(logging.ERROR, "disk full", timestamp))
        self.assertEqual(self.lines, ["ERROR disk full"])

    def test_next_window_reports_suppressed_count(self) -> None:
        self.log.log(logging.ERROR, "disk full", 0)
        self.log.log(logging.ERROR, "disk full", 5)
        self.log.log(logging.ERROR, "disk full", 10)
        line = self.log.log(logging.ERROR, "disk full", 60)
        self.assertEqual(line, "ERROR disk full [suppressed 2]")
        self.assertEqual(self.lines, ["ERROR disk full", "ERROR disk full [suppressed 2]"])

    def test_different_messages_and_levels_are_independent(self) -> None:
        self.log.log(logging.ERROR, "disk full", 0)
        self.log.log(logging.WARNING, "disk full", 1)
        self.log.log(logging.ERROR, "timeout", 2)
        self.assertEqual(
            self.lines,
            ["ERROR disk full", "WARNING disk full", "ERROR timeout"],
        )

    def test_flush_emits_pending_counts_and_resets(self) -> None:
        self.log.log(logging.ERROR, "disk full", 0)
        self.log.log(logging.ERROR, "disk full", 1)
        self.log.log(logging.ERROR, "disk full", 2)
        self.assertEqual(self.log.flush(), ["ERROR disk full [suppressed 2]"])
        self.assertEqual(self.log.flush(), [])
        self.assertEqual(self.log.log(logging.ERROR, "disk full", 3), "ERROR disk full")

    def test_invalid_window_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            DeduplicatingLog(window=0)


def demo() -> None:
    logger = DeduplicatingLog(window=60)
    for second, message in [(0, "disk full"), (5, "disk full"), (12, "disk full"), (61, "disk full"), (62, "disk full")]:
        logger.log(logging.ERROR, message, second)
    logger.flush()


if __name__ == "__main__":
    demo()
~~~

直接运行 `python log_dedup.py` 会依次输出：

~~~text
ERROR disk full
ERROR disk full [suppressed 2]
ERROR disk full [suppressed 1]
~~~

真实接入时把 `time.monotonic()` 传给 `log()` 即可。

## 工程思考

去重键的选择决定了效果。如果消息里带时间戳、请求 ID 或每次不同的路径，同一条错误会被当成不同消息，永远压不下去。实际使用时通常要先做归一化：把数字、UUID、文件路径替换成占位符，例如 `db timeout after 3.2s for user 123` 归一化为 `db timeout after <n>s for user <id>`，再用归一化后的文本做键；原始消息仍保留在第一次输出里。

计数不能只在窗口到期时输出，进程退出时也要 `flush()`，否则最后一段重复会被悄悄丢掉。示例把 `flush` 放在显式调用里，生产环境可以挂到 `atexit` 或定时任务上。另一个边界是内存：键的数量理论上会无限增长，长期运行的服务应给 `_entries` 加容量上限（如按最近使用淘汰），或者定期清理过期键。

这种去重是“日志层”的减噪，不应该代替指标：被抑制的次数更适合同时暴露为计数器（如 Prometheus counter），让告警基于速率而不是日志行数。

## 升级方向

可以把它封装成 `logging.Handler` 或 `logging.Filter` 接入现有日志体系；也可以增加采样策略（窗口内每 N 条放行一条）或把 key 归一化做成可配置函数。多进程或多实例部署时，每个进程各自计数是正常现象，聚合统计交给集中式日志或指标系统即可。

## 参考资料

- [Python logging 模块](https://docs.python.org/3/library/logging.html)
- [Python time.monotonic](https://docs.python.org/3/library/time.html#time.monotonic)
- [The Twelve-Factor App: Logs](https://12factor.net/logs)
