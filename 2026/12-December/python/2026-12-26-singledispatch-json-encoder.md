---
title: "JSON 序列化别堆 if：用 singledispatch 按类型扩展编码器"
date: 2026-12-26
category: python
tags: [python, json, singledispatch, serialization]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# JSON 序列化别堆 if：用 singledispatch 按类型扩展编码器

> 补档说明：本文归档日期为 2026-12-26；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

把对象导出成 JSON 时，`datetime`、`Decimal`、`Path`、`set` 都会让 `json.dumps` 抛出 `TypeError: Object of type datetime is not JSON serializable`。常见写法是传一个 `default` 函数，在里面堆 `isinstance` 分支：

~~~python
def default(value):
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(...)
~~~

每加一种类型就要改这个函数，分支顺序还不能错（`datetime` 是 `date` 的子类，先判断 `date` 就把时间部分丢了）；业务模块想序列化自己的类型，只能回来改公共代码。

`functools.singledispatch` 可以把“按类型分发”交给标准库：通用函数处理默认情况，每种类型用 `@encode.register(Type)` 注册独立实现，`datetime` 会优先于 `date` 被匹配，新类型在业务模块里注册即可。

## 核心原理

- **通用入口**：`@singledispatch def encode(value)` 的默认实现只放行 JSON 原生类型（`None`、`bool`、`int`、`float`、`str`），其他类型抛 `TypeError("unsupported type: ...")`。`json.dumps(default=encode)` 只对原生类型之外的对象调用它。
- **注册实现**：
  - `datetime`：带时区时转成 UTC 并输出 `...Z` 后缀；不带时区时保持 `isoformat()` 原样，不假装是 UTC。
  - `date`：`isoformat()`，例如 `2026-12-26`。
  - `Decimal`：`format(value, "f")` 输出普通小数形式，避免 `1E+3` 这种科学计数法；金额用字符串保存不丢精度。
  - `Path`：`as_posix()` 统一用 `/`，Windows 与 POSIX 输出一致。
  - `set` / `frozenset`：元素递归 `encode` 后按 `str` 排序输出列表，保证结果稳定可比较。
- **`dumps(value)`**：`json.dumps(value, default=encode, ensure_ascii=False, sort_keys=True)`，中文不转义、键按字典序输出，方便 diff。
- **运行时扩展**：业务代码可以用 `encode.register(MyType)` 注册新类型，不需要修改编码器本身。

## 完整可运行代码

保存为 `json_encoder.py`，要求 Python 3.11+，只使用标准库。测试覆盖原生值、UTC 时间、带偏移时间转 UTC、naive 时间、日期、Decimal 无指数形式、Path、集合排序、嵌套结构、不支持类型报错和自定义类型注册。

~~~bash
python -m unittest -v json_encoder
~~~

完整代码如下：

~~~python
from __future__ import annotations

import json
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from functools import singledispatch
from pathlib import Path
from typing import Any


