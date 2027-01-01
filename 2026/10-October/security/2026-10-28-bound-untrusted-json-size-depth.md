---
title: "接收不可信 JSON 前，先限制体积和嵌套深度"
date: 2026-10-28
category: security
tags: [security, json, input-validation, resource-limits, python]
difficulty: intermediate
reading_time: 7
python_version: "3.10+"
dependencies: ["Python standard library"]
series: "Daily-Tech-Share"
---

# 接收不可信 JSON 前，先限制体积和嵌套深度

## 真实痛点

接口、Webhook 和文件导入任务常把请求体直接交给 `json.loads()`。格式合法不代表成本安全：超大文本、很深的数组嵌套、重复字段和 `NaN`，都可能让服务消耗过多资源，或让上下游对同一份数据产生不同解释。Python 官方文档明确提醒，恶意 JSON 可能消耗大量 CPU 和内存，并建议限制待解析数据的大小。只捕获 `JSONDecodeError`，并不能限制输入体积，也不会阻止重复键被静默覆盖。更隐蔽的是，攻击者不一定发送明显的垃圾数据：一个深层嵌套对象就可能触发递归异常，重复键还可能让网关与业务服务对同一字段得出不同结果。

## 核心原理

先限制读取字节数，再扫描字符串之外的 `{`、`[` 和对应结束符，计算最大嵌套深度。扫描器必须识别字符串和反斜杠转义，否则 `"[[["` 这样的普通文本会被误判为结构。随后交给 `json.loads()`，用 `object_pairs_hook` 拒绝重复键，用 `parse_constant` 拒绝非标准的 `NaN`、`Infinity`，并通过 `parse_int`、`parse_float` 限制极端数字。

