---
title: "gzip 解压也要设上限：防压缩炸弹的流式读取"
date: 2027-04-14
category: security
tags: [security, gzip, zip-bomb, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# gzip 解压也要设上限：防压缩炸弹的流式读取

## 真实痛点

用户上传一个 10 KB 的 `.gz` 文件，解压后是 10 GB 的全零数据——这就是压缩炸弹（zip bomb）：压缩比可以高达上千倍，`gzip.decompress(data)` 一口气把 10 GB 读进内存，进程直接 OOM，甚至把磁盘写满。正确的做法是**边解压边计数**：每次只读一小块（如 64 KB），累计解压字节数，一旦超过上限立即抛错停止，绝不把整个解压结果放进内存。

## 核心原理

- **`decompress_limited(data, max_bytes=10 MiB, chunk_size=65536)`**：
  - `max_bytes` 为负抛 `DecompressLimitError`；
  - 用 `gzip.GzipFile(fileobj=io.BytesIO(data))` 打开压缩流（与 `gzip.decompress` 不同，它是流式的）；
  - 循环 `handle.read(chunk_size)`，把块追加到 `bytearray`，每次检查 `len(output) > max_bytes` 就抛 `DecompressLimitError`；
  - 读完返回 `bytes(output)`。
- 非法 gzip 数据由 `GzipFile` 抛 `OSError`（`gzip.BadGzipFile` 是其子类）。
- 边界：解压后大小恰好等于 `max_bytes` 通过；`max_bytes=0` 时只有空载荷能通过；分块大小可以任意小（测试用 7 字节验证）。

## 完整可运行代码

保存为 `gzip_limit.py`，要求 Python 3.11+，只使用标准库。测试覆盖正常往返、超限抛错、恰好等于上限通过、空载荷零上限通过、非空载荷零上限抛错、非法 gzip 抛 `OSError`、高压缩比炸弹被拦截、负上限抛错、小块读取、返回 `bytes` 与二进制数据往返。

~~~bash
python -m unittest -v gzip_limit
~~~

完整代码如下：

~~~python
"""带大小限制的 gzip 解压：防止压缩炸弹。"""

import gzip
import io


class DecompressLimitError(ValueError):
    """解压后数据超过限制。"""


def decompress_limited(data, max_bytes=10 * 1024 * 1024, chunk_size=65536):
    if max_bytes < 0:
        raise DecompressLimitError("max_bytes must be non-negative")
    output = bytearray()
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            output.extend(chunk)
            if len(output) > max_bytes:
                raise DecompressLimitError(f"decompressed data exceeds {max_bytes} bytes")
    return bytes(output)


if __name__ == "__main__":
    import gzip
    import unittest

    class GzipLimitTest(unittest.TestCase):
        def test_roundtrip_within_limit(self):
            payload = b"hello world" * 100
            self.assertEqual(decompress_limited(gzip.compress(payload), max_bytes=len(payload)), payload)

        def test_exceeding_limit_raises(self):
            payload = b"a" * 1000
            with self.assertRaises(DecompressLimitError):
                decompress_limited(gzip.compress(payload), max_bytes=100)

        def test_exact_limit_passes(self):
            payload = b"b" * 500
            self.assertEqual(decompress_limited(gzip.compress(payload), max_bytes=500), payload)

        def test_empty_payload_with_zero_limit(self):
            self.assertEqual(decompress_limited(gzip.compress(b""), max_bytes=0), b"")

        def test_non_empty_payload_with_zero_limit_raises(self):
            with self.assertRaises(DecompressLimitError):
                decompress_limited(gzip.compress(b"x"), max_bytes=0)

        def test_invalid_gzip_raises(self):
            with self.assertRaises(OSError):
                decompress_limited(b"not gzip data")

        def test_high_ratio_bomb_blocked(self):
            bomb = gzip.compress(b"a" * 1_000_000)
            with self.assertRaises(DecompressLimitError):
                decompress_limited(bomb, max_bytes=1024)

        def test_negative_limit_raises(self):
            with self.assertRaises(DecompressLimitError):
                decompress_limited(gzip.compress(b""), max_bytes=-1)

        def test_small_chunks_still_work(self):
            payload = b"chunked data " * 200
            result = decompress_limited(gzip.compress(payload), max_bytes=10_000, chunk_size=7)
            self.assertEqual(result, payload)

        def test_returns_bytes(self):
            result = decompress_limited(gzip.compress(b"abc"))
            self.assertIsInstance(result, bytes)

        def test_binary_data_roundtrip(self):
            payload = bytes(range(256)) * 10
            self.assertEqual(decompress_limited(gzip.compress(payload), max_bytes=len(payload)), payload)

    unittest.main()
~~~

## 工程思考

压缩炸弹不只有 gzip：zip 文件（`zipfile.ZipFile.read` 同样会全量解压）、HTTP 的 `Content-Encoding: gzip` 响应、tar.gz 包都可能有高压缩比。防护要点：**解压前限制压缩后大小**（上传上限）、**解压时限制解压后大小**（本实现）、**限制文件数量**（zip 里可以有几十万个小文件，解压时 inode 耗尽）。Web 服务里还要限制请求体大小与解压超时。

`gzip.GzipFile` 的 `read(n)` 在内部也可能一次解压超过 `n` 的缓冲，但不会把整个文件读进内存；如果压缩数据本身是恶意的（gzip 头里声明超大尺寸），`max_bytes` 检查会在累计超过时立即停止。生产里可以把 `max_bytes` 设成业务能接受的上限（比如头像 5 MB），并在错误信息里区分「解压超限」与「格式非法」——前者是可疑上传，后者只是文件坏了。

## 升级方向

可以加 `zipfile` 的成员大小与数量限制、tar 包的成员检查、流式 HTTP 响应解压限制、解压超时、按文件类型设不同上限，以及把超限事件记录为安全告警。

## 参考资料

- [Python gzip — Support for gzip files](https://docs.python.org/3/library/gzip.html)
- [Python io — BytesIO](https://docs.python.org/3/library/io.html#io.BytesIO)
- [RFC 1952: GZIP file format specification version 4.3](https://www.rfc-editor.org/rfc/rfc1952)
- [Wikipedia: Zip bomb](https://en.wikipedia.org/wiki/Zip_bomb)
- [Python zipfile — Work with ZIP archives](https://docs.python.org/3/library/zipfile.html)
