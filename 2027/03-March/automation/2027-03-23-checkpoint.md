---
title: "任务断点续跑：JSON 检查点与原子写入"
date: 2027-03-23
category: automation
tags: [automation, checkpoint, atomic, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 任务断点续跑：JSON 检查点与原子写入

## 真实痛点

批量任务跑了 800 个文件，进程被 OOM 杀掉，重启后从第 1 个重新开始——前面的时间全白费。简单做法是把「已完成」列表存成 JSON，但直接 `write_text` 覆盖有两个问题：写到一半断电/崩溃会留下半个文件，下次读取 `json.loads` 直接抛异常；或者把列表写进文件时先清空再写，中间失败状态就丢了。正确做法是「写临时文件 + `os.replace` 原子替换」，读取时对损坏文件容错，把已完成项当集合查询。

## 核心原理

- **`Checkpoint(path)`**：初始化时 `_load()` 读取已有状态——文件不存在、JSON 损坏、不是列表都当作空；列表里只保留字符串项（过滤掉脏数据）。
- **`is_done(item)`**：判断某项是否已完成。
- **`mark_done(item)`**：已完成返回 `False`；否则追加到列表并 `_save()`，返回 `True`。
- **`_save()`**：确保父目录存在；把 JSON 写到同目录的 `checkpoint.json.tmp`，再 `os.replace(tmp, path)` 原子替换——替换在同一文件系统上是原子操作，读者要么看到旧文件、要么看到新文件，不会看到半截内容；保存后不残留 `.tmp` 文件。
- **`remaining(items)`**：按原顺序返回尚未完成的项，直接喂给任务循环。
- **`reset()`**：清空内存状态并删除文件（文件不存在也安全）。

## 完整可运行代码

保存为 `checkpoint.py`，要求 Python 3.11+，只使用标准库。测试覆盖新检查点为空、`mark_done` 记录与重复调用、跨实例持久化、`remaining` 保持顺序、损坏 JSON 与非列表 JSON 容错、非字符串项过滤、不残留 `.tmp`、父目录自动创建、`reset` 清空与删除，以及文件不存在时 `reset` 安全。

~~~bash
python -m unittest -v checkpoint
~~~

完整代码如下：

~~~python
"""任务断点：用 JSON 文件记录已完成项，原子写入并支持断点续跑。"""

import json
import os
from pathlib import Path


class Checkpoint:
    def __init__(self, path):
        self.path = Path(path)
        self._done = self._load()

    def _load(self):
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        if not isinstance(data, list):
            return []
        return [item for item in data if isinstance(item, str)]

    def is_done(self, item):
        return item in self._done

    def mark_done(self, item):
        if item in self._done:
            return False
        self._done.append(item)
        self._save()
        return True

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self._done, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def remaining(self, items):
        return [item for item in items if item not in self._done]

    def reset(self):
        self._done = []
        if self.path.exists():
            self.path.unlink()


if __name__ == "__main__":
    import tempfile
    import unittest

    class CheckpointTest(unittest.TestCase):
        def setUp(self):
            self.tempdir = tempfile.TemporaryDirectory()
            self.path = Path(self.tempdir.name) / "state" / "checkpoint.json"

        def tearDown(self):
            self.tempdir.cleanup()

        def test_new_checkpoint_is_empty(self):
            checkpoint = Checkpoint(self.path)
            self.assertFalse(checkpoint.is_done("a"))
            self.assertEqual(checkpoint.remaining(["a", "b"]), ["a", "b"])

        def test_mark_done_tracks_item(self):
            checkpoint = Checkpoint(self.path)
            self.assertTrue(checkpoint.mark_done("a"))
            self.assertTrue(checkpoint.is_done("a"))
            self.assertEqual(checkpoint.remaining(["a", "b"]), ["b"])

        def test_mark_done_twice_returns_false(self):
            checkpoint = Checkpoint(self.path)
            checkpoint.mark_done("a")
            self.assertFalse(checkpoint.mark_done("a"))

        def test_state_persists_across_instances(self):
            Checkpoint(self.path).mark_done("a")
            reloaded = Checkpoint(self.path)
            self.assertTrue(reloaded.is_done("a"))
            self.assertFalse(reloaded.is_done("b"))

        def test_remaining_preserves_order(self):
            checkpoint = Checkpoint(self.path)
            checkpoint.mark_done("b")
            self.assertEqual(checkpoint.remaining(["a", "b", "c"]), ["a", "c"])

        def test_corrupt_json_treated_as_empty(self):
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text("{not json", encoding="utf-8")
            checkpoint = Checkpoint(self.path)
            self.assertEqual(checkpoint.remaining(["a"]), ["a"])

        def test_non_list_json_treated_as_empty(self):
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text('{"done": ["a"]}', encoding="utf-8")
            self.assertFalse(Checkpoint(self.path).is_done("a"))

        def test_non_string_items_filtered(self):
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text('["a", 1, null, "b"]', encoding="utf-8")
            checkpoint = Checkpoint(self.path)
            self.assertTrue(checkpoint.is_done("a"))
            self.assertTrue(checkpoint.is_done("b"))
            self.assertFalse(checkpoint.is_done("1"))

        def test_no_tmp_file_left_behind(self):
            checkpoint = Checkpoint(self.path)
            checkpoint.mark_done("a")
            self.assertEqual([item.name for item in self.path.parent.iterdir()], ["checkpoint.json"])

        def test_parent_directory_created(self):
            Checkpoint(self.path).mark_done("a")
            self.assertTrue(self.path.exists())

        def test_reset_clears_state_and_file(self):
            checkpoint = Checkpoint(self.path)
            checkpoint.mark_done("a")
            checkpoint.reset()
            self.assertFalse(checkpoint.is_done("a"))
            self.assertFalse(self.path.exists())

        def test_reset_on_missing_file_is_safe(self):
            Checkpoint(self.path).reset()
            self.assertFalse(self.path.exists())

    unittest.main()
~~~

## 工程思考

检查点适合「幂等或可重复执行」的批处理：每个任务处理完立刻 `mark_done`，重启后 `for item in checkpoint.remaining(items)` 就能跳过已完成的。注意粒度：每处理一个就写一次文件，几千个任务会有几千次磁盘写——可以在 `mark_done` 里按数量或时间批量落盘，但崩溃时会丢最近的进度；任务本身耗时远大于写 JSON 时（如处理一个大文件），逐项落盘更划算。任务数量极大时可以把列表换成追加式日志（每行一个 JSON，`open(path, "a")` 追加），读取时逐行解析并忽略损坏的尾行。

`os.replace` 在 Windows 上也能覆盖已存在的目标文件（与 POSIX `rename` 语义一致）；临时文件要放在同一目录、同一文件系统，跨分区的 `rename` 不是原子操作。多个进程同时写同一个检查点会互相覆盖，需要单实例锁（前面写过原子锁文件）或每个进程用独立的检查点文件。

## 升级方向

可以加按时间/数量批量落盘、追加式日志格式、检查点版本号与迁移、多进程分片检查点、记录每项完成时间与耗时，以及损坏文件的自动备份与恢复。

## 参考资料

- [Python os — os.replace](https://docs.python.org/3/library/os.html#os.replace)
- [Python pathlib — Object-oriented filesystem paths](https://docs.python.org/3/library/pathlib.html)
- [Python json — JSON encoder and decoder](https://docs.python.org/3/library/json.html)
- [Python tempfile — Temporary file and directory creation](https://docs.python.org/3/library/tempfile.html)
- [Wikipedia: Application checkpointing](https://en.wikipedia.org/wiki/Application_checkpointing)
