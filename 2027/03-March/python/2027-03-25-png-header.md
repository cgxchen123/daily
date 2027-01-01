---
title: "解析 PNG 文件头：签名、IHDR 字段与 CRC 校验"
date: 2027-03-25
category: python
tags: [python, struct, png, binary]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 解析 PNG 文件头：签名、IHDR 字段与 CRC 校验

## 真实痛点

上传图片时想在不加载整张图的情况下拿到宽高、位深和颜色类型——读文件头就够了。PNG 的结构很规整：8 字节固定签名，接着是第一个 chunk `IHDR`，里面用大端序存着宽、高、位深、颜色类型等字段，末尾还有 4 字节 CRC32 校验。用 `struct.unpack` 解析这些二进制字段，用 `zlib.crc32` 验证完整性，就能写出一个零依赖的 PNG 头解析器：拒绝伪造签名、拒绝被篡改的数据、拒绝非法字段组合。

## 核心原理

- **签名**：前 8 字节必须是 `\x89PNG\r\n\x1a\n`，否则报 `invalid PNG signature`。
- **chunk 结构**：4 字节长度（大端 `>I`）+ 4 字节类型 + 数据 + 4 字节 CRC。第一个 chunk 必须是 `IHDR` 且长度为 13，否则报错。
- **IHDR 字段**：`struct.unpack(">IIBBBBB", data[16:29])` 依次得到宽（4 字节）、高（4 字节）、位深、颜色类型、压缩方法、过滤方法、隔行方法。
- **CRC 校验**：`zlib.crc32` 计算 `类型 + 数据`（即 `data[12:29]`）的 CRC32，与末尾 4 字节比较，不一致报 `IHDR CRC mismatch`。
- **字段合法性**：宽高必须为正；颜色类型必须在 0/2/3/4/6 中并映射到名称（grayscale、truecolor、indexed、grayscale-alpha、truecolor-alpha）；位深只能是 1/2/4/8/16；压缩与过滤方法必须为 0；隔行只能是 0 或 1。
- **`build_png_header(...)`**：反向构造最小 PNG（签名 + IHDR + IEND），用于测试与示例，不用依赖真实图片文件。

## 完整可运行代码

保存为 `png_header.py`，要求 Python 3.11+，只使用标准库。测试覆盖 truecolor 完整字段、1 位灰度、索引色、隔行、非法签名、数据过短、首个 chunk 不是 IHDR、IHDR 长度错误、CRC 篡改、零尺寸、未知颜色类型、非法位深、非法隔行方法，以及构造头的长度（45 字节）。

~~~bash
python -m unittest -v png_header
~~~

完整代码如下：

~~~python
"""解析 PNG 文件头：签名、IHDR 字段与 CRC 校验。"""

import struct
import zlib

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_COLOR_TYPES = {0: "grayscale", 2: "truecolor", 3: "indexed", 4: "grayscale-alpha", 6: "truecolor-alpha"}


class PngError(ValueError):
    """PNG 数据不合法。"""


def parse_png_header(data):
    if len(data) < 33:
        raise PngError("data too short for PNG header")
    if data[:8] != PNG_SIGNATURE:
        raise PngError("invalid PNG signature")
    length, chunk_type = struct.unpack(">I4s", data[8:16])
    if chunk_type != b"IHDR":
        raise PngError(f"first chunk is not IHDR: {chunk_type!r}")
    if length != 13:
        raise PngError(f"IHDR length must be 13, got {length}")
    width, height, bit_depth, color_type, compression, filter_method, interlace = struct.unpack(
        ">IIBBBBB", data[16:29]
    )
    expected_crc = struct.unpack(">I", data[29:33])[0]
    actual_crc = zlib.crc32(data[12:29]) & 0xFFFFFFFF
    if actual_crc != expected_crc:
        raise PngError("IHDR CRC mismatch")
    if width == 0 or height == 0:
        raise PngError("image dimensions must be positive")
    if color_type not in _COLOR_TYPES:
        raise PngError(f"unknown color type: {color_type}")
    if bit_depth not in (1, 2, 4, 8, 16):
        raise PngError(f"invalid bit depth: {bit_depth}")
    if compression != 0 or filter_method != 0:
        raise PngError("unsupported compression or filter method")
    if interlace not in (0, 1):
        raise PngError(f"invalid interlace method: {interlace}")
    return {
        "width": width,
        "height": height,
        "bit_depth": bit_depth,
        "color_type": color_type,
        "color_name": _COLOR_TYPES[color_type],
        "interlace": interlace,
    }


