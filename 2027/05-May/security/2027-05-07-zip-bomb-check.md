---
title: "压缩包别直接解压：ZIP 炸弹与危险成员预检"
date: 2027-05-07
category: security
tags: [security, zip, zip-bomb, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 压缩包别直接解压：ZIP 炸弹与危险成员预检

## 真实痛点

用户上传一个 50 KB 的 ZIP，解压出来却可能塞满整个磁盘——这就是 ZIP 炸弹（压缩比极高的嵌套重复数据）。除了体积炸弹，压缩包里还可能藏着 `../evil.txt` 这样的路径穿越成员、绝对路径、反斜杠写法、超深目录或者符号链接成员，解压时都能把文件写到预期目录之外。**先读中央目录再决定是否解压**：`zipfile.ZipFile.infolist()` 不真正解压就能拿到每个成员的文件名、原始大小、压缩后大小与 Unix 权限位。写一个预检器，在解压前把这些风险全部列出来。

## 核心原理

- **`inspect_zip(path, *, max_members=1000, max_total_uncompressed=100MB, max_ratio=100, max_depth=10)`**：
  - 文件不存在或不是合法 ZIP（`BadZipFile`）抛 `ZipCheckError`；
  - 成员数超过 `max_members` → `too_many_members`；
  - 解压后总大小超过 `max_total_uncompressed` → `total_size_exceeded`（只报一次，附累计值）；
  - 单个成员 `file_size >= 1024` 且 `file_size / max(compress_size, 1) > max_ratio` → `high_compression_ratio`（小文件压缩比再高也不算炸弹，避免噪音；比值恰好等于阈值不报）；
  - 成员名以 `/` 或 `\` 开头、第二个字符是盘符冒号（如 `C:/`）、包含反斜杠、或任一路径段是 `..` → `unsafe_path`；
  - 路径段数超过 `max_depth` → `path_too_deep`；
  - `external_attr >> 16` 经 `stat.S_ISLNK` 判定为符号链接 → `symlink_member`。
  - 返回 `{"ok", "findings": [{"rule", "name", "detail"}], "member_count", "total_uncompressed", "max_ratio"}`；`max_ratio` 是压缩比最大的成员的比值。

## 完整可运行代码

保存为 `zip_bomb_check.py`，要求 Python 3.11+，只使用标准库。测试用 `tempfile` 与 `zipfile` 构造真实压缩包，覆盖正常 ZIP 通过、空 ZIP、非 ZIP 文件报错、文件不存在报错、成员数超限、高压缩比全零文件、小文件忽略压缩比、总解压大小超限、`../` 路径穿越、绝对路径、Windows 盘符路径、反斜杠路径、过深路径、正常深度通过、符号链接成员（`S_IFLNK` 权限位）、多问题同时报告、压缩比边界相等不报，以及不压缩（STORED）成员比值为 1，共 18 个用例。

~~~bash
python -m unittest -v zip_bomb_check
~~~

完整代码如下：

~~~python
"""Pre-flight checks for ZIP archives before extraction."""

from __future__ import annotations

import stat
import zipfile
from pathlib import Path


class ZipCheckError(ValueError):
    pass


def _is_unsafe_path(name: str) -> bool:
    if name.startswith(("/", "\\")):
        return True
    if len(name) >= 2 and name[1] == ":" and name[0].isalpha():
        return True
    if "\\" in name:
        return True
    return any(part == ".." for part in name.split("/"))


def _is_symlink(info: zipfile.ZipInfo) -> bool:
    return stat.S_ISLNK(info.external_attr >> 16)


def inspect_zip(
    path,
    *,
    max_members: int = 1000,
    max_total_uncompressed: int = 100 * 1024 * 1024,
    max_ratio: float = 100.0,
    max_depth: int = 10,
) -> dict:
    file_path = Path(path)
    if not file_path.is_file():
        raise ZipCheckError(f"file does not exist: {file_path}")
    try:
        archive = zipfile.ZipFile(file_path)
    except zipfile.BadZipFile as exc:
        raise ZipCheckError(f"not a valid zip archive: {exc}") from exc
    with archive:
        infos = archive.infolist()
        findings: list[dict] = []
        if len(infos) > max_members:
            findings.append(
                {
                    "rule": "too_many_members",
                    "name": None,
                    "detail": f"{len(infos)} members exceed limit {max_members}",
                }
            )
        total = 0
        total_reported = False
        highest_ratio = 0.0
        for info in infos:
            name = info.filename
            size = info.file_size
            compressed = info.compress_size
            total += size
            if not total_reported and total > max_total_uncompressed:
                findings.append(
                    {
                        "rule": "total_size_exceeded",
                        "name": None,
                        "detail": f"uncompressed size {total} exceeds limit {max_total_uncompressed}",
                    }
                )
                total_reported = True
            ratio = size / max(compressed, 1)
            highest_ratio = max(highest_ratio, ratio)
            if size >= 1024 and ratio > max_ratio:
                findings.append(
                    {
                        "rule": "high_compression_ratio",
                        "name": name,
                        "detail": f"ratio {ratio:.1f} exceeds limit {max_ratio}",
                    }
                )
            if _is_unsafe_path(name):
                findings.append(
                    {
                        "rule": "unsafe_path",
                        "name": name,
                        "detail": "path escapes the extraction directory or uses non-portable separators",
                    }
                )
            depth = len([part for part in name.split("/") if part])
            if depth > max_depth:
                findings.append(
                    {
                        "rule": "path_too_deep",
                        "name": name,
                        "detail": f"depth {depth} exceeds limit {max_depth}",
                    }
                )
            if _is_symlink(info):
                findings.append(
                    {
                        "rule": "symlink_member",
                        "name": name,
                        "detail": "archive contains a symbolic link",
                    }
                )
    return {
        "ok": not findings,
        "findings": findings,
        "member_count": len(infos),
        "total_uncompressed": total,
        "max_ratio": highest_ratio,
    }


if __name__ == "__main__":
    import tempfile
    import unittest

    class ZipBombCheckTests(unittest.TestCase):
        def make_zip(self, entries, compression=zipfile.ZIP_DEFLATED):
            temp = tempfile.TemporaryDirectory()
            self.addCleanup(temp.cleanup)
            path = Path(temp.name) / "test.zip"
            with zipfile.ZipFile(path, "w", compression=compression) as archive:
                for name, data in entries.items():
                    archive.writestr(name, data)
            return path

        def make_raw_zip(self):
            temp = tempfile.TemporaryDirectory()
            self.addCleanup(temp.cleanup)
            return Path(temp.name) / "test.zip"

        def rules(self, result):
            return [finding["rule"] for finding in result["findings"]]

        def test_normal_zip_passes(self):
            path = self.make_zip({"docs/readme.txt": b"hello world", "src/main.py": b"print(1)\n"})
            result = inspect_zip(path)
            self.assertTrue(result["ok"], result["findings"])
            self.assertEqual(result["member_count"], 2)
            self.assertEqual(result["total_uncompressed"], len(b"hello world") + len(b"print(1)\n"))

        def test_empty_zip_passes(self):
            path = self.make_raw_zip()
            with zipfile.ZipFile(path, "w"):
                pass
            result = inspect_zip(path)
            self.assertTrue(result["ok"])
            self.assertEqual(result["member_count"], 0)

        def test_not_a_zip_raises(self):
            temp = tempfile.TemporaryDirectory()
            self.addCleanup(temp.cleanup)
            path = Path(temp.name) / "plain.txt"
            path.write_text("not a zip", encoding="utf-8")
            with self.assertRaises(ZipCheckError):
                inspect_zip(path)

        def test_missing_file_raises(self):
            temp = tempfile.TemporaryDirectory()
            self.addCleanup(temp.cleanup)
            with self.assertRaises(ZipCheckError):
                inspect_zip(Path(temp.name) / "missing.zip")

        def test_too_many_members(self):
            path = self.make_zip({"a.txt": b"a", "b.txt": b"b", "c.txt": b"c"})
            result = inspect_zip(path, max_members=2)
            self.assertFalse(result["ok"])
            self.assertIn("too_many_members", self.rules(result))

        def test_high_compression_ratio(self):
            path = self.make_zip({"zeros.bin": b"\x00" * 200_000})
            result = inspect_zip(path, max_ratio=50)
            self.assertFalse(result["ok"])
            self.assertIn("high_compression_ratio", self.rules(result))
            self.assertGreater(result["max_ratio"], 50)

        def test_small_files_ignore_ratio(self):
            path = self.make_zip({"tiny.txt": b"\x00" * 10})
            result = inspect_zip(path, max_ratio=2)
            self.assertTrue(result["ok"], result["findings"])

        def test_total_uncompressed_exceeded(self):
            path = self.make_zip({"a.txt": b"a" * 100, "b.txt": b"b" * 100})
            result = inspect_zip(path, max_total_uncompressed=150)
            self.assertFalse(result["ok"])
            self.assertIn("total_size_exceeded", self.rules(result))

        def test_path_traversal_detected(self):
            path = self.make_zip({"../evil.txt": b"x"})
            result = inspect_zip(path)
            self.assertIn("unsafe_path", self.rules(result))

        def test_absolute_path_detected(self):
            path = self.make_zip({"/etc/passwd": b"x"})
            self.assertIn("unsafe_path", self.rules(inspect_zip(path)))

        def test_windows_drive_path_detected(self):
            path = self.make_zip({"C:/evil.txt": b"x"})
            self.assertIn("unsafe_path", self.rules(inspect_zip(path)))

        def test_backslash_path_detected(self):
            path = self.make_zip({"..\\evil.txt": b"x"})
            self.assertIn("unsafe_path", self.rules(inspect_zip(path)))

        def test_deep_path_detected(self):
            path = self.make_zip({"a/b/c/d/e/f.txt": b"x"})
            result = inspect_zip(path, max_depth=3)
            self.assertIn("path_too_deep", self.rules(result))

        def test_normal_depth_passes(self):
            path = self.make_zip({"a/b/file.txt": b"x"})
            result = inspect_zip(path, max_depth=3)
            self.assertTrue(result["ok"], result["findings"])

        def test_symlink_member_detected(self):
            path = self.make_raw_zip()
            info = zipfile.ZipInfo("link")
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr(info, "target")
            result = inspect_zip(path)
            self.assertIn("symlink_member", self.rules(result))

        def test_multiple_problems_reported(self):
            path = self.make_zip({"../zeros.bin": b"\x00" * 200_000, "b.txt": b"b", "c.txt": b"c"})
            result = inspect_zip(path, max_members=2, max_ratio=50)
            found = set(self.rules(result))
            self.assertTrue({"too_many_members", "high_compression_ratio", "unsafe_path"} <= found)

        def test_ratio_boundary_is_inclusive(self):
            path = self.make_zip({"data.bin": b"\x00" * 2048}, compression=zipfile.ZIP_STORED)
            result = inspect_zip(path, max_ratio=1.0)
            self.assertTrue(result["ok"], result["findings"])

        def test_stored_compression_ratio_is_one(self):
            path = self.make_zip({"data.bin": b"abc" * 1000}, compression=zipfile.ZIP_STORED)
            result = inspect_zip(path)
            self.assertAlmostEqual(result["max_ratio"], 1.0)

    unittest.main()
~~~

## 工程思考

ZIP 炸弹检测的关键是**不解压就估算**：`infolist()` 只读中央目录，`file_size` 与 `compress_size` 是头里声明的值（恶意构造的包可能撒谎，所以真正解压时仍应限制写入总量，可参考 gzip 上限那篇的流式计数思路）。`max_ratio` 设 100 是经验值——正常文本能压到 10–20 倍，全零数据能到 1000 倍以上；阈值太低会误伤正常压缩包，太高挡不住炸弹，按业务调整。

路径检查要在解压前做，并且**解压后也要用 `Path.resolve()` 确认目标仍在目标目录内**——两层防护更稳。符号链接成员尤其危险：解压出指向 `/etc` 的链接后，后续写入可能穿过链接写到别处。真正解压时用 `zipfile.ZipFile.extract` 会过滤部分危险路径，但自己预检并拒绝整个包更明确。

## 升级方向

可以支持 `tar.gz` 成员的同类检查（注意 tar 也有符号链接与路径穿越）、解压时按字节流计数强制上限、把 findings 输出为 JSON 报告接入上传接口，以及对嵌套压缩包（zip 里套 zip）递归预检。

## 参考资料

- [Python zipfile — Work with ZIP archives](https://docs.python.org/3/library/zipfile.html)
- [Python stat — Interpreting stat() results](https://docs.python.org/3/library/stat.html)
- [OWASP: File Upload Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html)
- [CWE-409: Improper Handling of Highly Compressed Data (Data Amplification)](https://cwe.mitre.org/data/definitions/409.html)
