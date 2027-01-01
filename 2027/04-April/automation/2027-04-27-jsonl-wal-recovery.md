---
title: "崩溃后别丢任务记录：JSONL 追加日志与尾部截断恢复"
date: 2027-04-27
category: automation
tags: [automation, jsonl, crash-recovery, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 崩溃后别丢任务记录：JSONL 追加日志与尾部截断恢复

## 真实痛点

自动化任务每处理完一条就追加一行 JSON 到进度文件，进程被 kill 或断电时，最后一行很可能只写了一半——`{"id": 12, "sta`。下次启动如果直接逐行 `json.loads`，会在半行处抛异常，整个进度文件读不出来，前面几百条已完成记录全白费。正确做法是：追加时每行完整写入并 `fsync`；恢复时逐行校验，遇到不完整或非法的尾部就截断到最后一个有效记录，把损坏部分丢掉。这就是一个极简的预写日志（WAL）。

## 核心原理

- **`append_record(path, record)`**：只接受 `dict`，否则抛 `WalError`；序列化为单行 JSON（`ensure_ascii=False`、紧凑分隔符）加换行，`flush()` 后 `os.fsync()` 落盘。
- **`append_records(path, records)`**：批量写入多条，一次 `flush` + `fsync`，返回写入条数；任一条不是 `dict` 就抛错且不写入。
- **`recover_records(path)`**：按字节读取整个文件，逐行处理：
  - 行必须以 `\n` 结尾，否则视为半行并停止；
  - 解码 UTF-8 失败、`json.loads` 失败、或者解析结果不是 `dict` 都停止；
  - 返回 `{"records", "valid_bytes", "truncated", "dropped"}`——`valid_bytes` 是最后一个有效记录结束的字节位置，`truncated` 表示文件后面还有被丢弃的内容，`dropped` 是丢弃部分的文本（UTF-8 替换解码）。采用保守策略：中间某行损坏时，该行及之后的内容全部丢弃。
  - 文件不存在时返回空记录、`truncated=False`。
- **`iter_records(path)`**：基于 `recover_records` 逐条产出有效记录。
- **`truncate_to_last_valid(path)`**：文件干净时返回 0 不动；有损坏尾部时以 `r+b` 模式 `truncate(valid_bytes)` 并 `fsync`，返回删掉的字节数；文件不存在返回 0。

## 完整可运行代码

保存为 `jsonl_wal.py`，要求 Python 3.11+，只使用标准库。测试覆盖不存在文件返回空、单条追加与读回、多条保序、中文与 emoji 往返、无换行半行丢弃、尾部非法 JSON 丢弃、尾部非法 UTF-8 丢弃、中间损坏行及其后全部丢弃、非对象 JSON 行丢弃、非 `dict` 记录报错（单条与批量）、批量写入条数、每行以换行结尾、干净文件截断为 0 且字节不变、截断后再次恢复无损坏并返回丢弃字节数、不存在文件截断返回 0、`iter_records` 跳过损坏尾部，以及干净文件的 `valid_bytes` 等于文件大小。

~~~bash
python -m unittest -v jsonl_wal
~~~

完整代码如下：

~~~python
"""Append-only JSONL log with crash-safe tail recovery."""

from __future__ import annotations

import json
import os
from pathlib import Path


class WalError(RuntimeError):
    pass


def append_record(path: str | Path, record: dict) -> None:
    if not isinstance(record, dict):
        raise WalError("record must be a dict")
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
    with open(path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(line + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def append_records(path: str | Path, records: list[dict]) -> int:
    lines = []
    for record in records:
        if not isinstance(record, dict):
            raise WalError("record must be a dict")
        lines.append(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
    with open(path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write("".join(lines))
        handle.flush()
        os.fsync(handle.fileno())
    return len(lines)


def recover_records(path: str | Path) -> dict:
    file_path = Path(path)
    data = file_path.read_bytes() if file_path.exists() else b""
    records: list[dict] = []
    valid_bytes = 0
    for raw_line in data.splitlines(keepends=True):
        if not raw_line.endswith(b"\n"):
            break
        try:
            text = raw_line.decode("utf-8")
            record = json.loads(text)
        except (UnicodeDecodeError, json.JSONDecodeError):
            break
        if not isinstance(record, dict):
            break
        records.append(record)
        valid_bytes += len(raw_line)
    truncated = valid_bytes < len(data)
    dropped = data[valid_bytes:].decode("utf-8", errors="replace")
    return {
        "records": records,
        "valid_bytes": valid_bytes,
        "truncated": truncated,
        "dropped": dropped,
    }


def iter_records(path: str | Path):
    yield from recover_records(path)["records"]


def truncate_to_last_valid(path: str | Path) -> int:
    file_path = Path(path)
    result = recover_records(file_path)
    if not result["truncated"]:
        return 0
    removed = file_path.stat().st_size - result["valid_bytes"]
    with open(file_path, "r+b") as handle:
        handle.truncate(result["valid_bytes"])
        handle.flush()
        os.fsync(handle.fileno())
    return removed


if __name__ == "__main__":
    import tempfile
    import unittest

    class JsonlWalTests(unittest.TestCase):
        def make_file(self):
            temp = tempfile.TemporaryDirectory()
            self.addCleanup(temp.cleanup)
            return Path(temp.name) / "tasks.jsonl"

        def test_missing_file_returns_empty(self):
            result = recover_records(self.make_file())
            self.assertEqual(result["records"], [])
            self.assertFalse(result["truncated"])
            self.assertEqual(result["valid_bytes"], 0)

        def test_append_and_recover_single_record(self):
            path = self.make_file()
            append_record(path, {"id": 1, "status": "done"})
            result = recover_records(path)
            self.assertEqual(result["records"], [{"id": 1, "status": "done"}])
            self.assertFalse(result["truncated"])

        def test_append_preserves_order(self):
            path = self.make_file()
            for index in range(3):
                append_record(path, {"id": index})
            records = recover_records(path)["records"]
            self.assertEqual([record["id"] for record in records], [0, 1, 2])

        def test_unicode_round_trip(self):
            path = self.make_file()
            append_record(path, {"message": "任务完成 ✅"})
            self.assertEqual(recover_records(path)["records"][0]["message"], "任务完成 ✅")

        def test_tail_without_newline_is_dropped(self):
            path = self.make_file()
            append_record(path, {"id": 1})
            with open(path, "a", encoding="utf-8", newline="\n") as handle:
                handle.write('{"id": 2, "sta')
            result = recover_records(path)
            self.assertEqual(result["records"], [{"id": 1}])
            self.assertTrue(result["truncated"])
            self.assertEqual(result["dropped"], '{"id": 2, "sta')

        def test_tail_with_invalid_json_is_dropped(self):
            path = self.make_file()
            append_record(path, {"id": 1})
            with open(path, "a", encoding="utf-8", newline="\n") as handle:
                handle.write("not json\n")
            result = recover_records(path)
            self.assertEqual(result["records"], [{"id": 1}])
            self.assertTrue(result["truncated"])

        def test_tail_with_invalid_utf8_is_dropped(self):
            path = self.make_file()
            append_record(path, {"id": 1})
            with open(path, "ab") as handle:
                handle.write(b"\xff\xfe\x00\n")
            result = recover_records(path)
            self.assertEqual(result["records"], [{"id": 1}])
            self.assertTrue(result["truncated"])

        def test_middle_corruption_drops_everything_after(self):
            path = self.make_file()
            append_record(path, {"id": 1})
            with open(path, "a", encoding="utf-8", newline="\n") as handle:
                handle.write("broken\n")
            append_record(path, {"id": 3})
            result = recover_records(path)
            self.assertEqual(result["records"], [{"id": 1}])
            self.assertTrue(result["truncated"])

        def test_non_object_json_line_is_dropped(self):
            path = self.make_file()
            append_record(path, {"id": 1})
            with open(path, "a", encoding="utf-8", newline="\n") as handle:
                handle.write("[1, 2, 3]\n")
            result = recover_records(path)
            self.assertEqual(result["records"], [{"id": 1}])
            self.assertTrue(result["truncated"])

        def test_append_record_rejects_non_dict(self):
            with self.assertRaises(WalError):
                append_record(self.make_file(), ["not", "a", "dict"])

        def test_append_records_batch(self):
            path = self.make_file()
            count = append_records(path, [{"id": 1}, {"id": 2}, {"id": 3}])
            self.assertEqual(count, 3)
            self.assertEqual(len(recover_records(path)["records"]), 3)

        def test_append_records_rejects_non_dict(self):
            with self.assertRaises(WalError):
                append_records(self.make_file(), [{"id": 1}, "bad"])

        def test_each_line_ends_with_newline(self):
            path = self.make_file()
            append_records(path, [{"id": 1}, {"id": 2}])
            data = path.read_bytes()
            self.assertTrue(data.endswith(b"\n"))
            self.assertEqual(data.count(b"\n"), 2)

        def test_truncate_noop_when_clean(self):
            path = self.make_file()
            append_record(path, {"id": 1})
            before = path.read_bytes()
            self.assertEqual(truncate_to_last_valid(path), 0)
            self.assertEqual(path.read_bytes(), before)

        def test_truncate_removes_broken_tail(self):
            path = self.make_file()
            append_record(path, {"id": 1})
            with open(path, "a", encoding="utf-8", newline="\n") as handle:
                handle.write('{"id": 2')
            removed = truncate_to_last_valid(path)
            self.assertEqual(removed, len('{"id": 2'))
            result = recover_records(path)
            self.assertFalse(result["truncated"])
            self.assertEqual(result["records"], [{"id": 1}])

        def test_truncate_returns_zero_for_missing_file(self):
            self.assertEqual(truncate_to_last_valid(self.make_file()), 0)

        def test_iter_records_skips_broken_tail(self):
            path = self.make_file()
            append_records(path, [{"id": 1}, {"id": 2}])
            with open(path, "a", encoding="utf-8", newline="\n") as handle:
                handle.write('{"id": 3, "broken')
            self.assertEqual([r["id"] for r in iter_records(path)], [1, 2])

        def test_valid_bytes_matches_file_size_when_clean(self):
            path = self.make_file()
            append_records(path, [{"id": 1}, {"id": 2}])
            result = recover_records(path)
            self.assertEqual(result["valid_bytes"], path.stat().st_size)

    unittest.main()
~~~

## 工程思考

为什么不用「写临时文件再原子重命名」？追加日志的优点是每处理一条只写一小段，不需要每次重写整个文件；`fsync` 保证已返回的记录在掉电后仍可见（具体语义还取决于文件系统与磁盘缓存）。代价是每追加一条都要一次磁盘同步，批量场景用 `append_records` 合并一次 `fsync` 更高效。

`recover_records` 的 `truncated=True` 是一个信号：说明上次进程没有正常结束。除了截断，还可以把 `dropped` 的内容写到单独的 `.corrupt` 文件里排查。注意「中间损坏就丢弃后面所有记录」是保守选择——追加日志理论上只会在尾部损坏，如果中间坏了往往意味着磁盘问题或文件被手动改过，继续信任后面的数据更危险。对于已完成的记录，可以配合业务上的幂等键（如任务 ID）重放，保证不重复执行。

## 升级方向

可以支持记录校验和（每行附带 CRC 或 HMAC）、按记录类型分流到不同文件、给日志加轮转与压缩、把 `dropped` 内容归档，以及在恢复后自动重跑未完成的记录。

## 参考资料

- [Python json — JSON encoder and decoder](https://docs.python.org/3/library/json.html)
- [Python os.fsync](https://docs.python.org/3/library/os.html#os.fsync)
- [JSON Lines](https://jsonlines.org/)
- [Python pathlib — Object-oriented filesystem paths](https://docs.python.org/3/library/pathlib.html)
