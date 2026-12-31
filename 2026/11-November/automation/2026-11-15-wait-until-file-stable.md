---
title: "文件到达后别立刻处理：等文件稳定再读取"
date: 2026-11-15
category: automation
tags: [automation, file-watch, reliability, python, etl]
difficulty: beginner
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 文件到达后别立刻处理：等文件稳定再读取

> 补档说明：本文归档日期为 2026-11-15；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

文件投递是最常见的自动化入口：合作方把 CSV 上传到共享目录、扫描仪把 PDF 写入挂载盘、上游系统用 SFTP 把导出文件放进来。很多脚本看到目录里出现文件就立刻读取，结果读到的是半写入内容：CSV 只有前几百行，JSON 截断在中途，压缩包打不开。

更隐蔽的是“先创建空文件再写入”的模式：文件已经存在，但大小还在增长，`exists()` 返回真并不代表内容完整。只靠 `sleep(5)` 又不可靠：大文件 5 秒写不完，小文件则白白等待。正确做法是观察文件的大小与修改时间，连续一段时间不再变化后再处理，同时设置超时避免永远等下去。

## 核心原理

`wait_until_stable` 循环采样文件的 `(st_size, st_mtime_ns)`：

- 每次采样与上一次比较，不同就更新“最近一次变化时间”并继续等待。
- 连续相同且距离最近一次变化超过 `stable_for` 秒，认为文件已经稳定，返回大小、修改时间与总等待时间。
- 文件还不存在（`FileNotFoundError`）时视为“尚未开始”，继续等待直到出现；中途消失也重新计时。
- 总耗时超过 `timeout` 抛 `TimeoutError`，避免目录里出现一个永远在写的文件时脚本卡死。
- 时钟、`sleep` 与 `stat` 函数都做成可注入参数：真实运行用 `time.monotonic`、`time.sleep` 与 `os.stat`，测试用假时钟与假采样序列，不依赖真实等待，结果完全确定。

`stable_for` 设得太短会误判（大文件写入中间可能停顿），太长会拖慢处理。经验值是大于一次写入缓冲的间隔，例如本地磁盘 1–2 秒、网络盘 3–5 秒；如果上游能提供临时文件 + 原子重命名，优先让上游改投递协议。

## 完整可运行代码

保存为 `stable_file.py`，要求 Python 3.11+，只使用标准库。命令行用法：`python stable_file.py upload.csv --stable-for 2 --timeout 30`；稳定后打印文件大小并返回 0，超时或参数非法返回 1。

~~~bash
python stable_file.py upload.csv
python -m unittest -v stable_file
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
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace


@dataclass(frozen=True)
class StableFile:
    size: int
    mtime_ns: int
    waited: float


def wait_until_stable(
    path: Path,
    *,
    stable_for: float = 2.0,
    timeout: float = 30.0,
    poll: float = 0.5,
    clock=time.monotonic,
    sleep=time.sleep,
    stat_fn=os.stat,
) -> StableFile:
    if stable_for < 0 or timeout <= 0 or poll <= 0:
        raise ValueError("stable_for must be >= 0, timeout and poll must be > 0")
    start = clock()
    current: tuple[int, int] | None = None
    since = start
    while True:
        now = clock()
        if now - start > timeout:
            raise TimeoutError(f"file did not stabilize within {timeout}s: {path}")
        try:
            info = stat_fn(path)
        except FileNotFoundError:
            current = None
        else:
            signature = (info.st_size, info.st_mtime_ns)
            if signature != current:
                current = signature
                since = now
            elif now - since >= stable_for:
                return StableFile(info.st_size, info.st_mtime_ns, now - start)
        sleep(poll)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Wait until a file stops changing before processing it.")
    parser.add_argument("path", type=Path)
    parser.add_argument("--stable-for", type=float, default=2.0)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--poll", type=float, default=0.5)
    args = parser.parse_args(argv)
    try:
        info = wait_until_stable(
            args.path,
            stable_for=args.stable_for,
            timeout=args.timeout,
            poll=args.poll,
        )
    except (TimeoutError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"stable: {args.path} size={info.size} waited={info.waited:.2f}s")
    return 0


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def st(size: int, mtime: int = 0):
    return SimpleNamespace(st_size=size, st_mtime_ns=mtime)


