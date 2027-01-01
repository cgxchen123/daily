---
title: "工具调用参数校验：必填、类型、枚举与未知字段"
date: 2027-03-21
category: ai-tools
tags: [ai-tools, tool-calling, json-schema, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 工具调用参数校验：必填、类型、枚举与未知字段

## 真实痛点

模型调用工具时返回的 JSON 参数经常不完美：少一个必填字段、把整数写成字符串、把 `true` 写成 `1`、枚举值拼成近义词、或者多带一个 schema 里没有的字段。直接把参数塞进函数会抛 `TypeError` 或更糟——静默用错值。用 JSON Schema 的一个子集做校验：递归检查对象、字符串、整数、数字、布尔、数组，收集所有错误路径（`args.options.hourly`）而不是遇到第一个就停，方便一次性告诉模型哪里错了让它重试。

## 核心原理

- **`validate(value, schema, path="args")`**：按 `schema["type"]` 分支：
  - `object`：非字典报 `expected object`；检查 `required` 缺字段；遍历键——不在 `properties` 里的字段在 `additionalProperties: false` 时报 `unexpected field`，否则跳过；已知字段递归校验（路径拼成 `args.name`）；
  - `string`：非字符串报错；有 `enum` 且值不在其中报 `value not in enum`；
  - `integer`：必须是非布尔 `int`（排除 `bool` 是 `int` 子类的坑）；检查 `minimum`/`maximum`；
  - `number`：非布尔 `int` 或 `float`；
  - `boolean`：必须是 `bool`；
  - `array`：非列表报错；有 `items` 时逐项递归，路径为 `args.tags[1]`；
  - schema 缺 `type` 抛 `SchemaError`，不支持的 `type` 也抛。
- **`validate_call(call, tools)`**：`call` 是 `{"name", "arguments"}`，`tools` 是 `{工具名: schema}`；未知工具报 `unknown tool`，`arguments` 不是对象报 `arguments: expected object`，否则调用 `validate`。

## 完整可运行代码

保存为 `tool_args_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖合法对象、缺必填、禁止未知字段、五种类型错误、整数上下界、枚举、数组元素、嵌套路径、多错误收集、schema 缺类型与不支持类型抛错、未知工具、非对象参数、合法调用，以及 `number` 接受整数拒绝布尔。

~~~bash
python -m unittest -v tool_args_check
~~~

完整代码如下：

~~~python
"""校验模型发起的工具调用参数：必填字段、类型、枚举、范围与未知字段。"""


class SchemaError(ValueError):
    """工具 schema 定义不合法。"""


def validate(value, schema, path="args"):
    errors = []
    expected = schema.get("type")
    if expected == "object":
        if not isinstance(value, dict):
            return [f"{path}: expected object"]
        properties = schema.get("properties", {})
        for name in schema.get("required", []):
            if name not in value:
                errors.append(f"{path}.{name}: missing required field")
        for name, item in value.items():
            if name not in properties:
                if schema.get("additionalProperties", True) is False:
                    errors.append(f"{path}.{name}: unexpected field")
                continue
            errors.extend(validate(item, properties[name], f"{path}.{name}"))
    elif expected == "string":
        if not isinstance(value, str):
            errors.append(f"{path}: expected string")
        elif "enum" in schema and value not in schema["enum"]:
            errors.append(f"{path}: value not in enum")
    elif expected == "integer":
        if not isinstance(value, int) or isinstance(value, bool):
            errors.append(f"{path}: expected integer")
        else:
            if "minimum" in schema and value < schema["minimum"]:
                errors.append(f"{path}: below minimum {schema['minimum']}")
            if "maximum" in schema and value > schema["maximum"]:
                errors.append(f"{path}: above maximum {schema['maximum']}")
    elif expected == "number":
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            errors.append(f"{path}: expected number")
    elif expected == "boolean":
        if not isinstance(value, bool):
            errors.append(f"{path}: expected boolean")
    elif expected == "array":
        if not isinstance(value, list):
            errors.append(f"{path}: expected array")
        elif "items" in schema:
            for index, item in enumerate(value):
                errors.extend(validate(item, schema["items"], f"{path}[{index}]"))
    elif expected is None:
        raise SchemaError("schema type is required")
    else:
        raise SchemaError(f"unsupported schema type: {expected!r}")
    return errors


def validate_call(call, tools):
    name = call.get("name")
    if name not in tools:
        return [f"unknown tool: {name!r}"]
    arguments = call.get("arguments")
    if not isinstance(arguments, dict):
        return ["arguments: expected object"]
    return validate(arguments, tools[name])


if __name__ == "__main__":
    import unittest

    WEATHER = {
        "type": "object",
        "required": ["city", "days"],
        "additionalProperties": False,
        "properties": {
            "city": {"type": "string"},
            "days": {"type": "integer", "minimum": 1, "maximum": 7},
            "unit": {"type": "string", "enum": ["celsius", "fahrenheit"]},
            "alerts": {"type": "boolean"},
            "options": {
                "type": "object",
                "properties": {"hourly": {"type": "boolean"}, "threshold": {"type": "number"}},
            },
            "tags": {"type": "array", "items": {"type": "string"}},
        },
    }

    class ToolArgsCheckTest(unittest.TestCase):
        def test_valid_object(self):
            args = {"city": "Beijing", "days": 3, "unit": "celsius"}
            self.assertEqual(validate(args, WEATHER), [])

        def test_missing_required_field(self):
            self.assertEqual(validate({"city": "Beijing"}, WEATHER), ["args.days: missing required field"])

        def test_unexpected_field_when_disallowed(self):
            args = {"city": "Beijing", "days": 1, "extra": 1}
            self.assertEqual(validate(args, WEATHER), ["args.extra: unexpected field"])

        def test_type_mismatches(self):
            self.assertEqual(validate("x", WEATHER), ["args: expected object"])
            self.assertEqual(validate({"city": 1, "days": 1}, WEATHER), ["args.city: expected string"])
            self.assertEqual(validate({"city": "a", "days": "3"}, WEATHER), ["args.days: expected integer"])
            self.assertEqual(validate({"city": "a", "days": True}, WEATHER), ["args.days: expected integer"])
            self.assertEqual(validate({"city": "a", "days": 1, "alerts": 1}, WEATHER), ["args.alerts: expected boolean"])

        def test_integer_range(self):
            self.assertEqual(validate({"city": "a", "days": 0}, WEATHER), ["args.days: below minimum 1"])
            self.assertEqual(validate({"city": "a", "days": 8}, WEATHER), ["args.days: above maximum 7"])

        def test_enum_check(self):
            args = {"city": "a", "days": 1, "unit": "kelvin"}
            self.assertEqual(validate(args, WEATHER), ["args.unit: value not in enum"])

        def test_array_items_validated(self):
            args = {"city": "a", "days": 1, "tags": ["ok", 2]}
            self.assertEqual(validate(args, WEATHER), ["args.tags[1]: expected string"])

        def test_nested_object_path(self):
            args = {"city": "a", "days": 1, "options": {"hourly": "yes"}}
            self.assertEqual(validate(args, WEATHER), ["args.options.hourly: expected boolean"])

        def test_multiple_errors_collected(self):
            args = {"days": 99, "unit": "kelvin", "extra": True}
            errors = validate(args, WEATHER)
            self.assertEqual(len(errors), 4)
            self.assertIn("args.city: missing required field", errors)
            self.assertIn("args.days: above maximum 7", errors)
            self.assertIn("args.unit: value not in enum", errors)
            self.assertIn("args.extra: unexpected field", errors)

        def test_schema_without_type_raises(self):
            with self.assertRaises(SchemaError):
                validate({}, {})

        def test_unsupported_type_raises(self):
            with self.assertRaises(SchemaError):
                validate({}, {"type": "date"})

        def test_validate_call_unknown_tool(self):
            self.assertEqual(validate_call({"name": "nope", "arguments": {}}, {"weather": WEATHER}), ["unknown tool: 'nope'"])

        def test_validate_call_non_object_arguments(self):
            call = {"name": "weather", "arguments": ["city"]}
            self.assertEqual(validate_call(call, {"weather": WEATHER}), ["arguments: expected object"])

        def test_validate_call_valid(self):
            call = {"name": "weather", "arguments": {"city": "Beijing", "days": 2}}
            self.assertEqual(validate_call(call, {"weather": WEATHER}), [])

        def test_number_accepts_int_and_rejects_bool(self):
            schema = {"type": "object", "properties": {"x": {"type": "number"}}}
            self.assertEqual(validate({"x": 1}, schema), [])
            self.assertEqual(validate({"x": 1.5}, schema), [])
            self.assertEqual(validate({"x": True}, schema), ["args.x: expected number"])

    unittest.main()
~~~

## 工程思考

真实项目可以直接用 `jsonschema` 库做完整 Draft 2020-12 校验（支持 `anyOf`、`pattern`、`format`、`$ref` 等），但工具调用的参数 schema 通常很简单，手写子集的好处是错误信息完全可控、零依赖。校验失败后的处理策略很重要：把错误列表原样回传给模型作为工具结果（「参数不合法：args.days 超出范围」），让模型自己修正重试，通常一次就能改对；不要直接把异常抛给用户。

注意 `bool` 是 `int` 的子类，`isinstance(True, int)` 为真——整数校验必须显式排除布尔，这是 Python 里最经典的校验漏洞之一。另外模型可能把 JSON 对象作为字符串传过来（`"arguments": "{\"city\": \"Beijing\"}"`），可以在 `validate_call` 前尝试 `json.loads` 一次。

## 升级方向

可以加 `pattern`、`minLength`/`maxLength`、`anyOf`/`oneOf`、`format`（日期/邮箱）、字符串形式的 JSON 参数自动解析、把错误列表格式化成给模型的重试提示，以及与 `jsonschema` 库的对照测试。

## 参考资料

- [JSON Schema: Documentation](https://json-schema.org/docs)
- [JSON Schema Validation: Draft 2020-12](https://json-schema.org/draft/2020-12/json-schema-validation)
- [OpenAI API: Function calling](https://platform.openai.com/docs/guides/function-calling)
- [Python isinstance()](https://docs.python.org/3/library/functions.html#isinstance)
