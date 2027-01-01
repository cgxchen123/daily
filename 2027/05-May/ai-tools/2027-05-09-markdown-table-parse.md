---
title: "模型输出的 Markdown 表格怎么解析：对齐、转义与列数校验"
date: 2027-05-09
category: ai-tools
tags: [ai-tools, markdown, table, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 模型输出的 Markdown 表格怎么解析：对齐、转义与列数校验

## 真实痛点

让模型把结果整理成表格，它经常回一段 Markdown 表格：`| 名称 | 分数 |` 加一行 `| --- | --- |` 再跟数据行。想把表格转成 JSON 做后续处理，`split("|")` 却会踩几个坑：单元格里可能有转义竖线 `\|`；列数可能因为模型幻觉多一列或少一列；对齐标记 `:---:` 不是数据；表格前后还可能有解释文字。写一个解析器：提取表头、对齐方式与数据行，校验列数并给出带行号的错误。

## 核心原理

- **`split_row(line)`**：去掉首尾空白与首尾的 `|`（行尾是 `\|` 时不当作边框），逐字符扫描：`\|` 还原成字面 `|`，其它 `|` 作为列分隔，每个单元格 `strip()`。
- **`parse_separator(line)`**：没有 `-` 直接返回 `None`；拆出每格并去空格，每格去掉开头的 `:` 与结尾的 `:` 后必须由至少一个 `-` 组成，否则返回 `None`；按 `:` 位置返回 `left`、`center`、`right` 或 `None`。
- **`parse_markdown_table(text)`**：
  - 找到第一行包含 `|` 的非空行作为表头；找不到抛 `TableError("no markdown table found")`；
  - 下一行必须是合法分隔行，列数也要与表头一致，否则抛带行号的 `TableError`；
  - 之后连续包含 `|` 的非空行作为数据行，遇到空行或不含 `|` 的行停止（所以只解析第一个表格）；
  - 每个数据行列数必须等于表头列数，否则抛 `TableError("line N: expected X columns, got Y")`；
  - 返回 `{"headers", "alignments", "rows"}`。
- **`table_to_records(table)`**：把 `rows` 与 `headers` 按位置组合成 `dict` 列表。

## 完整可运行代码

保存为 `markdown_table.py`，要求 Python 3.11+，只使用标准库。测试覆盖简单表格、四种对齐标记、无外边框行、单元格去空白、转义竖线、空单元格、单列表格、只有表头无数据、缺分隔行报错、分隔行格式非法报错、列数过多报错带行号、列数过少报错、表格前后有文字、没有表格报错、转 `dict` 记录、含空格的单元格、只解析第一个表格、单短横线分隔合法、`split_row` 空串处理，以及分隔行列数与表头不一致报错。

~~~bash
python -m unittest -v markdown_table
~~~

完整代码如下：

~~~python
"""Parse a Markdown table into headers, alignments and rows."""

from __future__ import annotations


class TableError(ValueError):
    pass


def split_row(line: str) -> list[str]:
    text = line.strip()
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|") and not text.endswith("\\|"):
        text = text[:-1]
    cells: list[str] = []
    current: list[str] = []
    index = 0
    while index < len(text):
        ch = text[index]
        if ch == "\\" and index + 1 < len(text) and text[index + 1] == "|":
            current.append("|")
            index += 2
            continue
        if ch == "|":
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
        index += 1
    cells.append("".join(current).strip())
    return cells


def parse_separator(line: str):
    if "-" not in line:
        return None
    cells = split_row(line)
    alignments: list[str | None] = []
    for cell in cells:
        compact = cell.replace(" ", "")
        if not compact or "-" not in compact:
            return None
        left = compact.startswith(":")
        right = compact.endswith(":")
        dashes = compact[1:] if left else compact
        dashes = dashes[:-1] if right else dashes
        if not dashes or set(dashes) != {"-"}:
            return None
        if left and right:
            alignments.append("center")
        elif left:
            alignments.append("left")
        elif right:
            alignments.append("right")
        else:
            alignments.append(None)
    return alignments


def parse_markdown_table(text: str) -> dict:
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if "|" in line and line.strip():
            start = index
            break
    if start is None:
        raise TableError("no markdown table found")
    if start + 1 >= len(lines):
        raise TableError("table is missing a separator row")
    alignments = parse_separator(lines[start + 1])
    if alignments is None:
        raise TableError(f"line {start + 2}: invalid separator row")
    headers = split_row(lines[start])
    if len(alignments) != len(headers):
        raise TableError(
            f"line {start + 2}: separator has {len(alignments)} columns, expected {len(headers)}"
        )
    rows: list[list[str]] = []
    for lineno, line in enumerate(lines[start + 2:], start=start + 3):
        if "|" not in line or not line.strip():
            break
        cells = split_row(line)
        if len(cells) != len(headers):
            raise TableError(f"line {lineno}: expected {len(headers)} columns, got {len(cells)}")
        rows.append(cells)
    return {"headers": headers, "alignments": alignments, "rows": rows}


def table_to_records(table: dict) -> list[dict]:
    return [dict(zip(table["headers"], row)) for row in table["rows"]]


if __name__ == "__main__":
    import unittest

    class MarkdownTableTests(unittest.TestCase):
        def test_simple_table(self):
            text = (
                "| name | score |\n"
                "| --- | --- |\n"
                "| alice | 90 |\n"
                "| bob | 85 |\n"
            )
            table = parse_markdown_table(text)
            self.assertEqual(table["headers"], ["name", "score"])
            self.assertEqual(table["alignments"], [None, None])
            self.assertEqual(table["rows"], [["alice", "90"], ["bob", "85"]])

        def test_alignment_markers(self):
            text = (
                "| a | b | c | d |\n"
                "| :--- | :---: | ---: | --- |\n"
                "| 1 | 2 | 3 | 4 |\n"
            )
            table = parse_markdown_table(text)
            self.assertEqual(table["alignments"], ["left", "center", "right", None])

        def test_rows_without_outer_pipes(self):
            text = "name | score\n--- | ---\nalice | 90\n"
            table = parse_markdown_table(text)
            self.assertEqual(table["headers"], ["name", "score"])
            self.assertEqual(table["rows"], [["alice", "90"]])

        def test_cells_are_trimmed(self):
            text = "|  name  |  score  |\n| --- | --- |\n|  alice  |  90  |\n"
            table = parse_markdown_table(text)
            self.assertEqual(table["headers"], ["name", "score"])
            self.assertEqual(table["rows"], [["alice", "90"]])

        def test_escaped_pipe_in_cell(self):
            text = "| expr | result |\n| --- | --- |\n| a \\| b | 1 |\n"
            table = parse_markdown_table(text)
            self.assertEqual(table["rows"], [["a | b", "1"]])

        def test_empty_cells_allowed(self):
            text = "| a | b |\n| --- | --- |\n|  | 2 |\n"
            table = parse_markdown_table(text)
            self.assertEqual(table["rows"], [["", "2"]])

        def test_single_column_table(self):
            text = "| item |\n| --- |\n| one |\n| two |\n"
            table = parse_markdown_table(text)
            self.assertEqual(table["headers"], ["item"])
            self.assertEqual(table["rows"], [["one"], ["two"]])

        def test_header_only_table(self):
            text = "| a | b |\n| --- | --- |\n"
            table = parse_markdown_table(text)
            self.assertEqual(table["rows"], [])

        def test_missing_separator_raises(self):
            with self.assertRaises(TableError):
                parse_markdown_table("| a | b |\n| 1 | 2 |\n")

        def test_invalid_separator_raises(self):
            with self.assertRaises(TableError):
                parse_markdown_table("| a | b |\n| --x-- | --- |\n| 1 | 2 |\n")

        def test_too_many_columns_raises_with_line_number(self):
            text = "| a | b |\n| --- | --- |\n| 1 | 2 | 3 |\n"
            with self.assertRaises(TableError) as ctx:
                parse_markdown_table(text)
            self.assertIn("line 3", str(ctx.exception))

        def test_too_few_columns_raises(self):
            text = "| a | b |\n| --- | --- |\n| 1 |\n"
            with self.assertRaises(TableError):
                parse_markdown_table(text)

        def test_text_around_table_is_ignored(self):
            text = (
                "Here is the result:\n\n"
                "| a | b |\n"
                "| --- | --- |\n"
                "| 1 | 2 |\n\n"
                "That is all.\n"
            )
            table = parse_markdown_table(text)
            self.assertEqual(table["rows"], [["1", "2"]])

        def test_no_table_raises(self):
            with self.assertRaises(TableError):
                parse_markdown_table("just some text\nwithout pipes\n")

        def test_table_to_records(self):
            text = "| name | score |\n| --- | --- |\n| alice | 90 |\n| bob | 85 |\n"
            records = table_to_records(parse_markdown_table(text))
            self.assertEqual(
                records,
                [{"name": "alice", "score": "90"}, {"name": "bob", "score": "85"}],
            )

        def test_text_with_spaces_in_cells(self):
            text = "| full name | note |\n| --- | --- |\n| Alice Smith | top scorer |\n"
            table = parse_markdown_table(text)
            self.assertEqual(table["rows"][0], ["Alice Smith", "top scorer"])

        def test_first_table_only(self):
            text = (
                "| a |\n| --- |\n| 1 |\n\n"
                "| b |\n| --- |\n| 2 |\n"
            )
            table = parse_markdown_table(text)
            self.assertEqual(table["headers"], ["a"])
            self.assertEqual(table["rows"], [["1"]])

        def test_single_dash_separator_valid(self):
            text = "| a | b |\n| - | - |\n| 1 | 2 |\n"
            table = parse_markdown_table(text)
            self.assertEqual(table["rows"], [["1", "2"]])

        def test_split_row_handles_empty_string(self):
            self.assertEqual(split_row(""), [""])
            self.assertEqual(split_row("| |"), [""])

        def test_separator_column_count_mismatch(self):
            with self.assertRaises(TableError):
                parse_markdown_table("| a | b |\n| --- |\n| 1 | 2 |\n")

    unittest.main()
~~~

## 工程思考

Markdown 表格是模型输出里结构化程度最高的格式之一，比让模型输出 JSON 更不容易「语法崩掉」——它天然能容忍解释文字。但表格也有自己的边界：单元格里想放竖线必须写成 `\|`，模型经常忘记转义，导致列数对不上；这时 `TableError` 的带行号信息能帮你判断是模型输出问题还是解析问题。

本解析器按 GFM 表格扩展的规则处理：分隔行每格至少一个 `-`，冒号控制对齐，列数由表头决定。如果模型在表格前面写了普通文本，解析器会跳过它找到第一行带 `|` 的内容；如果数据里本来就有管道字符但没转义，也可以选择更宽松的模式（按列数截断/补齐），不过严格报错更容易发现上游问题。转成 `dict` 后建议再做类型转换与取值校验，因为表格里一切都是字符串。

## 升级方向

可以支持解析文本里的多个表格、宽松模式自动补齐/截断列、把单元格按类型推断（数字、布尔、空值）、输出 CSV/JSONL，以及定位到具体行号重试提示模型修正。

## 参考资料

- [GitHub Docs: Organizing information with tables](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/organizing-information-with-tables)
- [GitHub Flavored Markdown Spec: Tables extension](https://github.github.com/gfm/#tables-extension-)
- [Python str — String methods](https://docs.python.org/3/library/stdtypes.html#string-methods)
- [Python unittest — Unit testing framework](https://docs.python.org/3/library/unittest.html)
