---
title: "清理旧文件先别直接删：用保留窗口、dry-run 与路径边界保护"
date: 2026-11-22
category: engineering
tags: [engineering, cleanup, retention, file-safety, python]
difficulty: beginner
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 清理旧文件先别直接删：用保留窗口、dry-run 与路径边界保护

> 补档说明：本文归档日期为 2026-11-22；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

日志、导出文件、临时备份越积越多，清理脚本却经常出事：条件写反把新文件删了、递归遍历跟着符号链接跑出目录、保留数量没算对把唯一备份删掉、第一次运行就直接 `unlink` 没有预览。清理是不可逆操作，一旦删错很难恢复。

安全清理应该具备四个习惯：先 dry-run 只列出候选、设置保留窗口（按天数并且至少保留最新 N 个）、只处理普通文件并跳过符号链接、删除前再次确认解析后的路径仍在允许的根目录内。把这些规则写进脚本并用测试覆盖，清理才能放心定时执行。

## 核心原理

候选文件的判定规则：

1. 只遍历 `root` 下匹配 `pattern`（默认 `*`）的普通文件，跳过目录与符号链接（`path.is_symlink()`）。
2. 按修改时间 `st_mtime` 从旧到新排序；最新 `keep_latest` 个文件始终保留，不受天数限制（防止“全部文件都超过 30 天”时把目录清空）。
3. 其余文件若满足 `now - mtime > older_than_days * 86400`，列为候选。
4. `prune()` 默认 `dry_run=True`，只返回候选列表不删除；`dry_run=False` 时才调用 `unlink()`。
5. 删除前对每个候选调用 `resolve()` 并检查 `is_relative_to(root.resolve())`，防止通过符号链接或特殊路径逃出根目录；不在根目录内的路径直接跳过。
6. 参数校验：`older_than_days < 0` 或 `keep_latest < 0` 直接抛 `ValueError`，避免负数把条件写反。

时间 `now` 作为参数传入，测试可以用固定时间戳构造文件的 `mtime`，不依赖真实时钟。

## 完整可运行代码

保存为 `prune_files.py`，要求 Python 3.11+，只使用标准库。命令行默认 dry-run，加 `--delete` 才真正删除；`--pattern "*.log"` 只清理匹配的文件。

~~~bash
python prune_files.py --root ./logs --older-than-days 30 --keep-latest 5
python prune_files.py --root ./logs --older-than-days 30 --keep-latest 5 --delete
python -m unittest -v prune_files
~~~

完整代码如下：

~~~python
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path


def find_candidates(
    root: Path,
    *,
    older_than_days: float,
    now: float,
    keep_latest: int = 0,
    pattern: str = "*",
) -> list[Path]:
    if older_than_days < 0 or keep_latest < 0:
        raise ValueError("older_than_days and keep_latest must be non-negative")
    if not root.is_dir():
        return []
    files = [path for path in root.rglob(pattern) if path.is_file() and not path.is_symlink()]
    ordered = sorted(files, key=lambda path: (path.stat().st_mtime, path.name))
    protected = set(ordered[-keep_latest:]) if keep_latest else set()
    cutoff = older_than_days * 86400
    return [
        path
        for path in ordered
        if path not in protected and now - path.stat().st_mtime > cutoff
    ]


