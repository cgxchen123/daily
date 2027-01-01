---
title: "JSON 重复键别静默覆盖：严格解析与重复键检测"
date: 2027-05-11
category: python
tags: [python, json, validation, duplicate-keys]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# JSON 重复键别静默覆盖：严格解析与重复键检测

## 真实痛点

`json.loads('{"id": 1, "id": 2}')` 不会报错——Python 默认让后面的键覆盖前面的，结果变成 `{"id": 2}`，第一条数据悄悄丢了。RFC 8259 说对象里的名字「应当（SHOULD）」唯一，但很多生成器（包括手写配置、模板拼接、模型输出）都会不小心写出重复键。等下游发现 id 不对时，原始文件早就被覆盖保存了。标准库的 `json.loads` 其实留了钩子：`object_pairs_hook` 能拿到对象的原始键值对列表，正好用来检测重复键。

## 核心原理

- **`strict_loads(text)`**：用 `json.loads(text, object_pairs_hook=hook)` 解析；`hook` 遍历每个对象的键值对列表，发现重复键立刻抛 `DuplicateKeyError(key)`（`ValueError` 子类，带 `key` 属性）。因为钩子对每个对象都会调用，顶层、嵌套对象、数组元素里的对象都能覆盖；`{"a": 1, "a": 2}` 这类重复无论值是否相同都拒绝。
- **`find_duplicate_keys(text)`**：同样的钩子，但不抛异常，而是把发现的重复键按首次发现顺序收集到列表（去重），解析完成后返回；没有重复返回空列表。适合「先报告所有问题再决定怎么修」的场景。
- 键名按解析后的字符串比较：JSON 转义 `"na\u006de"` 与 `"name"` 是同一个键，会被识别为重复；大小写不同的 `"a"` 与 `"A"` 不算重复。
- 非对象 JSON（数组、字符串、数字）正常解析；语法错误仍抛 `json.JSONDecodeError`，与重复键异常区分开。

## 完整可运行代码

保存为 `strict_json_keys.py`，要求 Python 3.11+，只使用标准库。测试覆盖普通对象、空对象、顶层重复键报错、嵌套重复键、数组元素里的重复键、值不同与重复三次的报错、嵌套与数组正常解析、非对象 JSON、语法错误抛 `JSONDecodeError`、`find_duplicate_keys` 返回列表/无重复为空/嵌套收集/发现顺序、大小写敏感、Unicode 键重复、转义键名与普通键名等价，以及两个函数结论一致，共 18 个用例。

~~~bash
python -m unittest -v strict_json_keys
~~~

完整代码如下：

~~~python
"""Strict JSON parsing that rejects duplicate object keys."""

from __future__ import annotations

import json


class DuplicateKeyError(ValueError):
    def __init__(self, key: str) -> None:
        self.key = key
        super().__init__(f"duplicate key: {key!r}")


def strict_loads(text: str):
    def hook(pairs):
        seen: set[str] = set()
        for key, _ in pairs:
            if key in seen:
                raise DuplicateKeyError(key)
            seen.add(key)
        return dict(pairs)

    return json.loads(text, object_pairs_hook=hook)


def find_duplicate_keys(text: str) -> list[str]:
    duplicates: list[str] = []

    def hook(pairs):
        seen: set[str] = set()
        for key, _ in pairs:
            if key in seen and key not in duplicates:
                duplicates.append(key)
            seen.add(key)
        return dict(pairs)

    json.loads(text, object_pairs_hook=hook)
    return duplicates


