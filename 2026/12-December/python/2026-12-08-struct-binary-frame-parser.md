---
title: "二进制协议别靠字符串拼：用 struct 解析帧、长度与 CRC 校验"
date: 2026-12-08
category: python
tags: [python, struct, binary-protocol, parsing]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 二进制协议别靠字符串拼：用 struct 解析帧、长度与 CRC 校验

> 补档说明：本文归档日期为 2026-12-08；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

从 TCP 连接、串口或二进制文件里读自定义协议时，新手写法通常是 `recv(1024)` 一次读出“一个包”，再用 `data[0]`、`data[2:6]` 硬切字段。真实环境里一帧可能被拆成两次到达，也可能两帧粘在一起；长度字段不检查，截断的数据会被当成合法 payload；没有校验和，传输中翻转一个比特也发现不了；协议升级加了版本号，旧解析器读到新帧却毫无察觉。

用标准库 `struct` 按固定格式解析头部，再根据长度字段切出 payload、用 `zlib.crc32` 校验完整性，几十行代码就能写出健壮、可测试的二进制帧解析器。

## 核心原理

帧格式（大端网络字节序）：

~~~text
magic(2) | version(1) | type(1) | length(2) | payload(length) | crc32(4)
~~~

- **头部结构体**：`HEADER = struct.Struct(">2sBBH")`，`>2sBBH` 表示大端、2 字节魔数 `b"PK"`、1 字节版本、1 字节类型、2 字节无符号长度；`CRC = struct.Struct(">I")` 存 4 字节校验和。
- **编码校验**：`encode_packet()` 检查版本必须为 1、类型在 `TYPE_PING`/`TYPE_DATA`/`TYPE_ACK` 内、payload 不超过 `MAX_PAYLOAD`（65535）；CRC32 覆盖 `version + type + length + payload`。
- **解码顺序**：先检查最小长度（6 + 4 字节）→ 魔数 → 总长度是否与长度字段一致 → CRC 校验 → 版本 → 类型。先校验完整性再判断版本和类型，避免损坏的数据被误报为“版本不支持”。
- **流式拼接**：`decode_stream()` 从偏移 0 开始读头部拿 `length`，切出 `6 + length + 4` 字节交给 `decode_packet()`，再移动到下一帧；输入不足时报 `packet is truncated`。
- **错误类型**：所有解析失败统一抛 `PacketError`，消息说明具体原因（`invalid magic`、`length mismatch`、`checksum mismatch`、`unsupported version`、`unsupported type`）。

## 完整可运行代码

保存为 `packet.py`，要求 Python 3.11+，只使用标准库。测试覆盖往返、空 payload、错误魔数、截断、长度不匹配（多一字节与少一字节）、校验和错误、不支持的版本与类型、编码字段校验、多帧流解析以及空流与截断流。

~~~bash
python -m unittest -v packet
~~~

完整代码如下：

~~~python
from __future__ import annotations

import struct
import unittest
import zlib
from dataclasses import dataclass

MAGIC = b"PK"
VERSION = 1
MAX_PAYLOAD = 65535
HEADER = struct.Struct(">2sBBH")
CRC = struct.Struct(">I")
TYPE_PING = 1
TYPE_DATA = 2
TYPE_ACK = 3
VALID_TYPES = (TYPE_PING, TYPE_DATA, TYPE_ACK)


class PacketError(Exception):
    pass


@dataclass(frozen=True)
class Packet:
    type: int
    payload: bytes
    version: int = VERSION


def encode_packet(packet: Packet) -> bytes:
    if packet.version != VERSION:
        raise PacketError(f"unsupported version: {packet.version}")
    if packet.type not in VALID_TYPES:
        raise PacketError(f"unsupported type: {packet.type}")
    if len(packet.payload) > MAX_PAYLOAD:
        raise PacketError(f"payload too large: {len(packet.payload)} > {MAX_PAYLOAD}")
    header = HEADER.pack(MAGIC, packet.version, packet.type, len(packet.payload))
    checksum = zlib.crc32(header[2:] + packet.payload) & 0xFFFFFFFF
    return header + packet.payload + CRC.pack(checksum)


