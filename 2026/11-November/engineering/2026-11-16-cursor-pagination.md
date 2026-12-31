---
title: "翻页别用 offset：用稳定排序键实现游标分页"
date: 2026-11-16
category: engineering
tags: [engineering, api, pagination, sqlite, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 翻页别用 offset：用稳定排序键实现游标分页

> 补档说明：本文归档日期为 2026-11-16；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

列表接口最常见的写法是 `LIMIT 20 OFFSET 40`。数据量小的时候没问题，一旦列表在翻页过程中发生变化，问题就来了：用户看完第一页，后台新插入一条记录，用户点下一页时，原本第 20 条会被挤到第 21 位，于是又出现一次，造成重复；反过来，如果第一页里有一条被删除，第二页会跳过一条，造成遗漏。

翻到很后面的页码时，`OFFSET 100000` 还要求数据库先扫描并丢弃十万行，越翻越慢。游标分页（keyset pagination）用“上一页最后一条的排序键”作为位置标记，既不受插入删除影响，也不需要扫描前面的行。

## 核心原理

给记录定义一个全序排序键，例如 `(created_at, id)`：`created_at` 是业务排序字段，`id` 用来在时间戳相同时打破平局，保证任意两条记录的顺序唯一且稳定。

- 第一页：按排序键升序取 `limit` 条。
- 下一页：传入上一页最后一条的排序键，只取严格大于该键的记录：`WHERE (created_at, id) > (?, ?) ORDER BY created_at, id LIMIT ?`。
- 游标：把 `(created_at, id)` 编码成不透明的 base64url 字符串返回给客户端，客户端不需要理解内容，也不要自己构造。
- `next_cursor`：只有当本次取满 `limit` 条且还有更多记录时才返回；最后一页返回 `None`。
- 校验：`limit <= 0` 直接报错；游标损坏、字段类型不对、base64 非法都返回 `ValueError`，接口层可以转成 400。

因为位置由排序键确定，而不是“第几行”，在翻页过程中插入或删除已经看过的记录都不会让后面的页重复或漏数据。

## 完整可运行代码

保存为 `cursor_pagination.py`，要求 Python 3.11+，只使用标准库。示例用内存列表模拟数据表，便于直接运行测试；真实 SQLite 查询的等价写法见后文。

~~~bash
python cursor_pagination.py
python -m unittest -v cursor_pagination
~~~

完整代码如下：

~~~python
from __future__ import annotations

import base64
import binascii
import json
import unittest
from dataclasses import dataclass


@dataclass(frozen=True)
class Record:
    id: int
    created_at: int
    name: str


def encode_cursor(record: Record) -> str:
    payload = json.dumps(
        {"created_at": record.created_at, "id": record.id},
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii")


def decode_cursor(cursor: str) -> tuple[int, int]:
    try:
        payload = base64.urlsafe_b64decode(cursor.encode("ascii"))
        data = json.loads(payload)
        created_at = data["created_at"]
        record_id = data["id"]
    except (ValueError, KeyError, TypeError, UnicodeError, binascii.Error) as exc:
        raise ValueError("invalid cursor") from exc
    if (
        not isinstance(created_at, int)
        or not isinstance(record_id, int)
        or isinstance(created_at, bool)
        or isinstance(record_id, bool)
    ):
        raise ValueError("invalid cursor")
    return created_at, record_id


def fetch_page(
    records: list[Record],
    *,
    limit: int,
    cursor: str | None = None,
) -> tuple[list[Record], str | None]:
    if limit <= 0:
        raise ValueError("limit must be positive")
    ordered = sorted(records, key=lambda record: (record.created_at, record.id))
    if cursor is not None:
        after = decode_cursor(cursor)
        ordered = [record for record in ordered if (record.created_at, record.id) > after]
    page = ordered[:limit]
    next_cursor = encode_cursor(page[-1]) if len(ordered) > limit and page else None
    return page, next_cursor


def make_records(count: int) -> list[Record]:
    return [Record(i, 100 + i // 3, f"r{i}") for i in range(1, count + 1)]


def collect_all(records: list[Record], limit: int) -> list[int]:
    seen: list[int] = []
    cursor: str | None = None
    while True:
        page, cursor = fetch_page(records, limit=limit, cursor=cursor)
        seen.extend(record.id for record in page)
        if cursor is None:
            return seen


class CursorPaginationTests(unittest.TestCase):
    def test_cursor_round_trip(self) -> None:
        record = Record(42, 1700000000, "x")
        self.assertEqual(decode_cursor(encode_cursor(record)), (1700000000, 42))
        self.assertEqual(encode_cursor(record), encode_cursor(record))

    def test_paginate_all_pages_without_duplicates_or_gaps(self) -> None:
        records = make_records(10)
        self.assertEqual(collect_all(records, limit=3), list(range(1, 11)))
        self.assertEqual(collect_all(records, limit=1), list(range(1, 11)))
        self.assertEqual(collect_all(records, limit=100), list(range(1, 11)))

    def test_same_timestamp_uses_id_tiebreaker(self) -> None:
        records = [Record(i, 500, f"r{i}") for i in (3, 1, 5, 2, 4)]
        self.assertEqual(collect_all(records, limit=2), [1, 2, 3, 4, 5])

    def test_insert_before_cursor_does_not_duplicate(self) -> None:
        records = make_records(6)
        first, cursor = fetch_page(records, limit=3)
        self.assertEqual([record.id for record in first], [1, 2, 3])
        records.append(Record(0, 99, "new"))
        rest, next_cursor = fetch_page(records, limit=3, cursor=cursor)
        self.assertEqual([record.id for record in rest], [4, 5, 6])
        self.assertIsNone(next_cursor)

    def test_delete_from_previous_page_does_not_skip(self) -> None:
        records = make_records(6)
        first, cursor = fetch_page(records, limit=3)
        self.assertEqual([record.id for record in first], [1, 2, 3])
        records = [record for record in records if record.id != 2]
        rest, _ = fetch_page(records, limit=3, cursor=cursor)
        self.assertEqual([record.id for record in rest], [4, 5, 6])

    def test_invalid_limit_and_cursor_are_rejected(self) -> None:
        records = make_records(3)
        for bad_limit in (0, -1):
            with self.subTest(limit=bad_limit):
                with self.assertRaises(ValueError):
                    fetch_page(records, limit=bad_limit)
        bad_cursors = ["", "!!!", "e30=", base64.urlsafe_b64encode(b'{"created_at":"x","id":1}').decode()]
        for bad in bad_cursors:
            with self.subTest(cursor=bad):
                with self.assertRaises(ValueError):
                    fetch_page(records, limit=2, cursor=bad)


def demo() -> None:
    records = make_records(7)
    cursor: str | None = None
    page_number = 1
    while True:
        page, cursor = fetch_page(records, limit=3, cursor=cursor)
        print(f"page {page_number}: {[record.id for record in page]} next={cursor!r}")
        if cursor is None:
            break
        page_number += 1


if __name__ == "__main__":
    demo()
~~~

## 工程思考

游标是不透明字符串，客户端只负责原样传回。把排序键放进游标时不要带敏感字段，也不要让客户端能通过改游标越权访问——游标只表示“从哪个位置继续”，权限校验仍应在查询条件里单独做。

SQLite 里的等价查询可以直接利用行值比较（row value）：

~~~sql
SELECT id, created_at, name
FROM records
WHERE (created_at, id) > (?, ?)
ORDER BY created_at, id
LIMIT ?;
~~~

需要按 `created_at DESC` 倒序时，把比较方向与排序一起反转，游标里保存同样的键即可。偏移分页并非一无是处：后台表格需要“跳到第 100 页”或显示总页数时，offset 更直观，此时应限制最大可翻页数，或者改用导出/异步任务。

## 升级方向

游标可以加签名（HMAC）防止客户端伪造或篡改排序键；多字段排序时把完整排序键放进游标；对“必须看到一致快照”的场景，可以在游标里带上快照时间或事务版本号。接口文档里要写明排序字段、游标有效期与 `limit` 上限，避免调用方依赖未定义的顺序。

## 参考资料

- [SQLite SELECT](https://www.sqlite.org/lang_select.html)
- [PostgreSQL: Row Constructor Comparison](https://www.postgresql.org/docs/current/functions-comparisons.html)
- [Python base64](https://docs.python.org/3/library/base64.html)
