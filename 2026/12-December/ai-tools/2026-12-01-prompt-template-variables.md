---
title: "提示词模板别到线上才缺变量：渲染前校验占位符与多余参数"
date: 2026-12-01
category: ai-tools
tags: [ai-tools, prompt-engineering, templates, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 提示词模板别到线上才缺变量：渲染前校验占位符与多余参数

> 补档说明：本文归档日期为 2026-12-01；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

提示词通常写成带占位符的模板：`请把下面的内容翻译成 {{target_lang}}：\n\n{{content}}`。常见渲染方式是 `template.format(**values)` 或 `template.replace("{{name}}", values["name"])`。问题是：

- 变量少传一个，`format` 抛 `KeyError`，错误信息只说缺 `content`，其他缺的变量要再跑一次才知道；
- 多传了变量没人发现，调用方以为改了提示词效果，其实模板里根本没用到 `topic`；
- 占位符名拼错（`{{ 1abc }}`）或括号没闭合（`{{name`）在渲染时被悄悄当成普通文本，模型收到残缺提示词却不会报错；
- 变量值是 `None`，渲染成字面量 `"None"` 混进提示词，输出质量下降却很难排查。

模板校验器在渲染前做三件事：解析时检查占位符语法，渲染时检查缺失与多余参数，报错时一次性列出全部问题。

## 核心原理

- **占位符语法**：`{{name}}` 或带空格的 `{{ name }}`，名字必须匹配 `[A-Za-z_][A-Za-z0-9_]*`。用 `PLACEHOLDER_RE = r"\{\{\s*([^{}]*?)\s*\}\}"` 逐个匹配，匹配之间的文本作为字面量保存。
- **语法检查**：占位符名字不合法（空名、数字开头、含空格）直接报告；占位符之外的文本里出现 `{{` 或 `}}`（未闭合或多余括号）报告 `stray '{{' or '}}'`；解析时收集全部问题再抛 `TemplateError`。
- **变量清单**：`variables` 按首次出现顺序去重，调用方可以用它生成示例参数或文档。
- **渲染前校验**：缺少的变量合并成一条 `missing values: ...`；传入模板没用的参数合并成 `unknown values: ...`（通常意味着拼写错误或提示词改了但调用方没改）；变量值为 `None` 单独报告。
- **渲染结果**：`_parts` 按顺序保存文本片段与变量名，校验通过后一次拼接完成，占位符多次出现时用同一个值替换。

## 完整可运行代码

保存为 `prompt_template.py`，要求 Python 3.11+，只使用标准库。测试覆盖变量提取与去重、正常渲染、缺失变量、多余参数、缺失与多余同时报告、`None` 值、非法占位符名、未闭合括号、多个语法问题、无占位符模板和相邻占位符。

~~~bash
python -m unittest -v prompt_template
~~~

完整代码如下：

~~~python
from __future__ import annotations

import re
import unittest
from dataclasses import dataclass
from typing import Any, Mapping

NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
PLACEHOLDER_RE = re.compile(r"\{\{\s*([^{}]*?)\s*\}\}")


class TemplateError(Exception):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = list(problems)


@dataclass(frozen=True)
class Template:
    source: str
    variables: tuple[str, ...]
    _parts: tuple[tuple[str, str], ...]

    @classmethod
    def parse(cls, source: str) -> Template:
        parts: list[tuple[str, str]] = []
        variables: list[str] = []
        problems: list[str] = []
        position = 0
        for match in PLACEHOLDER_RE.finditer(source):
            start, end = match.span()
            text = source[position:start]
            if text:
                if "{{" in text or "}}" in text:
                    problems.append("template: stray '{{' or '}}' outside a placeholder")
                parts.append(("text", text))
            name = match.group(1)
            if NAME_RE.fullmatch(name) is None:
                problems.append(f"template: invalid placeholder name {name!r}")
            else:
                parts.append(("var", name))
                if name not in variables:
                    variables.append(name)
            position = end
        tail = source[position:]
        if tail:
            if "{{" in tail or "}}" in tail:
                problems.append("template: stray '{{' or '}}' outside a placeholder")
            parts.append(("text", tail))
        if problems:
            raise TemplateError(problems)
        return cls(source=source, variables=tuple(variables), _parts=tuple(parts))

    def render(self, values: Mapping[str, Any]) -> str:
        problems: list[str] = []
        missing = [name for name in self.variables if name not in values]
        extra = sorted(set(values) - set(self.variables))
        if missing:
            problems.append("missing values: " + ", ".join(missing))
        if extra:
            problems.append("unknown values: " + ", ".join(extra))
        for name in self.variables:
            if name in values and values[name] is None:
                problems.append(f"value for {name!r} is None")
        if problems:
            raise TemplateError(problems)
        rendered: list[str] = []
        for kind, content in self._parts:
            if kind == "text":
                rendered.append(content)
            else:
                rendered.append(str(values[content]))
        return "".join(rendered)


class PromptTemplateTests(unittest.TestCase):
    def test_variables_are_extracted_in_order_without_duplicates(self) -> None:
        template = Template.parse("Hello {{name}}, welcome to {{ place }}. Bye {{name}}.")
        self.assertEqual(template.variables, ("name", "place"))

    def test_render_replaces_placeholders(self) -> None:
        template = Template.parse("Hi {{name}}, you have {{count}} messages.")
        self.assertEqual(template.render({"name": "Ada", "count": 3}), "Hi Ada, you have 3 messages.")
        self.assertEqual(Template.parse("Hi {{ name }}").render({"name": "Ada"}), "Hi Ada")

    def test_missing_values_are_reported_together(self) -> None:
        template = Template.parse("Hi {{name}}, you have {{count}} messages.")
        with self.assertRaises(TemplateError) as ctx:
            template.render({"name": "Ada"})
        self.assertEqual(ctx.exception.problems, ["missing values: count"])
        with self.assertRaises(TemplateError) as ctx:
            template.render({})
        self.assertEqual(ctx.exception.problems, ["missing values: name, count"])

    def test_unknown_values_are_reported(self) -> None:
        template = Template.parse("Hi {{name}}")
        with self.assertRaises(TemplateError) as ctx:
            template.render({"name": "Ada", "typo": "x"})
        self.assertEqual(ctx.exception.problems, ["unknown values: typo"])

    def test_missing_and_unknown_values_are_both_reported(self) -> None:
        template = Template.parse("Hi {{name}}, topic: {{topic}}")
        with self.assertRaises(TemplateError) as ctx:
            template.render({"name": "Ada", "topc": "python"})
        self.assertEqual(
            ctx.exception.problems,
            ["missing values: topic", "unknown values: topc"],
        )

    def test_none_value_is_rejected(self) -> None:
        template = Template.parse("Hi {{name}}, you have {{count}} messages.")
        with self.assertRaises(TemplateError) as ctx:
            template.render({"name": None, "count": 3})
        self.assertEqual(ctx.exception.problems, ["value for 'name' is None"])

    def test_invalid_placeholder_names_are_rejected(self) -> None:
        for source, name in (("{{ 1abc }}", "1abc"), ("{{ first name }}", "first name"), ("{{ }}", "")):
            with self.subTest(source=source):
                with self.assertRaises(TemplateError) as ctx:
                    Template.parse(source)
                self.assertEqual(ctx.exception.problems, [f"template: invalid placeholder name {name!r}"])

    def test_stray_braces_are_rejected(self) -> None:
        for source in ("Hello {{name", "Hello }} world", "{{name}} }}"):
            with self.subTest(source=source):
                with self.assertRaises(TemplateError) as ctx:
                    Template.parse(source)
                self.assertEqual(ctx.exception.problems, ["template: stray '{{' or '}}' outside a placeholder"])

    def test_multiple_parse_problems_are_collected(self) -> None:
        with self.assertRaises(TemplateError) as ctx:
            Template.parse("{{ 1a }} and {{ 2b }}")
        self.assertEqual(
            ctx.exception.problems,
            ["template: invalid placeholder name '1a'", "template: invalid placeholder name '2b'"],
        )

    def test_template_without_placeholders(self) -> None:
        template = Template.parse("plain prompt text")
        self.assertEqual(template.variables, ())
        self.assertEqual(template.render({}), "plain prompt text")

    def test_adjacent_placeholders_are_supported(self) -> None:
        template = Template.parse("{{a}}{{b}}")
        self.assertEqual(template.variables, ("a", "b"))
        self.assertEqual(template.render({"a": "x", "b": "y"}), "xy")


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

模板解析放在启动阶段（`Template.parse(prompt_text)`），渲染放在每次请求前（`template.render(values)`），这样语法错误在部署前就能发现，而不是等某个用户触发到那条分支才暴露。`variables` 清单还可以用来生成提示词的参数文档：把模板和示例值放在一起，评审时一眼看出这个提示词依赖哪些输入。

`unknown values` 检查很有价值：提示词改版删掉了一个变量，调用方却还在传旧参数，没有这条检查的话谁都不会注意到。如果确实想允许“额外上下文”，可以给 `render` 加一个 `allow_extra=False` 参数，但默认严格更安全。

`{{...}}` 语法与 Jinja2、Mustache 类似，但本实现不支持循环、条件与过滤器。提示词里如果确实需要字面量 `{{`，建议在模板中避免直接写，或在业务层先做占位符转义。需要更复杂的逻辑时，用 Jinja2 的 `StrictUndefined` 模式，并同样在渲染前校验变量。

## 升级方向

可以增加 `allow_extra` 开关、默认值（`{{name|default:guest}}`）、变量类型与长度限制、从模板生成示例 JSON，以及把 `Template` 序列化为提示词版本记录（模板哈希 + 变量清单）用于追踪线上用的是哪一版提示词。

## 参考资料

- [Python re](https://docs.python.org/3/library/re.html)
- [Python string.Template](https://docs.python.org/3/library/string.html#template-strings)
- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
- [Jinja2 Template Designer Documentation](https://jinja.palletsprojects.com/en/stable/templates/)