def decode_packet(data: bytes) -> Packet:
    if len(data) < HEADER.size + CRC.size:
        raise PacketError("packet is truncated")
    magic, version, packet_type, length = HEADER.unpack_from(data)
    if magic != MAGIC:
        raise PacketError("invalid magic")
    expected = HEADER.size + length + CRC.size
    if len(data) != expected:
        raise PacketError(f"length mismatch: header says {expected} bytes, got {len(data)}")
    payload = data[HEADER.size:HEADER.size + length]
    (checksum,) = CRC.unpack_from(data, HEADER.size + length)
    actual = zlib.crc32(data[2:HEADER.size + length]) & 0xFFFFFFFF
    if checksum != actual:
        raise PacketError("checksum mismatch")
    if version != VERSION:
        raise PacketError(f"unsupported version: {version}")
    if packet_type not in VALID_TYPES:
        raise PacketError(f"unsupported type: {packet_type}")
    return Packet(type=packet_type, payload=payload, version=version)


def decode_stream(data: bytes) -> list[Packet]:
    packets: list[Packet] = []
    offset = 0
    while offset < len(data):
        if len(data) - offset < HEADER.size:
            raise PacketError("packet is truncated")
        _, _, _, length = HEADER.unpack_from(data, offset)
        end = offset + HEADER.size + length + CRC.size
        if end > len(data):
            raise PacketError("packet is truncated")
        packets.append(decode_packet(data[offset:end]))
        offset = end
    return packets


def build_raw(version: int, packet_type: int, payload: bytes) -> bytes:
    header = HEADER.pack(MAGIC, version, packet_type, len(payload))
    checksum = zlib.crc32(header[2:] + payload) & 0xFFFFFFFF
    return header + payload + CRC.pack(checksum)


