---
title: "模型输出夹带解释文字：稳健提取 JSON 结果"
date: 2027-03-03
category: ai-tools
tags: [ai-tools, json, llm, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 模型输出夹带解释文字：稳健提取 JSON 结果

## 真实痛点

让模型返回 JSON，它常常回你「这是结果：\n```json\n{...}\n```\n希望有帮助」——直接 `json.loads` 必然报错。用正则从第一个 `{` 到最后一个 `}` 硬截也不行：字符串里出现 `}` 会提前截断，嵌套数组和对象会算错边界，输出里还有尾逗号（`{"a": [1, 2,],}`）时照样解析失败。需要一个不依赖模型「听话」的提取器：先剥代码围栏，再按括号配对扫描出第一个完整的 JSON 值，最后才尝试清理字符串外的尾逗号。

## 核心原理

- **`strip_fences(text)`**：用正则 ```` ```(?:语言)?\s*\n(.*?)``` ```` 找第一个围栏块并返回其中内容；没有围栏就返回原文（后续扫描会跳过围栏标记）。
- **`_scan_value(text, start)`**：从 `{` 或 `[` 开始逐字符扫描，维护括号栈，并跟踪字符串状态与转义——字符串里的 `}`、`]`、`"` 都不会被误判；括号配平归零时返回结束下标（含闭括号），不配平返回 `None`。
- **`strip_trailing_commas(text)`**：同样在字符串外工作——遇到 `,` 时向后看跳过空白，若下一个字符是 `}` 或 `]` 就丢掉这个逗号；字符串里的 `"a, }"` 原样保留。
- **`extract_json(text)`**：剥围栏 → 找第一个 `{` 或 `[` → 扫描出完整值 → `json.loads`；失败时用去尾逗号版本再试一次；仍失败或找不到/不配平就抛 `JsonExtractError`。

## 完整可运行代码

保存为 `json_output_extract.py`，要求 Python 3.11+，只使用标准库。测试覆盖纯 JSON、代码围栏、说明文字包裹围栏与裸 JSON、数组、嵌套括号与字符串内括号、尾逗号修复、字符串内逗号保留、无 JSON/不配平/语法错误抛异常、无语言围栏、`strip_trailing_commas` 不动字符串、多个 JSON 值取第一个，以及没有围栏时返回原文。

~~~bash
python -m unittest -v json_output_extract
~~~

完整代码如下：

~~~python
"""从模型输出中提取 JSON：剥离代码围栏、截取首个完整 JSON 值、清理尾逗号。"""

import json
import re

_FENCE_RE = re.compile(r"```(?:[A-Za-z0-9_-]+)?\s*\n(.*?)```", re.DOTALL)


class JsonExtractError(ValueError):
    """无法从文本中提取合法 JSON。"""


def strip_fences(text):
    match = _FENCE_RE.search(text)
    if not match:
        return text
    return match.group(1).strip()


def _scan_value(text, start):
    stack = []
    in_string = False
    escape = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "{[":
            stack.append("}" if char == "{" else "]")
        elif char in "}]":
            if not stack or stack[-1] != char:
                return None
            stack.pop()
            if not stack:
                return index + 1
    return None


def strip_trailing_commas(text):
    out = []
    in_string = False
    escape = False
    for index, char in enumerate(text):
        if in_string:
            out.append(char)
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
            out.append(char)
        elif char == ",":
            rest = text[index + 1:].lstrip()
            if rest[:1] in ("}", "]"):
                continue
            out.append(char)
        else:
            out.append(char)
    return "".join(out)


def extract_json(text):
    cleaned = strip_fences(text)
    start = None
    for index, char in enumerate(cleaned):
        if char in "{[":
            start = index
            break
    if start is None:
        raise JsonExtractError("no JSON object or array found")
    end = _scan_value(cleaned, start)
    if end is None:
        raise JsonExtractError("unbalanced JSON value")
    candidate = cleaned[start:end]
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        repaired = strip_trailing_commas(candidate)
        try:
            return json.loads(repaired)
        except json.JSONDecodeError as error:
            raise JsonExtractError(f"invalid JSON: {error}") from error


if __name__ == "__main__":
    import unittest

    class JsonOutputExtractTest(unittest.TestCase):
        def test_plain_json(self):
            self.assertEqual(extract_json('{"a": 1}'), {"a": 1})

        def test_fenced_json(self):
            text = '```json\n{"a": [1, 2]}\n```'
            self.assertEqual(extract_json(text), {"a": [1, 2]})

        def test_explanation_around_fenced(self):
            text = '这是结果：\n```json\n{"ok": true}\n```\n希望有帮助。'
            self.assertEqual(extract_json(text), {"ok": True})

        def test_explanation_around_plain(self):
            text = '结果如下：{"ok": true} 希望有帮助'
            self.assertEqual(extract_json(text), {"ok": True})

        def test_array_value(self):
            text = '[{"id": 1}, {"id": 2}]'
            self.assertEqual(extract_json(text), [{"id": 1}, {"id": 2}])

        def test_nested_braces_and_strings(self):
            text = '{"text": "a } b", "nested": {"x": [1, {"y": 2}]}}'
            self.assertEqual(extract_json(text)["nested"]["x"][1]["y"], 2)

        def test_trailing_comma_repaired(self):
            text = '{"a": 1, "b": [1, 2,],}'
            self.assertEqual(extract_json(text), {"a": 1, "b": [1, 2]})

        def test_comma_inside_string_kept(self):
            text = '{"s": "a, }"}'
            self.assertEqual(extract_json(text), {"s": "a, }"})

        def test_no_json_raises(self):
            with self.assertRaises(JsonExtractError):
                extract_json("这里没有 JSON")

        def test_unbalanced_raises(self):
            with self.assertRaises(JsonExtractError):
                extract_json('{"a": 1')

        def test_invalid_json_raises(self):
            with self.assertRaises(JsonExtractError):
                extract_json('{"a": }')

        def test_strip_fences_without_language(self):
            self.assertEqual(strip_fences("```\n[1]\n```"), "[1]")

        def test_strip_trailing_commas_ignores_strings(self):
            text = '{"s": "x,}", "a": [1,2,],}'
            self.assertEqual(strip_trailing_commas(text), '{"s": "x,}", "a": [1,2]}')

        def test_first_json_value_wins(self):
            self.assertEqual(extract_json('{"a": 1} {"b": 2}'), {"a": 1})

        def test_strip_fences_returns_original_when_absent(self):
            self.assertEqual(strip_fences("abc"), "abc")

    unittest.main()
~~~

## 工程思考

能约束模型输出格式时优先用结构化输出（JSON Schema / function calling），提取器只是兜底。真实链路里还要加两件事：一是长度上限与深度上限，防止恶意或失控输出把扫描器拖慢；二是 schema 校验（字段缺失、类型不对）和解析分开做，解析成功不代表数据可用。`extract_json` 只修尾逗号，不修单引号、注释、缺引号的键——那些修复规则越激进越容易把正常文本改坏，遇到时应该让模型重试。

如果模型一次输出多个 JSON 值（比如批量结果每行一个对象），`extract_json` 只取第一个；需要全部提取时可以循环调用 `_scan_value` 并跳过已消费的前缀。

## 升级方向

可以加 JSON Schema 校验、多个值的批量提取、限制最大长度与嵌套深度、统计修复次数（衡量模型听话程度），以及把失败样本记录下来做提示词迭代。

## 参考资料

- [RFC 8259: The JavaScript Object Notation (JSON) Data Interchange Format](https://www.rfc-editor.org/rfc/rfc8259)
- [Python json — JSON encoder and decoder](https://docs.python.org/3/library/json.html)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
- [json_repair: Repair invalid JSON documents](https://github.com/mangiucugna/json_repair)
