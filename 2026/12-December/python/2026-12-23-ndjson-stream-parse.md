---
title: "日志和导出别存成 JSON 数组：用 JSON Lines 逐行解析并报告行号"
date: 2026-12-23
category: python
tags: [python, json, ndjson, parsing]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 日志和导出别存成 JSON 数组：用 JSON Lines 逐行解析并报告行号

> 补档说明：本文归档日期为 2026-12-23；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

把日志或导出数据存成一个大 JSON 数组，读写都不方便：写入时要先把整个数组拼好，追加一条记录得重写整个文件；读取时 `json.load()` 把全部内容载入内存，文件大了直接卡死；中间有一条记录损坏，整个文件都解析失败，前面好的数据也读不出来。

JSON Lines（每行一个 JSON 值，也叫 NDJSON）解决了这些问题：一条记录一行，用 `\n` 分隔，可以随时追加；读取时可以逐行流式处理；某一行坏了只影响那一行，还能精确报出行号。日志采集器、数据导入工具和 `jq` 都原生支持这种格式。

## 核心原理

- **`parse_lines(lines, max_line_length=1_000_000)`**：遍历每一行（行号从 1 开始，包含空行，与编辑器行号一致），`strip()` 后为空就跳过；超过 `max_line_length` 记一条 `ParseError(line, "line longer than N characters")` 并继续；`json.loads()` 失败记 `ParseError(line, "invalid JSON: ...")` 并继续解析后续行。返回 `(records, errors)` 两个列表。
- **`iter_records(lines, max_line_length=1_000_000)`**：生成器版本，逐条产出记录；遇到坏行或超长行抛 `NdjsonError(line, message)`。调用方可以在异常之前先处理已经拿到的记录，也可以捕获异常后继续读下一行。
- **任意 JSON 值**：对象、数组、字符串、数字、`null` 都可以作为一行，不强制必须是对象。
- **错误隔离**：`parse_lines` 收集全部错误供一次展示；`iter_records` 遇到第一个错误就停止，适合“宁可失败也不要脏数据”的导入流程。

## 完整可运行代码

保存为 `ndjson.py`，要求 Python 3.11+，只使用标准库。测试覆盖多个对象、空行与行号、坏行继续解析、多个错误、超长行拒绝、任意 JSON 值、首尾空白、生成器正常产出、生成器异常带行号、生成器拒绝超长行。

~~~bash
python -m unittest -v ndjson
~~~

完整代码如下：

~~~python
from __future__ import annotations

import json
import unittest
from dataclasses import dataclass
from typing import Any, Iterator


@dataclass(frozen=True)
class ParseError:
    line: int
    message: str


class NdjsonError(Exception):
    def __init__(self, line: int, message: str) -> None:
        super().__init__(f"line {line}: {message}")
        self.line = line
        self.message = message


def parse_lines(lines: list[str], *, max_line_length: int = 1_000_000) -> tuple[list[Any], list[ParseError]]:
    records: list[Any] = []
    errors: list[ParseError] = []
    for number, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line:
            continue
        if len(line) > max_line_length:
            errors.append(ParseError(number, f"line longer than {max_line_length} characters"))
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError as exc:
            errors.append(ParseError(number, f"invalid JSON: {exc.msg}"))
    return records, errors


def iter_records(lines: list[str], *, max_line_length: int = 1_000_000) -> Iterator[Any]:
    for number, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line:
            continue
        if len(line) > max_line_length:
            raise NdjsonError(number, f"line longer than {max_line_length} characters")
        try:
            yield json.loads(line)
        except json.JSONDecodeError as exc:
            raise NdjsonError(number, f"invalid JSON: {exc.msg}") from None