class PacketTests(unittest.TestCase):
    def test_round_trip(self) -> None:
        packet = Packet(type=TYPE_DATA, payload=b"hello")
        encoded = encode_packet(packet)
        self.assertEqual(decode_packet(encoded), packet)

    def test_empty_payload_round_trip(self) -> None:
        packet = Packet(type=TYPE_PING, payload=b"")
        encoded = encode_packet(packet)
        self.assertEqual(len(encoded), HEADER.size + CRC.size)
        self.assertEqual(decode_packet(encoded), packet)

    def test_invalid_magic_is_rejected(self) -> None:
        data = bytearray(encode_packet(Packet(type=TYPE_DATA, payload=b"abc")))
        data[0] = ord("X")
        with self.assertRaises(PacketError) as ctx:
            decode_packet(bytes(data))
        self.assertEqual(str(ctx.exception), "invalid magic")

    def test_truncated_packet_is_rejected(self) -> None:
        data = encode_packet(Packet(type=TYPE_DATA, payload=b"abc"))
        with self.assertRaises(PacketError) as ctx:
            decode_packet(data[:5])
        self.assertEqual(str(ctx.exception), "packet is truncated")

    def test_length_mismatch_is_rejected(self) -> None:
        data = encode_packet(Packet(type=TYPE_DATA, payload=b"abc"))
        with self.assertRaises(PacketError) as ctx:
            decode_packet(data + b"\x00")
        self.assertEqual(str(ctx.exception), "length mismatch: header says 13 bytes, got 14")
        with self.assertRaises(PacketError) as ctx:
            decode_packet(data[:-1])
        self.assertEqual(str(ctx.exception), "length mismatch: header says 13 bytes, got 12")

    def test_checksum_mismatch_is_rejected(self) -> None:
        data = bytearray(encode_packet(Packet(type=TYPE_DATA, payload=b"abc")))
        data[HEADER.size] ^= 0xFF
        with self.assertRaises(PacketError) as ctx:
            decode_packet(bytes(data))
        self.assertEqual(str(ctx.exception), "checksum mismatch")

    def test_unsupported_version_is_rejected(self) -> None:
        raw = build_raw(version=2, packet_type=TYPE_DATA, payload=b"abc")
        with self.assertRaises(PacketError) as ctx:
            decode_packet(raw)
        self.assertEqual(str(ctx.exception), "unsupported version: 2")

    def test_unsupported_type_is_rejected(self) -> None:
        raw = build_raw(version=VERSION, packet_type=99, payload=b"abc")
        with self.assertRaises(PacketError) as ctx:
            decode_packet(raw)
        self.assertEqual(str(ctx.exception), "unsupported type: 99")

    def test_encode_validates_fields(self) -> None:
        with self.assertRaises(PacketError):
            encode_packet(Packet(type=TYPE_DATA, payload=b"x" * (MAX_PAYLOAD + 1)))
        with self.assertRaises(PacketError):
            encode_packet(Packet(type=99, payload=b"x"))
        with self.assertRaises(PacketError):
            encode_packet(Packet(type=TYPE_DATA, payload=b"x", version=2))

    def test_decode_stream_reads_multiple_packets(self) -> None:
        packets = [
            Packet(type=TYPE_PING, payload=b""),
            Packet(type=TYPE_DATA, payload=b"first"),
            Packet(type=TYPE_ACK, payload=b"ok"),
        ]
        stream = b"".join(encode_packet(packet) for packet in packets)
        self.assertEqual(decode_stream(stream), packets)

    def test_decode_stream_handles_empty_and_truncated_input(self) -> None:
        self.assertEqual(decode_stream(b""), [])
        stream = encode_packet(Packet(type=TYPE_DATA, payload=b"first")) + encode_packet(Packet(type=TYPE_DATA, payload=b"second"))
        with self.assertRaises(PacketError) as ctx:
            decode_stream(stream[:-2])
        self.assertEqual(str(ctx.exception), "packet is truncated")
        with self.assertRaises(PacketError) as ctx:
            decode_stream(b"PK\x01")
        self.assertEqual(str(ctx.exception), "packet is truncated")


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

真实的流式读取要维护一个缓冲区：把 `recv()` 到的字节追加到 `bytearray`，如果不足头部长度就继续读；头部齐了读出 `length`，再判断缓冲区里是否有 `6 + length + 4` 字节；不够就等下一次读取，够了就切出一帧解析，剩下的留给下一轮。这样无论对方一次发半帧还是连发十帧，都能正确解析。本文的 `decode_stream()` 处理的是“已经攒够的连续字节”，是流式状态机的核心部分。

CRC32 用来发现传输或存储中的随机错误，不是安全校验：攻击者可以改 payload 后重新计算 CRC。需要防篡改时应换成 HMAC（共享密钥）或数字签名。协议里保留 `version` 字段，未来格式变化时可以按版本分支解析，而不是让旧代码猜新格式。

`struct.Struct` 预编译格式字符串，比每次调用 `struct.pack` 更快；大端（`>`）是网络协议惯例，跨语言实现时不容易踩字节序的坑。payload 长度字段是 2 字节，超过 65535 的负载要在协议层分片，或者把长度字段扩成 4 字节并升级版本号。

## 升级方向

可以把 `decode_stream` 改成增量解析器：`feed(data: bytes) -> list[Packet]` 内部维护缓冲区，返回本次解析出的完整帧；加入 `HMAC-SHA256` 认证；payload 支持压缩或 JSON 编码；用随机字节做模糊测试，确保任何输入都只抛 `PacketError` 而不会崩溃。

## 参考资料

- [Python struct](https://docs.python.org/3/library/struct.html)
- [Python zlib.crc32](https://docs.python.org/3/library/zlib.html#zlib.crc32)
- [RFC 1952: GZIP file format specification](https://www.rfc-editor.org/rfc/rfc1952)
- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
