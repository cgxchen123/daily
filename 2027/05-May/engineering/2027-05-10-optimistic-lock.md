---
title: "并发更新别互相覆盖：版本号与 CAS 乐观锁"
date: 2027-05-10
category: engineering
tags: [engineering, concurrency, optimistic-locking, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 并发更新别互相覆盖：版本号与 CAS 乐观锁

## 真实痛点

两个客户端同时编辑同一条记录：A 读到版本 1，B 也读到版本 1，A 先保存成功，B 后保存——B 基于旧数据的修改把 A 的改动悄悄覆盖了。悲观锁（先锁住再改）能防，但持有锁期间要阻塞别人，代价高。乐观锁换个思路：每条记录带一个版本号，更新时必须提交「我基于哪个版本改的」，版本不匹配就拒绝并让客户端重读重试。HTTP 的 `ETag` / `If-Match` 就是这套机制的标准实现。本文用 Python 写一个带版本号的存储 `VersionedStore`，演示 CAS（Compare-And-Swap）语义。

## 核心原理

- **`VersionedStore`** 内部保存 `key -> (version, value)`：
  - `get(key)`：不存在返回 `None`；存在返回 `{"version": n, "value": 深拷贝}`，调用方改返回值不会污染存储；
  - `put(key, value, expected_version=None)`：
    - `expected_version is None` 表示「创建新记录」：key 已存在则抛 `VersionConflict(key, expected=None, actual=当前版本)`，否则写入版本 1；
    - 带版本号表示「更新」：key 不存在或当前版本不等于 `expected_version` 都抛 `VersionConflict(key, expected, actual)`，匹配则写入并返回 `版本 + 1`；
    - 写入的值同样深拷贝。
  - `delete(key, expected_version)`：版本匹配才删除，否则抛 `VersionConflict`；
  - `keys()`：返回排序后的 key 列表。
- **`VersionConflict`** 是 `RuntimeError` 子类，携带 `key`、`expected`、`actual` 三个属性，消息格式 `version conflict for 'key': expected X, actual Y`。

## 完整可运行代码

保存为 `optimistic_lock.py`，要求 Python 3.11+，只使用标准库。测试覆盖创建返回版本 1、`get` 返回版本与值、缺失返回 `None`、`get` 返回深拷贝、匹配版本更新、过期版本更新报错且值不变、重复创建报错、更新不存在的 key 报错、匹配版本删除、过期版本删除报错、删除不存在报错、连续更新版本递增、冲突异常暴露 expected/actual、创建冲突的 actual 为当前版本、两个读者只有一个成功、冲突后重试成功、`keys` 排序、写入与读出都做深拷贝，以及标量值可存取，共 19 个用例。

~~~bash
python -m unittest -v optimistic_lock
~~~

完整代码如下：

~~~python
"""Optimistic concurrency control with per-record version numbers."""

from __future__ import annotations

import copy


class VersionConflict(RuntimeError):
    def __init__(self, key: str, expected: int | None, actual: int | None) -> None:
        self.key = key
        self.expected = expected
        self.actual = actual
        super().__init__(
            f"version conflict for {key!r}: expected {expected}, actual {actual}"
        )


class VersionedStore:
    def __init__(self) -> None:
        self._records: dict[str, tuple[int, object]] = {}

    def get(self, key: str) -> dict | None:
        record = self._records.get(key)
        if record is None:
            return None
        version, value = record
        return {"version": version, "value": copy.deepcopy(value)}

    def put(self, key: str, value, expected_version: int | None = None) -> int:
        record = self._records.get(key)
        actual = None if record is None else record[0]
        if expected_version is None:
            if record is not None:
                raise VersionConflict(key, None, actual)
            new_version = 1
        else:
            if record is None or actual != expected_version:
                raise VersionConflict(key, expected_version, actual)
            new_version = actual + 1
        self._records[key] = (new_version, copy.deepcopy(value))
        return new_version

    def delete(self, key: str, expected_version: int) -> None:
        record = self._records.get(key)
        actual = None if record is None else record[0]
        if record is None or actual != expected_version:
            raise VersionConflict(key, expected_version, actual)
        del self._records[key]

    def keys(self) -> list[str]:
        return sorted(self._records)


if __name__ == "__main__":
    import unittest

    class OptimisticLockTests(unittest.TestCase):
        def test_create_returns_version_one(self):
            store = VersionedStore()
            self.assertEqual(store.put("user:1", {"name": "alice"}), 1)

        def test_get_returns_version_and_value(self):
            store = VersionedStore()
            store.put("user:1", {"name": "alice"})
            record = store.get("user:1")
            self.assertEqual(record, {"version": 1, "value": {"name": "alice"}})

        def test_get_missing_returns_none(self):
            self.assertIsNone(VersionedStore().get("missing"))

        def test_get_returns_deep_copy(self):
            store = VersionedStore()
            store.put("cfg", {"nested": {"count": 1}})
            record = store.get("cfg")
            record["value"]["nested"]["count"] = 99
            self.assertEqual(store.get("cfg")["value"]["nested"]["count"], 1)

        def test_update_with_matching_version(self):
            store = VersionedStore()
            store.put("user:1", {"name": "alice"})
            self.assertEqual(store.put("user:1", {"name": "alice2"}, expected_version=1), 2)
            self.assertEqual(store.get("user:1")["value"]["name"], "alice2")

        def test_update_with_stale_version_raises(self):
            store = VersionedStore()
            store.put("user:1", {"name": "alice"})
            store.put("user:1", {"name": "bob"}, expected_version=1)
            with self.assertRaises(VersionConflict):
                store.put("user:1", {"name": "carol"}, expected_version=1)
            self.assertEqual(store.get("user:1")["value"]["name"], "bob")

        def test_create_existing_key_raises(self):
            store = VersionedStore()
            store.put("user:1", {"name": "alice"})
            with self.assertRaises(VersionConflict):
                store.put("user:1", {"name": "other"})

        def test_update_missing_key_raises(self):
            store = VersionedStore()
            with self.assertRaises(VersionConflict):
                store.put("ghost", {"x": 1}, expected_version=1)

        def test_delete_with_matching_version(self):
            store = VersionedStore()
            store.put("user:1", {"name": "alice"})
            store.delete("user:1", expected_version=1)
            self.assertIsNone(store.get("user:1"))

        def test_delete_with_stale_version_raises(self):
            store = VersionedStore()
            store.put("user:1", {"name": "alice"})
            store.put("user:1", {"name": "bob"}, expected_version=1)
            with self.assertRaises(VersionConflict):
                store.delete("user:1", expected_version=1)
            self.assertIsNotNone(store.get("user:1"))

        def test_delete_missing_key_raises(self):
            with self.assertRaises(VersionConflict):
                VersionedStore().delete("ghost", expected_version=1)

        def test_versions_increment_across_updates(self):
            store = VersionedStore()
            version = store.put("counter", 0)
            for expected in range(1, 6):
                self.assertEqual(version, expected)
                version = store.put("counter", expected, expected_version=expected)
            self.assertEqual(store.get("counter"), {"version": 6, "value": 5})

        def test_conflict_exposes_expected_and_actual(self):
            store = VersionedStore()
            store.put("doc", "v1")
            store.put("doc", "v2", expected_version=1)
            with self.assertRaises(VersionConflict) as ctx:
                store.put("doc", "v3", expected_version=1)
            error = ctx.exception
            self.assertEqual(error.key, "doc")
            self.assertEqual(error.expected, 1)
            self.assertEqual(error.actual, 2)
            self.assertIn("expected 1, actual 2", str(error))

        def test_conflict_on_create_reports_actual_version(self):
            store = VersionedStore()
            store.put("doc", "v1")
            store.put("doc", "v2", expected_version=1)
            with self.assertRaises(VersionConflict) as ctx:
                store.put("doc", "dup")
            self.assertIsNone(ctx.exception.expected)
            self.assertEqual(ctx.exception.actual, 2)

        def test_two_readers_one_wins(self):
            store = VersionedStore()
            store.put("doc", {"count": 0})
            first = store.get("doc")
            second = store.get("doc")
            store.put("doc", {"count": first["value"]["count"] + 1}, expected_version=first["version"])
            with self.assertRaises(VersionConflict):
                store.put("doc", {"count": second["value"]["count"] + 1}, expected_version=second["version"])
            self.assertEqual(store.get("doc")["value"]["count"], 1)

        def test_retry_after_conflict_succeeds(self):
            store = VersionedStore()
            store.put("doc", {"count": 0})
            store.put("doc", {"count": 1}, expected_version=1)
            current = store.get("doc")
            new_version = store.put("doc", {"count": current["value"]["count"] + 1}, expected_version=current["version"])
            self.assertEqual(new_version, 3)
            self.assertEqual(store.get("doc")["value"]["count"], 2)

        def test_keys_sorted(self):
            store = VersionedStore()
            store.put("b", 1)
            store.put("a", 2)
            self.assertEqual(store.keys(), ["a", "b"])

        def test_stored_value_is_deep_copied(self):
            store = VersionedStore()
            payload = {"tags": ["a"]}
            store.put("doc", payload)
            payload["tags"].append("b")
            self.assertEqual(store.get("doc")["value"], {"tags": ["a"]})

        def test_put_accepts_scalar_values(self):
            store = VersionedStore()
            store.put("flag", True)
            store.put("count", 0)
            store.put("count", 1, expected_version=1)
            self.assertEqual(store.get("flag")["value"], True)
            self.assertEqual(store.get("count"), {"version": 2, "value": 1})

    unittest.main()
~~~

## 工程思考

乐观锁适合**冲突不频繁**的场景：读多写少、客户端能接受重试。高冲突场景下 CAS 会反复失败，不如用数据库行锁或串行队列。真实系统里版本号可以放在 `version` 列、`updated_at` 时间戳或内容哈希里，更新语句写成 `UPDATE t SET value=?, version=version+1 WHERE id=? AND version=?`，检查受影响行数为 0 就抛冲突——和本文 `put` 的逻辑一一对应。

「冲突后重试」要注意：重试必须重新读取最新值再计算新值（不能拿旧值硬算），并且限制重试次数避免活锁。本文的单线程实现天然原子；多线程下需要给 `put`/`delete`/`get` 加锁，或者依赖数据库/Redis 的原子操作。注意 `expected_version=None` 同时表示「创建」与「未提供版本」，调用方要清楚语义；需要区分「不检查版本强制覆盖」时可以另加 `force=True` 参数。

## 升级方向

可以支持批量 CAS 事务、冲突重试辅助函数（读取-修改-写入循环带次数上限）、版本历史保留与回滚、基于内容哈希的版本号，以及接入 HTTP `ETag`/`If-Match` 的转换层。

## 参考资料

- [Wikipedia: Optimistic concurrency control](https://en.wikipedia.org/wiki/Optimistic_concurrency_control)
- [Wikipedia: Compare-and-swap](https://en.wikipedia.org/wiki/Compare-and-swap)
- [MDN Web Docs: If-Match header](https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/If-Match)
- [Python copy — Shallow and deep copy operations](https://docs.python.org/3/library/copy.html)
