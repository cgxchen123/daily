---
title: "SQLite 批量写入：UPSERT、分块提交与失败回滚"
date: 2027-03-17
category: python
tags: [python, sqlite, transaction, database]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# SQLite 批量写入：UPSERT、分块提交与失败回滚

## 真实痛点

用 SQLite 同步数据时常见两种写法：循环 `execute` 每条一提交，几万行慢得离谱；或者一次 `executemany` 塞进整个文件，中间一条违反约束（唯一键冲突、负数量）就整批失败、前功尽弃。正确姿势是用 `with connection:` 事务上下文包住批量写入——成功整体提交、异常整体回滚；数据量大时按块提交，牺牲「全有或全无」换取「大部分成功、失败块可重试」。配合 `ON CONFLICT(id) DO UPDATE` 的 UPSERT，重复同步也幂等。

## 核心原理

- **`open_db(path=":memory:")`**：连接数据库，打开 `PRAGMA foreign_keys = ON`，建 `items(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, quantity INTEGER NOT NULL CHECK (quantity >= 0))` 表——`id` 主键、`name` 唯一、`quantity` 非负，三种约束正好用来演示回滚。
- **`upsert_items(connection, items)`**：`with connection:` 里 `executemany` 执行 `INSERT ... ON CONFLICT(id) DO UPDATE SET name = excluded.name, quantity = excluded.quantity`；任何一行违反约束（不同 id 同名、负数数量）都会抛 `sqlite3.IntegrityError`，事务上下文自动回滚，之前已写入的行也撤销。
- **`chunked(items, size)`**：生成器按 `size` 切片，`size <= 0` 抛 `ValueError`。
- **`upsert_in_chunks(connection, items, size)`**：每个块独立一个 `with connection:` 事务，块内失败只回滚当前块，之前的块已提交；返回成功写入的行数。
- **`fetch_items(connection)`**：按 `id` 排序返回字典列表，方便断言。

## 完整可运行代码

保存为 `sqlite_batch.py`，要求 Python 3.11+，只使用标准库。测试覆盖新库为空、批量插入、同 id 更新、唯一键冲突整体回滚、CHECK 约束回滚、分块切片、块大于数据量、块大小为 0 报错、分块写入全部成功、分块失败保留已提交块、空列表返回 0、按 id 排序，以及重复 UPSERT 幂等。

~~~bash
python -m unittest -v sqlite_batch
~~~

完整代码如下：

~~~python
"""用 sqlite3 做事务化批量写入：UPSERT、分块提交与失败回滚。"""

import sqlite3


