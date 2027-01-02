---
title: "模型生成的 Python 别直接 exec：用 AST 白名单检查导入与危险调用"
date: 2027-01-02
category: ai-tools
tags: [ai-tools, python, ast, security]
difficulty: intermediate
reading_time: 9 min
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 模型生成的 Python 别直接 exec：用 AST 白名单检查导入与危险调用

## 真实痛点

让模型写一段计算脚本、再在服务里跑出来，最容易踩的坑是直接 `exec(model_output)`。模型可能生成 `import os`、`open()`、`eval()`，也可能被提示注入诱导去读环境变量、删文件或发起网络请求。只靠关键词黑名单（比如检查源码里有没有 `"os"`）也挡不住：`getattr(__builtins__, "__imp" + "ort__")("os")`、`().__class__.__base__.__subclasses__()` 这类写法都能绕过字符串匹配。

在真正执行前，先做一层静态结构检查：把代码解析成抽象语法树（AST），只允许白名单里的导入与调用，拒绝动态执行、文件访问和能摸到内部对象的属性名。它不是沙箱，但能把绝大多数危险代码挡在 `exec` 之前，并且给出「第几行、什么问题」的明确报错。

## 核心原理

- **先解析再判断**：`ast.parse(source)` 把源码变成树；语法错误直接返回行号，不会执行任何代码。
- **导入白名单**：只允许纯计算模块（`math`、`statistics`、`decimal` 等）；`Import` 取 `alias.name` 的根模块，`ImportFrom` 取 `node.module` 的根模块。
- **调用黑名单**：`eval`、`exec`、`compile`、`open`、`__import__`、`input` 等直接报错。
- **属性黑名单**：`__class__`、`__subclasses__`、`__globals__`、`__builtins__`、`__code__`、`__dict__` 等用于逃逸的双下划线属性一律拒绝。
- **名字黑名单**：直接引用 `__builtins__`、`__loader__` 等也报错。
- **一次报告全部问题**：用 `ast.walk()` 遍历整棵树，把所有违规连同行号收集起来，而不是遇到第一个就停。

## 完整可运行代码

保存为 `ast_guard.py`，要求 Python 3.11+，只使用标准库。末尾的 `run_tests()` 覆盖安全样例、危险导入与调用、语法错误、属性逃逸与 `__import__` 调用。

```bash
python ast_guard.py
```

完整代码如下：

```python
"""用 AST 白名单检查模型生成的 Python 代码，返回违规列表。"""

import ast

ALLOWED_IMPORTS = {
    "math", "statistics", "datetime", "decimal", "fractions", "itertools", "collections",
}
BANNED_CALLS = {
    "eval", "exec", "compile", "open", "__import__", "input",
    "breakpoint", "globals", "locals", "vars", "setattr", "delattr", "getattr",
}
BANNED_NAMES = {"__builtins__", "__loader__", "__spec__", "__import__"}
BANNED_ATTRIBUTES = {
    "__subclasses__", "__globals__", "__builtins__", "__code__",
    "__class__", "__bases__", "__mro__", "__dict__", "__getattribute__",
}


def check_source(source: str) -> list[str]:
    """返回违规描述列表；空列表表示通过静态白名单检查。"""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [f"line {exc.lineno}: syntax error: {exc.msg}"]
    problems: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root not in ALLOWED_IMPORTS:
                    problems.append(f"line {node.lineno}: import not allowed: {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root not in ALLOWED_IMPORTS:
                problems.append(f"line {node.lineno}: import not allowed: {node.module or ''}")
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id in BANNED_CALLS:
                problems.append(f"line {node.lineno}: call not allowed: {func.id}()")
        elif isinstance(node, ast.Attribute):
            if node.attr in BANNED_ATTRIBUTES:
                problems.append(f"line {node.lineno}: attribute not allowed: {node.attr}")
        elif isinstance(node, ast.Name):
            if node.id in BANNED_NAMES:
                problems.append(f"line {node.lineno}: name not allowed: {node.id}")
    return problems


SAFE_SAMPLE = """
import math

def mean(values):
    return sum(values) / len(values)

print(round(mean([1.0, 2.0, 3.0]), 2), math.sqrt(4))
"""

UNSAFE_SAMPLE = """
import os
import subprocess

data = open("/etc/passwd").read()
eval("1 + 1")
os.system("rm -rf /tmp/demo")
"""


def run_tests() -> None:
    assert check_source(SAFE_SAMPLE) == []
    problems = check_source(UNSAFE_SAMPLE)
    assert "line 2: import not allowed: os" in problems
    assert "line 3: import not allowed: subprocess" in problems
    assert any("call not allowed: open()" in item for item in problems)
    assert any("call not allowed: eval()" in item for item in problems)
    assert check_source("def broken(:\n    pass\n")[0].startswith("line 1: syntax error")
    sneaky = "x = ().__class__.__bases__[0].__subclasses__()"
    assert any("attribute not allowed: __class__" in item for item in check_source(sneaky))
    assert any("call not allowed: __import__()" in item for item in check_source("__import__('os')"))
    assert check_source("x = 1\nimport os\n") == ["line 2: import not allowed: os"]
    print("all checks passed")


if __name__ == "__main__":
    run_tests()
```

## 工程思考

静态白名单只是第一层。它能挡住明显的危险导入与逃逸属性，但挡不住逻辑炸弹（死循环、超大内存分配）、算法层面的资源滥用，也挡不住通过允许模块的边角行为间接做坏事。因此真正执行时仍要叠加进程隔离（独立用户、只读文件系统、无网络命名空间）和资源限制（超时、内存上限、`RLIMIT_*`），把检查与隔离当成两层独立防线。

几个容易忽略的细节：`ast.walk()` 会访问所有节点，`Call` 里的 `func` 也会作为 `Attribute` 或 `Name` 单独被访问，所以属性检查只在 `Attribute` 分支做，避免同一问题报两遍；`from math import *` 的 `module` 是 `math`，白名单按根模块判断即可；`SyntaxError` 的 `lineno` 在部分场景可能为 `None`，工程里可以回退成 `0` 或 `?`；如果允许 `import math`，模型就能访问 `math` 里的全部公开函数，白名单应该按「业务真正需要的模块」收紧，而不是照抄示例。

## 升级方向

可以把白名单做成配置项（按任务类型给不同模块集合）、限制 AST 节点类型（如禁止过深的循环嵌套）、在调用检查里加入 `getattr` 字符串常量检测、输出机器可读的 JSON 违规列表（行号、列号、原因），以及把检查结果回传给模型让它自行修正后重试。

## 参考资料

- [ast — Abstract syntax trees](https://docs.python.org/3/library/ast.html)
- [Built-in Functions: exec and eval](https://docs.python.org/3/library/functions.html#exec)
- [unittest — Unit testing framework](https://docs.python.org/3/library/unittest.html)
