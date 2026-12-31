---
title: "提示词模板变量校验：缺失、多余与转义大括号"
date: 2027-03-11
category: ai-tools
tags: [ai-tools, prompt, template, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 提示词模板变量校验：缺失、多余与转义大括号

## 真实痛点

提示词模板写成 `"请把 {document} 翻译成 {language}"`，上线后调用方传了 `lang` 而不是 `language`，`str.format` 直接抛 `KeyError: 'language'`，请求在业务代码里炸掉；更隐蔽的是模板里写了个 `{` 想表达 JSON 示例，结果被当成占位符解析。上线前做一次模板体检：列出模板需要的变量、检查调用参数有没有缺失或多余、正确处理 `{{` 和 `}}` 转义，并在渲染时只做单次替换——避免用户输入里的 `{name}` 被二次展开。

## 核心原理

- **`extract_variables(template)`**：逐字符扫描。遇到 `{{` 或 `}}` 当作字面量大括号跳过；遇到 `{` 找下一个 `}`，中间必须是合法变量名 `[A-Za-z_][A-Za-z0-9_]*`，否则抛 `TemplateError`；未闭合的 `{`、落单的 `}` 也抛错；返回去重且保持首次出现顺序的变量名列表。
- **`validate(template, values)`**：返回 `{"missing": [...], "unused": [...]}`——模板需要但 `values` 里没有的按模板顺序列出；`values` 里多出来的按字母序列出。
- **`render(template, values)`**：先校验缺失变量，缺失时抛 `TemplateError` 并列出名字；然后重新扫描，把 `{name}` 替换为 `str(values[name])`，`{{`/`}}` 还原为单个大括号。替换结果直接写入输出列表，不会重新扫描——所以值里的 `{a}` 原样保留。
- 多余参数在 `render` 时被忽略（`validate` 可以提前提示）。

## 完整可运行代码

保存为 `prompt_template_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖简单变量、重复变量去重、转义大括号、未闭合 `{`、四种非法变量名、落单 `}`、缺失与多余报告、全部匹配、正常渲染、缺失抛错带变量名、转义渲染、非字符串值转字符串、忽略多余值，以及值里的占位符不被二次解析。

~~~bash
python -m unittest -v prompt_template_check
~~~

完整代码如下：

~~~python
"""校验提示词模板的变量占位符，并严格渲染。"""

import re

_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class TemplateError(ValueError):
    """模板语法或变量不匹配。"""


def extract_variables(template):
    names = []
    index = 0
    length = len(template)
    while index < length:
        char = template[index]
        if char == "{":
            if index + 1 < length and template[index + 1] == "{":
                index += 2
                continue
            end = template.find("}", index + 1)
            if end == -1:
                raise TemplateError("unclosed '{' in template")
            name = template[index + 1:end]
            if not _NAME_RE.match(name):
                raise TemplateError(f"invalid variable name: {name!r}")
            if name not in names:
                names.append(name)
            index = end + 1
        elif char == "}":
            if index + 1 < length and template[index + 1] == "}":
                index += 2
                continue
            raise TemplateError("unmatched '}' in template")
        else:
            index += 1
    return names


def validate(template, values):
    variables = extract_variables(template)
    missing = [name for name in variables if name not in values]
    unused = sorted(name for name in values if name not in variables)
    return {"missing": missing, "unused": unused}


def render(template, values):
    variables = extract_variables(template)
    missing = [name for name in variables if name not in values]
    if missing:
        raise TemplateError(f"missing variables: {', '.join(missing)}")
    out = []
    index = 0
    length = len(template)
    while index < length:
        char = template[index]
        if char == "{":
            if index + 1 < length and template[index + 1] == "{":
                out.append("{")
                index += 2
                continue
            end = template.find("}", index + 1)
            out.append(str(values[template[index + 1:end]]))
            index = end + 1
        elif char == "}":
            if index + 1 < length and template[index + 1] == "}":
                out.append("}")
                index += 2
                continue
        else:
            out.append(char)
            index += 1
    return "".join(out)


if __name__ == "__main__":
    import unittest

    class PromptTemplateCheckTest(unittest.TestCase):
        def test_extract_simple_variables(self):
            self.assertEqual(extract_variables("你好 {name}，今天 {topic}"), ["name", "topic"])

        def test_extract_deduplicates_in_order(self):
            self.assertEqual(extract_variables("{a} {a} {b}"), ["a", "b"])

        def test_extract_skips_escaped_braces(self):
            self.assertEqual(extract_variables("{{not_var}} {real}"), ["real"])

        def test_unclosed_brace_raises(self):
            with self.assertRaises(TemplateError):
                extract_variables("hello {name")

        def test_invalid_variable_names_raise(self):
            for bad in ("{1abc}", "{a-b}", "{}", "{a b}"):
                with self.assertRaises(TemplateError):
                    extract_variables(bad)

        def test_unmatched_closing_brace_raises(self):
            with self.assertRaises(TemplateError):
                extract_variables("hello } world")

        def test_validate_reports_missing_and_unused(self):
            result = validate("{a} {b}", {"a": 1, "c": 2})
            self.assertEqual(result, {"missing": ["b"], "unused": ["c"]})

        def test_validate_clean_when_all_match(self):
            self.assertEqual(validate("{a} {b}", {"a": 1, "b": 2}), {"missing": [], "unused": []})

        def test_render_replaces_variables(self):
            self.assertEqual(render("Hi {name}", {"name": "Ada"}), "Hi Ada")

        def test_render_missing_raises_with_name(self):
            with self.assertRaises(TemplateError) as context:
                render("Hi {name}", {})
            self.assertIn("name", str(context.exception))

        def test_render_escaped_braces(self):
            self.assertEqual(render("{{x}} = {x}", {"x": 1}), "{x} = 1")

        def test_render_stringifies_values(self):
            self.assertEqual(render("n={n}", {"n": 3}), "n=3")

        def test_render_ignores_extra_values(self):
            self.assertEqual(render("{a}", {"a": "x", "b": "y"}), "x")

        def test_render_does_not_reparse_inserted_values(self):
            self.assertEqual(render("v={v}", {"v": "{a}"}), "v={a}")

    unittest.main()
~~~

## 工程思考

Python 的 `str.format` 也支持 `{{` 转义和命名占位符，但它的格式说明符（`{x!r:>10}`）、属性访问（`{user.name}`）和下标（`{items[0]}`）在提示词场景里容易带来意外——用户输入里的 `{` 不会报错但会破坏语义。自定义扫描器只支持最简单的 `{name}`，牺牲了格式能力换来确定性：模板里出现非变量的大括号必须写成 `{{`/`}}`，解析器会明确报错而不是悄悄吞掉。

校验最好放在 CI：加载所有模板文件，用示例参数跑 `validate`，确保模板和调用代码同步演进；也可以和调用方实际传的键做对比，提前发现「参数改名但模板没改」。如果提示词需要条件逻辑，应该换成 Jinja2 这类真正的模板引擎，而不是继续给占位符语法打补丁。

## 升级方向

可以支持默认值语法 `{name:default}`、变量类型校验、扫描模板目录的 CI 检查、与调用方参数做静态对比，以及带循环与条件的 Jinja2 版本。

## 参考资料

- [Python string — Format String Syntax](https://docs.python.org/3/library/string.html#format-string-syntax)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
- [Jinja2 Documentation](https://jinja.palletsprojects.com/en/stable/)
- [OpenAI Cookbook](https://cookbook.openai.com/)
