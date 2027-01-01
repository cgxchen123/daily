---
title: "Makefile 别写成一次性脚本：审计 .PHONY、重复目标与常见命令"
date: 2027-06-07
category: open-source
tags: [open-source, makefile, audit, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# Makefile 别写成一次性脚本：审计 .PHONY、重复目标与常见命令

## 真实痛点

开源项目喜欢用 `make test`、`make lint` 当统一入口。但 Makefile 有几个容易忽略的坑：`test`、`clean` 这种命令目标如果没有声明 `.PHONY`，一旦目录里恰好有个同名文件，make 就会说「`test` is up to date」什么都不做；`.PHONY` 里写了不存在的目标名，或者同一个目标定义了两次（后一个会覆盖前一个的配方，还只给个警告）；新人改 Makefile 时漏声明 `.PHONY` 是最常见的问题。本文写一个静态审计器：解析目标、依赖与 `.PHONY` 声明，报出重复定义、悬空的 `.PHONY` 和没声明 `.PHONY` 的常见命令目标。

## 核心原理

- **逐行解析**：跳过以 Tab 开头的配方行（那是命令，不是目标定义）；去掉行内 `#` 注释；空白行跳过。
- **`.PHONY` 行**：`^\.PHONY\s*:\s*(.*)$`，把冒号后的名字全部加入 `phony` 集合，支持多行声明。
- **目标行**：`^([A-Za-z0-9_./-]+)\s*:(?!=)\s*(.*)$`——`(?!=)` 排除 `VAR := value` 这种变量赋值（它的冒号后面紧跟等号）；变量赋值 `VAR = x` 不含冒号也不匹配；模式规则 `%.o: %.c` 含 `%` 不在字符类里，跳过。第一个捕获组是目标名，冒号后是依赖列表。
- **`parse_makefile(text)`**：返回 `{"targets": {name: deps}, "phony": set, "duplicates": [name]}`；同一目标第二次出现记进 `duplicates`（dict 会覆盖旧值，所以单独记录）。
- **`audit_makefile(text)`**：返回问题列表：
  - 没有任何目标 → `no targets defined`；
  - 重复定义 → `target defined more than once: <name>`；
  - `.PHONY` 里声明了但没定义的目标 → `.PHONY target not defined: <name>`；
  - 常见命令目标（`all`、`clean`、`test`、`build`、`install`、`lint`、`check`、`format`、`dist`、`docs`）出现在 `targets` 里却没有进 `phony` → `command-like target not declared .PHONY: <name>`；
  - 文件类目标（如 `dist/app.js`）不要求 `.PHONY`。

## 完整可运行代码

保存为 `makefile_audit.py`，要求 Python 3.11+，只使用标准库。测试覆盖目标与依赖解析、多目标、单行与多行 `.PHONY`、配方行忽略、`:=` 变量忽略、`=` 变量忽略、重复目标记录、空文件、`.PHONY` 悬空目标、未声明 `.PHONY` 的命令目标、已声明 `.PHONY` 通过、文件目标不误报、注释行、行内注释、模式规则忽略、完整 Makefile 无问题、重复目标报问题，共 18 个用例。

~~~bash
python -m unittest -v makefile_audit
~~~

完整代码如下：

~~~python
"""Audit a Makefile for .PHONY declarations, duplicate targets and common commands."""

from __future__ import annotations

import re

TARGET_RE = re.compile(r"^([A-Za-z0-9_./-]+)\s*:(?!=)\s*(.*)$")
PHONY_RE = re.compile(r"^\.PHONY\s*:\s*(.*)$")

COMMON_COMMAND_TARGETS = {"all", "clean", "test", "build", "install", "lint", "check", "format", "dist", "docs"}


def parse_makefile(text: str) -> dict:
    targets: dict[str, list[str]] = {}
    phony: set[str] = set()
    duplicates: list[str] = []
    for raw in text.splitlines():
        if raw.startswith("\t"):
            continue
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        phony_match = PHONY_RE.match(line)
        if phony_match:
            phony.update(phony_match.group(1).split())
            continue
        target_match = TARGET_RE.match(line)
        if not target_match:
            continue
        name = target_match.group(1)
        deps = target_match.group(2).split()
        if name in targets:
            duplicates.append(name)
        targets[name] = deps
    return {"targets": targets, "phony": phony, "duplicates": duplicates}


def audit_makefile(text: str) -> list[str]:
    parsed = parse_makefile(text)
    issues: list[str] = []
    if not parsed["targets"]:
        issues.append("no targets defined")
    for name in parsed["duplicates"]:
        issues.append(f"target defined more than once: {name}")
    for name in sorted(parsed["phony"] - set(parsed["targets"])):
        issues.append(f".PHONY target not defined: {name}")
    for name in sorted((COMMON_COMMAND_TARGETS & set(parsed["targets"])) - parsed["phony"]):
        issues.append(f"command-like target not declared .PHONY: {name}")
    return issues


if __name__ == "__main__":
    import unittest

    GOOD = (
        ".PHONY: all test clean build\n"
        "\n"
        "all: build\n"
        "\n"
        "build:\n"
        "\tpython -m build\n"
        "\n"
        "test:\n"
        "\tpytest\n"
        "\n"
        "clean:\n"
        "\trm -rf dist\n"
    )

    class MakefileAuditTests(unittest.TestCase):
        def test_parse_targets_and_dependencies(self):
            parsed = parse_makefile("build: deps lint\n\tpython -m build\n")
            self.assertEqual(parsed["targets"], {"build": ["deps", "lint"]})

        def test_parse_multiple_targets(self):
            parsed = parse_makefile("a:\nb: a\n")
            self.assertEqual(set(parsed["targets"]), {"a", "b"})

        def test_parse_phony_single_line(self):
            parsed = parse_makefile(".PHONY: test lint\n")
            self.assertEqual(parsed["phony"], {"test", "lint"})

        def test_parse_phony_multiple_lines(self):
            parsed = parse_makefile(".PHONY: test\n.PHONY: lint\n")
            self.assertEqual(parsed["phony"], {"test", "lint"})

        def test_recipe_lines_ignored(self):
            parsed = parse_makefile("test:\n\techo a: b\n")
            self.assertEqual(parsed["targets"], {"test": []})

        def test_colon_equals_variable_ignored(self):
            parsed = parse_makefile("PYTHON := python3\ntest:\n")
            self.assertEqual(parsed["targets"], {"test": []})

        def test_equals_variable_ignored(self):
            parsed = parse_makefile("CC = gcc\nall:\n")
            self.assertEqual(set(parsed["targets"]), {"all"})

        def test_duplicate_target_recorded(self):
            parsed = parse_makefile("test:\ntest:\n")
            self.assertEqual(parsed["duplicates"], ["test"])

        def test_empty_makefile(self):
            self.assertIn("no targets defined", audit_makefile(""))

        def test_phony_target_not_defined(self):
            issues = audit_makefile(".PHONY: ghost\ntest:\n")
            self.assertIn(".PHONY target not defined: ghost", issues)

        def test_command_target_without_phony_flagged(self):
            issues = audit_makefile("clean:\n\trm -rf dist\n")
            self.assertIn("command-like target not declared .PHONY: clean", issues)

        def test_declared_phony_command_target_ok(self):
            self.assertEqual(audit_makefile(".PHONY: clean\nclean:\n\trm -rf dist\n"), [])

        def test_file_target_not_flagged(self):
            self.assertEqual(audit_makefile("dist/app.js: src/app.js\n\tcp $< $@\n"), [])

        def test_comment_lines_ignored(self):
            parsed = parse_makefile("# test: not a target\nreal:\n")
            self.assertEqual(set(parsed["targets"]), {"real"})

        def test_inline_comment_stripped(self):
            parsed = parse_makefile("build: deps # comment\n")
            self.assertEqual(parsed["targets"], {"build": ["deps"]})

        def test_pattern_rules_ignored(self):
            parsed = parse_makefile("%.o: %.c\n\tcc -c $<\n")
            self.assertEqual(parsed["targets"], {})

        def test_good_makefile_has_no_issues(self):
            self.assertEqual(audit_makefile(GOOD), [])

        def test_duplicate_target_reported(self):
            issues = audit_makefile(".PHONY: test\ntest:\ntest:\n")
            self.assertIn("target defined more than once: test", issues)

    unittest.main()
~~~

## 工程思考

为什么 `.PHONY` 这么重要？make 判断目标要不要重建的依据是「目标文件是否存在、是否比依赖新」。`test` 这种目标不产生文件，如果恰好目录里有个叫 `test` 的目录（很常见，放测试代码的目录！），make 会认为 `test` 已经是最新的，直接输出 `make: 'test' is up to date.`——这是新手最迷惑的 Makefile 问题之一。声明 `.PHONY: test` 就是告诉 make「这个名字不是文件，每次都执行」。

为什么只对「常见命令名」报未声明 `.PHONY`？make 无法从语法上区分「命令目标」和「文件目标」：`dist/app.js: src/app.js` 的依赖关系是真实的文件生成规则，不该要求 `.PHONY`。而 `clean`、`test`、`lint` 这些名字几乎总是命令，检查它们能把误报控制到很低。

为什么用 `(?!=)` 排除 `:=`？`PYTHON := python3` 这行在正则里会被误认为「目标 `PYTHON` 依赖 `= python3`」。用负向前瞻 `:(?!=)` 就能排除；`VAR = x` 这种没有冒号的赋值本来就不匹配目标正则。Makefile 语法很杂（还有 `::`、`+=`、`?=`），静态解析不可能全覆盖，但常见写法都能正确处理。

## 升级方向

可以检查依赖里引用的目标是否存在（区分文件路径和命令名）、检测默认目标是不是 `.PHONY` 或 `all`、支持 `include` 的文件递归解析，以及把审计接进 `pre-commit` 或 CI。

## 参考资料

- [GNU Make Manual — Phony Targets](https://www.gnu.org/software/make/manual/html_node/Phony-Targets.html)
- [GNU Make Manual — Rules](https://www.gnu.org/software/make/manual/html_node/Rules.html)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
