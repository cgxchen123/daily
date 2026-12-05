---
title: "增量同步别只记最后运行时间：用 watermark 与重叠窗口接住迟到数据"
date: 2026-11-05
category: automation
tags: [automation, incremental-sync, watermark, idempotency, sqlite]
difficulty: intermediate
reading_time: 12
python_version: "3.11+"
dependencies: []
series: "可靠增量数据管道"
---

# 增量同步别只记最后运行时间：用 watermark 与重叠窗口接住迟到数据

> 补档说明：本文归档日期为 2026-11-05；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

定时同步程序最容易出现的一种“看起来成功、实际漏数据”的问题，是把上次运行时间直接当成下次查询起点。假设同步任务每小时运行一次，第一次在 10:00 完成，第二次在 11:00 启动，程序于是向上游查询“11:00 之后的数据”。但上游数据并不一定按业务发生时间立即可见：消息可能排队，事务可能延迟提交，第三方接口可能晚几分钟才完成索引，甚至某个 10:40 发生的事件到 11:20 才进入查询结果。若游标已经推进到 11:00，这条迟到记录就可能永久落在查询范围之外。

把起点简单改成“当前时间减一小时”也不够可靠。任务运行时间会变化，机器时钟可能有偏差，接口分页可能中途失败；如果在只处理完第一页时就推进游标，第二页的数据可能被跳过。另一方面，完全不保存进度又会让每次同步都从头扫描，数据量变大后成本无法控制。

可靠的增量同步需要把三个概念分开：上游事件发生时间、任务成功处理到的水位线（watermark），以及为了容忍迟到而向前回看的重叠窗口。水位线表示“已完整处理过的事件时间边界”，不等于任务启动时间，更不等于服务器当前时间。重叠窗口则允许下一轮重新读取边界附近的数据，再依靠稳定事件 ID 和幂等写入消除重复。

## 核心原理

假设上一轮成功水位线是 12:00，重叠窗口为 48 小时，那么下一轮查询下界是 10:00，而不是 12:00。10:00 至 12:00 的记录会再次出现，这是有意设计的重复读取。目标数据库以 event_id 为唯一键执行 UPSERT：已经处理过的事件更新为相同结果，新出现的迟到事件则被插入。只要事件 ID 稳定，重复读取不会变成重复业务记录。

水位线只能在完整批次成功后推进。真实 API 适配器必须先把所有分页取完，确认没有下一页，再把完整结果交给处理函数；若分页中途超时、响应格式错误或数据校验失败，就不能提交新的水位线。示例把事件写入和水位线更新放在同一个 SQLite 事务中，任何数据库写入异常都会回滚两者，避免出现“数据没写全，游标却已前进”的状态。

水位线应取本批次观察到的最大事件时间与旧水位线两者中的较大值。不能使用任务运行时的 now 作为水位线：当上游暂时没有新数据时，直接推进到当前时间会把随后到达的旧事件排除在窗口之外。空批次因此保持原水位线不变；只收到较旧的重叠数据时，也不能让水位线倒退。

重叠窗口不是无限期补漏的保证。若某条记录迟到时间超过窗口长度，它仍可能被遗漏。窗口长度应依据上游 SLA、历史延迟分布和可接受的重复读取成本设定；对于可能长期迟到或被修订的数据，还需要周期性全量对账、按分区重扫，或使用上游提供的单调变更序号。事件时间也必须带时区，示例统一转换成 UTC，避免夏令时和不同机器时区造成比较错误。

## 完整可运行代码

保存为 `watermark_sync.py`。要求 Python 3.11 或更高版本，只使用标准库中的 sqlite3、datetime、json 和 unittest，不需要安装第三方包。示例使用内存数据库，不连接真实 API，也不会写入外部文件。

先运行演示，再执行内置测试：

~~~bash
python watermark_sync.py
python -m unittest -v watermark_sync
~~~

完整代码如下。sync_events 接收已经完整取回的一批事件；如果上游有分页，必须在调用它之前完成分页，并且只有所有页面都成功时才能调用。事件结构至少包含 event_id 和 ISO-8601 occurred_at，其余字段作为业务载荷保存。

~~~python
from __future__ import annotations

import json
import sqlite3
import unittest
from datetime import datetime, timedelta, timezone
from typing import Iterable


def parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("occurred_at must include a UTC offset")
    return parsed.astimezone(timezone.utc)


