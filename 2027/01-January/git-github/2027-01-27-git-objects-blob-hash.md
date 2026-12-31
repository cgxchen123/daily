---
title: "Git 对象到底存了什么：手算 blob 哈希理解内容寻址"
date: 2027-01-27
category: git-github
tags: [git-github, git-internals, blob, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# Git 对象到底存了什么：手算 blob 哈希理解内容寻址

## 真实痛点

`git hash-object` 算出来的哈希和 `sha1sum` 对同一个文件算出来的不一样；同样内容的文件改个名字，哈希不变；提交历史一改，后面所有提交的哈希全变；`.git/objects` 里的文件是二进制乱码。这些现象都指向同一件事：Git 是内容寻址的文件系统，每个对象是 `类型 长度\0内容` 再取 SHA-1，blob 存文件内容、commit 存树指针与元数据。用几十行 Python 手算一遍 blob 哈希、解析一个 commit 对象，这些规则就清楚了。

## 核心原理

- **`blob_object(data)`**：Git 对象格式是 `b"blob " + 十进制长度 + b"\0" + 原始字节`。哈希算的不是文件内容本身，而是这个带头的完整对象。
- **`blob_hash(data)`**：对 `blob_object(data)` 取 SHA-1 十六进制。空内容的哈希是 `e69de29bb2d1d6434b8b29ae775ad8c2e48c5391`，所有空文件在 Git 里共享同一个 blob。
- **`store_blob(data)`**：松散对象在 `.git/objects` 里的存储形式是 `zlib.compress(blob_object(data))`；目录名是哈希前两位，文件名是剩下 38 位。
- **`parse_commit(raw)`**：commit 对象用第一个空行分成头部和消息；头部每行 `key value`，`parent` 可以出现多次（合并提交）；`gpgsig`、`mergetag` 这类多行字段的续行以空格开头，解析时跳过；返回 `tree`、`parent` 列表、`author`、`committer` 与 `message`。

## 完整可运行代码

保存为 `git_objects.py`，要求 Python 3.11+，只使用标准库。测试覆盖空 blob 哈希、对象头格式、与 `sha1(blob 对象)` 公式一致、zlib 存取往返、基本 commit 解析、多 parent、多行消息、空对象默认值、续行忽略，以及内容逐字节敏感。

~~~bash
python -m unittest -v git_objects
~~~

完整代码如下：

~~~python
"""Git 对象基础：计算 blob 哈希并解析 commit 对象。"""

import hashlib
import zlib


def blob_object(data: bytes) -> bytes:
    return f"blob {len(data)}\0".encode("ascii") + data


def blob_hash(data: bytes) -> str:
    return hashlib.sha1(blob_object(data)).hexdigest()


def store_blob(data: bytes) -> bytes:
    return zlib.compress(blob_object(data))


def parse_commit(raw: bytes):
    text = raw.decode("utf-8", errors="replace")
    header_text, _, message = text.partition("\n\n")
    result = {"tree": "", "parent": [], "author": "", "committer": "", "message": message}
    for line in header_text.splitlines():
        if line.startswith(" "):
            continue
        key, _, value = line.partition(" ")
        if key == "parent":
            result["parent"].append(value)
        elif key in ("tree", "author", "committer"):
            result[key] = value
    return result


if __name__ == "__main__":
    import unittest

    class GitObjectsTest(unittest.TestCase):
        def test_blob_hash_empty(self):
            self.assertEqual(
                blob_hash(b""), "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
            )

        def test_blob_object_format(self):
            self.assertEqual(blob_object(b"hi"), b"blob 2\0hi")
            self.assertEqual(blob_object(b""), b"blob 0\0")

        def test_blob_hash_matches_git_formula(self):
            for data in (b"hello\n", b"\x00\x01\x02", "你好".encode("utf-8")):
                expected = hashlib.sha1(blob_object(data)).hexdigest()
                self.assertEqual(blob_hash(data), expected)

        def test_store_blob_roundtrip(self):
            compressed = store_blob(b"data")
            self.assertEqual(zlib.decompress(compressed), b"blob 4\0data")

        def test_parse_commit_basic(self):
            raw = (
                b"tree 4b825dc642cb6eb9a060e54bf8d69288fbee4904\n"
                b"author Alice <alice@example.com> 1700000000 +0800\n"
                b"committer Bob <bob@example.com> 1700000100 +0800\n"
                b"\n"
                b"Initial commit\n"
            )
            commit = parse_commit(raw)
            self.assertEqual(commit["tree"], "4b825dc642cb6eb9a060e54bf8d69288fbee4904")
            self.assertEqual(commit["parent"], [])
            self.assertEqual(commit["author"], "Alice <alice@example.com> 1700000000 +0800")
            self.assertEqual(commit["committer"], "Bob <bob@example.com> 1700000100 +0800")
            self.assertEqual(commit["message"], "Initial commit\n")

        def test_parse_commit_multiple_parents(self):
            raw = b"tree t\nparent aaa\nparent bbb\n\nmerge\n"
            self.assertEqual(parse_commit(raw)["parent"], ["aaa", "bbb"])

        def test_parse_commit_multiline_message(self):
            raw = b"tree t\n\nsubject line\n\nbody line 1\nbody line 2\n"
            self.assertEqual(
                parse_commit(raw)["message"], "subject line\n\nbody line 1\nbody line 2\n"
            )

        def test_parse_commit_missing_fields(self):
            commit = parse_commit(b"")
            self.assertEqual(
                commit,
                {"tree": "", "parent": [], "author": "", "committer": "", "message": ""},
            )

        def test_parse_commit_continuation_lines_ignored(self):
            raw = (
                b"tree t\n"
                b"parent p\n"
                b"author A <a@e> 1 +0000\n"
                b"committer C <c@e> 2 +0000\n"
                b"gpgsig -----BEGIN PGP SIGNATURE-----\n"
                b" abcdef\n"
                b" -----END PGP SIGNATURE-----\n"
                b"\n"
                b"message\n"
            )
            commit = parse_commit(raw)
            self.assertEqual(commit["tree"], "t")
            self.assertEqual(commit["parent"], ["p"])
            self.assertEqual(commit["author"], "A <a@e> 1 +0000")
            self.assertEqual(commit["message"], "message\n")

        def test_blob_hash_depends_on_exact_bytes(self):
            self.assertNotEqual(blob_hash(b"hello\n"), blob_hash(b"hello"))
            self.assertEqual(blob_hash(b"hello\n"), blob_hash(b"hello\n"))

    unittest.main()
~~~

## 工程思考

理解了对象格式，几个常见疑问就通了：同样的文件内容不管叫 `a.txt` 还是 `b.txt`，blob 哈希都一样，仓库只存一份；commit 里记录了 `tree` 和 `parent` 的哈希，改动历史会让后面所有提交的哈希连锁变化；`git cat-file -p <hash>` 读出来的就是 `blob_object` 去掉头之后的内容，`git hash-object <file>` 算的就是 `blob_hash`。`.git/objects` 里只有 zlib 压缩过的松散对象，对象本身不可变，所以 `git gc` 把松散对象打包成 packfile 不会改变任何哈希。

要注意 `blob_hash` 只处理 blob；tree 和 commit 对象各自有自己的头（`tree <len>\0`、`commit <len>\0`）。另外新仓库可以选择 SHA-256 对象格式，哈希算法不再是 SHA-1，但“类型 + 长度 + 内容”的结构不变。

## 升级方向

可以解析 tree 对象的二进制条目（mode、文件名、哈希）、验证 commit 的 GPG/SSH 签名、读取 packfile 中的压缩对象、支持 SHA-256 仓库，以及调用 `git hash-object` 与自算结果交叉验证。

## 参考资料

- [Pro Git: Git Internals - Git Objects](https://git-scm.com/book/en/v2/Git-Internals-Git-Objects)
- [Git: git-hash-object](https://git-scm.com/docs/git-hash-object)
- [Git: git-cat-file](https://git-scm.com/docs/git-cat-file)
- [Python hashlib](https://docs.python.org/3/library/hashlib.html)
