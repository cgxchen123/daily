---
title: "日志文件别无限变大：用大小阈值与保留份数做轮转"
date: 2026-12-14
category: automation
tags: [automation, logging, log-rotation, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 日志文件别无限变大：用大小阈值与保留份数做轮转

> 补档说明：本文归档日期为 2026-12-14；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

定时脚本、后台任务每天往同一个 `app.log` 追加日志，几个月后文件涨到几百 MB：打开慢、传输慢、磁盘迟早被写满。手动删掉又丢了排查线索。按天切文件名要处理日期格式与跨月；Linux 的 logrotate 是系统级工具，Windows 上没有；而自己写轮转脚本时，备份编号的顺序、最旧备份的清理、空文件的创建都很容易写错。

一个按大小触发的轮转函数可以很短：文件超过 `max_bytes` 时，把 `.1` 移到 `.2`、`.2` 移到 `.3`……删掉超出 `backup_count` 的最旧备份，再把当前日志改名为 `.1` 并新建空文件。逻辑简单，测试可以覆盖每一种边界。

## 核心原理

- **参数校验**：`max_bytes <= 0` 或 `backup_count <= 0` 抛 `ValueError`；日志文件不存在抛 `FileNotFoundError`。
- **阈值判断**：`stat().st_size <= max_bytes` 时不动文件，返回 `RotateResult(rotated=False)`；正好等于阈值也不轮转。
- **删除最旧备份**：如果 `app.log.{backup_count}` 存在，先删除并记录到 `removed`。
- **备份后移**：从 `backup_count - 1` 递减到 1，把 `app.log.i` 重命名为 `app.log.{i+1}`，用 `Path.replace()` 覆盖目标。
- **当前日志归档**：把 `app.log` 重命名为 `app.log.1`，再创建空文件 `app.log`，返回 `RotateResult(rotated=True, removed=...)`。

## 完整可运行代码

保存为 `log_rotate.py`，要求 Python 3.11+，只使用标准库。测试用临时目录覆盖未超阈值、正好等于阈值、首次轮转、备份移动与最旧删除、只保留一份、连续两次轮转的顺序，以及非法参数与文件不存在。

~~~bash
python -m unittest -v log_rotate
~~~

完整代码如下：

~~~python
from __future__ import annotations

import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RotateResult:
    rotated: bool
    removed: tuple[str, ...] = ()


def rotate_log(path: str | Path, *, max_bytes: int, backup_count: int) -> RotateResult:
    if max_bytes <= 0 or backup_count <= 0:
        raise ValueError("max_bytes and backup_count must be > 0")
    log_path = Path(path)
    if not log_path.exists():
        raise FileNotFoundError(str(log_path))
    if log_path.stat().st_size <= max_bytes:
        return RotateResult(rotated=False)
    removed: list[str] = []
    oldest = log_path.with_name(f"{log_path.name}.{backup_count}")
    if oldest.exists():
        oldest.unlink()
        removed.append(oldest.name)
    for index in range(backup_count - 1, 0, -1):
        source = log_path.with_name(f"{log_path.name}.{index}")
        if source.exists():
            source.replace(log_path.with_name(f"{log_path.name}.{index + 1}"))
    log_path.replace(log_path.with_name(f"{log_path.name}.1"))
    log_path.write_text("", encoding="utf-8")
    return RotateResult(rotated=True, removed=tuple(removed))


class LogRotateTests(unittest.TestCase):
    def test_below_threshold_is_not_rotated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "app.log"
            log.write_text("hello", encoding="utf-8")
            result = rotate_log(log, max_bytes=100, backup_count=3)
            self.assertFalse(result.rotated)
            self.assertEqual(log.read_text(encoding="utf-8"), "hello")
            self.assertFalse((Path(tmp) / "app.log.1").exists())

    def test_exact_threshold_is_not_rotated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "app.log"
            log.write_text("12345", encoding="utf-8")
            self.assertFalse(rotate_log(log, max_bytes=5, backup_count=2).rotated)
            self.assertEqual(log.read_text(encoding="utf-8"), "12345")

    def test_rotation_moves_content_to_first_backup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "app.log"
            log.write_text("x" * 11, encoding="utf-8")
            result = rotate_log(log, max_bytes=10, backup_count=3)
            self.assertTrue(result.rotated)
            self.assertEqual(log.read_text(encoding="utf-8"), "")
            self.assertEqual((Path(tmp) / "app.log.1").read_text(encoding="utf-8"), "x" * 11)

    def test_backups_are_shifted_and_oldest_removed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "app.log"
            log.write_text("third", encoding="utf-8")
            (Path(tmp) / "app.log.1").write_text("second", encoding="utf-8")
            (Path(tmp) / "app.log.2").write_text("first", encoding="utf-8")
            result = rotate_log(log, max_bytes=4, backup_count=2)
            self.assertTrue(result.rotated)
            self.assertEqual(result.removed, ("app.log.2",))
            self.assertEqual(log.read_text(encoding="utf-8"), "")
            self.assertEqual((Path(tmp) / "app.log.1").read_text(encoding="utf-8"), "third")
            self.assertEqual((Path(tmp) / "app.log.2").read_text(encoding="utf-8"), "second")
            self.assertFalse((Path(tmp) / "app.log.3").exists())

    def test_backup_count_one_keeps_only_latest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "app.log"
            log.write_text("new", encoding="utf-8")
            (Path(tmp) / "app.log.1").write_text("old", encoding="utf-8")
            result = rotate_log(log, max_bytes=1, backup_count=1)
            self.assertTrue(result.rotated)
            self.assertEqual(result.removed, ("app.log.1",))
            self.assertEqual((Path(tmp) / "app.log.1").read_text(encoding="utf-8"), "new")

    def test_repeated_rotations_preserve_order(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "app.log"
            log.write_text("first-entry", encoding="utf-8")
            rotate_log(log, max_bytes=3, backup_count=3)
            log.write_text("second-entry", encoding="utf-8")
            rotate_log(log, max_bytes=3, backup_count=3)
            self.assertEqual((Path(tmp) / "app.log.1").read_text(encoding="utf-8"), "second-entry")
            self.assertEqual((Path(tmp) / "app.log.2").read_text(encoding="utf-8"), "first-entry")

    def test_invalid_arguments_and_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "app.log"
            log.write_text("x", encoding="utf-8")
            with self.assertRaises(ValueError):
                rotate_log(log, max_bytes=0, backup_count=3)
            with self.assertRaises(ValueError):
                rotate_log(log, max_bytes=10, backup_count=0)
            with self.assertRaises(FileNotFoundError):
                rotate_log(Path(tmp) / "missing.log", max_bytes=10, backup_count=3)


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

Windows 上正在被写入的文件不能直接重命名，可能抛 `PermissionError`。轮转前要先关闭日志文件句柄，或者在写入模式上配合“按日期命名”的方案。多进程同时写同一个文件还会出现竞争：两个进程同时触发轮转可能互相覆盖，更稳的做法是每个进程写自己的日志文件，或者交给系统 logrotate 在进程外处理。

按大小轮转的代价是一天的日志可能分散在 `.1`、`.2` 里，排查时按编号从大到小拼起来看即可。`backup_count` 要结合磁盘空间和排查需求设置，比如 5 份 × 10 MB。生产环境如果用的是 Python 的 `logging`，标准库已经有 `logging.handlers.RotatingFileHandler`（按大小）与 `TimedRotatingFileHandler`（按时间），进程内场景优先用它们；本文的函数适合独立脚本、外部命令或需要自己控制文件布局的场景。

轮转后的空文件权限要正确，包含敏感信息的日志备份在删除前最好考虑覆盖或加密。

## 升级方向

可以给旧备份加 `.gz` 压缩、增加按日期命名模式、限制所有备份的总大小、提供 `dry_run` 只打印计划不实际移动，以及封装成 `logging.Handler` 或接入 cron 定期检查。

## 参考资料

- [Python logging.handlers.RotatingFileHandler](https://docs.python.org/3/library/logging.handlers.html#logging.handlers.RotatingFileHandler)
- [Python pathlib](https://docs.python.org/3/library/pathlib.html)
- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
- [logrotate(8) man page](https://man7.org/linux/man-pages/man8/logrotate.8.html)
