---
title: "故障发生后才开日志太晚：用有界事件缓冲区保留现场"
date: 2026-10-31
category: engineering
tags: [diagnostics, event-buffer, logging, observability, python]
difficulty: intermediate
reading_time: 6
python_version: "3.10+"
dependencies: []
series: "工程故障定位实践"
---

# 故障发生后才开日志太晚：用有界事件缓冲区保留现场

> 补档说明：本文归档日期为 2026-10-31；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

设备、后台任务或采集程序经常不是一启动就出错，而是连续运行几分钟后才出现超时、断连或状态跳变。若只在异常发生时打印一行“failed”，此前几十秒的状态已经丢失；若把所有调试信息永久写进日志，又可能让磁盘持续增长，还把大量正常事件淹没在故障线索里。

工程上需要的往往不是“保存所有日志”，而是“出问题时能拿到故障前的一小段现场”。例如串口采集程序可以持续记录连接、帧计数、超时和重连事件；检测到异常时，再把最近 N 条事件写入文件。这个机制不替代正式日志系统，只负责保留短时间上下文。

## 核心原理

使用 **collections.deque(maxlen=N)** 保存固定数量的事件。队列满后追加新事件会自动丢弃最旧的一条，因此内存上限由容量控制。再用 **threading.Lock** 把序号分配、追加和快照串成一个临界区，避免多个线程同时写入时出现重复序号或不完整快照。

每条事件同时记录 UTC 墙上时间和 **time.monotonic_ns()**。前者便于跨机器阅读，后者适合比较同一进程内的时间间隔；单调时钟的起点没有日历含义，不能拿它当时间戳。字段先经过 JSON 序列化检查，避免到故障导出时才发现对象不可编码或包含 NaN。

导出时先复制一份快照，再在目标文件同一目录写临时文件，完成写入和 **fsync** 后调用 **os.replace** 替换目标文件。这样可以避免直接覆盖旧文件时留下半截内容；它仍不是跨平台、跨文件系统的完整持久化承诺，断电恢复要求更高的系统还需要目录同步和独立存储策略。

## 完整可运行代码

将下面代码保存为 **event_buffer.py**。要求 Python 3.10 或更高版本，只使用标准库，不需要安装第三方依赖。

~~~python
from __future__ import annotations

import argparse
import json
import os
import tempfile
import threading
import time
import unittest
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class EventBuffer:
    """Keep a bounded, thread-safe snapshot of recent diagnostic events."""

    def __init__(self, capacity: int = 100) -> None:
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1:
            raise ValueError("capacity must be a positive integer")
        self._events: deque[dict[str, Any]] = deque(maxlen=capacity)
        self._lock = threading.Lock()
        self._sequence = 0

    def record(self, name: str, **fields: Any) -> int:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("event name must be a non-empty string")
        try:
            safe_fields = json.loads(
                json.dumps(fields, ensure_ascii=False, allow_nan=False)
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("event fields must contain finite JSON values") from exc

        with self._lock:
            self._sequence += 1
            event = {
                "sequence": self._sequence,
                "time_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                "monotonic_ns": time.monotonic_ns(),
                "name": name.strip(),
                "fields": safe_fields,
            }
            self._events.append(event)
            return self._sequence

    def snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            return json.loads(
                json.dumps(list(self._events), ensure_ascii=False, allow_nan=False)
            )

    def dump_jsonl(self, destination: Path) -> int:
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        records = self.snapshot()
        temporary_path: Path | None = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="\n",
                dir=destination.parent,
                prefix=f".{destination.name}.",
                suffix=".tmp",
                delete=False,
            ) as handle:
                temporary_path = Path(handle.name)
                for event in records:
                    handle.write(
                        json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n"
                    )
                handle.flush()
                os.fsync(handle.fileno())

            os.replace(temporary_path, destination)
        except Exception:
            if temporary_path is not None:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError:
                    pass
            raise

        return len(records)

    def __len__(self) -> int:
        with self._lock:
            return len(self._events)


def make_demo_buffer(capacity: int) -> EventBuffer:
    buffer = EventBuffer(capacity)
    buffer.record("service.started", component="collector")
    for index in range(5):
        buffer.record("sample.received", sample=index)
    buffer.record("service.timeout", timeout_ms=500)
    return buffer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Keep recent events in memory and dump them as JSONL."
    )
    parser.add_argument("--capacity", type=int, default=100)
    parser.add_argument("--output", type=Path, default=Path("diagnostics.jsonl"))
    args = parser.parse_args(argv)

    try:
        buffer = make_demo_buffer(args.capacity)
        count = buffer.dump_jsonl(args.output)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"error: {exc}\n")

    print(f"saved {count} events to {args.output}")
    return 0


