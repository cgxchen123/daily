---
title: "SQLite 写入别只靠自动提交：用显式事务与批量插入保证原子性"
date: 2026-11-18
category: python
tags: [python, sqlite, transactions, atomicity, batch]
difficulty: beginner
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# SQLite 写入别只靠自动提交：用显式事务与批量插入保证原子性

> 补档说明：本文归档日期为 2026-11-18；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

用 `sqlite3` 写数据时，很多人写完一条就 `commit()` 一次，或者逐条 `execute` 循环几百次才提交。前者慢得离谱（每次提交都要刷盘），后者一旦中途报错，前面已经插入的行留在了库里，数据变成“写了一半”的状态。

更常见的是导入 CSV/JSON 时批量写库：第 800 行触发唯一约束或非空约束失败，前 799 行已经提交，重跑又因为主键冲突失败，只能手工清理。正确做法是把一批写入放进同一个显式事务：要么全部成功，要么全部回滚，失败后可以安全重跑。

## 核心原理

Python 的 `sqlite3` 默认 `isolation_level=""`，执行 `INSERT/UPDATE/DELETE` 前会隐式开启事务，需要 `commit()` 或 `rollback()` 结束。连接对象本身也是上下文管理器：

~~~python
with conn:
    conn.executemany("INSERT INTO items(name) VALUES (?)", rows)
~~~

- 正常退出 `with`：自动 `commit()`。
- 块内抛异常：自动 `rollback()`，这一批写入全部撤销。
- `with conn:` 只管理事务，**不会关闭连接**，连接还可以继续使用。

配合 `executemany` 把一批语句一次交给 SQLite，减少 Python 与数据库之间的往返；同一事务内的多条写入共享一次提交开销。对于“存在则更新、不存在则插入”的场景，用 `INSERT ... ON CONFLICT(id) DO UPDATE SET ...`（upsert）代替“先查再写”，避免并发下的竞态。

## 完整可运行代码

保存为 `sqlite_batch.py`，要求 Python 3.11+，只使用标准库。测试用内存数据库覆盖：批量插入、批量中途失败回滚、已有数据不受失败批次影响、upsert 更新与插入、`with conn` 不关闭连接。

~~~bash
python sqlite_batch.py
python -m unittest -v sqlite_batch
~~~

完整代码如下：

~~~python
from __future__ import annotations

import sqlite3
import unittest


def init_db(conn: sqlite3.Connection) -> None:
    with conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS items ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "name TEXT NOT NULL UNIQUE)"
        )


def insert_many(conn: sqlite3.Connection, names: list[str | None]) -> int:
    rows = [(name,) for name in names]
    with conn:
        cursor = conn.executemany("INSERT INTO items(name) VALUES (?)", rows)
    return cursor.rowcount


def upsert_items(conn: sqlite3.Connection, items: list[tuple[int, str]]) -> None:
    with conn:
        conn.executemany(
            "INSERT INTO items(id, name) VALUES (?, ?) "
            "ON CONFLICT(id) DO UPDATE SET name = excluded.name",
            items,
        )


def list_items(conn: sqlite3.Connection) -> list[tuple[int, str]]:
    return conn.execute("SELECT id, name FROM items ORDER BY id").fetchall()


class SqliteBatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = sqlite3.connect(":memory:")
        init_db(self.conn)

    def tearDown(self) -> None:
        self.conn.close()

    def test_insert_many_in_single_transaction(self) -> None:
        names = [f"item-{index}" for index in range(1000)]
        self.assertEqual(insert_many(self.conn, names), 1000)
        self.assertEqual(len(list_items(self.conn)), 1000)

    def test_failed_batch_rolls_back_everything(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            insert_many(self.conn, ["first", None, "third"])
        self.assertEqual(list_items(self.conn), [])

    def test_failed_batch_keeps_existing_rows(self) -> None:
        insert_many(self.conn, ["existing-1", "existing-2"])
        with self.assertRaises(sqlite3.IntegrityError):
            insert_many(self.conn, ["new-1", "existing-1"])
        self.assertEqual(
            [name for _, name in list_items(self.conn)],
            ["existing-1", "existing-2"],
        )

    def test_upsert_updates_existing_and_inserts_new(self) -> None:
        insert_many(self.conn, ["alpha", "beta"])
        upsert_items(self.conn, [(1, "alpha-updated"), (3, "gamma")])
        self.assertEqual(
            list_items(self.conn),
            [(1, "alpha-updated"), (2, "beta"), (3, "gamma")],
        )

    def test_context_manager_does_not_close_connection(self) -> None:
        with self.conn:
            self.conn.execute("INSERT INTO items(name) VALUES (?)", ("one",))
        self.assertEqual(self.conn.execute("SELECT count(*) FROM items").fetchone()[0], 1)
        self.assertEqual(self.conn.execute("SELECT 1").fetchone()[0], 1)

    def test_duplicate_in_batch_rolls_back(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            insert_many(self.conn, ["same", "same"])
        self.assertEqual(list_items(self.conn), [])


def demo() -> None:
    conn = sqlite3.connect(":memory:")
    init_db(conn)
    print("inserted:", insert_many(conn, ["alpha", "beta", "gamma"]))
    try:
        insert_many(conn, ["delta", None, "epsilon"])
    except sqlite3.IntegrityError as exc:
        print("batch failed and rolled back:", exc)
    upsert_items(conn, [(1, "alpha-updated"), (4, "delta")])
    print("rows:", list_items(conn))
    conn.close()


if __name__ == "__main__":
    demo()
~~~

## 工程思考

事务边界要尽量短：只把必须一起成功或失败的一组写入放进同一个 `with conn:`，不要在事务里做网络请求、读大文件或等用户输入，否则会长时间持有写锁，阻塞其他写入。批量导入几千行时，可以按固定大小分块提交（例如每 500 行一个事务），既控制单次事务大小，也让失败时只需重跑当前块。

`rowcount` 对 `executemany` 返回受影响的行数，可以用来确认批量写入数量；但不要依赖它判断“哪些行失败”，失败时异常会直接抛出并回滚。并发写入场景建议开启 WAL 模式并设置 `busy_timeout`：

~~~python
conn = sqlite3.connect("app.db")
conn.execute("PRAGMA journal_mode=WAL")
conn.execute("PRAGMA busy_timeout=5000")
~~~

另外，`sqlite3` 连接默认只能在创建它的线程使用；多线程时每个线程各自建连接，或显式使用连接池，不要跨线程共享同一个连接对象。

## 升级方向

需要更复杂的迁移时，可以用 `PRAGMA user_version` 记录 schema 版本，把建表与升级语句也放进事务；批量导入可以结合 `INSERT OR IGNORE` / `ON CONFLICT DO NOTHING` 处理重复行，或者先把原始数据写入临时表、校验通过后再合并到正式表。无论哪种方式，核心原则不变：一批数据要么整体可见，要么完全不可见。

## 参考资料

- [Python sqlite3 模块](https://docs.python.org/3/library/sqlite3.html)
- [SQLite: Transaction](https://www.sqlite.org/lang_transaction.html)
- [SQLite: UPSERT](https://www.sqlite.org/lang_upsert.html)
- [SQLite: Write-Ahead Logging](https://www.sqlite.org/wal.html)
