---
title: "批处理别先转成 list：用 itertools.batched 与 islice 惰性分块"
date: 2027-01-18
category: python
tags: [python, itertools, 批处理, 惰性求值]
difficulty: beginner
reading_time: 7
python_version: "3.12+"
dependencies: []
series: "Daily-Tech-Share"
---

# 批处理别先转成 list：用 itertools.batched 与 islice 惰性分块

## 真实痛点

批量调用接口或写数据库时，常见写法是 `[items[i:i + 100] for i in range(0, len(items), 100)]`：先把所有数据塞进列表，再切片分组。数据来自文件或生成器时，这个写法根本用不了（没有 `len` 和切片）；数据量大时，先物化整个列表再分块，内存直接翻倍。分块本身可以惰性进行：读一块、处理一块、再读下一块。Python 3.12 起标准库有 `itertools.batched`，旧版本用 `islice` 循环几行就能实现同样的效果。

## 核心原理

- **`chunked(iterable, size)`**：生成器函数。`size <= 0` 抛 `ValueError`；用 `iter(iterable)` 拿到迭代器，循环调用 `tuple(islice(iterator, size))` 取下一块，空元组表示迭代结束，否则产出这一块。
- **惰性**：每次 `next()` 只消费一块的数据——测试里用计数生成器验证取第一块只消费了 2 个元素；配合 `itertools.count()` 这种无限迭代器，用 `islice(chunked(...), 2)` 也能只取前两块。
- **任意可迭代对象**：列表、生成器、字符串都能分块，不要求支持切片或 `len`；最后一块不足 `size` 也会照常产出，不会丢尾部数据。
- **标准库对照**：Python 3.12 的 `itertools.batched(iterable, n)` 行为与 `chunked` 一致，返回元组；测试在 3.12+ 上直接对比两者的输出，旧版本用 `skipUnless` 跳过这一项。

## 完整可运行代码

保存为 `batched_chunks.py`，要求 Python 3.12+（`chunked` 本身 3.11 也能跑，3.12 才能对照 `itertools.batched`），只使用标准库。测试覆盖基本分块、整除、块大于输入、空输入、生成器、非法 size、字符串、无限迭代器惰性取块、只消费一块，以及 3.12+ 与 `itertools.batched` 结果一致。

~~~bash
python -m unittest -v batched_chunks
~~~

完整代码如下：

~~~python
"""可迭代对象分块：手写 chunked 与标准库 itertools.batched 对照。"""

import itertools
from itertools import islice


def chunked(iterable, size):
    if size <= 0:
        raise ValueError("size must be positive")
    iterator = iter(iterable)
    while True:
        chunk = tuple(islice(iterator, size))
        if not chunk:
            return
        yield chunk


if __name__ == "__main__":
    import sys
    import unittest

    class BatchedChunksTest(unittest.TestCase):
        def test_chunked_basic(self):
            self.assertEqual(list(chunked([1, 2, 3, 4, 5], 2)), [(1, 2), (3, 4), (5,)])

        def test_chunked_exact_multiple(self):
            self.assertEqual(list(chunked([1, 2, 3, 4], 2)), [(1, 2), (3, 4)])

        def test_chunked_larger_than_input(self):
            self.assertEqual(list(chunked([1, 2], 10)), [(1, 2)])

        def test_chunked_empty_iterable(self):
            self.assertEqual(list(chunked([], 3)), [])

        def test_chunked_works_on_generators(self):
            self.assertEqual(
                list(chunked((x for x in range(5)), 2)), [(0, 1), (2, 3), (4,)]
            )

        def test_chunked_invalid_size(self):
            with self.assertRaises(ValueError):
                list(chunked([1], 0))
            with self.assertRaises(ValueError):
                list(chunked([1], -2))

        def test_chunked_strings(self):
            self.assertEqual(
                list(chunked("abcdef", 4)), [("a", "b", "c", "d"), ("e", "f")]
            )

        def test_chunked_is_lazy(self):
            self.assertEqual(
                list(islice(chunked(itertools.count(), 3), 2)), [(0, 1, 2), (3, 4, 5)]
            )

        def test_chunked_consumes_only_one_chunk(self):
            consumed = []

            def source():
                for value in range(10):
                    consumed.append(value)
                    yield value

            iterator = chunked(source(), 2)
            self.assertEqual(next(iterator), (0, 1))
            self.assertEqual(consumed, [0, 1])

        @unittest.skipUnless(sys.version_info >= (3, 12), "itertools.batched needs 3.12+")
        def test_matches_itertools_batched(self):
            data = list(range(7))
            self.assertEqual(list(chunked(data, 3)), list(itertools.batched(data, 3)))

    unittest.main()
~~~

## 工程思考

Python 3.12 及以上直接用 `itertools.batched(iterable, n)` 就行，不需要自己写；Python 3.13 还给 `batched` 加了 `strict` 参数，要求最后一块必须正好是 `n` 个，否则抛错，适合“输入长度必须整除”的场景。3.11 及以下没有 `batched`，就用这里的 `chunked`，逻辑与标准库一致。

一个小细节：`chunked` 是生成器函数，`size <= 0` 的 `ValueError` 要等到第一次迭代才会抛出，而不是调用 `chunked(items, 0)` 的瞬间。如果调用方希望立刻失败，把校验放到生成器外面（返回内层生成器），或者在调用前先检查参数。分块后常见的下一步是批量处理——配合有界线程池或逐批提交事务，就能在内存可控的前提下把大批量任务跑完。

## 升级方向

可以支持 `strict` 模式检查尾部完整性、给每块附带序号与偏移量用于断点续跑、结合有界并发逐块处理，以及在旧版本里提供 `batched` 的兼容导入。

## 参考资料

- [Python itertools.batched](https://docs.python.org/3/library/itertools.html#itertools.batched)
- [Python itertools.islice](https://docs.python.org/3/library/itertools.html#itertools.islice)
- [Python itertools recipes](https://docs.python.org/3/library/itertools.html#itertools-recipes)
- [What's New In Python 3.12](https://docs.python.org/3/whatsnew/3.12.html)