class EventBufferTests(unittest.TestCase):
    def test_keeps_only_the_newest_events(self) -> None:
        buffer = EventBuffer(2)
        buffer.record("first")
        buffer.record("second")
        buffer.record("third")
        events = buffer.snapshot()
        self.assertEqual([event["sequence"] for event in events], [2, 3])
        self.assertEqual([event["name"] for event in events], ["second", "third"])

    def test_snapshot_is_detached(self) -> None:
        buffer = EventBuffer(2)
        buffer.record("sample", details={"value": 1})
        snapshot = buffer.snapshot()
        snapshot[0]["fields"]["details"]["value"] = 99
        self.assertEqual(buffer.snapshot()[0]["fields"]["details"]["value"], 1)

    def test_rejects_non_json_fields(self) -> None:
        buffer = EventBuffer(2)
        with self.assertRaises(ValueError):
            buffer.record("bad", value=object())

    def test_rejects_invalid_capacity(self) -> None:
        for capacity in (0, -1, True):
            with self.subTest(capacity=capacity):
                with self.assertRaises(ValueError):
                    EventBuffer(capacity)

    def test_dump_jsonl_creates_parent_and_preserves_unicode(self) -> None:
        buffer = EventBuffer(3)
        buffer.record("设备连接", port="COM6")
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "nested" / "diagnostics.jsonl"
            written = buffer.dump_jsonl(output)
            rows = [
                json.loads(line)
                for line in output.read_text(encoding="utf-8").splitlines()
            ]
        self.assertEqual(written, 1)
        self.assertEqual(rows[0]["name"], "设备连接")
        self.assertEqual(rows[0]["fields"]["port"], "COM6")

    def test_concurrent_records_have_unique_sequences(self) -> None:
        buffer = EventBuffer(100)

        def write_events(worker: int) -> None:
            for index in range(25):
                buffer.record("sample", worker=worker, index=index)

        with ThreadPoolExecutor(max_workers=4) as executor:
            list(executor.map(write_events, range(4)))

        sequences = [event["sequence"] for event in buffer.snapshot()]
        self.assertEqual(sorted(sequences), list(range(1, 101)))


if __name__ == "__main__":
    raise SystemExit(main())
~~~

先运行演示，容量设为 4，输出文件会保留最后 4 条事件：

~~~bash
python event_buffer.py --capacity 4 --output diagnostics.jsonl
~~~

再执行内置回归测试：

~~~bash
python -m unittest -v event_buffer
~~~

演示程序会写入启动、采样和超时事件。测试覆盖队列淘汰、快照隔离、非法字段、容量参数、JSONL 文件导出以及多线程序号唯一性。真实设备接入时，把 **buffer.record(...)** 放在状态转换处；异常分支调用 **buffer.dump_jsonl(...)**，不要把每个高频采样值都无差别写入缓冲区。

## 工程思考

容量不是越大越好。可以先估算“每秒事件数 × 希望保留的秒数”，再用实际事件大小测内存占用。事件名称应表达状态变化，例如 **device.timeout**、**frame.received**、**link.reconnected**，字段只放定位所需的计数、端口别名和错误码。不要把密码、令牌、完整用户数据或未经脱敏的请求体写入诊断文件。

缓冲区只保留进程内最近事件，进程崩溃或机器断电时，尚未导出的内容仍会丢失；多进程之间也不会共享同一份队列。它适合补充短时现场，不适合代替审计日志、持久消息队列或集中式可观测平台。

## 升级方向

下一步可以增加事件级别过滤、按故障类型选择导出窗口，并给导出文件附加设备编号、软件版本和配置摘要。若需要跨进程或跨机器追踪，再引入结构化日志采集端；只有当数据量、保留周期和检索需求明确后，才值得增加数据库或消息队列。

## 参考文档

- [collections.deque](https://docs.python.org/3/library/collections.html#collections.deque)
- [time.monotonic_ns](https://docs.python.org/3/library/time.html#time.monotonic_ns)
- [os.replace](https://docs.python.org/3/library/os.html#os.replace)
- [tempfile.NamedTemporaryFile](https://docs.python.org/3/library/tempfile.html#tempfile.NamedTemporaryFile)
