---
title: "CSV 结构检查：BOM、重复表头与列数不一致"
date: 2027-04-02
category: python
tags: [python, csv, data-validation, encoding]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# CSV 结构检查：BOM、重复表头与列数不一致

## 真实痛点

导入用户提供的 CSV 时，最常见的四个坑：文件带 UTF-8 BOM（`\ufeff`），第一列列名变成 `\ufeffname`，按列名取值全部取不到；表头有重复列名或空列名，字典映射互相覆盖；某一行少了一个逗号，列数对不上，数据整体错位；中间夹着空行。这些错误不会让 `csv.reader` 报错，只会悄悄把脏数据放进系统。写一个结构检查器：先剥 BOM，再检查表头重复、空表头、必填列，以及每一行的列数与空行。

## 核心原理

- **`read_csv(text, delimiter=",")`**：文本以 `\ufeff` 开头先去掉；用 `csv.reader(io.StringIO(text), delimiter=...)` 解析成行列表（引号内的逗号、换行由 `csv` 模块正确处理）。
- **`audit_csv(text, required=(), delimiter=",")`** 返回问题列表：
  - 空文本或空表头 → `csv is empty`；
  - 表头有重复列名 → `duplicate header columns: name`；
  - 表头有空列名 → `empty header column`；
  - `required` 里的列不在表头 → `missing required column: email`；
  - 数据行（从第 2 行起）为空行（`[]` 或所有单元格都是空白）→ `row N: empty row`；
  - 列数不等于表头列数 → `row N: expected X columns, got Y`。
- **`rows_as_dicts(text, delimiter=",")`**：按表头把每行转成字典，列数不一致的行跳过——适合在审计通过后做数据读取。

## 完整可运行代码

保存为 `csv_schema_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖合法 CSV、BOM 剥离、重复表头、空表头列、缺必填列、列数不一致、空行（`,,` 与纯空行）、空文本、只有表头、分号分隔符、`rows_as_dicts` 跳过坏行、引号内逗号，以及多问题收集。

~~~bash
python -m unittest -v csv_schema_check
~~~

完整代码如下：

~~~python
"""检查 CSV 结构：BOM、表头重复、列数一致与必填列。"""

import csv
import io


def read_csv(text, delimiter=","):
    if text.startswith("\ufeff"):
        text = text[1:]
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    return [row for row in reader]


def audit_csv(text, required=(), delimiter=","):
    issues = []
    rows = read_csv(text, delimiter=delimiter)
    if not rows:
        return ["csv is empty"]
    header = rows[0]
    if not header:
        return ["csv is empty"]
    if len(header) != len(set(header)):
        duplicates = sorted({name for name in header if header.count(name) > 1})
        issues.append(f"duplicate header columns: {', '.join(duplicates)}")
    if any(not name.strip() for name in header):
        issues.append("empty header column")
    for name in required:
        if name not in header:
            issues.append(f"missing required column: {name}")
    for number, row in enumerate(rows[1:], start=2):
        if not row or all(not cell.strip() for cell in row):
            issues.append(f"row {number}: empty row")
            continue
        if len(row) != len(header):
            issues.append(f"row {number}: expected {len(header)} columns, got {len(row)}")
    return issues


def rows_as_dicts(text, delimiter=","):
    rows = read_csv(text, delimiter=delimiter)
    if not rows:
        return []
    header = rows[0]
    result = []
    for row in rows[1:]:
        if len(row) != len(header):
            continue
        result.append(dict(zip(header, row)))
    return result


if __name__ == "__main__":
    import unittest

    class CsvSchemaCheckTest(unittest.TestCase):
        def test_valid_csv(self):
            text = "name,age\nalice,30\nbob,25\n"
            self.assertEqual(audit_csv(text), [])

        def test_bom_stripped(self):
            text = "\ufeffname,age\nalice,30\n"
            self.assertEqual(audit_csv(text), [])
            self.assertEqual(rows_as_dicts(text)[0]["name"], "alice")

        def test_duplicate_header(self):
            self.assertEqual(audit_csv("name,name\nx,y\n"), ["duplicate header columns: name"])

        def test_empty_header_column(self):
            self.assertIn("empty header column", audit_csv("name,\nx,y\n"))

        def test_missing_required_column(self):
            self.assertEqual(audit_csv("name,age\na,1\n", required=("email",)), ["missing required column: email"])

        def test_wrong_column_count(self):
            self.assertEqual(audit_csv("a,b,c\n1,2\n"), ["row 2: expected 3 columns, got 2"])

        def test_empty_row_reported(self):
            self.assertEqual(audit_csv("a,b\n,\n"), ["row 2: empty row"])
            self.assertEqual(audit_csv("a,b\n\n1,2\n"), ["row 2: empty row"])

        def test_empty_text(self):
            self.assertEqual(audit_csv(""), ["csv is empty"])

        def test_header_only(self):
            self.assertEqual(audit_csv("a,b\n"), [])

        def test_semicolon_delimiter(self):
            self.assertEqual(audit_csv("a;b\n1;2\n", delimiter=";"), [])

        def test_rows_as_dicts(self):
            text = "name,age\nalice,30\nbroken\nbob,25\n"
            self.assertEqual(
                rows_as_dicts(text),
                [{"name": "alice", "age": "30"}, {"name": "bob", "age": "25"}],
            )

        def test_quoted_comma_is_single_cell(self):
            self.assertEqual(rows_as_dicts('name,note\nalice,"a, b"\n')[0]["note"], "a, b")

        def test_multiple_issues_collected(self):
            issues = audit_csv("a,a\n1,2,3\n", required=("b",))
            self.assertEqual(len(issues), 3)

    unittest.main()
~~~

## 工程思考

BOM 问题在 Excel 导出的 CSV 里特别常见：Excel 保存 UTF-8 CSV 时会加 BOM，用 `encoding="utf-8"` 读会把它留在第一个字段里，应该用 `utf-8-sig` 读文件（或像本实现一样手动剥掉 `\ufeff`）。`csv.reader` 默认按 `,` 分隔，但欧洲地区常用 `;`，应该用 `csv.Sniffer` 自动嗅探或让用户指定。

列数不一致的行有时是「字段内包含未加引号的换行」导致——`csv` 模块会把多行合成一行，列数反而对不上。这种坏行在 `rows_as_dicts` 里被跳过，但更好的做法是报错时给出原始行号并拒绝整批导入。空行判断用「所有单元格都是空白」，避免把 `,,` 这种有逗号但没内容的行当有效数据。

## 升级方向

可以加 `csv.Sniffer` 自动检测分隔符与引号、逐字段类型校验（数字/日期/邮箱）、重复数据行检测、限制单行长度防内存炸弹，以及输出带行号的错误报告。

## 参考资料

- [Python csv — CSV File Reading and Writing](https://docs.python.org/3/library/csv.html)
- [RFC 4180: Common Format and MIME Type for Comma-Separated Values (CSV) Files](https://www.rfc-editor.org/rfc/rfc4180)
- [Python io — Core tools for working with streams](https://docs.python.org/3/library/io.html)
- [Wikipedia: Byte order mark](https://en.wikipedia.org/wiki/Byte_order_mark)
