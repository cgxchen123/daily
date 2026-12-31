---
title: "缓存别把对象锁死在内存里：用 WeakValueDictionary 做自动回收的缓存"
date: 2027-01-10
category: python
tags: [python, weakref, 缓存, 内存]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 缓存别把对象锁死在内存里：用 WeakValueDictionary 做自动回收的缓存

## 真实痛点

为了少重复解析，代码里常写一个字典缓存：`cache[key] = parsed_document`。字典持有强引用，只要缓存还在，这些对象就永远不会被回收——跑得越久内存越大，最后 OOM。`functools.lru_cache` 有容量上限能缓解，但被淘汰之前对象还是被锁着。如果缓存的对象本来就被别处长期持有（比如文档对象、连接包装对象），其实可以让缓存“跟着对象走”：对象活着缓存命中，对象没人用了缓存自动消失。这就是 `weakref.WeakValueDictionary` 的用途。

## 核心原理

- **弱引用不增加引用计数**：`WeakValueDictionary` 存的是值的弱引用，对象没有其他强引用时会被回收，对应条目自动从字典消失。
- **`WeakCache(factory)`**：用工厂函数按 key 创建对象。`get(key)` 先查弱字典，命中直接返回；未命中调用 `factory(key)` 创建、写入弱字典并返回。`clear()` 清空，`__contains__` 与 `__len__` 只统计仍存活的对象。
- **命中依赖强引用**：调用方还持有对象时，弱缓存命中返回同一实例；调用方释放后对象被回收，下一次 `get` 会重新创建。测试用工厂调用次数和实例序号验证“同一实例”与“重建”。
- **值必须支持弱引用**：自定义类默认支持；`int`、`str`、`list`、`dict` 等内置类型不支持，写入时会抛 `TypeError`。
- **回收时机**：CPython 靠引用计数立即回收；其他实现要等垃圾回收器，所以测试里显式 `gc.collect()`，代码里不要假设 `del` 之后马上消失。

## 完整可运行代码

保存为 `weak_cache.py`，要求 Python 3.11+，只使用标准库。测试覆盖首次创建与缓存命中、无强引用时自动消失、释放后重新创建、强引用保活、包含判断与计数、过期 key 不在包含里、多 key 独立、`weakref.finalize` 回收回调、不可弱引用值报 `TypeError`，以及 `clear()` 清空。

~~~bash
python -m unittest -v weak_cache
~~~

完整代码如下：

~~~python
"""弱引用缓存：对象没有强引用时自动从缓存消失。"""

import weakref


class WeakCache:
    def __init__(self, factory):
        self._factory = factory
        self._cache = weakref.WeakValueDictionary()

    def get(self, key):
        obj = self._cache.get(key)
        if obj is None:
            obj = self._factory(key)
            self._cache[key] = obj
        return obj

    def clear(self):
        self._cache.clear()

    def __contains__(self, key):
        return key in self._cache

    def __len__(self):
        return len(self._cache)


if __name__ == "__main__":
    import gc
    import unittest

    class Payload:
        next_serial = 0

        def __init__(self, key):
            Payload.next_serial += 1
            self.serial = Payload.next_serial
            self.key = key

    class CountingFactory:
        def __init__(self):
            self.calls = []

        def __call__(self, key):
            self.calls.append(key)
            return Payload(key)

    class WeakCacheTest(unittest.TestCase):
        def test_get_creates_and_caches(self):
            factory = CountingFactory()
            cache = WeakCache(factory)
            first = cache.get("a")
            second = cache.get("a")
            self.assertIs(first, second)
            self.assertEqual(factory.calls, ["a"])

        def test_object_released_when_no_strong_refs(self):
            cache = WeakCache(CountingFactory())
            obj = cache.get("a")
            del obj
            gc.collect()
            self.assertEqual(len(cache), 0)

        def test_next_get_creates_new_instance(self):
            factory = CountingFactory()
            cache = WeakCache(factory)
            first = cache.get("a")
            first_serial = first.serial
            del first
            gc.collect()
            second = cache.get("a")
            self.assertEqual(factory.calls, ["a", "a"])
            self.assertNotEqual(second.serial, first_serial)

        def test_strong_reference_keeps_entry_alive(self):
            cache = WeakCache(CountingFactory())
            obj = cache.get("a")
            gc.collect()
            self.assertEqual(len(cache), 1)
            self.assertIs(cache.get("a"), obj)

        def test_contains_and_len(self):
            cache = WeakCache(CountingFactory())
            obj = cache.get("a")
            self.assertIn("a", cache)
            self.assertNotIn("b", cache)
            self.assertEqual(len(cache), 1)
            self.assertEqual(obj.key, "a")

        def test_expired_key_not_in_contains(self):
            cache = WeakCache(CountingFactory())
            obj = cache.get("a")
            del obj
            gc.collect()
            self.assertNotIn("a", cache)

        def test_multiple_keys_independent(self):
            cache = WeakCache(CountingFactory())
            a = cache.get("a")
            b = cache.get("b")
            self.assertEqual(len(cache), 2)
            del a
            gc.collect()
            self.assertEqual(len(cache), 1)
            self.assertIn("b", cache)
            self.assertEqual(b.key, "b")

        def test_finalize_callback_runs_on_collection(self):
            events = []
            cache = WeakCache(CountingFactory())
            obj = cache.get("a")
            weakref.finalize(obj, events.append, "collected")
            del obj
            gc.collect()
            self.assertEqual(events, ["collected"])
            self.assertEqual(len(cache), 0)

        def test_non_weakrefable_value_raises(self):
            cache = WeakCache(lambda key: 42)
            with self.assertRaises(TypeError):
                cache.get("a")

        def test_clear_removes_all_entries(self):
            cache = WeakCache(CountingFactory())
            a = cache.get("a")
            b = cache.get("b")
            self.assertEqual(len(cache), 2)
            cache.clear()
            self.assertEqual(len(cache), 0)
            self.assertNotIn("a", cache)
            self.assertEqual((a.key, b.key), ("a", "b"))

    unittest.main()
~~~

## 工程思考

弱缓存适合“对象本来就被别处长期持有”的场景：比如给文档对象缓存解析后的语法树、给连接对象缓存编译好的语句、给模型对象缓存配置。调用方一直拿着文档对象，缓存就命中；文档关闭释放后，缓存条目自动消失，不会拖住内存。反过来，如果每次都是 `cache.get(key).value` 这种立刻用完的写法，对象在表达式结束后就没有强引用了，下次 `get` 又要重建，命中率会很低——这种场景应该用有容量上限的强缓存（比如 `lru_cache` 或 TTL 缓存）。

几个边界要注意：弱字典不是线程安全的，多线程共享要自己加锁；值必须是可弱引用的对象，内置的 `str`、`int`、`list`、`dict` 不行，需要包一层自定义类或换别的缓存方案；对象回收的时机依赖 Python 实现，不能把它当资源释放的保证——要确定性地关闭文件或连接，还是用 `with` 和 `weakref.finalize` 显式管理。

## 升级方向

可以加线程锁与容量上限、统计命中与重建次数、用 `weakref.finalize` 在对象回收时关闭资源并写日志，或者把弱缓存与 `lru_cache` 组合成“弱引用值 + LRU 淘汰”的两层缓存。

## 参考资料

- [Python weakref](https://docs.python.org/3/library/weakref.html)
- [Python WeakValueDictionary](https://docs.python.org/3/library/weakref.html#weakref.WeakValueDictionary)
- [PEP 205: Weak References](https://peps.python.org/pep-0205/)
- [Python gc](https://docs.python.org/3/library/gc.html)
