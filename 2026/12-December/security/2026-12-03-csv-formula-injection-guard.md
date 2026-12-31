---
title: "导出表格别让单元格变成公式：CSV 公式注入与防护前缀"
date: 2026-12-03
category: security
tags: [security, csv, injection, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 导出表格别让单元格变成公式：CSV 公式注入与防护前缀

> 补档说明：本文归档日期为 2026-12-03；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

后台把用户填写的昵称、备注、收货地址导出成 CSV，运营用 Excel 打开。如果某个用户把昵称写成 `=HYPERLINK("http://evil.example","点我领奖")` 或 `=cmd|' /C calc'!A0`，表格软件会把它当公式计算：前者诱导点击，后者在旧版本 Excel 上可能触发命令执行。这就是 CSV 公式注入（CSV Injection / Formula Injection）。

只检查 `=` 开头不够。Excel 还会把 `+`、`-`、`@`、制表符和回车开头的单元格当公式，前导空格也可能被忽略。但简单地“见到 `-` 就加前缀”又会把负数 `-42` 变成文本，导出的金额、温度列全都没法求和。防护要区分“看起来像公式的负号”和“真正的负数”。

## 核心原理

- **危险前缀表**：`FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")`，覆盖表格软件识别为公式开头的字符。
- **前导空白**：用 `lstrip()` 后的结果判断是否以危险字符开头，但前缀 `'` 加在原始文本前面，保留原始内容。
- **负数放行**：以 `-` 开头时先用 `NUMBER_RE = r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?"` 做整串匹配，`-42`、`-3.14`、`-1e5` 原样输出；`-1+1`、`-cmd`、`-2*3` 加前缀。
- **防护前缀**：危险单元格前加单引号 `'`，Excel 会把它当纯文本显示，且单引号本身不显示。
- **正确转义**：`write_csv()` 使用标准库 `csv.writer`，逗号、引号、换行由 `csv` 模块处理，防护前缀只加在内容上，不破坏 CSV 结构。
- **回读还原**：`unescape_cell()` 只在“去掉 `'` 后是危险开头”时才去掉前缀，避免误删用户本来就以单引号开头的内容；`read_csv()` 用 `csv.reader` 读回验证往返一致。

## 完整可运行代码

保存为 `csv_export.py`，要求 Python 3.11+，只使用标准库。测试覆盖各种危险前缀、普通文本不变、负数放行、负号开头的公式被转义、前导空白、逐行转义、逗号引号换行往返、公式单元格导出与 `unescape_cell` 往返还原。

~~~bash
python -m unittest -v csv_export
~~~

完整代码如下：

~~~python
from __future__ import annotations

import csv
import io
import re
import unittest
from typing import Iterable, Sequence

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?")


def escape_cell(value: object) -> str:
    text = "" if value is None else str(value)
    candidate = text.lstrip()
    if candidate.startswith("-"):
        if NUMBER_RE.fullmatch(candidate) is not None:
            return text
        return "'" + text
    if candidate.startswith(FORMULA_PREFIXES):
        return "'" + text
    return text


def unescape_cell(value: str) -> str:
    if value.startswith("'") and value[1:].lstrip().startswith(FORMULA_PREFIXES):
        return value[1:]
    return value


def escape_row(row: Sequence[object]) -> list[str]:
    return [escape_cell(cell) for cell in row]


def write_csv(rows: Iterable[Sequence[object]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    for row in rows:
        writer.writerow(escape_row(row))
    return buffer.getvalue()


def read_csv(text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(text)))


class CsvExportTests(unittest.TestCase):
    def test_formula_prefixes_are_escaped(self) -> None:
        for raw, expected in (
            ("=1+1", "'=1+1"),
            ("+SUM(A1:A9)", "'+SUM(A1:A9)"),
            ("@SUM(A1)", "'@SUM(A1)"),
            ("\t=1+1", "'\t=1+1"),
            ("\r=1+1", "'\r=1+1"),
            ("-cmd|' /C calc'!A0", "'-cmd|' /C calc'!A0"),
        ):
            with self.subTest(raw=raw):
                self.assertEqual(escape_cell(raw), expected)

    def test_plain_text_is_unchanged(self) -> None:
        for raw in ("hello", "a=b", "", "100%", "user@example.com", "a-b"):
            with self.subTest(raw=raw):
                self.assertEqual(escape_cell(raw), raw)
        self.assertEqual(escape_cell(None), "")

    def test_negative_numbers_are_not_escaped(self) -> None:
        for raw in ("-42", "-3.14", "-0.5", "-1e5", "-2E-3"):
            with self.subTest(raw=raw):
                self.assertEqual(escape_cell(raw), raw)

    def test_negative_looking_formulas_are_escaped(self) -> None:
        for raw in ("-1+1", "-cmd", "-2*3", "-A1"):
            with self.subTest(raw=raw):
                self.assertEqual(escape_cell(raw), "'" + raw)

    def test_leading_whitespace_is_checked(self) -> None:
        self.assertEqual(escape_cell(" =1+1"), "' =1+1")
        self.assertEqual(escape_cell("  hello"), "  hello")

    def test_escape_row_maps_every_cell(self) -> None:
        self.assertEqual(escape_row(["name", "=1+1", "-42", None]), ["name", "'=1+1", "-42", ""])

    def test_write_csv_quotes_commas_quotes_and_newlines(self) -> None:
        rows = [["name", "note"], ["Ada", 'hi, "there"\nline2']]
        text = write_csv(rows)
        self.assertEqual(read_csv(text), rows)

    def test_write_csv_escapes_formula_cells(self) -> None:
        text = write_csv([["label", "value"], ["total", "=SUM(B2:B9)"], ["offset", "-42"]])
        self.assertIn("'=SUM(B2:B9)", text)
        self.assertEqual(
            read_csv(text),
            [["label", "value"], ["total", "'=SUM(B2:B9)"], ["offset", "-42"]],
        )

    def test_unescape_removes_guard_only_for_formula_cells(self) -> None:
        self.assertEqual(unescape_cell("'=1+1"), "=1+1")
        self.assertEqual(unescape_cell("'-42"), "-42")
        self.assertEqual(unescape_cell("'hello"), "'hello")
        self.assertEqual(unescape_cell("-42"), "-42")
        self.assertEqual(unescape_cell(""), "")

    def test_round_trip_with_unescape(self) -> None:
        rows = [["name", "formula"], ["Ada", "=1+1"]]
        exported = read_csv(write_csv(rows))
        restored = [[unescape_cell(cell) for cell in row] for row in exported]
        self.assertEqual(restored, rows)


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

防护要加在“离开系统”的边界：导出接口把所有用户可控字段过一遍 `write_csv()`，而不是在每个表单校验里各自处理。内部服务之间传 CSV 时，如果读回的程序自己会 `unescape_cell()`，前缀就不会污染数据；对外下载的文件则保留前缀让表格软件按文本显示。

除了 CSV，Excel 导出库（xlsxwriter、openpyxl）也有类似问题：写入字符串时单元格类型设为字符串，不要以公式模式写入用户输入。导出接口还应设置 `Content-Type: text/csv; charset=utf-8` 与 `Content-Disposition: attachment`，避免浏览器直接渲染。

前缀防护是缓解措施而不是根治：表格软件的公式能力仍在，用户打开来源不明的文件本身就有风险。导出文件名、表头等也要避免直接拼接用户输入，下载接口同样要鉴权。

## 升级方向

可以按列声明类型（数字列直接转 `int`/`float`，不经过字符串判断）、支持 TSV 导出、把危险前缀做成可配置项以适配不同表格软件，以及增加 `--strict` 模式把公式单元格直接拒绝而不是转义。配合日志记录被转义的次数，还能发现异常输入。

## 参考资料

- [OWASP: CSV Injection](https://owasp.org/www-community/attacks/CSV_Injection)
- [Python csv](https://docs.python.org/3/library/csv.html)
- [Python re](https://docs.python.org/3/library/re.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
- [RFC 4180: Common Format and MIME Type for CSV Files](https://www.rfc-editor.org/rfc/rfc4180)