def connect() -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    db.execute("""
        CREATE TABLE IF NOT EXISTS events (
            event_id TEXT PRIMARY KEY,
            occurred_at TEXT NOT NULL,
            payload_json TEXT NOT NULL
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS sync_state (
            name TEXT PRIMARY KEY,
            watermark TEXT NOT NULL
        )
    """)
    return db


def sync_events(
    db: sqlite3.Connection,
    events: Iterable[dict[str, object]],
    *,
    overlap: timedelta = timedelta(days=2),
) -> tuple[int, str | None]:
    if overlap < timedelta(0):
        raise ValueError("overlap cannot be negative")

    prepared: list[tuple[str, str, str, datetime]] = []
    for event in events:
        event_id = event.get("event_id")
        occurred_at = event.get("occurred_at")
        if not isinstance(event_id, str) or not event_id.strip():
            raise ValueError("event_id must be a non-empty string")
        if not isinstance(occurred_at, str):
            raise ValueError("occurred_at must be an ISO-8601 string")
        instant = parse_utc(occurred_at)
        payload = {
            key: value
            for key, value in event.items()
            if key not in {"event_id", "occurred_at"}
        }
        payload_json = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        prepared.append((event_id, instant.isoformat(), payload_json, instant))

    row = db.execute(
        "SELECT watermark FROM sync_state WHERE name = ?",
        ("events",),
    ).fetchone()
    old_watermark = parse_utc(row[0]) if row else None
    lower_bound = old_watermark - overlap if old_watermark else None

    accepted = [
        item for item in prepared
        if lower_bound is None or item[3] >= lower_bound
    ]
    accepted.sort(key=lambda item: (item[3], item[0]))

    # Keep the watermark monotonic: an older overlapping batch must not
    # move the checkpoint backwards.
    candidates = [item[3] for item in prepared]
    if old_watermark is not None:
        candidates.append(old_watermark)
    new_watermark = max(candidates) if candidates else None

    # Data writes and checkpoint movement share one transaction.
    with db:
        db.executemany(
            """
            INSERT INTO events(event_id, occurred_at, payload_json)
            VALUES (?, ?, ?)
            ON CONFLICT(event_id) DO UPDATE SET
                occurred_at = excluded.occurred_at,
                payload_json = excluded.payload_json
            """,
            [
                (event_id, occurred_at, payload)
                for event_id, occurred_at, payload, _ in accepted
            ],
        )
        if new_watermark is not None:
            db.execute(
                """
                INSERT INTO sync_state(name, watermark) VALUES (?, ?)
                ON CONFLICT(name) DO UPDATE SET watermark = excluded.watermark
                """,
                ("events", new_watermark.isoformat()),
            )

    return len(accepted), new_watermark.isoformat() if new_watermark else None


class WatermarkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = connect()

    def tearDown(self) -> None:
        self.db.close()

    def test_first_batch_inserts_and_sets_watermark(self) -> None:
        count, watermark = sync_events(self.db, [
            {
                "event_id": "a",
                "occurred_at": "2026-11-05T10:00:00Z",
                "value": 1,
            },
            {
                "event_id": "b",
                "occurred_at": "2026-11-05T11:00:00+00:00",
                "value": 2,
            },
        ])
        self.assertEqual(count, 2)
        self.assertEqual(watermark, "2026-11-05T11:00:00+00:00")
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM events").fetchone()[0],
            2,
        )

    def test_overlap_rerun_is_idempotent(self) -> None:
        first = {
            "event_id": "a",
            "occurred_at": "2026-11-05T10:00:00Z",
            "value": 1,
        }
        sync_events(self.db, [first])
        count, _ = sync_events(self.db, [first])
        self.assertEqual(count, 1)
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM events").fetchone()[0],
            1,
        )

    def test_late_arrival_inside_overlap_is_captured(self) -> None:
        sync_events(self.db, [
            {"event_id": "newer", "occurred_at": "2026-11-05T12:00:00Z"}
        ])
        count, _ = sync_events(self.db, [
            {"event_id": "late", "occurred_at": "2026-11-04T23:00:00Z"}
        ])
        self.assertEqual(count, 1)
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM events").fetchone()[0],
            2,
        )

    def test_naive_timestamp_is_rejected_without_writes(self) -> None:
        with self.assertRaisesRegex(ValueError, "UTC offset"):
            sync_events(self.db, [
                {"event_id": "bad", "occurred_at": "2026-11-05T10:00:00"}
            ])
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM events").fetchone()[0],
            0,
        )
        self.assertIsNone(
            self.db.execute(
                "SELECT watermark FROM sync_state"
            ).fetchone()
        )

    def test_older_overlap_batch_does_not_regress_watermark(self) -> None:
        sync_events(self.db, [
            {"event_id": "new", "occurred_at": "2026-11-05T12:00:00Z"}
        ])
        _, watermark = sync_events(self.db, [
            {"event_id": "late", "occurred_at": "2026-11-04T23:00:00Z"}
        ])
        self.assertEqual(watermark, "2026-11-05T12:00:00+00:00")

    def test_empty_batch_does_not_advance_watermark(self) -> None:
        sync_events(self.db, [
            {"event_id": "a", "occurred_at": "2026-11-05T10:00:00Z"}
        ])
        before = self.db.execute(
            "SELECT watermark FROM sync_state WHERE name='events'"
        ).fetchone()[0]
        _, after = sync_events(self.db, [])
        self.assertEqual(after, before)

    def test_negative_overlap_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "cannot be negative"):
            sync_events(
                self.db,
                [],
                overlap=timedelta(seconds=-1),
            )


