---
title: "大文件哈希校验：hashlib.file_digest 与常量时间比较"
date: 2027-04-10
category: python
tags: [python, hashlib, checksum, file]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 大文件哈希校验：hashlib.file_digest 与常量时间比较

## 真实痛点

下载完一个发布包，要核对官网给的 SHA-256；或者判断两个大文件内容是否相同——不能 `read()` 整个文件进内存（几个 GB 直接 OOM）。传统做法是手动写循环 `read(65536)` 再 `update`，Python 3.11 起标准库提供了 `hashlib.file_digest(fileobj, "sha256")`，一行完成流式摘要。校验时还要注意别用 `==` 比较哈希字符串——用 `hmac.compare_digest` 做常量时间比较，比较前统一大小写并去掉空白，避免「官网给的是大写、本地算的是小写」的误判。

## 核心原理

- **`digest_file(path, algorithm="sha256", chunk_size=65536)`**：先检查算法在 `hashlib.algorithms_available` 里（否则抛 `DigestError`），用 `hashlib.new(algorithm)` 创建哈希对象，`iter(lambda: handle.read(chunk_size), b"")` 分块读取并 `update`，返回十六进制摘要。
- **`digest_file_builtin(path, algorithm="sha256")`**：用 `hashlib.file_digest(handle, algorithm).hexdigest()` 一行完成——内部同样是流式读取，结果与手动分块完全一致。
- **`verify_digest(path, expected, algorithm="sha256")`**：计算实际摘要，与 `expected.strip().lower()` 用 `hmac.compare_digest` 比较——大小写不敏感、容忍首尾空白、常量时间。
- **`compare_files(path_a, path_b, algorithm="sha256")`**：比较两个文件的摘要是否相同。

## 完整可运行代码

保存为 `file_digest_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖空文件与 `"hello"` 的已知 SHA-256、MD5、小块（`chunk_size=3`）与 `file_digest` 一致、大写与空白容忍、错误哈希被拒、MD5 校验、不支持算法抛错、文件相同/不同比较，以及 SHA-256 摘要长度。

~~~bash
python -m unittest -v file_digest_check
~~~

完整代码如下：

~~~python
"""用 hashlib.file_digest 计算文件摘要并校验已知哈希。"""

import hashlib
import hmac


class DigestError(ValueError):
    """算法不支持或格式不合法。"""


def digest_file(path, algorithm="sha256", chunk_size=65536):
    if algorithm not in hashlib.algorithms_available:
        raise DigestError(f"unsupported algorithm: {algorithm}")
    hasher = hashlib.new(algorithm)
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def digest_file_builtin(path, algorithm="sha256"):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, algorithm).hexdigest()


def verify_digest(path, expected, algorithm="sha256"):
    actual = digest_file(path, algorithm=algorithm)
    return hmac.compare_digest(actual.lower(), expected.strip().lower())


def compare_files(path_a, path_b, algorithm="sha256"):
    return digest_file(path_a, algorithm=algorithm) == digest_file(path_b, algorithm=algorithm)


if __name__ == "__main__":
    import tempfile
    import unittest
    from pathlib import Path

    EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    HELLO_SHA256 = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
    HELLO_MD5 = "5d41402abc4b2a76b9719d911017c592"

    class FileDigestCheckTest(unittest.TestCase):
        def setUp(self):
            self.tempdir = tempfile.TemporaryDirectory()
            self.addCleanup(self.tempdir.cleanup)
            self.root = Path(self.tempdir.name)

        def write(self, name, data):
            path = self.root / name
            path.write_bytes(data)
            return path

        def test_empty_file_sha256(self):
            path = self.write("empty.bin", b"")
            self.assertEqual(digest_file(path), EMPTY_SHA256)

        def test_hello_sha256(self):
            path = self.write("hello.txt", b"hello")
            self.assertEqual(digest_file(path), HELLO_SHA256)

        def test_hello_md5(self):
            path = self.write("hello.txt", b"hello")
            self.assertEqual(digest_file(path, algorithm="md5"), HELLO_MD5)

        def test_small_chunks_match_builtin(self):
            data = bytes(range(256)) * 40
            path = self.write("data.bin", data)
            self.assertEqual(digest_file(path, chunk_size=3), digest_file_builtin(path))

        def test_digest_file_matches_builtin_for_hello(self):
            path = self.write("hello.txt", b"hello")
            self.assertEqual(digest_file(path), digest_file_builtin(path))

        def test_verify_digest_accepts_uppercase_and_whitespace(self):
            path = self.write("hello.txt", b"hello")
            self.assertTrue(verify_digest(path, f"  {HELLO_SHA256.upper()}  "))

        def test_verify_digest_rejects_wrong_hash(self):
            path = self.write("hello.txt", b"hello")
            self.assertFalse(verify_digest(path, "0" * 64))

        def test_verify_digest_with_md5(self):
            path = self.write("hello.txt", b"hello")
            self.assertTrue(verify_digest(path, HELLO_MD5, algorithm="md5"))

        def test_unsupported_algorithm_raises(self):
            path = self.write("hello.txt", b"hello")
            with self.assertRaises(DigestError):
                digest_file(path, algorithm="not-a-hash")

        def test_compare_files_equal(self):
            first = self.write("a.bin", b"\x00\x01\x02" * 100)
            second = self.write("b.bin", b"\x00\x01\x02" * 100)
            self.assertTrue(compare_files(first, second))

        def test_compare_files_different(self):
            first = self.write("a.bin", b"abc")
            second = self.write("b.bin", b"abd")
            self.assertFalse(compare_files(first, second))

        def test_digest_length(self):
            path = self.write("hello.txt", b"hello")
            self.assertEqual(len(digest_file(path)), 64)

    unittest.main()
~~~

## 工程思考

校验下载文件时，**哈希值本身也要来自可信渠道**（HTTPS 官网、签名邮件），否则攻击者把文件和哈希一起替换就毫无意义——更强的方案是 GPG 签名或 Sigstore。`md5` 与 `sha1` 只适合校验文件完整性（防传输损坏），不能用于安全场景（碰撞攻击已实用化）；安全场景用 SHA-256 或 SHA-3。`hmac.compare_digest` 对哈希比较的意义在于避免时序侧信道——虽然校验下载文件时攻击者拿不到响应时间，但同样的代码复用到「校验 API 签名」时就是必须的。

`file_digest` 需要文件对象支持 `readinto` 或 `read`（Python 3.11+），文本模式会报错——打开文件用 `"rb"`。流式读取的块大小 64KB 是常见默认值，SSD 上更大块（1MB）可能略快，可以用 `timeit` 实测。

## 升级方向

可以加进度回调、多算法同时计算、目录递归校验（生成 MANIFEST 清单）、与 `sha256sum` 文件格式互转、并行分块哈希，以及 GPG/Sigstore 签名验证。

## 参考资料

- [Python hashlib — hashlib.file_digest](https://docs.python.org/3/library/hashlib.html#hashlib.file_digest)
- [Python hashlib — Secure hashes and message digests](https://docs.python.org/3/library/hashlib.html)
- [Python hmac — hmac.compare_digest](https://docs.python.org/3/library/hmac.html#hmac.compare_digest)
- [NIST FIPS 180-4: Secure Hash Standard (SHS)](https://csrc.nist.gov/pubs/fips/180-4/upd1/final)