def prune(
    root: Path,
    *,
    older_than_days: float,
    now: float,
    keep_latest: int = 0,
    dry_run: bool = True,
    pattern: str = "*",
) -> list[Path]:
    root_resolved = root.resolve()
    candidates = find_candidates(
        root,
        older_than_days=older_than_days,
        now=now,
        keep_latest=keep_latest,
        pattern=pattern,
    )
    targets: list[Path] = []
    for path in candidates:
        if not path.resolve().is_relative_to(root_resolved):
            continue
        if not dry_run:
            path.unlink()
        targets.append(path)
    return targets


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prune old files with a retention window and dry-run preview.")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--older-than-days", type=float, required=True)
    parser.add_argument("--keep-latest", type=int, default=0)
    parser.add_argument("--pattern", default="*")
    parser.add_argument("--delete", action="store_true", help="actually delete files; default is dry-run")
    args = parser.parse_args(argv)
    try:
        targets = prune(
            args.root,
            older_than_days=args.older_than_days,
            now=time.time(),
            keep_latest=args.keep_latest,
            dry_run=not args.delete,
            pattern=args.pattern,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    verb = "deleted" if args.delete else "would delete"
    for path in targets:
        print(f"{verb}: {path}")
    print(f"{verb} {len(targets)} file(s)")
    return 0


class PruneFilesTests(unittest.TestCase):
    NOW = 1_800_000_000.0

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.files = {}
        for name, age_days in [("oldest.log", 40), ("old.log", 35), ("mid.log", 10), ("new.log", 5), ("newest.log", 1)]:
            path = self.root / name
            path.write_text(name, encoding="utf-8", newline="\n")
            timestamp = self.NOW - age_days * 86400
            os.utime(path, (timestamp, timestamp))
            self.files[name] = path

    def tearDown(self) -> None:
        self.temp.cleanup()

    def names(self, paths: list[Path]) -> list[str]:
        return [path.name for path in paths]

    def test_candidates_by_age(self) -> None:
        candidates = find_candidates(self.root, older_than_days=30, now=self.NOW)
        self.assertEqual(self.names(candidates), ["oldest.log", "old.log"])

    def test_keep_latest_protects_newest_files(self) -> None:
        candidates = find_candidates(self.root, older_than_days=30, now=self.NOW, keep_latest=4)
        self.assertEqual(self.names(candidates), ["oldest.log"])
        self.assertEqual(find_candidates(self.root, older_than_days=30, now=self.NOW, keep_latest=5), [])
        self.assertEqual(
            self.names(find_candidates(self.root, older_than_days=30, now=self.NOW, keep_latest=3)),
            ["oldest.log", "old.log"],
        )

    def test_pattern_filters_files(self) -> None:
        (self.root / "note.txt").write_text("keep", encoding="utf-8", newline="\n")
        old_timestamp = self.NOW - 90 * 86400
        os.utime(self.root / "note.txt", (old_timestamp, old_timestamp))
        candidates = find_candidates(self.root, older_than_days=30, now=self.NOW, pattern="*.log")
        self.assertEqual(self.names(candidates), ["oldest.log", "old.log"])

    def test_dry_run_does_not_delete(self) -> None:
        targets = prune(self.root, older_than_days=30, now=self.NOW, dry_run=True)
        self.assertEqual(self.names(targets), ["oldest.log", "old.log"])
        self.assertTrue(self.files["oldest.log"].exists())
        self.assertTrue(self.files["old.log"].exists())

    def test_delete_removes_only_candidates(self) -> None:
        targets = prune(self.root, older_than_days=30, now=self.NOW, dry_run=False)
        self.assertEqual(self.names(targets), ["oldest.log", "old.log"])
        self.assertFalse(self.files["oldest.log"].exists())
        self.assertFalse(self.files["old.log"].exists())
        self.assertTrue(self.files["mid.log"].exists())
        self.assertTrue(self.files["newest.log"].exists())

    def test_symlink_is_skipped(self) -> None:
        outside = Path(self.temp.name).parent / f"outside-{os.getpid()}.log"
        outside.write_text("outside", encoding="utf-8", newline="\n")
        old_timestamp = self.NOW - 90 * 86400
        os.utime(outside, (old_timestamp, old_timestamp))
        link = self.root / "link.log"
        try:
            os.symlink(outside, link)
        except (OSError, NotImplementedError):
            outside.unlink(missing_ok=True)
            self.skipTest("symlinks are not available in this environment")
        try:
            candidates = find_candidates(self.root, older_than_days=30, now=self.NOW)
            self.assertNotIn(link, candidates)
            prune(self.root, older_than_days=30, now=self.NOW, dry_run=False)
            self.assertTrue(outside.exists())
        finally:
            outside.unlink(missing_ok=True)

    def test_invalid_arguments_rejected(self) -> None:
        with self.assertRaises(ValueError):
            find_candidates(self.root, older_than_days=-1, now=self.NOW)
        with self.assertRaises(ValueError):
            find_candidates(self.root, older_than_days=30, now=self.NOW, keep_latest=-1)

    def test_cli_dry_run_then_delete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.log"
            path.write_text("x", encoding="utf-8", newline="\n")
            old_timestamp = time.time() - 40 * 86400
            os.utime(path, (old_timestamp, old_timestamp))
            self.assertEqual(main(["--root", tmp, "--older-than-days", "30"]), 0)
            self.assertTrue(path.exists())
            self.assertEqual(main(["--root", tmp, "--older-than-days", "30", "--delete"]), 0)
            self.assertFalse(path.exists())


if __name__ == "__main__":
    raise SystemExit(main())
~~~

## 工程思考

“至少保留最新 N 个”是防止误删的关键：如果所有文件都超过保留天数（比如服务停了一周），只按天数会把整个目录清空，而 `keep_latest` 能保证总有最近的数据可用。按 `mtime` 判断也有局限：复制或解压会改变修改时间，必要时可以改成解析文件名中的日期，或者同时保留两种判断。

符号链接在清理脚本里尤其危险：一个指向外部目录的链接可能让 `rglob` 或删除操作影响到根目录之外。示例在收集阶段就跳过链接，删除前又用 `resolve().is_relative_to(root)` 二次校验，双重保护。测试里对无法创建符号链接的环境（例如未开启开发者模式的 Windows）会自动跳过该用例，其余逻辑不受影响。真正删除前先把候选列表输出并保存（例如重定向到日志文件），出问题时至少知道删了什么。

这个脚本可以和定时任务配合：先每天 dry-run 输出候选，确认规则稳定后再改为 `--delete`；也可以先只清理最旧的一批、观察一段时间再放宽窗口。

## 升级方向

可以增加按总大小清理（超过配额时从最旧删起）、按文件名日期解析、把每次删除记录成 JSON 审计日志、以及支持排除规则（如 `--exclude "*.keep"`）。在 CI 或服务器上运行时，建议把 `--delete` 与定时器分开配置，并给脚本加只读挂载测试或单元测试，避免规则改动引入误删。

## 参考资料

- [Python pathlib](https://docs.python.org/3/library/pathlib.html)
- [Python os.utime](https://docs.python.org/3/library/os.html#os.utime)
- [Python pathlib.Path.is_relative_to](https://docs.python.org/3/library/pathlib.html#pathlib.PurePath.is_relative_to)
- [Python argparse](https://docs.python.org/3/library/argparse.html)