if __name__ == "__main__":
    db = connect()
    inserted, watermark = sync_events(db, [
        {
            "event_id": "evt-001",
            "occurred_at": "2026-11-05T09:00:00Z",
            "kind": "payment.updated",
            "amount": 128,
        },
        {
            "event_id": "evt-002",
            "occurred_at": "2026-11-05T09:30:00+00:00",
            "kind": "invoice.created",
            "amount": 256,
        },
    ])
    print(f"inserted={inserted}")
    print(f"watermark={watermark}")
    db.close()
~~~

## 工程思考

第一，幂等键必须来自业务事件本身。不要用“事件时间 + 数值”临时拼接 ID，因为同一时刻可能发生多条合法事件，业务字段也可能被修订。优先使用上游稳定的 event_id；若上游没有稳定 ID，应先设计可证明唯一且稳定的复合键，并明确字段规范化规则。UPSERT 的更新策略也要谨慎：有些事件是不可变事实，重复到达时只应忽略；有些事件代表状态修订，则应按上游版本号或更新时间判断新旧，不能盲目让较旧载荷覆盖较新结果。

第二，时间水位线和分页游标不是同一个东西。分页游标负责在一次运行中取完当前查询结果，水位线负责跨运行记录已经处理到哪里。一个稳妥的适配器流程是：读取旧水位线、计算重叠下界、完整拉取所有页面、验证每条记录、在单一事务中写入事件并更新水位线。若使用游标分页，必须保存本轮的临时分页状态，直到整轮完成后再确认；不能把某一页的 next_cursor 当成全局事件时间水位线。

第三，重叠窗口会带来重复读取和重复写入，这是正确性换取成本的设计。窗口太短会漏掉迟到数据，太长则增加 API 请求、数据库写入和日志量。应从上游公布的最大延迟、实测 P95/P99 延迟以及数据修订周期出发选取窗口，并为窗口外迟到事件设计告警和补偿流程。示例使用两天只是演示参数，不代表所有业务都应设置为两天。

第四，水位线只表示当前同步器已经完整处理过的事件时间范围，不表示所有历史数据都绝对齐全。若上游可能回补数周前的数据，应增加每日或每周的历史对账任务；对账发现差异后，仍通过相同的稳定事件 ID 幂等写入。监控也不应只看任务是否退出 0，还要记录本轮读取数量、插入数量、更新数量、重复数量、最早/最晚事件时间、当前水位线、迟到量和分页是否完整。

## 升级方向

生产实现可以把 SQLite 换成 PostgreSQL 等事务数据库，并将水位线按租户、数据源或分区分别保存，避免一个慢分区拖住全部同步。若上游支持单调递增的变更序号或 CDC 日志位置，应优先使用其原生游标；事件时间适合业务分析，但并不总能作为可靠的传输顺序。对于多个消费者并发处理同一数据源，还要通过数据库行锁、租约或分区所有权避免两个工作进程同时推进同一水位线。

下一步可以增加“窗口外迟到事件”专项对账：定期抽取历史时间段，与目标库按 event_id 比较，输出缺失、重复和载荷不一致清单。对账结果应可重跑、可审计，并在修复完成后再次核验。这样，重叠窗口负责日常低成本捕获，历史对账负责发现超出窗口的异常，两者共同构成可解释的增量同步方案。

## 参考资料

- [Python datetime：带时区的日期时间对象](https://docs.python.org/3.11/library/datetime.html#aware-and-naive-objects)
- [Python sqlite3：事务控制](https://docs.python.org/3.11/library/sqlite3.html#transaction-control)
