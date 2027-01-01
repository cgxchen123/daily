---
title: "分布式 ID 别用自增：雪花算法生成与解析"
date: 2027-05-26
category: engineering
tags: [engineering, distributed-id, snowflake, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 分布式 ID 别用自增：雪花算法生成与解析

## 真实痛点

单机自增 ID 在分库分表、多实例部署下会撞号；UUID 虽然不撞，但 128 位太长、无序，作为数据库主键会让索引页分裂得厉害。Snowflake（雪花）算法是常见的折中：一个 64 位整数，高位放毫秒时间戳，中间放机器号，低位放同一毫秒内的序列号——既全局唯一，又大致随时间递增。但自己实现时有几个细节容易漏：同一毫秒内序列号用完要等到下一毫秒、时钟回拨要报错或等待、机器号越界要早发现。本文写一个可注入时钟的生成器，外加把 ID 拆回时间戳、机器号和序列号的解析函数。

## 核心原理

- **位布局**：`[41 位毫秒时间戳偏移][10 位机器号][12 位序列号]`，共 63 位，落在有符号 64 位整数范围内。`TIMESTAMP_SHIFT = 22`、`MACHINE_SHIFT = 12`、`MAX_MACHINE_ID = 1023`、`MAX_SEQUENCE = 4095`。
- **`SnowflakeGenerator(epoch_ms, machine_id, now_fn=None, sleep_fn=None, max_backwards_ms=0)`**：
  - 机器号必须在 `0..1023`，`max_backwards_ms` 非负，否则抛 `SnowflakeError`；
  - `now_fn`/`sleep_fn` 可注入，测试里用假时钟就能精确控制毫秒和回拨，不用 `time.sleep`；
  - `next_id()`：当前毫秒大于上次 → 序列号归零；等于上次 → 序列号加一，超过 4095 回绕到 0 并循环 `sleep(1)` 等下一毫秒；小于上次（时钟回拨）→ 回拨量在 `max_backwards_ms` 内先等待追平，否则抛 `SnowflakeError`。
- **`parse_id(value, epoch_ms)`**：用掩码和右移拆出 `timestamp_ms`（加回 epoch）、`machine_id`、`sequence`；负数 ID 抛 `SnowflakeError`。
- 时间戳用「相对自定义 epoch 的毫秒偏移」，41 位可容纳约 69 年，选一个固定的起始时间（比如项目上线日）即可。

## 完整可运行代码

保存为 `snowflake_id.py`，要求 Python 3.11+，只使用标准库。测试覆盖首个 ID 的字段、同毫秒序列递增、跨毫秒序列重置、序列耗尽等待下一毫秒、时钟回拨报错、回拨在容忍范围内等待追平、回拨超限报错、机器号边界、负容忍值报错、解析往返、负 ID 报错、64 位范围、不同机器同毫秒不冲突、跨毫秒单调递增、真实时钟生成可解析，共 15 个用例。

~~~bash
python -m unittest -v snowflake_id
~~~

完整代码如下：

~~~python
"""Generate and parse 64-bit Snowflake-style distributed IDs."""

from __future__ import annotations

import time

MACHINE_BITS = 10
SEQUENCE_BITS = 12
MAX_MACHINE_ID = (1 << MACHINE_BITS) - 1
MAX_SEQUENCE = (1 << SEQUENCE_BITS) - 1
MACHINE_SHIFT = SEQUENCE_BITS
TIMESTAMP_SHIFT = SEQUENCE_BITS + MACHINE_BITS


class SnowflakeError(ValueError):
    pass


class SnowflakeGenerator:
    def __init__(self, epoch_ms: int, machine_id: int, now_fn=None, sleep_fn=None, max_backwards_ms: int = 0):
        if not 0 <= machine_id <= MAX_MACHINE_ID:
            raise SnowflakeError(f"machine_id must be in 0..{MAX_MACHINE_ID}")
        if max_backwards_ms < 0:
            raise SnowflakeError("max_backwards_ms must be non-negative")
        self.epoch_ms = epoch_ms
        self.machine_id = machine_id
        self._now = now_fn or (lambda: int(time.time() * 1000))
        self._sleep = sleep_fn or (lambda ms: time.sleep(ms / 1000))
        self._max_backwards_ms = max_backwards_ms
        self._last_ts = -1
        self._sequence = 0

    def next_id(self) -> int:
        ts = self._now()
        if ts < self._last_ts:
            backwards = self._last_ts - ts
            if backwards <= self._max_backwards_ms and self._max_backwards_ms > 0:
                self._sleep(backwards)
                ts = self._now()
            if ts < self._last_ts:
                raise SnowflakeError(f"clock moved backwards by {self._last_ts - ts} ms")
        if ts == self._last_ts:
            self._sequence = (self._sequence + 1) & MAX_SEQUENCE
            if self._sequence == 0:
                ts = self._wait_next_ms(self._last_ts)
        else:
            self._sequence = 0
        self._last_ts = ts
        return ((ts - self.epoch_ms) << TIMESTAMP_SHIFT) | (self.machine_id << MACHINE_SHIFT) | self._sequence

    def _wait_next_ms(self, last_ts: int) -> int:
        ts = self._now()
        while ts <= last_ts:
            self._sleep(1)
            ts = self._now()
        return ts


def parse_id(value: int, epoch_ms: int) -> dict:
    if value < 0:
        raise SnowflakeError("id must be non-negative")
    sequence = value & MAX_SEQUENCE
    machine_id = (value >> MACHINE_SHIFT) & MAX_MACHINE_ID
    timestamp_ms = (value >> TIMESTAMP_SHIFT) + epoch_ms
    return {"timestamp_ms": timestamp_ms, "machine_id": machine_id, "sequence": sequence}


if __name__ == "__main__":
    import unittest

    EPOCH = 1_700_000_000_000

    class FakeClock:
        def __init__(self, start: int):
            self.now = start

        def __call__(self) -> int:
            return self.now

        def advance(self, ms: int) -> None:
            self.now += ms

    class SnowflakeIdTests(unittest.TestCase):
        def test_first_id_fields(self):
            clock = FakeClock(EPOCH + 1000)
            gen = SnowflakeGenerator(EPOCH, machine_id=1, now_fn=clock, sleep_fn=clock.advance)
            value = gen.next_id()
            parsed = parse_id(value, EPOCH)
            self.assertEqual(parsed, {"timestamp_ms": EPOCH + 1000, "machine_id": 1, "sequence": 0})

        def test_sequence_increments_within_same_ms(self):
            clock = FakeClock(EPOCH + 5)
            gen = SnowflakeGenerator(EPOCH, 2, now_fn=clock, sleep_fn=clock.advance)
            ids = [gen.next_id() for _ in range(3)]
            self.assertEqual([parse_id(v, EPOCH)["sequence"] for v in ids], [0, 1, 2])
            self.assertEqual(ids, sorted(ids))

        def test_time_advance_resets_sequence(self):
            clock = FakeClock(EPOCH + 5)
            gen = SnowflakeGenerator(EPOCH, 2, now_fn=clock, sleep_fn=clock.advance)
            gen.next_id()
            gen.next_id()
            clock.advance(1)
            value = gen.next_id()
            self.assertEqual(parse_id(value, EPOCH)["sequence"], 0)
            self.assertEqual(parse_id(value, EPOCH)["timestamp_ms"], EPOCH + 6)

        def test_sequence_overflow_waits_for_next_ms(self):
            clock = FakeClock(EPOCH + 10)
            gen = SnowflakeGenerator(EPOCH, 3, now_fn=clock, sleep_fn=clock.advance)
            last = None
            for _ in range(MAX_SEQUENCE + 2):
                last = gen.next_id()
            parsed = parse_id(last, EPOCH)
            self.assertEqual(parsed["sequence"], 0)
            self.assertEqual(parsed["timestamp_ms"], EPOCH + 11)

        def test_clock_backwards_raises(self):
            clock = FakeClock(EPOCH + 100)
            gen = SnowflakeGenerator(EPOCH, 1, now_fn=clock, sleep_fn=clock.advance)
            gen.next_id()
            clock.advance(-5)
            with self.assertRaises(SnowflakeError):
                gen.next_id()

        def test_small_backwards_within_tolerance_waits(self):
            clock = FakeClock(EPOCH + 100)
            gen = SnowflakeGenerator(EPOCH, 1, now_fn=clock, sleep_fn=clock.advance, max_backwards_ms=5)
            gen.next_id()
            clock.advance(-2)
            value = gen.next_id()
            self.assertEqual(parse_id(value, EPOCH)["timestamp_ms"], EPOCH + 100)
            self.assertEqual(parse_id(value, EPOCH)["sequence"], 1)

        def test_backwards_beyond_tolerance_raises(self):
            clock = FakeClock(EPOCH + 100)
            gen = SnowflakeGenerator(EPOCH, 1, now_fn=clock, sleep_fn=clock.advance, max_backwards_ms=5)
            gen.next_id()
            clock.advance(-10)
            with self.assertRaises(SnowflakeError):
                gen.next_id()

        def test_machine_id_bounds(self):
            for bad in (-1, MAX_MACHINE_ID + 1):
                with self.assertRaises(SnowflakeError):
                    SnowflakeGenerator(EPOCH, bad)
            SnowflakeGenerator(EPOCH, 0)
            SnowflakeGenerator(EPOCH, MAX_MACHINE_ID)

        def test_negative_tolerance_raises(self):
            with self.assertRaises(SnowflakeError):
                SnowflakeGenerator(EPOCH, 0, max_backwards_ms=-1)

        def test_parse_roundtrip(self):
            clock = FakeClock(EPOCH + 123456)
            gen = SnowflakeGenerator(EPOCH, 777, now_fn=clock, sleep_fn=clock.advance)
            value = gen.next_id()
            self.assertEqual(parse_id(value, EPOCH), {"timestamp_ms": EPOCH + 123456, "machine_id": 777, "sequence": 0})

        def test_parse_negative_id_raises(self):
            with self.assertRaises(SnowflakeError):
                parse_id(-1, EPOCH)

        def test_ids_fit_in_signed_64_bits(self):
            clock = FakeClock(EPOCH + 1)
            gen = SnowflakeGenerator(EPOCH, MAX_MACHINE_ID, now_fn=clock, sleep_fn=clock.advance)
            self.assertLess(gen.next_id(), 1 << 63)

        def test_different_machines_same_ms_differ(self):
            clock = FakeClock(EPOCH + 1)
            a = SnowflakeGenerator(EPOCH, 1, now_fn=clock, sleep_fn=clock.advance).next_id()
            b = SnowflakeGenerator(EPOCH, 2, now_fn=clock, sleep_fn=clock.advance).next_id()
            self.assertNotEqual(a, b)
            self.assertEqual(parse_id(a, EPOCH)["machine_id"], 1)
            self.assertEqual(parse_id(b, EPOCH)["machine_id"], 2)

        def test_monotonic_across_milliseconds(self):
            clock = FakeClock(EPOCH + 1)
            gen = SnowflakeGenerator(EPOCH, 1, now_fn=clock, sleep_fn=clock.advance)
            first = gen.next_id()
            clock.advance(10)
            second = gen.next_id()
            self.assertGreater(second, first)

        def test_real_clock_generates_parseable_id(self):
            epoch = 1_600_000_000_000
            gen = SnowflakeGenerator(epoch, 5)
            parsed = parse_id(gen.next_id(), epoch)
            self.assertEqual(parsed["machine_id"], 5)
            self.assertGreater(parsed["timestamp_ms"], epoch)

    unittest.main()
~~~

## 工程思考

为什么默认时钟回拨直接报错？ID 的唯一性依赖「时间戳单调不减 + 同毫秒序列号递增」，时钟回拨后如果继续生成，就可能发出和之前重复的 ID。生产环境里 NTP 同步造成的回拨通常是几毫秒，所以提供了 `max_backwards_ms` 参数：在容忍范围内等时钟追平，超过就抛错让上层决定（比如换机器、告警）。测试里注入假时钟，回拨、序列耗尽这些边界都能毫秒级复现。

为什么不用 `uuid4`？UUID 是随机的，做主键写入 B+ 树索引时插入位置分散，页分裂多、写放大；Snowflake ID 高位是时间，新 ID 总在索引末尾附近，顺序写入友好。另外 64 位整数比 128 位 UUID 省一半存储，很多数据库和 JSON 场景对整数更友好。

机器号怎么分配？10 位支持 1024 个实例，可以由配置中心、Kubernetes StatefulSet 序号或数据库自增分配。如果实例数会超过 1024，可以压缩序列号位数（比如 9 位机器号 + 13 位序列号），但同毫秒吞吐上限会变——这个取舍要按业务 QPS 算清楚。

## 升级方向

可以支持自定义位宽分配、生成器实例复用与线程安全（加锁或每线程一个生成器）、从 ID 反推生成时间并格式化为日期字符串，或者把 `machine_id` 改成从环境变量/主机名哈希读取。

## 参考资料

- [Wikipedia — Snowflake ID](https://en.wikipedia.org/wiki/Snowflake_ID)
- [Python time — Time access and conversions](https://docs.python.org/3/library/time.html)
- [Python — Bitwise Operations on Integer Types](https://docs.python.org/3/library/stdtypes.html#bitwise-operations-on-integer-types)
