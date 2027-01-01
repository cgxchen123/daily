---
title: "别再手写工具 JSON Schema：从 Python 函数签名自动生成"
date: 2027-04-23
category: ai-tools
tags: [ai-tools, function-calling, json-schema, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 别再手写工具 JSON Schema：从 Python 函数签名自动生成

## 真实痛点

给模型定义工具时，每个函数都要手写一份 JSON Schema：`{"type": "object", "properties": {...}, "required": [...]}`。函数参数一改，schema 忘了同步，模型就按旧参数调用，轻则校验失败，重则静默丢参数。其实类型注解里已经写清楚了——用 `inspect.signature` 读参数、用 `typing.get_type_hints` 解析注解，就能自动生成 `name`、`description` 与 `parameters`。这篇文章写一个生成器，支持基础类型、`list`、`dict`、`Optional`、`Literal` 和 `Annotated`。

## 核心原理

- **`schema_for_type(annotation)`**：
  - `str`/`int`/`float`/`bool` → `string`/`integer`/`number`/`boolean`；
  - `list` → `{"type": "array"}`；`list[T]` 额外带 `items`；`dict` / `dict[K, V]` → `{"type": "object"}`；
  - `Optional[T]`（`T | None` 或 `Union[T, None]`）→ 取 `T` 的 schema；多个非 `None` 类型的联合抛 `ToolSchemaError`；
  - `Literal[...]` → 按值的实际类型给出 `type` 并附 `enum`，混合类型（如字符串加整数）抛错；
  - `Annotated[T, "说明"]` → 先算 `T` 的 schema，再把字符串元数据拼成 `description`；
  - 其它类型抛 `ToolSchemaError`。
- **`tool_schema(func, *, name=None, description=None)`**：
  - `get_type_hints(func, include_extras=True)` 解析注解（兼容 `from __future__ import annotations`）；
  - `*args` / `**kwargs` 抛 `ToolSchemaError`；缺类型注解的参数抛错；
  - 没有默认值的参数进 `required`；有默认值且不为 `None` 的写进 `default`（`False` 与 `0` 也会保留）；`None` 默认值不写 `default`；
  - 返回 `{"name", "description", "parameters": {"type": "object", "properties", "required"}}`；描述默认取 `inspect.getdoc(func)`，可用参数覆盖。

## 完整可运行代码

保存为 `tool_schema_from_signature.py`，要求 Python 3.11+，只使用标准库。测试覆盖基础类型、缺注解报错、默认值与 required、Optional 带与不带默认值、`list[str]` 与裸 `list`、`dict[str, int]`、`Literal` 字符串与整数、混合 Literal 报错、`Annotated` 标量与列表描述、`*args`/`**kwargs` 报错、自定义类型报错、name/description 覆盖、多类型联合报错、完整 schema 形状、Optional 加 Annotated，以及 `False`/`0` 默认值保留。

~~~bash
python -m unittest -v tool_schema_from_signature
~~~

完整代码如下：

~~~python
"""Generate a tool JSON Schema from a Python function signature."""

from __future__ import annotations

import inspect
import types
from typing import Annotated, Literal, Union, get_args, get_origin, get_type_hints


class ToolSchemaError(ValueError):
    pass


def _literal_kind(values: list) -> str:
    kinds: set[str] = set()
    for value in values:
        if isinstance(value, bool):
            kinds.add("boolean")
        elif isinstance(value, int):
            kinds.add("integer")
        elif isinstance(value, float):
            kinds.add("number")
        elif isinstance(value, str):
            kinds.add("string")
        else:
            raise ToolSchemaError(f"unsupported literal value: {value!r}")
    if len(kinds) != 1:
        raise ToolSchemaError("literal values must share a single JSON type")
    return kinds.pop()


def schema_for_type(annotation) -> dict:
    origin = get_origin(annotation)
    if origin is Annotated:
        args = get_args(annotation)
        base = schema_for_type(args[0])
        notes = [item for item in args[1:] if isinstance(item, str)]
        if notes:
            base["description"] = " ".join(notes)
        return base
    if origin is Union or origin is types.UnionType:
        args = [arg for arg in get_args(annotation) if arg is not type(None)]
        if len(args) != 1:
            raise ToolSchemaError("only Optional unions are supported")
        return schema_for_type(args[0])
    if origin is Literal:
        values = list(get_args(annotation))
        return {"type": _literal_kind(values), "enum": values}
    if origin is list:
        schema: dict = {"type": "array"}
        args = get_args(annotation)
        if args:
            schema["items"] = schema_for_type(args[0])
        return schema
    if origin is dict:
        return {"type": "object"}
    if annotation is str:
        return {"type": "string"}
    if annotation is bool:
        return {"type": "boolean"}
    if annotation is int:
        return {"type": "integer"}
    if annotation is float:
        return {"type": "number"}
    if annotation is list:
        return {"type": "array"}
    if annotation is dict:
        return {"type": "object"}
    raise ToolSchemaError(f"unsupported type annotation: {annotation!r}")


def tool_schema(func, *, name: str | None = None, description: str | None = None) -> dict:
    try:
        hints = get_type_hints(func, include_extras=True)
    except Exception as exc:
        raise ToolSchemaError(f"cannot resolve type hints: {exc}") from exc
    signature = inspect.signature(func)
    properties: dict = {}
    required: list[str] = []
    for param_name, param in signature.parameters.items():
        if param.kind in (param.VAR_POSITIONAL, param.VAR_KEYWORD):
            raise ToolSchemaError(f"parameter '{param_name}' cannot be variadic")
        if param_name not in hints:
            raise ToolSchemaError(f"parameter '{param_name}' is missing a type annotation")
        schema = schema_for_type(hints[param_name])
        if param.default is not inspect.Parameter.empty:
            if param.default is not None:
                schema["default"] = param.default
        else:
            required.append(param_name)
        properties[param_name] = schema
    resolved_description = description if description is not None else (inspect.getdoc(func) or "")
    return {
        "name": name or func.__name__,
        "description": resolved_description,
        "parameters": {
            "type": "object",
            "properties": properties,
            "required": required,
        },
    }


if __name__ == "__main__":
    import unittest

    class ToolSchemaTests(unittest.TestCase):
        def test_primitive_types(self):
            def f(a: str, b: int, c: float, d: bool):
                """Basic types."""

            schema = tool_schema(f)
            props = schema["parameters"]["properties"]
            self.assertEqual(props["a"], {"type": "string"})
            self.assertEqual(props["b"], {"type": "integer"})
            self.assertEqual(props["c"], {"type": "number"})
            self.assertEqual(props["d"], {"type": "boolean"})
            self.assertEqual(schema["parameters"]["required"], ["a", "b", "c", "d"])

        def test_missing_annotation_raises(self):
            def f(a):
                pass

            with self.assertRaises(ToolSchemaError):
                tool_schema(f)

        def test_defaults_and_required(self):
            def search(query: str, limit: int = 10):
                """Search docs."""

            schema = tool_schema(search)
            params = schema["parameters"]
            self.assertEqual(params["required"], ["query"])
            self.assertEqual(params["properties"]["limit"], {"type": "integer", "default": 10})
            self.assertEqual(schema["name"], "search")
            self.assertEqual(schema["description"], "Search docs.")

        def test_optional_with_none_default(self):
            def f(user: str, note: str | None = None):
                pass

            schema = tool_schema(f)
            params = schema["parameters"]
            self.assertEqual(params["required"], ["user"])
            self.assertEqual(params["properties"]["note"], {"type": "string"})

        def test_optional_without_default_is_required(self):
            def f(note: str | None):
                pass

            schema = tool_schema(f)
            self.assertEqual(schema["parameters"]["required"], ["note"])
            self.assertEqual(schema["parameters"]["properties"]["note"], {"type": "string"})

        def test_list_of_strings(self):
            def f(tags: list[str]):
                pass

            schema = tool_schema(f)
            self.assertEqual(
                schema["parameters"]["properties"]["tags"],
                {"type": "array", "items": {"type": "string"}},
            )

        def test_bare_list(self):
            def f(items: list):
                pass

            schema = tool_schema(f)
            self.assertEqual(schema["parameters"]["properties"]["items"], {"type": "array"})

        def test_dict_type(self):
            def f(meta: dict[str, int]):
                pass

            schema = tool_schema(f)
            self.assertEqual(schema["parameters"]["properties"]["meta"], {"type": "object"})

        def test_literal_strings(self):
            def f(mode: Literal["fast", "accurate"]):
                pass

            schema = tool_schema(f)
            self.assertEqual(
                schema["parameters"]["properties"]["mode"],
                {"type": "string", "enum": ["fast", "accurate"]},
            )

        def test_literal_integers(self):
            def f(level: Literal[1, 2, 3]):
                pass

            schema = tool_schema(f)
            self.assertEqual(
                schema["parameters"]["properties"]["level"],
                {"type": "integer", "enum": [1, 2, 3]},
            )

        def test_literal_mixed_types_raise(self):
            def f(bad: Literal["a", 1]):
                pass

            with self.assertRaises(ToolSchemaError):
                tool_schema(f)

        def test_annotated_description(self):
            def f(email: Annotated[str, "User email address"]):
                pass

            schema = tool_schema(f)
            self.assertEqual(
                schema["parameters"]["properties"]["email"],
                {"type": "string", "description": "User email address"},
            )

        def test_annotated_list_description(self):
            def f(tags: Annotated[list[str], "Tags to filter"]):
                pass

            schema = tool_schema(f)
            self.assertEqual(
                schema["parameters"]["properties"]["tags"],
                {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Tags to filter",
                },
            )

        def test_varargs_raise(self):
            def f(*args: str):
                pass

            with self.assertRaises(ToolSchemaError):
                tool_schema(f)

        def test_kwargs_raise(self):
            def f(**kwargs: str):
                pass

            with self.assertRaises(ToolSchemaError):
                tool_schema(f)

        def test_unsupported_type_raises(self):
            class Custom:
                pass

            def f(value: Custom):
                pass

            with self.assertRaises(ToolSchemaError):
                tool_schema(f)

        def test_name_and_description_override(self):
            def f(x: int):
                """Docstring."""

            schema = tool_schema(f, name="custom_tool", description="Overridden")
            self.assertEqual(schema["name"], "custom_tool")
            self.assertEqual(schema["description"], "Overridden")

        def test_union_of_two_types_raises(self):
            def f(x: str | int):
                pass

            with self.assertRaises(ToolSchemaError):
                tool_schema(f)

        def test_full_schema_shape(self):
            def create_ticket(
                title: Annotated[str, "Ticket title"],
                priority: Literal["low", "high"] = "low",
                labels: list[str] | None = None,
            ) -> dict:
                """Create a support ticket."""

            schema = tool_schema(create_ticket)
            self.assertEqual(schema["name"], "create_ticket")
            self.assertEqual(schema["description"], "Create a support ticket.")
            self.assertEqual(
                schema["parameters"],
                {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string", "description": "Ticket title"},
                        "priority": {"type": "string", "enum": ["low", "high"], "default": "low"},
                        "labels": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["title"],
                },
            )

        def test_optional_annotated(self):
            def f(note: Annotated[str | None, "Optional note"] = None):
                pass

            schema = tool_schema(f)
            self.assertEqual(
                schema["parameters"]["properties"]["note"],
                {"type": "string", "description": "Optional note"},
            )

        def test_default_false_and_zero_are_kept(self):
            def f(verbose: bool = False, offset: int = 0):
                pass

            schema = tool_schema(f)
            props = schema["parameters"]["properties"]
            self.assertEqual(props["verbose"]["default"], False)
            self.assertEqual(props["offset"]["default"], 0)

    unittest.main()
~~~

## 工程思考

自动生成 schema 的最大好处是单一事实来源：函数签名是源，schema 是派生结果，改参数不改文档的问题自然消失。`Annotated[str, "用户邮箱"]` 把参数说明写在类型旁边，模型看到的工具描述更完整；`Literal` 能把可选值约束成枚举，模型乱填的概率明显下降。

几个边界要注意：第一，`Optional` 只处理「T 或 None」，真正的多类型联合（如 `str | int`）应改写为 `Literal` 或拆成两个参数，生成器直接报错比生成含糊 schema 好；第二，默认值必须是 JSON 可序列化的简单值，复杂对象不要放进函数默认值；第三，如果工具函数有 `**kwargs`，说明它本身不适合作为结构化工具暴露。最后，生成的 schema 仍可以交给校验器检查（例如确认 `required` 里的字段都在 `properties` 中）。

## 升级方向

可以支持 `Enum` 转 `enum`、嵌套 `dataclass`/`TypedDict` 转对象 schema、为参数加 `minimum`/`maximum` 约束、生成后自动校验 `required ⊆ properties`，以及把生成的 schema 直接对接 OpenAI/Anthropic 的工具调用格式。

## 参考资料

- [OpenAI API: Function calling](https://platform.openai.com/docs/guides/function-calling)
- [Python inspect — Inspect live objects](https://docs.python.org/3/library/inspect.html)
- [Python typing — Support for type hints](https://docs.python.org/3/library/typing.html)
- [Understanding JSON Schema](https://json-schema.org/understanding-json-schema/)