class NdjsonTests(unittest.TestCase):
    def test_parses_multiple_objects(self) -> None:
        records, errors = parse_lines(['{"a": 1}', '{"b": 2}'])
        self.assertEqual(records, [{"a": 1}, {"b": 2}])
        self.assertEqual(errors, [])

    def test_skips_blank_lines_but_keeps_line_numbers(self) -> None:
        records, errors = parse_lines(["", "   ", '{"a": 1}', ""])
        self.assertEqual(records, [{"a": 1}])
        self.assertEqual(errors, [])
        _, errors = parse_lines(["", "not json"])
        self.assertEqual(errors[0].line, 2)

    def test_invalid_line_is_reported_and_parsing_continues(self) -> None:
        records, errors = parse_lines(['{"a": 1}', "not json", '{"c": 3}'])
        self.assertEqual(records, [{"a": 1}, {"c": 3}])
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].line, 2)
        self.assertTrue(errors[0].message.startswith("invalid JSON: "))

    def test_multiple_errors_are_collected(self) -> None:
        records, errors = parse_lines(["{", '{"ok": true}', "[1, 2"])
        self.assertEqual(records, [{"ok": True}])
        self.assertEqual([error.line for error in errors], [1, 3])

    def test_long_lines_are_rejected(self) -> None:
        records, errors = parse_lines(['{"a": 123456789}'], max_line_length=10)
        self.assertEqual(records, [])
        self.assertEqual(errors[0].line, 1)
        self.assertEqual(errors[0].message, "line longer than 10 characters")

    def test_any_json_value_is_accepted(self) -> None:
        records, errors = parse_lines(["[1, 2]", '"text"', "42", "null", '{"nested": {"x": [1]}}'])
        self.assertEqual(records, [[1, 2], "text", 42, None, {"nested": {"x": [1]}}])
        self.assertEqual(errors, [])

    def test_whitespace_around_line_is_stripped(self) -> None:
        records, errors = parse_lines(['  {"a": 1}  '])
        self.assertEqual(records, [{"a": 1}])
        self.assertEqual(errors, [])

    def test_iter_records_yields_values(self) -> None:
        records = list(iter_records(["", '{"a": 1}', '{"b": 2}']))
        self.assertEqual(records, [{"a": 1}, {"b": 2}])

    def test_iter_records_raises_with_line_number(self) -> None:
        iterator = iter_records(['{"a": 1}', "bad"])
        self.assertEqual(next(iterator), {"a": 1})
        with self.assertRaises(NdjsonError) as ctx:
            next(iterator)
        self.assertEqual(ctx.exception.line, 2)
        self.assertTrue(ctx.exception.message.startswith("invalid JSON: "))

    def test_iter_records_rejects_long_lines(self) -> None:
        with self.assertRaises(NdjsonError) as ctx:
            list(iter_records(['{"a": 1}'], max_line_length=3))
        self.assertEqual(ctx.exception.line, 1)
        self.assertEqual(ctx.exception.message, "line longer than 3 characters")


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

写入时每行用 `json.dumps(record, ensure_ascii=False)` 加 `\n` 即可，注意 `json.dumps` 默认不会产生换行（`indent=None`），正好满足一行一条。读取时用文件对象逐行迭代：

~~~python
with open("events.ndjson", encoding="utf-8") as handle:
    for record in iter_records(handle):
        process(record)
~~~

`for line in handle` 是惰性的，不会把整个文件读进内存；`max_line_length` 是防御异常输入的保护，避免一行几个 GB 把内存吃满。如果数据来自不可信来源，还应该限制总行数或总字节数。

Python 的 `json` 模块默认接受 `NaN`、`Infinity` 这类非标准值，与其他语言的 JSON 解析器交互时可能出问题；需要严格标准时可以在 `json.loads` 里传入 `parse_constant` 拒绝它们。坏行处理策略取决于业务：日志分析可以跳过并计数，账单或配置导入应该直接失败并指出行号。

## 升级方向

可以加写入函数、从文件或流读取的封装、跳过坏行并统计数量、按字段过滤、支持 gzip 压缩的 NDJSON，以及输出每行字节数便于定位超长记录。

## 参考资料

- [JSON Lines](https://jsonlines.org/)
- [Python json](https://docs.python.org/3/library/json.html)
- [jq manual](https://jqlang.github.io/jq/manual/)
- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
