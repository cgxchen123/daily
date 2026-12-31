---
title: "带过期时间的租约锁：获取、续约与抢占"
date: 2027-03-10
category: engineering
tags: [engineering, lock, lease, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 带过期时间的租约锁：获取、续约与抢占

## 真实痛点

进程 A 拿到一把锁后崩溃了，锁没释放，整个任务队列就永久卡住。解决办法是给锁加过期时间（租约，lease）：持有者在租约有效期内独占，过期后别人可以抢占；任务没做完就定期续约。听起来简单，边界却很多：到期那一刻算不算过期？过期的持有者还能续约吗？释放时租约已经过期，该返回成功还是失败？写一个显式传入「当前时间」的租约锁，把每个边界都固定下来并写进测试。

## 核心原理

- **`LeaseLock(ttl)`**：`ttl` 必须为正数，否则抛 `LeaseError`；内部记录 `_owner` 与 `_expires_at`。
- **`acquire(owner, now)`**：owner 不能为空；如果当前有持有者且 `now < expires_at`，返回 `False`（同一持有者也不能重入，续约请用 `renew`）；否则写入新持有者并把过期时间设为 `now + ttl`，返回 `True`——包括租约过期后的抢占。
- **`renew(owner, now)`**：只有当前持有者、且 `now < expires_at` 时才能续约，把过期时间延长到 `now + ttl` 并返回 `True`；过期后不能「复活」，非持有者也不能续约。
- **`release(owner, now)`**：只有持有者能释放，释放后清空持有者与过期时间；如果释放时租约已经过期，仍然清空状态但返回 `False`——说明这次释放没有意义，锁可能已被别人抢走。
- **`holder(now)` / `expires_at()`**：查询当前有效持有者（过期返回 `None`）与过期时间戳。所有时间都是调用方传入的整数，方便测试也避免时区问题。

## 完整可运行代码

保存为 `lease_lock.py`，要求 Python 3.11+，只使用标准库。测试覆盖非法 ttl、空 owner、首次获取、有效期内他人被拒、同持有者不能重入、过期抢占、到期时刻即过期、续约延长、非持有者续约失败、过期后续约失败、释放、非持有者释放失败、过期后释放返回 `False`、过期后 `holder` 为 `None`，以及 `expires_at` 随获取与续约变化。

~~~bash
python -m unittest -v lease_lock
~~~

完整代码如下：

~~~python
"""带过期时间的租约锁：获取、续约、释放与过期抢占。"""


class LeaseError(ValueError):
    """租约操作不合法。"""


class LeaseLock:
    def __init__(self, ttl):
        if ttl <= 0:
            raise LeaseError("ttl must be positive")
        self.ttl = ttl
        self._owner = None
        self._expires_at = None

    def acquire(self, owner, now):
        if not owner:
            raise LeaseError("owner must be non-empty")
        if self._owner is not None and now < self._expires_at:
            return False
        self._owner = owner
        self._expires_at = now + self.ttl
        return True

    def renew(self, owner, now):
        if self._owner != owner:
            return False
        if now >= self._expires_at:
            return False
        self._expires_at = now + self.ttl
        return True

    def release(self, owner, now):
        if self._owner != owner:
            return False
        expired = now >= self._expires_at
        self._owner = None
        self._expires_at = None
        return not expired

    def holder(self, now):
        if self._owner is None or now >= self._expires_at:
            return None
        return self._owner

    def expires_at(self):
        return self._expires_at


if __name__ == "__main__":
    import unittest

    class LeaseLockTest(unittest.TestCase):
        def test_invalid_ttl_raises(self):
            with self.assertRaises(LeaseError):
                LeaseLock(0)
            with self.assertRaises(LeaseError):
                LeaseLock(-5)

        def test_empty_owner_raises(self):
            with self.assertRaises(LeaseError):
                LeaseLock(10).acquire("", 0)

        def test_first_acquire_succeeds(self):
            lock = LeaseLock(10)
            self.assertTrue(lock.acquire("a", 0))
            self.assertEqual(lock.holder(0), "a")

        def test_second_owner_rejected_while_active(self):
            lock = LeaseLock(10)
            lock.acquire("a", 0)
            self.assertFalse(lock.acquire("b", 5))
            self.assertEqual(lock.holder(5), "a")

        def test_same_owner_cannot_reacquire_while_active(self):
            lock = LeaseLock(10)
            lock.acquire("a", 0)
            self.assertFalse(lock.acquire("a", 5))

        def test_expired_lease_can_be_taken_over(self):
            lock = LeaseLock(10)
            lock.acquire("a", 0)
            self.assertTrue(lock.acquire("b", 11))
            self.assertEqual(lock.holder(11), "b")

        def test_exact_expiry_is_expired(self):
            lock = LeaseLock(10)
            lock.acquire("a", 0)
            self.assertIsNone(lock.holder(10))
            self.assertTrue(lock.acquire("b", 10))

        def test_renew_extends_expiry(self):
            lock = LeaseLock(10)
            lock.acquire("a", 0)
            self.assertTrue(lock.renew("a", 8))
            self.assertEqual(lock.expires_at(), 18)
            self.assertEqual(lock.holder(17), "a")

        def test_renew_by_non_owner_fails(self):
            lock = LeaseLock(10)
            lock.acquire("a", 0)
            self.assertFalse(lock.renew("b", 5))
            self.assertEqual(lock.expires_at(), 10)

        def test_renew_after_expiry_fails(self):
            lock = LeaseLock(10)
            lock.acquire("a", 0)
            self.assertFalse(lock.renew("a", 10))

        def test_release_frees_lock(self):
            lock = LeaseLock(10)
            lock.acquire("a", 0)
            self.assertTrue(lock.release("a", 5))
            self.assertIsNone(lock.holder(5))
            self.assertTrue(lock.acquire("b", 5))

        def test_release_by_non_owner_fails(self):
            lock = LeaseLock(10)
            lock.acquire("a", 0)
            self.assertFalse(lock.release("b", 5))
            self.assertEqual(lock.holder(5), "a")

        def test_release_after_expiry_returns_false(self):
            lock = LeaseLock(10)
            lock.acquire("a", 0)
            self.assertFalse(lock.release("a", 10))
            self.assertIsNone(lock.holder(10))

        def test_holder_none_when_expired(self):
            lock = LeaseLock(10)
            lock.acquire("a", 0)
            self.assertIsNone(lock.holder(10))

        def test_expires_at_tracks_acquire_and_renew(self):
            lock = LeaseLock(10)
            self.assertIsNone(lock.expires_at())
            lock.acquire("a", 3)
            self.assertEqual(lock.expires_at(), 13)
            lock.renew("a", 10)
            self.assertEqual(lock.expires_at(), 20)

    unittest.main()
~~~

## 工程思考

单机内存里的租约锁解决不了分布式场景的「暂停进程」问题：持有者 GC 停顿超过 TTL，锁被 B 抢走，A 恢复后以为自己还持有锁，继续写共享资源。生产里的分布式锁要配 **fencing token**——每次获取锁拿到一个单调递增的编号，写资源时带上编号，存储端拒绝比已见过的编号更小的请求（Kleppmann 的文章把这个问题讲得很清楚）。本实现里的 `expires_at` 可以作为类似思路的起点：把「租约版本号」也加进去，就能拒绝过期持有者的写入。

另一个细节是 `release` 在过期时返回 `False`：调用方应该把这当成「我的锁可能已经被别人拿走」的信号，而不是成功。续约要留出足够的提前量（比如 TTL 的 1/3），避免网络延迟导致刚续约就过期。

## 升级方向

可以加 fencing token 版本号、自动续约的守护线程、可注入时钟、Redis/etcd 后端，以及锁等待队列。

## 参考资料

- [Martin Kleppmann: How to do distributed locking](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html)
- [Redis: SET command (NX / PX options)](https://redis.io/docs/latest/commands/set/)
- [USENIX OSDI '06: The Chubby lock service for loosely-coupled distributed systems](https://www.usenix.org/conference/osdi-06/chubby-lock-service-loosely-coupled-distributed-systems)
- [Python time — Time access and conversions](https://docs.python.org/3/library/time.html)
