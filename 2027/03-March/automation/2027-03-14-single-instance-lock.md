---
title: "定时任务防重入：原子锁文件、过期接管与令牌释放"
date: 2027-03-14
category: automation
tags: [automation, locking, cron, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 定时任务防重入：原子锁文件、过期接管与令牌释放

## 真实痛点

cron 每分钟拉起一次同步任务，某次因为下游变慢跑了 3 分钟，于是同时有三个实例在写同一张表。用「检查 PID 文件是否存在」来防重入有两个坑：检查与创建不是原子操作，两个实例可能同时看到「不存在」；进程崩溃后锁文件残留，任务从此永远被拒。用 `os.open(O_CREAT | O_EXCL)` 做原子创建，写入 PID、开始时间与随机令牌；超过 `stale_after` 的锁视为过期可以接管；释放时核对令牌，保证被接管的旧实例不会误删新持有者的锁。

## 核心原理

- **`SingleInstanceLock(path, stale_after=None)`**：`stale_after` 是过期秒数，`None` 表示永不过期。
- **`acquire(now)`**：已持有且文件还在直接返回 `True`；文件存在时先判断是否过期——`owner()` 读不出内容（损坏）视为过期，`now - started >= stale_after` 视为过期，否则返回 `False`；过期则删除旧文件，然后 `os.open(path, O_CREAT | O_EXCL | O_WRONLY)` 原子创建，写入 `pid`、`now`、`token`（`secrets.token_hex(8)`）三行，保存令牌并返回 `True`；并发竞争导致 `FileExistsError` 时返回 `False`。
- **`release()`**：未持有返回 `False`；读取文件第三行与自己的令牌比对，不一致（锁已被接管）就清空本地令牌并返回 `False`，一致才删除文件并返回 `True`。
- **`owner()`**：读取 PID 与开始时间，文件缺失或格式损坏返回 `None`。

## 完整可运行代码

保存为 `single_instance_lock.py`，要求 Python 3.11+，只使用标准库。测试覆盖获取后文件与 owner 信息、第二个实例被拒、同实例重复获取、释放后他人可获取、未持有释放返回 `False`、过期接管、未过期拒绝、`stale_after=None` 永不过期、损坏锁文件视为过期、旧实例不能释放新锁，以及文件缺失时 `owner()` 返回 `None`。

~~~bash
python -m unittest -v single_instance_lock
~~~

完整代码如下：

~~~python
"""用原子锁文件保证定时任务同一时刻只跑一个实例，支持过期接管与令牌校验释放。"""

import os
import secrets
from pathlib import Path


class SingleInstanceLock:
    def __init__(self, path, stale_after=None):
        self.path = Path(path)
        self.stale_after = stale_after
        self._token = None

    def acquire(self, now):
        if self._token is not None and self.path.exists():
            return True
        if self.path.exists():
            if not self._is_stale(now):
                return False
            try:
                self.path.unlink()
            except FileNotFoundError:
                pass
        token = secrets.token_hex(8)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(f"{os.getpid()}\n{now}\n{token}\n")
        self._token = token
        return True

    def _is_stale(self, now):
        if self.stale_after is None:
            return False
        info = self.owner()
        if info is None:
            return True
        return now - info["started"] >= self.stale_after

    def release(self):
        if self._token is None:
            return False
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError:
            self._token = None
            return False
        if len(lines) < 3 or lines[2] != self._token:
            self._token = None
            return False
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass
        self._token = None
        return True

    def owner(self):
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
            return {"pid": int(lines[0]), "started": int(lines[1])}
        except (OSError, IndexError, ValueError):
            return None


if __name__ == "__main__":
    import tempfile
    import unittest

    class SingleInstanceLockTest(unittest.TestCase):
        def setUp(self):
            self.tempdir = tempfile.TemporaryDirectory()
            self.path = Path(self.tempdir.name) / "task.lock"

        def tearDown(self):
            self.tempdir.cleanup()

        def test_acquire_creates_lock_file(self):
            lock = SingleInstanceLock(self.path)
            self.assertTrue(lock.acquire(0))
            self.assertTrue(self.path.exists())
            self.assertEqual(lock.owner()["started"], 0)

        def test_second_instance_rejected(self):
            first = SingleInstanceLock(self.path)
            second = SingleInstanceLock(self.path)
            self.assertTrue(first.acquire(0))
            self.assertFalse(second.acquire(1))

        def test_same_instance_reacquire_succeeds(self):
            lock = SingleInstanceLock(self.path)
            self.assertTrue(lock.acquire(0))
            self.assertTrue(lock.acquire(5))

        def test_release_allows_other_instance(self):
            first = SingleInstanceLock(self.path)
            second = SingleInstanceLock(self.path)
            first.acquire(0)
            self.assertTrue(first.release())
            self.assertTrue(second.acquire(1))

        def test_release_without_acquire_returns_false(self):
            self.assertFalse(SingleInstanceLock(self.path).release())

        def test_stale_lock_can_be_taken_over(self):
            first = SingleInstanceLock(self.path)
            second = SingleInstanceLock(self.path, stale_after=60)
            first.acquire(0)
            self.assertTrue(second.acquire(100))
            self.assertEqual(second.owner()["started"], 100)

        def test_fresh_lock_is_not_stale(self):
            first = SingleInstanceLock(self.path)
            second = SingleInstanceLock(self.path, stale_after=60)
            first.acquire(0)
            self.assertFalse(second.acquire(50))

        def test_no_stale_after_means_never_expires(self):
            first = SingleInstanceLock(self.path)
            second = SingleInstanceLock(self.path)
            first.acquire(0)
            self.assertFalse(second.acquire(10**9))

        def test_corrupt_lock_file_is_stale(self):
            self.path.write_text("garbage\n", encoding="utf-8")
            lock = SingleInstanceLock(self.path, stale_after=60)
            self.assertTrue(lock.acquire(10))
            self.assertEqual(lock.owner()["started"], 10)

        def test_old_instance_cannot_release_new_lock(self):
            first = SingleInstanceLock(self.path)
            second = SingleInstanceLock(self.path, stale_after=60)
            first.acquire(0)
            self.assertTrue(second.acquire(100))
            self.assertFalse(first.release())
            self.assertTrue(self.path.exists())
            self.assertEqual(second.owner()["started"], 100)

        def test_owner_none_when_file_missing(self):
            self.assertIsNone(SingleInstanceLock(self.path).owner())

    unittest.main()
~~~

## 工程思考

`O_CREAT | O_EXCL` 在本地文件系统上是原子的，但放到 NFS 等网络文件系统上不保证，跨机器互斥应该用 Redis `SET NX PX`、etcd 租约或数据库锁。锁文件放在临时目录（`tempfile.gettempdir()`）会在重启后清空，放在固定数据目录则要配 `stale_after` 防止残留锁永久阻塞；`stale_after` 要大于任务的最长预期运行时间，否则正常跑着的任务会被误接管。时间用整数秒传入便于测试，生产里用 `time.time()`。

令牌校验解决了「旧实例醒来后释放新锁」的问题：A 卡住超过过期时间，B 接管，A 恢复后调用 `release()` 发现令牌不匹配，不会删掉 B 的锁——但它自己的任务逻辑可能还在跑，所以任务本身也应该在关键步骤检查自己是否仍持有锁。

## 升级方向

可以加自动心跳续期、PID 存活检查（同机时 `os.kill(pid, 0)`）、任务级超时中断、基于 `fcntl.flock` 的自动释放版本，以及锁等待与重试。

## 参考资料

- [Python os — Miscellaneous operating system interfaces](https://docs.python.org/3/library/os.html)
- [Python secrets — Generate secure random numbers for managing secrets](https://docs.python.org/3/library/secrets.html)
- [Python tempfile — Temporary file and directory creation](https://docs.python.org/3/library/tempfile.html)
- [flock(2) — Linux manual page](https://man7.org/linux/man-pages/man2/flock.2.html)
- [crontab(5) — Linux manual page](https://man7.org/linux/man-pages/man5/crontab.5.html)