@singledispatch
def encode(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    raise TypeError(f"unsupported type: {type(value).__name__}")


@encode.register(datetime)
def _encode_datetime(value: datetime) -> str:
    if value.tzinfo is None:
        return value.isoformat()
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


@encode.register(date)
def _encode_date(value: date) -> str:
    return value.isoformat()


@encode.register(Decimal)
def _encode_decimal(value: Decimal) -> str:
    return format(value, "f")


@encode.register(Path)
def _encode_path(value: Path) -> str:
    return value.as_posix()


@encode.register(set)
@encode.register(frozenset)
def _encode_set(value: set[Any] | frozenset[Any]) -> list[Any]:
    return sorted((encode(item) for item in value), key=str)


def dumps(value: Any) -> str:
    return json.dumps(value, default=encode, ensure_ascii=False, sort_keys=True)


class JsonEncoderTests(unittest.TestCase):
    def test_plain_values_use_standard_json(self) -> None:
        self.assertEqual(dumps({"b": 1, "a": [True, None, 1.5]}), '{"a": [true, null, 1.5], "b": 1}')
        self.assertEqual(dumps({"name": "中文"}), '{"name": "中文"}')

    def test_utc_datetime_uses_z_suffix(self) -> None:
        value = datetime(2026, 12, 26, 8, 0, tzinfo=timezone.utc)
        self.assertEqual(dumps({"when": value}), '{"when": "2026-12-26T08:00:00Z"}')

    def test_offset_datetime_is_converted_to_utc(self) -> None:
        value = datetime(2026, 12, 26, 16, 0, tzinfo=timezone(timedelta(hours=8)))
        self.assertEqual(dumps({"when": value}), '{"when": "2026-12-26T08:00:00Z"}')

    def test_naive_datetime_keeps_local_isoformat(self) -> None:
        value = datetime(2026, 12, 26, 8, 0)
        self.assertEqual(dumps({"when": value}), '{"when": "2026-12-26T08:00:00"}')

    def test_date_uses_isoformat(self) -> None:
        self.assertEqual(dumps({"day": date(2026, 12, 26)}), '{"day": "2026-12-26"}')

    def test_decimal_is_written_without_exponent(self) -> None:
        self.assertEqual(dumps({"price": Decimal("12.50")}), '{"price": "12.50"}')
        self.assertEqual(dumps({"big": Decimal("1E+3")}), '{"big": "1000"}')

    def test_path_uses_posix_separators(self) -> None:
        self.assertEqual(dumps({"path": Path("docs/guide.md")}), '{"path": "docs/guide.md"}')

    def test_sets_are_sorted(self) -> None:
        self.assertEqual(dumps({"tags": {3, 1, 2}}), '{"tags": [1, 2, 3]}')
        self.assertEqual(dumps({"tags": frozenset({"b", "a"})}), '{"tags": ["a", "b"]}')

    def test_nested_structures(self) -> None:
        payload = {
            "items": {1, 2},
            "files": [Path("a/b.txt"), Path("c.txt")],
            "meta": {"at": datetime(2026, 12, 26, 0, 0, tzinfo=timezone.utc), "amount": Decimal("0.10")},
        }
        self.assertEqual(
            dumps(payload),
            '{"files": ["a/b.txt", "c.txt"], "items": [1, 2], '
            '"meta": {"amount": "0.10", "at": "2026-12-26T00:00:00Z"}}',
        )

    def test_unsupported_type_raises_type_error(self) -> None:
        with self.assertRaises(TypeError) as ctx:
            dumps({"x": object()})
        self.assertIn("unsupported type: object", str(ctx.exception))

    def test_custom_type_can_be_registered(self) -> None:
        class Money:
            def __init__(self, amount: int, currency: str) -> None:
                self.amount = amount
                self.currency = currency

        @encode.register(Money)
        def _encode_money(value: Money) -> str:
            return f"{value.amount} {value.currency}"

        self.assertEqual(dumps({"price": Money(10, "CNY")}), '{"price": "10 CNY"}')


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

`singledispatch` 的分发按运行时类型选择最具体的注册实现，所以 `datetime` 和 `date` 可以各自注册而不互相覆盖；它查找的是第一个参数的类型，所以约定 `encode(value)` 只接收一个参数。注册是全局的（挂在 `encode` 函数上），大型项目里如果多个模块都往同一个函数注册，要注意命名冲突；也可以封装成独立的编码器对象。

`json.dumps` 的 `default` 只处理它不认识的对象，`dict`、`list`、`tuple` 会递归处理其中的值，所以嵌套结构里的 `datetime` 也会被 `encode` 处理。集合本身无序，直接输出会导致每次结果不同，排序后输出列表对缓存、哈希和 diff 都更友好。

时间统一用 UTC 加 `Z`、金额用字符串、路径用 `/`，是跨系统交换 JSON 时最省心的约定。解码端需要对应地把字符串转回对象，可以再写一个 `object_hook` 或在业务层转换。

## 升级方向

可以注册 `UUID`、`Enum`、`dataclass`（用 `dataclasses.asdict`），提供对应的解码函数，支持 `indent` 美化输出，或者继承 `json.JSONEncoder` 做成可配置的编码器类。

## 参考资料

- [Python functools.singledispatch](https://docs.python.org/3/library/functools.html#functools.singledispatch)
- [Python json](https://docs.python.org/3/library/json.html)
- [Python datetime](https://docs.python.org/3/library/datetime.html)
- [Python decimal](https://docs.python.org/3/library/decimal.html)
- [Python pathlib](https://docs.python.org/3/library/pathlib.html)
