---
title: "离线协作不是传文件：用最小 CRDT 看懂多端状态合并"
date: 2026-11-01
category: trends
tags: [local-first, crdt, offline-first, distributed-systems, python]
difficulty: intermediate
reading_time: 9
python_version: "3.10+"
dependencies: []
series: "Local-first 与分布式数据实践"
---

> 补档说明：本文归档日期为 2026-11-01；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

# 离线协作不是传文件：用最小 CRDT 看懂多端状态合并

## 真实痛点

手机记事、桌面待办和现场采集工具越来越希望“断网也能继续用”：设备 A 在地铁里新增一条记录，设备 B 在实验室修改另一条记录；两台设备重新联网后，应用需要把双方离线期间的改动合并起来。

最简单的做法是让两端各自保存一个 JSON 文件，恢复网络后把文件上传到服务器，再用“最后写入者覆盖”解决冲突。问题在于：如果两端都从旧版本开始修改，后上传的文件可能把先上传的改动整个覆盖；如果直接按时间戳选新值，设备时钟偏差也会影响结果。把所有写入都交给中心服务器串行处理可以简化冲突，却会让离线写入受网络状态约束。

Local-first 的核心不是“不要服务器”，而是让本地数据在断网时仍可读取和修改，网络恢复后再同步；数据控制权、长期可访问性和协作能力也需要一起考虑。Ink & Switch 在 2019 年提出的 local-first 原则把离线工作、多设备、协作、隐私和用户控制放在同一组设计目标中。CRDT 是实现某些协作数据结构的一条技术路线，但不是所有 local-first 应用都必须使用 CRDT。

## 核心原理

先看最简单的状态型 CRDT：Grow-only Set（G-Set，只增集合）。每台设备维护一个集合，只允许添加元素；收到另一台设备的完整状态后，用集合并集进行合并：

- **交换律**：A ∪ B = B ∪ A，先收到谁都一样。
- **结合律**：(A ∪ B) ∪ C = A ∪ (B ∪ C)，分批合并与一次合并结果一致。
- **幂等律**：A ∪ A = A，重复收到同一份状态不会重复产生效果。

为什么并集能成立？因为每次 add 只会让集合增加元素，不会把已有元素移除；合并结果同时包含双方已经知道的所有元素，而且不会额外制造一个双方都没添加过的元素。并集正好是这两个状态共同的最小上界，因此设备不必争论“谁的文件更新”，也不必依赖两台设备的墙上时钟来排序新增操作。

这三个性质让重复、乱序到达的状态消息不会改变最终集合。只要设备最终能够交换到彼此的状态，且期间没有删除操作，副本就会收敛到相同结果。这里的“最终”很重要：如果网络会丢消息，同步层仍要负责重试、断线续传或周期性反熵交换；只有合并函数，没有消息传递机制，并不会自动让设备同步。CRDT 研究把这类合并规则建立在可收敛的数据类型之上；Automerge 等实际项目则把相关思路扩展到更丰富的文档结构。

下面用 Python 标准库实现一个教学版 G-Set。它不联网、不负责传输，只模拟两台离线设备各自修改、交换状态和合并。这样可以先验证数据类型本身的性质，再决定如何接入 WebSocket、蓝牙、文件导入或其他同步通道。

## 完整可运行代码

保存为 gset_demo.py。要求 Python 3.10 或更高版本，只使用标准库，无需安装第三方依赖。代码同时包含演示和 8 项单元测试。

