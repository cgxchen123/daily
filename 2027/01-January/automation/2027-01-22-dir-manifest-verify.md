---
title: "目录被改了什么？用哈希清单校验发布包与备份"
date: 2027-01-22
category: automation
tags: [automation, manifest, sha256, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 目录被改了什么？用哈希清单校验发布包与备份

## 真实痛点

发布包上传后再下载回来，内容还是原来的吗？备份跑完了，目录里的文件有没有被误删或改动？增量同步之后，两边是否完全一致？只看文件数量或大小不够——同样大小的文件内容可能不同，少一个文件多一个文件也容易漏看。把目录里每个文件的路径、大小和 SHA-256 记成一份清单，校验时重新生成当前清单并对比，就能精确列出缺失、改动和新增的文件。

## 核心原理

- **`file_digest(path)`**：按 64 KiB 分块流式读取文件计算 SHA-256，大文件不会占满内存。
- **`build_manifest(root)`**：递归遍历目录，跳过 `.git`、`node_modules`、`__pycache__`、`.venv`、`dist`、`build`，为每个文件记录 `{"sha256": ..., "size": ...}`，键是相对路径（统一 `/` 分隔）；排序遍历保证输出确定。
- **`verify_manifest(root, manifest)`**：重新生成当前清单并对比，返回三类差异：`missing`（清单里有但目录里没有）、`changed`（两边都有但 SHA-256 不同）、`extra`（目录里有但清单里没有）。
- **`save_manifest(path, manifest)` / `load_manifest(path)`**：清单存成缩进、键排序的 JSON，方便提交、对比和存档。

## 完整可运行代码

保存为 `dir_manifest.py`，要求 Python 3.11+，只使用标准库。测试覆盖哈希与大小记录、跳过忽略目录、检测改动/缺失/新增、干净目录零差异、相同大小不同内容、保存与读取往返、确定性输出，以及空目录。

~~~bash
python -m unittest -v dir_manifest
~~~

完整代码如下：

~~~python
"""目录清单：生成文件哈希清单并校验目录是否被改动。"""

import hashlib
import json
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "dist", "build"}


def file_digest(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_manifest(root):
    root = Path(root)
    manifest = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        manifest[rel.as_posix()] = {
            "sha256": file_digest(path),
            "size": path.stat().st_size,
        }
    return manifest


def verify_manifest(root, manifest):
    current = build_manifest(root)
    missing = sorted(set(manifest) - set(current))
    extra = sorted(set(current) - set(manifest))
    changed = sorted(
        rel
        for rel in set(manifest) & set(current)
        if manifest[rel]["sha256"] != current[rel]["sha256"]
    )
    return {"missing": missing, "changed": changed, "extra": extra}


def save_manifest(path, manifest):
    Path(path).write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def load_manifest(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


if __name__ == "__main__":
    import tempfile
    import unittest

    class DirManifestTest(unittest.TestCase):
        def test_build_manifest_records_hash_and_size(self):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "a.txt").write_text("hello", encoding="utf-8")
                manifest = build_manifest(root)
                self.assertEqual(
                    manifest["a.txt"],
                    {
                        "sha256": "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
                        "size": 5,
                    },
                )

        def test_build_manifest_skips_ignored_dirs(self):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "src").mkdir()
                (root / "src" / "app.py").write_text("print(1)\n", encoding="utf-8")
                (root / "node_modules").mkdir()
                (root / "node_modules" / "x.js").write_text("1\n", encoding="utf-8")
                (root / ".git").mkdir()
                (root / ".git" / "config").write_text("[core]\n", encoding="utf-8")
                self.assertEqual(list(build_manifest(root)), ["src/app.py"])

        def test_verify_manifest_detects_change(self):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                target = root / "a.txt"
                target.write_text("hello", encoding="utf-8")
                manifest = build_manifest(root)
                target.write_text("hello world", encoding="utf-8")
                report = verify_manifest(root, manifest)
                self.assertEqual(report["changed"], ["a.txt"])
                self.assertEqual(report["missing"], [])
                self.assertEqual(report["extra"], [])

        def test_verify_manifest_detects_missing(self):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                target = root / "a.txt"
                target.write_text("hello", encoding="utf-8")
                manifest = build_manifest(root)
                target.unlink()
                report = verify_manifest(root, manifest)
                self.assertEqual(report["missing"], ["a.txt"])
                self.assertEqual(report["changed"], [])

        def test_verify_manifest_detects_extra(self):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "a.txt").write_text("hello", encoding="utf-8")
                manifest = build_manifest(root)
                (root / "b.txt").write_text("new", encoding="utf-8")
                report = verify_manifest(root, manifest)
                self.assertEqual(report["extra"], ["b.txt"])

        def test_verify_manifest_clean_returns_empty(self):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "a.txt").write_text("hello", encoding="utf-8")
                manifest = build_manifest(root)
                self.assertEqual(
                    verify_manifest(root, manifest),
                    {"missing": [], "changed": [], "extra": []},
                )

        def test_verify_detects_same_size_different_content(self):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                target = root / "a.txt"
                target.write_text("abc", encoding="utf-8")
                manifest = build_manifest(root)
                target.write_text("abd", encoding="utf-8")
                self.assertEqual(verify_manifest(root, manifest)["changed"], ["a.txt"])

        def test_save_and_load_manifest_roundtrip(self):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "a.txt").write_text("hello", encoding="utf-8")
                manifest = build_manifest(root)
                path = root / "manifest.json"
                save_manifest(path, manifest)
                self.assertEqual(load_manifest(path), manifest)
                self.assertIn('"a.txt"', path.read_text(encoding="utf-8"))

        def test_manifest_is_deterministic(self):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "b.txt").write_text("b", encoding="utf-8")
                (root / "a.txt").write_text("a", encoding="utf-8")
                self.assertEqual(build_manifest(root), build_manifest(root))
                self.assertEqual(list(build_manifest(root)), ["a.txt", "b.txt"])

        def test_empty_directory_manifest(self):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                manifest = build_manifest(root)
                self.assertEqual(manifest, {})
                self.assertEqual(
                    verify_manifest(root, manifest),
                    {"missing": [], "changed": [], "extra": []},
                )

    unittest.main()
~~~

## 工程思考

清单文件本身不要放在被扫描的目录里，否则 `build_manifest` 会把它也算进去、校验时变成 `extra`；放外面或者给它加忽略规则。如果担心清单被篡改，可以对清单再做一次签名或 HMAC（前面写过校验和与签名），否则攻击者改了文件再改清单，校验就失效了。

校验大目录时每次都算全部文件的 SHA-256 可能很慢，可以先用 `size` 快速比对，只对大小相同的文件算哈希；或者按修改时间筛选候选。`verify_manifest` 的三类差异输出很适合接进自动化：发布流水线下载产物后跑一次，备份任务结束后跑一次，同步任务结束时跑一次，有差异就告警并列出具体文件。

## 升级方向

可以排除清单文件自身与自定义忽略模式、按大小/时间先预筛再算哈希、给清单加 HMAC 或签名、生成增量清单只记录变更，以及把差异输出成可读的 Markdown 或 JSON 报告。

## 参考资料

- [Python hashlib](https://docs.python.org/3/library/hashlib.html)
- [Python pathlib](https://docs.python.org/3/library/pathlib.html)
- [Python json](https://docs.python.org/3/library/json.html)
- [SLSA: Supply-chain Levels for Software Artifacts](https://slsa.dev/)