def open_db(path=":memory:"):
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            quantity INTEGER NOT NULL CHECK (quantity >= 0)
        )
        """
    )
    return connection


def upsert_items(connection, items):
    with connection:
        connection.executemany(
            """
            INSERT INTO items (id, name, quantity) VALUES (?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET name = excluded.name, quantity = excluded.quantity
            """,
            items,
        )
    return len(items)


def chunked(items, size):
    if size <= 0:
        raise ValueError("chunk size must be positive")
    for start in range(0, len(items), size):
        yield items[start:start + size]


def upsert_in_chunks(connection, items, size):
    total = 0
    for batch in chunked(items, size):
        with connection:
            connection.executemany(
                """
                INSERT INTO items (id, name, quantity) VALUES (?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET name = excluded.name, quantity = excluded.quantity
                """,
                batch,
            )
        total += len(batch)
    return total


def fetch_items(connection):
    rows = connection.execute("SELECT id, name, quantity FROM items ORDER BY id").fetchall()
    return [{"id": row[0], "name": row[1], "quantity": row[2]} for row in rows]


if __name__ == "__main__":
    import unittest

    class SqliteBatchTest(unittest.TestCase):
        def setUp(self):
            self.connection = open_db()
            self.addCleanup(self.connection.close)

        def test_new_db_is_empty(self):
            self.assertEqual(fetch_items(self.connection), [])

        def test_upsert_inserts_rows(self):
            self.assertEqual(upsert_items(self.connection, [(1, "apple", 3), (2, "pear", 5)]), 2)
            self.assertEqual(
                fetch_items(self.connection),
                [{"id": 1, "name": "apple", "quantity": 3}, {"id": 2, "name": "pear", "quantity": 5}],
            )

        def test_upsert_updates_existing_row(self):
            upsert_items(self.connection, [(1, "apple", 3)])
            upsert_items(self.connection, [(1, "apple", 7)])
            self.assertEqual(fetch_items(self.connection)[0]["quantity"], 7)

        def test_conflict_rolls_back_whole_transaction(self):
            upsert_items(self.connection, [(1, "apple", 3)])
            with self.assertRaises(sqlite3.IntegrityError):
                upsert_items(self.connection, [(1, "apple", 9), (2, "apple", 1)])
            self.assertEqual(fetch_items(self.connection), [{"id": 1, "name": "apple", "quantity": 3}])

        def test_check_constraint_rolls_back(self):
            with self.assertRaises(sqlite3.IntegrityError):
                upsert_items(self.connection, [(1, "apple", 3), (2, "pear", -1)])
            self.assertEqual(fetch_items(self.connection), [])

        def test_chunked_splits_items(self):
            self.assertEqual(list(chunked([1, 2, 3, 4, 5], 2)), [[1, 2], [3, 4], [5]])

        def test_chunked_single_chunk_when_large(self):
            self.assertEqual(list(chunked([1, 2], 10)), [[1, 2]])

        def test_chunked_rejects_zero_size(self):
            with self.assertRaises(ValueError):
                list(chunked([1], 0))

        def test_upsert_in_chunks_inserts_all(self):
            items = [(index, f"item-{index}", index) for index in range(1, 6)]
            self.assertEqual(upsert_in_chunks(self.connection, items, 2), 5)
            self.assertEqual(len(fetch_items(self.connection)), 5)

        def test_chunk_failure_keeps_previous_chunks(self):
            items = [(1, "a", 1), (2, "b", 2), (3, "c", -1)]
            with self.assertRaises(sqlite3.IntegrityError):
                upsert_in_chunks(self.connection, items, 2)
            self.assertEqual(
                fetch_items(self.connection),
                [{"id": 1, "name": "a", "quantity": 1}, {"id": 2, "name": "b", "quantity": 2}],
            )

        def test_empty_chunks_returns_zero(self):
            self.assertEqual(upsert_in_chunks(self.connection, [], 5), 0)

        def test_fetch_sorted_by_id(self):
            upsert_items(self.connection, [(2, "b", 2), (1, "a", 1)])
            self.assertEqual([row["id"] for row in fetch_items(self.connection)], [1, 2])

        def test_repeated_upsert_is_idempotent(self):
            items = [(1, "a", 1), (2, "b", 2)]
            upsert_items(self.connection, items)
            upsert_items(self.connection, items)
            self.assertEqual(len(fetch_items(self.connection)), 2)

    unittest.main()
~~~

## 工程思考

`with connection:` 只管理事务，不会关闭连接，所以测试里用 `addCleanup(self.connection.close)` 收尾；生产里可以再用 `contextlib.closing` 或 `with sqlite3.connect(...) as conn:`（注意 `sqlite3.Connection` 的上下文管理器也只提交/回滚，不关闭）。Python 3.12 起 `sqlite3` 的 `autocommit` 属性让事务控制更显式，3.11 的默认行为是「DML 前隐式开启事务」，本实现的显式 `with connection:` 在两种版本下行为一致。

UPSERT 用 `excluded` 引用本次尝试插入的值；如果要「保留旧值」可以写 `DO NOTHING`。分块大小要权衡：太小提交次数多、磁盘同步开销大；太大单块回滚代价高。真实同步任务建议记录已提交的块边界（比如最大 id 或批次号），失败后从断点续传。

## 升级方向

可以加断点续传（记录批次号）、`PRAGMA journal_mode=WAL` 提升并发、`executemany` 分批与 `RETURNING` 子句、数据库迁移版本管理（`PRAGMA user_version`），以及把 SQLite 换成 PostgreSQL 的 `COPY` 批量导入。

## 参考资料

- [Python sqlite3 — DB-API 2.0 interface for SQLite databases](https://docs.python.org/3/library/sqlite3.html)
- [SQLite: UPSERT](https://www.sqlite.org/lang_upsert.html)
- [SQLite: Transactions](https://www.sqlite.org/lang_transaction.html)
- [SQLite: Foreign Key Support](https://www.sqlite.org/foreignkeys.html)
- [Python Data Model: Context Managers](https://docs.python.org/3/reference/datamodel.html#context-managers)