```python
from __future__ import annotations

import argparse
import json
import unittest
from typing import Iterable


class GrowOnlySet:
    """A teaching G-Set: elements can be added, but never removed."""

    FORMAT_VERSION = 1

    def __init__(self, items: Iterable[str] = ()) -> None:
        self._items: set[str] = set()
        for item in items:
            self.add(item)

    @staticmethod
    def _validate_item(item: object) -> str:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("item must be a non-empty string")
        return item

    def add(self, item: str) -> None:
        self._items.add(self._validate_item(item))

    def contains(self, item: str) -> bool:
        return self._validate_item(item) in self._items

    def merge(self, other: "GrowOnlySet") -> None:
        if not isinstance(other, GrowOnlySet):
            raise TypeError("other must be a GrowOnlySet")
        self._items.update(other._items)

    def snapshot(self) -> dict[str, object]:
        return {
            "version": self.FORMAT_VERSION,
            "items": sorted(self._items),
        }

    def merge_snapshot(self, payload: object) -> None:
        if not isinstance(payload, dict):
            raise ValueError("snapshot must be a JSON object")
        if set(payload) != {"version", "items"}:
            raise ValueError("snapshot fields must be exactly version and items")

        version = payload["version"]
        if type(version) is not int or version != self.FORMAT_VERSION:
            raise ValueError("unsupported snapshot version")

        raw_items = payload["items"]
        if not isinstance(raw_items, list):
            raise ValueError("snapshot items must be a list")

        # Validate the complete message before changing local state.
        incoming = {self._validate_item(item) for item in raw_items}
        self._items.update(incoming)

    def __len__(self) -> int:
        return len(self._items)

    def __iter__(self):
        return iter(sorted(self._items))


def run_demo() -> dict[str, object]:
    device_a = GrowOnlySet(["note:100"])
    device_b = GrowOnlySet(["note:200"])

    # Both devices continue editing while disconnected.
    device_a.add("note:101")
    device_b.add("note:201")

    # Exchange snapshots after the connection is restored.
    device_a.merge_snapshot(device_b.snapshot())
    device_b.merge_snapshot(device_a.snapshot())

    state_a = device_a.snapshot()
    state_b = device_b.snapshot()
    return {
        "device_a": state_a,
        "device_b": state_b,
        "converged": state_a == state_b,
    }


class GrowOnlySetTests(unittest.TestCase):
    def test_offline_additions_converge(self) -> None:
        device_a = GrowOnlySet(["a"])
        device_b = GrowOnlySet(["b"])
        device_a.add("a-local")
        device_b.add("b-local")

        device_a.merge(device_b)
        device_b.merge(device_a)

        self.assertEqual(device_a.snapshot(), device_b.snapshot())
        self.assertEqual(
            list(device_a),
            ["a", "a-local", "b", "b-local"],
        )

    def test_merge_is_commutative(self) -> None:
        left = GrowOnlySet(["a", "b"])
        right = GrowOnlySet(["b", "c"])
        merged_left = GrowOnlySet(left)
        merged_right = GrowOnlySet(right)

        merged_left.merge(right)
        merged_right.merge(left)

        self.assertEqual(merged_left.snapshot(), merged_right.snapshot())

    def test_merge_is_associative(self) -> None:
        a = GrowOnlySet(["a"])
        b = GrowOnlySet(["b"])
        c = GrowOnlySet(["c"])
        left = GrowOnlySet(a)
        left.merge(b)
        left.merge(c)

        right_tail = GrowOnlySet(b)
        right_tail.merge(c)
        right = GrowOnlySet(a)
        right.merge(right_tail)

        self.assertEqual(left.snapshot(), right.snapshot())

    def test_merge_is_idempotent_for_repeated_snapshot(self) -> None:
        source = GrowOnlySet(["x", "y"])
        receiver = GrowOnlySet(["z"])
        payload = source.snapshot()

        receiver.merge_snapshot(payload)
        first = receiver.snapshot()
        receiver.merge_snapshot(payload)

        self.assertEqual(receiver.snapshot(), first)

    def test_snapshot_round_trip(self) -> None:
        source = GrowOnlySet(["设备-A", "记录-2"])
        receiver = GrowOnlySet()
        receiver.merge_snapshot(json.loads(json.dumps(source.snapshot())))

        self.assertEqual(receiver.snapshot(), source.snapshot())

    def test_invalid_snapshot_does_not_partially_update(self) -> None:
        receiver = GrowOnlySet(["existing"])
        invalid = {"version": 1, "items": ["valid-new", 42]}

        with self.assertRaises(ValueError):
            receiver.merge_snapshot(invalid)

        self.assertEqual(receiver.snapshot()["items"], ["existing"])

    def test_rejects_unknown_version_and_extra_fields(self) -> None:
        receiver = GrowOnlySet()
        with self.assertRaises(ValueError):
            receiver.merge_snapshot({"version": 2, "items": []})
        with self.assertRaises(ValueError):
            receiver.merge_snapshot(
                {"version": 1, "items": [], "owner": "device-a"}
            )

    def test_rejects_empty_item(self) -> None:
        with self.assertRaises(ValueError):
            GrowOnlySet(["   "])


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Demonstrate offline state merging with a grow-only set."
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="run the built-in regression tests",
    )
    args = parser.parse_args()

    if args.self_test:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(GrowOnlySetTests)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.wasSuccessful() else 1

    print(json.dumps(run_demo(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

运行演示：

```bash
python gset_demo.py
```

运行测试：

```bash
python gset_demo.py --self-test
```

演示中，两台设备分别添加自己的记录，再交换快照；最终 device_a 与 device_b 的状态应相同。测试还覆盖重复消息、合并交换顺序、快照往返、未知版本、额外字段和非法元素。这里验证的是 G-Set 的本地合并规则，不代表已经实现网络同步或持久化。

## 工程思考

G-Set 故意没有 remove()。这不是遗漏，而是它的语义边界：如果设备 A 删除某元素，设备 B 仍保存旧元素，那么下一次并集会把它重新带回来。真实待办应用需要删除、撤销或“删除后又重新添加”时，应研究 2P-Set、Observed-Remove Set（OR-Set）等带有删除信息和因果标记的数据类型，不能简单地把 Python set 的 discard() 加进去就宣称冲突已解决。

还要区分三个层次：

1. **数据类型**决定并发更新如何合并；
2. **同步协议**决定何时发送、如何确认、断线后怎样补传；
3. **存储与产品策略**决定备份、加密、设备撤销、数据导出和冲突呈现。

元素身份也必须稳定。若一条记录用“标题文本”作为 ID，用户改标题就可能被当成删除旧元素、添加新元素；若两台设备分别生成可能碰撞的编号，合并后又可能把两条不同记录误认为同一条。真实系统通常需要全局唯一 ID、设备标识或带命名空间的标识，并把业务字段与 CRDT 元素身份分开。

本例的 snapshot() 发送整个集合，适合小数据演示。数据量增大后，反复传输完整状态会浪费带宽，需要增量变更、压缩、版本向量或专门的同步协议。多设备系统还必须处理设备身份、重复请求、状态损坏、权限撤销和数据迁移。状态型 CRDT 的“幂等合并”也不等于任意业务请求都可以重复执行；例如扣款、发货或发送通知仍然需要业务级幂等键和授权检查。

## 升级方向

如果要把这个演示做成真正的离线协作应用，可以先明确数据模型和冲突语义，再评估 Automerge 等成熟实现，而不是自己从头设计文本、列表和嵌套对象的合并算法。接着补充本地持久化、离线队列、断网/重连测试、增量同步、加密和可移植导出格式。

选择 CRDT 之前也要问：业务是否真的需要多个副本独立写入？能否接受最终一致性？删除与权限变化如何表达？是否存在必须由中心仲裁的业务约束？CRDT 解决的是特定数据类型的并发合并问题，不会自动解决授权、业务不变量、数据保留和产品体验。

## 参考资料

- [Ink & Switch：Local-first software](https://www.inkandswitch.com/essay/local-first/)
- [Shapiro 等：Conflict-free Replicated Data Types（INRIA 技术报告）](https://hal.inria.fr/inria-00609399/document)
- [Automerge 官方文档](https://automerge.org/docs/)
- [Automerge：Eventual Consistency 术语说明](https://automerge.org/docs/reference/glossary/)