这些阈值是应用策略，不是 JSON 标准规定：示例把输入限制为 1 MB、嵌套限制为 32 层、整数限制为 1000 位。实际项目应根据请求契约和资源预算调整。字节数限制不能替代字段数量、字符串长度和业务范围检查，但能为后续解析设定硬上限；深度限制也不限制数组元素总数，两者需要同时考虑。扫描器只计算容器深度，括号配对和完整语法仍交给标准解析器验证，避免自己重新实现一套 JSON 语法。Python 文档说明了解析钩子的行为，也明确指出默认解析器会接受重复键及非标准数字，参见 [json 模块官方文档](https://docs.python.org/3.13/library/json.html)。

## 完整可运行代码

将下面内容保存为 `safe_json.py`。程序从文件或标准输入读取，最多读取上限加 1 字节；成功时只输出类型和顶层键，不回显原始输入。失败返回退出码 2。这里不尝试修复输入，也不把超限内容截断后继续解析，因为截断可能改变原始数据语义。

```python
from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

MAX_BYTES = 1_000_000
MAX_DEPTH = 32
MAX_NUMBER_DIGITS = 1_000


class InputRejected(ValueError):
    """Raised when an input violates the parser's safety policy."""


def check_nesting_depth(text: str, limit: int = MAX_DEPTH) -> None:
    depth = 0
    in_string = False
    escaped = False

    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue

        if char == '"':
            in_string = True
        elif char in "{[":
            depth += 1
            if depth > limit:
                raise InputRejected(f"嵌套层数超过上限 {limit}")
        elif char in "}]":
            depth -= 1
            if depth < 0:
                raise InputRejected("JSON 结构不合法")


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise InputRejected(f"对象包含重复字段：{key}")
        result[key] = value
    return result


def parse_bounded_int(value: str) -> int:
    digits = value.lstrip("-")
    if len(digits) > MAX_NUMBER_DIGITS:
        raise InputRejected(f"整数位数超过上限 {MAX_NUMBER_DIGITS}")
    return int(value)


def parse_finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise InputRejected("浮点数超出有限范围")
    return number


def reject_non_finite(value: str) -> None:
    raise InputRejected(f"不接受非标准数字：{value}")


def parse_untrusted_json(
    raw: bytes,
    *,
    max_bytes: int = MAX_BYTES,
    max_depth: int = MAX_DEPTH,
) -> Any:
    if len(raw) > max_bytes:
        raise InputRejected(f"输入超过 {max_bytes} 字节上限")

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InputRejected("输入必须是有效 UTF-8") from exc

    check_nesting_depth(text, max_depth)

    try:
        return json.loads(
            text,
            object_pairs_hook=unique_object,
            parse_int=parse_bounded_int,
            parse_float=parse_finite_float,
            parse_constant=reject_non_finite,
        )
    except InputRejected:
        raise
    except (json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise InputRejected("JSON 格式错误或数字超出解析限制") from exc


def read_limited(path: str) -> bytes:
    if path == "-":
        return sys.stdin.buffer.read(MAX_BYTES + 1)

    try:
        with open(path, "rb") as stream:
            return stream.read(MAX_BYTES + 1)
    except OSError as exc:
        raise InputRejected(f"无法读取输入文件：{exc}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="在有限体积和嵌套深度内验证不可信 JSON"
    )
    parser.add_argument(
        "input",
        nargs="?",
        default="-",
        help="JSON 文件路径；省略或使用 - 时从标准输入读取",
    )
    args = parser.parse_args(argv)

    try:
        value = parse_untrusted_json(read_limited(args.input))
    except InputRejected as exc:
        print(f"拒绝输入：{exc}", file=sys.stderr)
        return 2

    if isinstance(value, dict):
        summary = {"type": "object", "keys": sorted(value)}
    elif isinstance(value, list):
        summary = {"type": "array", "items": len(value)}
    else:
        summary = {"type": type(value).__name__}

    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

创建 `test_safe_json.py`，覆盖正常输入、体积、深度、字符串括号、重复键、非标准数字、浮点溢出、超长整数和非法 UTF-8：

```python
import unittest

from safe_json import InputRejected, parse_untrusted_json


class SafeJsonTests(unittest.TestCase):
    def test_valid_object(self):
        self.assertEqual(
            parse_untrusted_json(b'{"name":"demo","items":[1,2]}'),
            {"name": "demo", "items": [1, 2]},
        )

    def test_size_limit(self):
        with self.assertRaises(InputRejected):
            parse_untrusted_json(b'{"x":"12345"}', max_bytes=8)

    def test_depth_limit(self):
        raw = (b"[" * 4) + b"0" + (b"]" * 4)
        with self.assertRaises(InputRejected):
            parse_untrusted_json(raw, max_depth=3)

    def test_brackets_inside_string_do_not_count(self):
        self.assertEqual(
            parse_untrusted_json(b'{"text":"[[[[{{{{"}'),
            {"text": "[[[[{{{{"},
        )

    def test_duplicate_keys(self):
        with self.assertRaises(InputRejected):
            parse_untrusted_json(b'{"role":"user","role":"admin"}')

    def test_non_finite_constant(self):
        with self.assertRaises(InputRejected):
            parse_untrusted_json(b'{"score":NaN}')

    def test_float_overflow(self):
        with self.assertRaises(InputRejected):
            parse_untrusted_json(b'{"score":1e9999}')

    def test_integer_digit_limit(self):
        raw = b'{"count":' + (b"9" * 1001) + b"}"
        with self.assertRaises(InputRejected):
            parse_untrusted_json(raw)

    def test_invalid_utf8(self):
        with self.assertRaises(InputRejected):
            parse_untrusted_json(b'{"name":"' + bytes([0xFF]) + b'"}')


if __name__ == "__main__":
    unittest.main()
```

再创建 `sample.json`：

```json
{"name":"demo","items":[1,2]}
```

在同一目录执行：

```bash
python -m unittest -v
python safe_json.py sample.json
```

第一条命令运行 9 项测试；第二条命令输出 `{"type": "object", "keys": ["items", "name"]}`。本轮在 Python 3.13.5 环境实测：9 项测试全部通过；正常样例退出码为 0，超大、超深和重复键输入均以退出码 2 被拒绝。

## 工程思考

字节上限必须放在读取阶段，不能先把整个请求体读进内存再检查。深度预扫描是线性遍历，随后标准解析器仍会再次遍历；它解决的是明确的输入边界，不是完整沙箱。拒绝重复键也可能影响依赖“最后一个值生效”的旧客户端，因此应把行为写进接口契约。日志只记录拒绝原因和请求关联 ID，不要记录完整原文。对于鉴权、金额、权限范围等关键字段，还应在解析后做显式类型与取值校验；解析器只能保证数据结构可接受，不能替业务做授权。

## 升级方向

接入 Web 服务时，还要在 HTTP 层限制请求体、设置读取超时和并发上限；高风险场景可把解析放进有资源限制的独立进程。若业务需要更复杂的字段规则，再增加 schema 校验，但不要把“JSON 能解析”误当成“数据可信”。上线前先用真实流量样本校准阈值，并监控超限拒绝率；不要因为少数合法请求失败就直接取消限制，而应确认请求是否确实符合接口设计。