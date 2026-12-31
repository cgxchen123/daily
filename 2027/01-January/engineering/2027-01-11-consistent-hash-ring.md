---
title: "缓存节点增减别全量迁移：用一致性哈希环与虚拟节点分散键"
date: 2027-01-11
category: engineering
tags: [engineering, consistent-hashing, 分布式, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 缓存节点增减别全量迁移：用一致性哈希环与虚拟节点分散键

## 真实痛点

三台缓存服务器，用 `hash(key) % 3` 决定 key 落在哪台。某天加了一台变成 `% 4`，几乎每个 key 都换了位置——缓存大面积失效，请求全打到数据库。节点故障下线时同样如此。问题在于取模映射对节点数量太敏感：节点数变一下，整个映射全乱。一致性哈希把节点和 key 都映射到一个环上，key 顺时针找最近的节点；增加或移除一个节点，只影响环上相邻区间的那部分 key，迁移量大约只有 `1/N`。

## 核心原理

- **哈希环**：`_hash(text)` 用 SHA-256 取前 4 字节转成整数作为环上位置；节点和 key 用同一个哈希函数映射到 `[0, 2^32)` 的环上。
- **虚拟节点**：每个物理节点在环上放 `replicas` 个位置（`_node_keys()` 用 `node#i` 生成），避免物理节点少时环上分布不均；`replicas` 越大分布越均匀。
- **`add_node()` / `remove_node()`**：把节点的虚拟位置插入或移出 `_sorted_keys` 有序列表，`_ring` 记录位置到节点的映射；重复添加同一个节点是幂等的。
- **`get_node(key)`**：用 `bisect_left` 在有序位置列表里找到第一个大于等于 key 位置的点，越过末尾则回到环头；环为空抛 `ValueError`。
- **`nodes()`**：返回当前环上的节点名，排序去重，方便核对状态。

## 完整可运行代码

保存为 `consistent_hash.py`，要求 Python 3.11+，只使用标准库。测试覆盖同一 key 稳定映射、键分布到多个节点、加节点只迁移少量键且都迁到新节点、移除节点只迁移原本属于它的键、空环报错、加回与移除恢复原映射、节点列表排序去重、移除未知节点无副作用、重复添加幂等，以及相同配置的两个环结果一致。

~~~bash
python -m unittest -v consistent_hash
~~~

完整代码如下：

~~~python
"""一致性哈希：节点增减时尽量少迁移键。"""

import bisect
import hashlib


class ConsistentHashRing:
    def __init__(self, nodes=(), replicas=100):
        self._replicas = replicas
        self._ring = {}
        self._sorted_keys = []
        for node in nodes:
            self.add_node(node)

    def _hash(self, key: str) -> int:
        digest = hashlib.sha256(key.encode("utf-8")).digest()
        return int.from_bytes(digest[:4], "big")

    def _node_keys(self, node: str):
        return [self._hash(f"{node}#{i}") for i in range(self._replicas)]

    def add_node(self, node: str):
        for position in self._node_keys(node):
            if position in self._ring:
                continue
            self._ring[position] = node
            bisect.insort(self._sorted_keys, position)

    def remove_node(self, node: str):
        for position in self._node_keys(node):
            if self._ring.get(position) == node:
                del self._ring[position]
                index = bisect.bisect_left(self._sorted_keys, position)
                if index < len(self._sorted_keys) and self._sorted_keys[index] == position:
                    del self._sorted_keys[index]

    def get_node(self, key: str):
        if not self._sorted_keys:
            raise ValueError("hash ring is empty")
        position = self._hash(key)
        index = bisect.bisect_left(self._sorted_keys, position)
        if index == len(self._sorted_keys):
            index = 0
        return self._ring[self._sorted_keys[index]]

    def nodes(self):
        return sorted(set(self._ring.values()))


if __name__ == "__main__":
    import unittest

    KEYS = [f"key-{i}" for i in range(500)]

    class ConsistentHashTest(unittest.TestCase):
        def test_same_key_maps_to_same_node(self):
            ring = ConsistentHashRing(["a", "b", "c"], replicas=100)
            first = ring.get_node("user-1")
            for _ in range(5):
                self.assertEqual(ring.get_node("user-1"), first)

        def test_key_distributed_across_nodes(self):
            ring = ConsistentHashRing(["a", "b", "c"], replicas=100)
            mapped = {ring.get_node(key) for key in KEYS}
            self.assertGreaterEqual(len(mapped), 2)
            self.assertTrue(mapped <= {"a", "b", "c"})

        def test_add_node_moves_minimal_keys(self):
            ring = ConsistentHashRing(["a", "b", "c"], replicas=100)
            before = {key: ring.get_node(key) for key in KEYS}
            ring.add_node("d")
            after = {key: ring.get_node(key) for key in KEYS}
            moved = [key for key in KEYS if before[key] != after[key]]
            self.assertGreater(len(moved), 0)
            self.assertLess(len(moved), len(KEYS) * 0.5)
            self.assertTrue(all(after[key] == "d" for key in moved))

        def test_remove_node_remaps_only_its_keys(self):
            ring = ConsistentHashRing(["a", "b", "c"], replicas=100)
            before = {key: ring.get_node(key) for key in KEYS}
            self.assertTrue(any(node == "b" for node in before.values()))
            ring.remove_node("b")
            after = {key: ring.get_node(key) for key in KEYS}
            for key in KEYS:
                if before[key] != "b":
                    self.assertEqual(after[key], before[key])
                else:
                    self.assertIn(after[key], {"a", "c"})

        def test_empty_ring_raises(self):
            ring = ConsistentHashRing()
            with self.assertRaises(ValueError):
                ring.get_node("key")

        def test_add_and_remove_restores_mapping(self):
            ring = ConsistentHashRing(["a", "b", "c"], replicas=50)
            before = {key: ring.get_node(key) for key in KEYS}
            ring.add_node("d")
            ring.remove_node("d")
            after = {key: ring.get_node(key) for key in KEYS}
            self.assertEqual(before, after)

        def test_nodes_list_sorted_unique(self):
            ring = ConsistentHashRing(["c", "a", "b"], replicas=10)
            self.assertEqual(ring.nodes(), ["a", "b", "c"])

        def test_remove_unknown_node_no_effect(self):
            ring = ConsistentHashRing(["a", "b"], replicas=20)
            before = {key: ring.get_node(key) for key in KEYS}
            ring.remove_node("missing")
            after = {key: ring.get_node(key) for key in KEYS}
            self.assertEqual(before, after)
            self.assertEqual(ring.nodes(), ["a", "b"])

        def test_duplicate_add_node_is_idempotent(self):
            ring = ConsistentHashRing(["a", "b"], replicas=20)
            before = {key: ring.get_node(key) for key in KEYS}
            ring.add_node("a")
            after = {key: ring.get_node(key) for key in KEYS}
            self.assertEqual(before, after)
            self.assertEqual(ring.nodes(), ["a", "b"])

        def test_two_rings_with_same_nodes_agree(self):
            first = ConsistentHashRing(["a", "b", "c"], replicas=100)
            second = ConsistentHashRing(["a", "b", "c"], replicas=100)
            for key in KEYS[:50]:
                self.assertEqual(first.get_node(key), second.get_node(key))

    unittest.main()
~~~

## 工程思考

虚拟节点数量决定分布均匀度：只给每个节点放 1 个位置，三四个节点时环上区间很可能一大一小，某个节点承担一半以上流量；放到 100 个以上虚拟位置后，每个节点大致承担 `1/N` 的键。测试里 500 个键加一个节点后迁移比例明显低于 50%，理论期望是 25%，迁移的键全部落到新节点，这正是“只影响相邻区间”的体现。

多客户端场景下，所有客户端必须用同一种哈希函数和同样的 `replicas` 配置，否则同一个 key 在不同客户端眼里会落到不同节点。本文是简化版：只取单个节点、没有副本（真实系统通常沿环顺时针取多个不同节点存副本）、没有节点权重（可以用虚拟节点数量模拟权重）和迁移流程。生产中如果不想自己维护环，很多客户端库（如各类 Redis 分片客户端）已经内置一致性哈希；如果只是做缓存分片、能接受少量迁移，也可以了解 rendezvous hashing 等替代方案。

## 升级方向

可以按节点权重配置不同的 `replicas` 数量、为每个 key 返回顺时针的前 N 个不同节点作为副本位置、换用 `blake2b` 或与现有客户端一致的哈希函数、输出迁移键清单用于预热缓存，以及监控每个节点承载的键比例。

## 参考资料

- [Wikipedia: Consistent hashing](https://en.wikipedia.org/wiki/Consistent_hashing)
- [Amazon Dynamo paper](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf)
- [Python bisect](https://docs.python.org/3/library/bisect.html)
- [Python hashlib](https://docs.python.org/3/library/hashlib.html)