def build_png_header(width, height, bit_depth=8, color_type=2, interlace=0):
    ihdr_data = struct.pack(">IIBBBBB", width, height, bit_depth, color_type, 0, 0, interlace)
    ihdr = struct.pack(">I", 13) + b"IHDR" + ihdr_data + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr_data) & 0xFFFFFFFF)
    iend = struct.pack(">I", 0) + b"IEND" + struct.pack(">I", zlib.crc32(b"IEND") & 0xFFFFFFFF)
    return PNG_SIGNATURE + ihdr + iend


if __name__ == "__main__":
    import unittest

    class PngHeaderTest(unittest.TestCase):
        def test_parse_truecolor(self):
            header = parse_png_header(build_png_header(100, 50))
            self.assertEqual(
                header,
                {
                    "width": 100,
                    "height": 50,
                    "bit_depth": 8,
                    "color_type": 2,
                    "color_name": "truecolor",
                    "interlace": 0,
                },
            )

        def test_parse_grayscale_one_bit(self):
            header = parse_png_header(build_png_header(16, 16, bit_depth=1, color_type=0))
            self.assertEqual(header["color_name"], "grayscale")
            self.assertEqual(header["bit_depth"], 1)

        def test_parse_indexed(self):
            header = parse_png_header(build_png_header(8, 8, color_type=3))
            self.assertEqual(header["color_name"], "indexed")

        def test_parse_interlaced(self):
            header = parse_png_header(build_png_header(8, 8, interlace=1))
            self.assertEqual(header["interlace"], 1)

        def test_invalid_signature_rejected(self):
            data = b"NOTPNG!!" + build_png_header(1, 1)[8:]
            with self.assertRaises(PngError):
                parse_png_header(data)

        def test_short_data_rejected(self):
            with self.assertRaises(PngError):
                parse_png_header(PNG_SIGNATURE)

        def test_non_ihdr_first_chunk_rejected(self):
            data = bytearray(build_png_header(1, 1))
            data[12:16] = b"IDAT"
            with self.assertRaises(PngError):
                parse_png_header(bytes(data))

        def test_wrong_ihdr_length_rejected(self):
            data = bytearray(build_png_header(1, 1))
            data[8:12] = struct.pack(">I", 12)
            with self.assertRaises(PngError):
                parse_png_header(bytes(data))

        def test_crc_mismatch_rejected(self):
            data = bytearray(build_png_header(1, 1))
            data[30] ^= 0xFF
            with self.assertRaises(PngError):
                parse_png_header(bytes(data))

        def test_zero_dimensions_rejected(self):
            with self.assertRaises(PngError):
                parse_png_header(build_png_header(0, 10))

        def test_unknown_color_type_rejected(self):
            with self.assertRaises(PngError):
                parse_png_header(build_png_header(1, 1, color_type=5))

        def test_invalid_bit_depth_rejected(self):
            with self.assertRaises(PngError):
                parse_png_header(build_png_header(1, 1, bit_depth=3))

        def test_invalid_interlace_rejected(self):
            with self.assertRaises(PngError):
                parse_png_header(build_png_header(1, 1, interlace=2))

        def test_built_header_length(self):
            self.assertEqual(len(build_png_header(1, 1)), 45)

    unittest.main()
~~~

## 工程思考

PNG 规范里位深与颜色类型有组合限制（比如索引色只能 1/2/4/8 位，真彩色只能 8/16 位），这个解析器只做了各自的范围检查，没有交叉校验；真正做图片处理时应该交给 Pillow/libpng。解析不可信文件时要注意长度字段：本实现只读 IHDR（固定 13 字节），不会因为长度字段过大而分配内存；如果要继续解析后续 chunk，必须按文件实际长度截断，防止「长度炸弹」。

`struct` 的 `>` 前缀表示大端序，PNG 规范规定所有多字节整数都是网络字节序（大端）；CRC32 是 IEEE 802.3 多项式，Python 的 `zlib.crc32` 正好对应。`build_png_header` 生成的 IEND chunk 是空的（长度 0），这正是规范要求的结束块。

## 升级方向

可以解析全部 chunk（IDAT、PLTE、tEXt）、校验每个 chunk 的 CRC、提取文本元数据、校验位深与颜色类型的组合合法性、处理 APNG 的 acTL/fcTL，以及接入 `io.BytesIO` 流式读取。

## 参考资料

- [W3C: Portable Network Graphics (PNG) Specification (Third Edition)](https://www.w3.org/TR/png-3/)
- [RFC 2083: PNG (Portable Network Graphics) Specification](https://www.rfc-editor.org/rfc/rfc2083)
- [Python struct — Interpret bytes as packed binary data](https://docs.python.org/3/library/struct.html)
- [Python zlib — Compression compatible with gzip](https://docs.python.org/3/library/zlib.html)
- [PNG: The Official Home Site](https://www.libpng.org/pub/png/)