if __name__ == "__main__":
    import unittest

    class StrictJsonKeysTests(unittest.TestCase):
        def test_plain_object_parses(self):
            self.assertEqual(strict_loads('{"id": 1, "name": "alice"}'), {"id": 1, "name": "alice"})

        def test_empty_object_parses(self):
            self.assertEqual(strict_loads("{}"), {})

        def test_top_level_duplicate_raises(self):
            with self.assertRaises(DuplicateKeyError) as ctx:
                strict_loads('{"id": 1, "id": 2}')
            self.assertEqual(ctx.exception.key, "id")
            self.assertIn("duplicate key", str(ctx.exception))

        def test_nested_duplicate_raises(self):
            text = '{"user": {"id": 1, "id": 2}}'
            with self.assertRaises(DuplicateKeyError) as ctx:
                strict_loads(text)
            self.assertEqual(ctx.exception.key, "id")

        def test_duplicate_in_array_element_raises(self):
            text = '[{"ok": 1}, {"k": 1, "k": 2}]'
            with self.assertRaises(DuplicateKeyError):
                strict_loads(text)

        def test_duplicate_with_different_values_raises(self):
            with self.assertRaises(DuplicateKeyError):
                strict_loads('{"a": [1, 2], "a": [3, 4]}')

        def test_triple_duplicate_raises(self):
            with self.assertRaises(DuplicateKeyError):
                strict_loads('{"x": 1, "x": 2, "x": 3}')

        def test_nested_objects_and_arrays_parse(self):
            text = '{"items": [{"id": 1}, {"id": 2}], "meta": {"total": 2}}'
            self.assertEqual(
                strict_loads(text),
                {"items": [{"id": 1}, {"id": 2}], "meta": {"total": 2}},
            )

        def test_non_object_json_parses(self):
            self.assertEqual(strict_loads("[1, 2, 3]"), [1, 2, 3])
            self.assertEqual(strict_loads('"text"'), "text")
            self.assertEqual(strict_loads("42"), 42)

        def test_invalid_json_raises_decode_error(self):
            with self.assertRaises(json.JSONDecodeError):
                strict_loads("{not json}")

        def test_find_duplicate_keys_returns_list(self):
            self.assertEqual(find_duplicate_keys('{"id": 1, "id": 2}'), ["id"])

        def test_find_duplicate_keys_empty_when_clean(self):
            self.assertEqual(find_duplicate_keys('{"a": 1, "b": 2}'), [])

        def test_find_duplicate_keys_nested(self):
            text = '{"outer": {"k": 1, "k": 2}, "k": 3, "k": 4}'
            self.assertEqual(find_duplicate_keys(text), ["k"])

        def test_find_duplicate_keys_preserves_discovery_order(self):
            text = '{"b": 1, "a": 1, "b": 2, "a": 2, "c": 3}'
            self.assertEqual(find_duplicate_keys(text), ["b", "a"])

        def test_case_sensitive_keys_are_not_duplicates(self):
            self.assertEqual(find_duplicate_keys('{"a": 1, "A": 2}'), [])
            self.assertEqual(strict_loads('{"a": 1, "A": 2}'), {"a": 1, "A": 2})

        def test_unicode_keys(self):
            with self.assertRaises(DuplicateKeyError):
                strict_loads('{"名称": "甲", "名称": "乙"}')

        def test_escaped_key_names_match(self):
            with self.assertRaises(DuplicateKeyError):
                strict_loads('{"na\\u006de": 1, "name": 2}')

        def test_find_duplicate_keys_matches_strict_loads(self):
            text = '{"x": 1, "x": 2}'
            self.assertEqual(find_duplicate_keys(text), ["x"])
            with self.assertRaises(DuplicateKeyError):
                strict_loads(text)

    unittest.main()
~~~

## 工程思考

`object_pairs_hook` 的代价是每个对象都要多遍历一遍键值对，但对配置、API 响应、导入数据这类体量完全可接受。更常见的做法是：加载配置时用 `strict_loads` 直接失败，加载用户数据时用 `find_duplicate_keys` 收集问题并写进校验报告。注意 `find_duplicate_keys` 返回的只是键名，不带路径——如果有多个同名键出现在不同层级，列表会去重；需要定位到具体位置时可以把钩子改成抛异常模式逐个修，或者自己写带路径的解析器。

另一个容易忽略的点：**序列化方向**。Python 的 `json.dumps` 不会产生重复键（dict 的键唯一），但如果你用字符串模板拼 JSON、或者合并两个 JSON 对象时直接拼接文本，就可能制造重复键。所以解析端严格检查 + 生成端用 `json.dumps` 是配套的。JSON Lines 每行独立解析，同样适用。

## 升级方向

可以支持带路径的重复键报告（记录 `user.id` 这样的 JSON Path）、批量校验 JSONL 文件并汇总、与 JSON Schema 校验组合使用，以及在解析大文件时流式检测。

## 参考资料

- [Python json — JSON encoder and decoder](https://docs.python.org/3/library/json.html)
- [RFC 8259: The JavaScript Object Notation (JSON) Data Interchange Format](https://datatracker.ietf.org/doc/html/rfc8259)
- [Python json.JSONDecodeError](https://docs.python.org/3/library/json.html#json.JSONDecodeError)
- [Python unittest — Unit testing framework](https://docs.python.org/3/library/unittest.html)