class StableFileTests(unittest.TestCase):
    def run_wait(self, probe, *, stable_for=2.0, timeout=10.0, poll=0.5):
        clock = FakeClock()
        calls = {"count": 0}

        def stat_fn(path):
            index = calls["count"]
            calls["count"] += 1
            return probe(index)

        return wait_until_stable(
            Path("upload.csv"),
            stable_for=stable_for,
            timeout=timeout,
            poll=poll,
            clock=clock,
            sleep=clock.sleep,
            stat_fn=stat_fn,
        )

    def test_stable_file_returns_after_window(self) -> None:
        result = self.run_wait(lambda n: st(100))
        self.assertEqual(result.size, 100)
        self.assertGreaterEqual(result.waited, 2.0)
        self.assertLessEqual(result.waited, 2.5)

    def test_growing_file_waits_until_stable(self) -> None:
        def probe(n):
            return st(10 * (n + 1) if n < 3 else 30)

        result = self.run_wait(probe)
        self.assertEqual(result.size, 30)
        self.assertEqual(result.waited, 3.0)

    def test_missing_file_then_appears(self) -> None:
        def probe(n):
            if n < 2:
                raise FileNotFoundError
            return st(7)

        result = self.run_wait(probe)
        self.assertEqual(result.size, 7)
        self.assertEqual(result.waited, 3.0)

    def test_timeout_when_file_keeps_growing(self) -> None:
        with self.assertRaises(TimeoutError):
            self.run_wait(lambda n: st(n + 1), stable_for=2.0, timeout=3.0)

    def test_timeout_when_file_never_appears(self) -> None:
        def probe(n):
            raise FileNotFoundError

        with self.assertRaises(TimeoutError):
            self.run_wait(probe, timeout=2.0)

    def test_zero_stable_for_requires_two_samples(self) -> None:
        result = self.run_wait(lambda n: st(5), stable_for=0.0)
        self.assertEqual(result.waited, 0.5)

    def test_invalid_arguments_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.run_wait(lambda n: st(1), stable_for=-1.0)
        with self.assertRaises(ValueError):
            self.run_wait(lambda n: st(1), timeout=0.0)
        with self.assertRaises(ValueError):
            self.run_wait(lambda n: st(1), poll=0.0)

    def test_cli_times_out_for_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.csv"
            self.assertEqual(main([str(missing), "--timeout", "0.1", "--poll", "0.05"]), 1)


if __name__ == "__main__":
    raise SystemExit(main())
~~~

## 工程思考

测试里的 `run_wait` 用假时钟与假 `stat` 序列，精确验证“增长中等待、稳定后返回、缺失后出现、永不结束超时”四种情况，不依赖真实文件与 `sleep`，因此不会偶发失败。真实使用时不需要改任何调用方式，默认参数就是 `time.monotonic`、`time.sleep` 与 `os.stat`。

这个函数只负责“等稳定”，不负责“判断内容是否合法”。文件稳定后仍应校验大小不为 0、CSV 表头完整、JSON 能解析，再进入业务处理。处理完成后最好把文件移动到 `processed/` 或 `failed/` 子目录，避免下次扫描重复处理；移动用同盘重命名，原子且快。

如果上游能配合，最稳妥的方案是让写入方先写 `.tmp` 文件，写完再 `rename` 成正式文件名；这样“出现即完整”。但在无法改变上游的共享目录、扫描仪、第三方系统场景里，观察大小与修改时间的稳定窗口仍是成本最低的兜底方案。

## 升级方向

可以把它包进目录监听循环：扫描目录里所有匹配后缀的文件，逐个等待稳定后处理；增加“处理中”锁文件避免多个实例重复处理；对网络文件系统可以同时检查文件能否独占打开（Windows 上文件被写入方占用时无法重命名，也是一种“未写完”的信号）。更复杂的流水线可以接入消息队列与文件到达事件，但底层仍应保留超时与稳定判断。

## 参考资料

- [Python os.stat](https://docs.python.org/3/library/os.html#os.stat)
- [Python time.monotonic](https://docs.python.org/3/library/time.html#time.monotonic)
- [Python pathlib](https://docs.python.org/3/library/pathlib.html)
