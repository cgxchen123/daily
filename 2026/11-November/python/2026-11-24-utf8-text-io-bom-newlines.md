---
title: "文件编码别靠系统默认：显式 UTF-8、BOM 与换行处理"
date: 2026-11-24
category: python
tags: [python, encoding, utf-8, file-io, cross-platform]
difficulty: beginner
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 文件编码别靠系统默认：显式 UTF-8、BOM 与换行处理

> 补档说明：本文归档日期为 2026-11-24；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

同一份 Python 脚本在 Linux/macOS 上读写中文正常，到 Windows 上却报 `UnicodeDecodeError: 'gbk' codec can't decode byte`，或者写出乱码——原因是 `open()` 与 `Path.read_text()` 不指定 `encoding` 时使用系统默认编码：Linux/macOS 通常是 UTF-8，Windows 简体中文环境是 GBK/CP936。

还有两类跨平台问题：带 BOM 的 UTF-8 文件（Windows 记事本常见）按文本读成字符串后再 `json.loads` 会直接报 `Unexpected UTF-8 BOM`，用 CSV 读取时第一个列名会带一个看不见的 `\ufeff`；Windows 写出的 CRLF 文本在按行处理时行尾多出 `\r`，导致比较和解析出错。

## 核心原理

把文本读写集中到两个函数里，规则固定：

- **读写都显式指定 `encoding="utf-8"`**，不依赖系统默认。
- **识别并去掉 BOM**：`detect_bom` 检查 UTF-8 BOM（`\xef\xbb\xbf`）与 UTF-16 LE/BE BOM；`decode_bytes` 在按对应编码解码前去掉 BOM，避免 `\ufeff` 混进正文或 JSON 解析失败。
- **统一换行**：读取时把 `\r\n` 与 `\r` 归一化为 `\n`；写入时默认 LF，需要 Windows 兼容时显式传 `newline="\r\n"`，拒绝其他值。
- **默认严格模式**：解码失败直接抛 `UnicodeDecodeError`，而不是悄悄替换成乱码；确实需要容错时显式传 `errors="replace"`。
- **不猜编码**：遇到非 UTF-8 文件应明确报错并让调用方指定编码（如 `gb18030`），不要用启发式猜测。

## 完整可运行代码

保存为 `text_io.py`，要求 Python 3.11+，只使用标准库。测试覆盖 BOM 检测、带 BOM 文件读取、JSON BOM 报错对比、CRLF 归一化、写入换行选项、非法字节严格与替换模式、UTF-16 LE、中文与 emoji 往返。

~~~bash
python text_io.py
python -m unittest -v text_io
~~~

完整代码如下：

~~~python
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

UTF8_BOM = b"\xef\xbb\xbf"
UTF16_LE_BOM = b"\xff\xfe"
UTF16_BE_BOM = b"\xfe\xff"


def detect_bom(data: bytes) -> str | None:
    if data.startswith(UTF8_BOM):
        return "utf-8-sig"
    if data.startswith(UTF16_LE_BOM):
        return "utf-16-le"
    if data.startswith(UTF16_BE_BOM):
        return "utf-16-be"
    return None


def decode_bytes(data: bytes, *, encoding: str = "utf-8", errors: str = "strict") -> str:
    normalized = encoding.lower().replace("_", "-")
    if normalized in ("utf-8", "utf8") and data.startswith(UTF8_BOM):
        data = data[len(UTF8_BOM):]
    elif normalized == "utf-16-le" and data.startswith(UTF16_LE_BOM):
        data = data[len(UTF16_LE_BOM):]
    elif normalized == "utf-16-be" and data.startswith(UTF16_BE_BOM):
        data = data[len(UTF16_BE_BOM):]
    return data.decode(encoding, errors=errors)


def read_text(path: Path, *, encoding: str = "utf-8", errors: str = "strict") -> str:
    text = decode_bytes(path.read_bytes(), encoding=encoding, errors=errors)
    return text.replace("\r\n", "\n").replace("\r", "\n")


def write_text(path: Path, text: str, *, encoding: str = "utf-8", newline: str = "\n") -> None:
    if newline not in ("\n", "\r\n"):
        raise ValueError("newline must be '\\n' or '\\r\\n'")
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if newline == "\r\n":
        normalized = normalized.replace("\n", "\r\n")
    path.write_bytes(normalized.encode(encoding))


class TextIoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_detect_bom(self) -> None:
        self.assertEqual(detect_bom(UTF8_BOM + b"a"), "utf-8-sig")
        self.assertEqual(detect_bom(UTF16_LE_BOM + b"a"), "utf-16-le")
        self.assertEqual(detect_bom(UTF16_BE_BOM + b"a"), "utf-16-be")
        self.assertIsNone(detect_bom(b"plain"))

    def test_read_text_strips_bom_and_normalizes_newlines(self) -> None:
        path = self.root / "bom.txt"
        path.write_bytes(UTF8_BOM + "第一行\r\n第二行\r第三行".encode("utf-8"))
        self.assertEqual(read_text(path), "第一行\n第二行\n第三行")

    def test_json_with_bom_fails_but_decode_bytes_helps(self) -> None:
        data = UTF8_BOM + b'{"name": "demo"}'
        with self.assertRaises(json.JSONDecodeError):
            json.loads(data.decode("utf-8"))
        self.assertEqual(json.loads(decode_bytes(data)), {"name": "demo"})

    def test_write_text_defaults_to_lf(self) -> None:
        path = self.root / "out.txt"
        write_text(path, "a\r\nb\n")
        self.assertEqual(path.read_bytes(), b"a\nb\n")

    def test_write_text_crlf_option(self) -> None:
        path = self.root / "win.txt"
        write_text(path, "a\nb\n", newline="\r\n")
        self.assertEqual(path.read_bytes(), b"a\r\nb\r\n")
        with self.assertRaises(ValueError):
            write_text(path, "a", newline="\r")

    def test_decode_bytes_strict_and_replace(self) -> None:
        with self.assertRaises(UnicodeDecodeError):
            decode_bytes(b"\xff\xfe", encoding="utf-8")
        replaced = decode_bytes(b"ok\xff", encoding="utf-8", errors="replace")
        self.assertIn("\ufffd", replaced)

    def test_utf16_le_bom_is_stripped(self) -> None:
        data = UTF16_LE_BOM + "hi".encode("utf-16-le")
        self.assertEqual(decode_bytes(data, encoding="utf-16-le"), "hi")

    def test_round_trip_unicode(self) -> None:
        path = self.root / "unicode.txt"
        text = "中文、emoji 🚀、符号 <>&\n第二行"
        write_text(path, text)
        self.assertEqual(read_text(path), text)
        self.assertEqual(path.read_bytes(), text.encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
~~~

## 工程思考

把 `read_text`/`write_text` 作为项目里统一的文本入口，比在每个调用点写 `open(..., encoding="utf-8")` 更不容易漏掉。写入用 `path.write_bytes(text.encode(...))` 而不是文本模式，可以避免平台换行自动转换带来的意外：想写 CRLF 就显式传 `newline="\r\n"`，否则永远是 LF。

BOM 的处理要区分“读取时去掉”和“写入时不加”：读取时去掉 BOM 让 JSON、CSV 解析正常；写入时除非有明确要求（例如给旧版 Excel 的 CSV），不要主动写 BOM。Windows 终端打印中文乱码是另一个常见问题，可以在程序入口对标准输出重新配置编码：`sys.stdout.reconfigure(encoding="utf-8")`（Python 3.7+）。

测试里覆盖了 `json.loads` 读取带 BOM 的字符串抛错、`decode_bytes` 后成功解析的对比，把“为什么需要这个函数”变成可执行的证据。对于确实要读 GBK 文件的场景，调用方显式传 `encoding="gb18030"` 即可，不要在读取函数里做猜测。

## 升级方向

可以增加按文件头检测 UTF-16 编码并自动选择编码的参数，或者封装一个 `read_json` / `write_json`（`ensure_ascii=False`、`indent=2`、末尾换行）。处理大量文件时，可以批量检查仓库里非 UTF-8 或带 BOM 的文本文件，配合换行检查脚本一起作为 CI 守卫。

## 参考资料

- [Python: Unicode HOWTO](https://docs.python.org/3/howto/unicode.html)
- [Python codecs: BOM](https://docs.python.org/3/library/codecs.html#codecs.BOM)
- [Python pathlib.Path.read_text](https://docs.python.org/3/library/pathlib.html#pathlib.Path.read_text)
- [Python json.loads](https://docs.python.org/3/library/json.html#json.loads)
