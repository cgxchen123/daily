---
title: "命令行字符串别用 split 切：shlex 解析引号、转义与安全拼接"
date: 2027-05-27
category: python
tags: [python, shlex, cli, parsing]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 命令行字符串别用 split 切：shlex 解析引号、转义与安全拼接

## 真实痛点

从配置里读一行 `git commit -m "fix bug"`，用 `line.split()` 切出来是 `['git', 'commit', '-m', '"fix', 'bug"']`——引号没被当成语法，参数被空格切碎了。反过来，把参数列表拼成命令行字符串时手写 `" ".join(args)`，只要某个参数含空格，下游解析就会错位；如果这个字符串还要交给 shell 执行，用户可控的参数（比如 `; rm -rf`）直接变成命令注入。`shlex` 模块就是干这个的：`shlex.split` 按 shell 规则解析引号和转义，`shlex.join` 把参数列表安全地拼回去，保证「拼完再解析」能还原出原来的参数。

## 核心原理

- **`split_command(line)`**：包装 `shlex.split(line)`，按 POSIX shell 规则处理单引号、双引号和反斜杠转义；引号未闭合时 `shlex` 抛 `ValueError`，这里包装成 `CommandLineError`；空字符串返回 `[]`，多余空白自动折叠。
- **`join_command(args)`**：包装 `shlex.join(args)`，含空格或特殊字符的参数会被自动加引号或转义；空列表抛 `CommandLineError`。关键性质：`split_command(join_command(args)) == args`。
- **`parse_options(tokens)`**：解析已经切好的参数列表：
  - `--key=value` → 赋值，值可以是空字符串；
  - 不带等号的 `--flag` → 一律当作布尔 `True`，**绝不吞下一个参数**，避免「flag 后面的位置参数被误当值」；
  - `--` → 结束选项，后面的 token 全部进位置参数；
  - 不以 `--` 开头的 token → 收集到 `_positional`；
  - 重复的 `--key` 或空的 `--=value` 抛 `CommandLineError`。
- 组合用法：`parse_options(split_command(line))` 一步完成「字符串 → 结构化选项」。

## 完整可运行代码

保存为 `command_line_tools.py`，要求 Python 3.11+，只使用标准库。测试覆盖双引号参数、单引号、反斜杠转义空格、未闭合引号报错、空字符串、空白折叠、简单拼接、含空格与引号的拼接往返、空列表拼接报错、`--key=value`、无等号即布尔开关、`--flag`、位置参数、混合选项与位置参数、重复选项报错、`--` 结束选项、空值、flag 后跟选项、空 key 报错、先 split 再 parse 的联合用例，共 20 个用例。

~~~bash
python -m unittest -v command_line_tools
~~~

完整代码如下：

~~~python
"""Split, quote and parse command-line strings with shlex."""

from __future__ import annotations

import shlex


class CommandLineError(ValueError):
    pass


def split_command(line: str) -> list[str]:
    try:
        return shlex.split(line)
    except ValueError as exc:
        raise CommandLineError(str(exc)) from exc


def join_command(args: list[str]) -> str:
    if not args:
        raise CommandLineError("args must not be empty")
    return shlex.join(args)


def parse_options(tokens: list[str]) -> dict:
    options: dict = {}
    positional: list[str] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token == "--":
            positional.extend(tokens[index + 1 :])
            break
        if not token.startswith("--"):
            positional.append(token)
            index += 1
            continue
        body = token[2:]
        if not body:
            raise CommandLineError("empty option name")
        if "=" in body:
            key, _, value = body.partition("=")
            if not key:
                raise CommandLineError(f"empty option name in {token!r}")
        else:
            key = body
            value = True
        if key in options:
            raise CommandLineError(f"duplicate option: --{key}")
        options[key] = value
        index += 1
    if positional:
        options["_positional"] = positional
    return options


if __name__ == "__main__":
    import unittest

    class CommandLineToolsTests(unittest.TestCase):
        def test_split_quoted_argument(self):
            self.assertEqual(split_command('git commit -m "fix bug"'), ["git", "commit", "-m", "fix bug"])

        def test_split_single_quotes(self):
            self.assertEqual(split_command("echo 'hello world'"), ["echo", "hello world"])

        def test_split_escaped_space(self):
            self.assertEqual(split_command(r"cp a\ b.txt c.txt"), ["cp", "a b.txt", "c.txt"])

        def test_split_unclosed_quote_raises(self):
            with self.assertRaises(CommandLineError):
                split_command('echo "unterminated')

        def test_split_empty_string(self):
            self.assertEqual(split_command(""), [])

        def test_split_collapses_whitespace(self):
            self.assertEqual(split_command("  ls    -la  "), ["ls", "-la"])

        def test_join_plain_args(self):
            self.assertEqual(join_command(["ls", "-la"]), "ls -la")

        def test_join_quotes_spaces_and_roundtrips(self):
            args = ["python", "-c", "print('hi there')", "a b"]
            joined = join_command(args)
            self.assertEqual(split_command(joined), args)

        def test_join_empty_args_raises(self):
            with self.assertRaises(CommandLineError):
                join_command([])

        def test_parse_options_equals_form(self):
            self.assertEqual(parse_options(["--mode=fast"]), {"mode": "fast"})

        def test_parse_options_without_equals_is_flag(self):
            self.assertEqual(parse_options(["--mode", "fast"]), {"mode": True, "_positional": ["fast"]})

        def test_parse_options_flag(self):
            self.assertEqual(parse_options(["--verbose"]), {"verbose": True})

        def test_parse_options_positional(self):
            self.assertEqual(parse_options(["build", "target"]), {"_positional": ["build", "target"]})

        def test_parse_options_mixed(self):
            parsed = parse_options(["run", "--jobs=4", "--dry-run", "script.py"])
            self.assertEqual(parsed, {"_positional": ["run", "script.py"], "jobs": "4", "dry-run": True})

        def test_parse_options_duplicate_raises(self):
            with self.assertRaises(CommandLineError):
                parse_options(["--mode=a", "--mode=b"])

        def test_parse_options_double_dash_ends_options(self):
            parsed = parse_options(["--verbose", "--", "--not-an-option", "x"])
            self.assertEqual(parsed, {"verbose": True, "_positional": ["--not-an-option", "x"]})

        def test_parse_options_empty_value(self):
            self.assertEqual(parse_options(["--prefix="]), {"prefix": ""})

        def test_parse_options_flag_followed_by_option(self):
            parsed = parse_options(["--dry-run", "--jobs=2"])
            self.assertEqual(parsed, {"dry-run": True, "jobs": "2"})

        def test_parse_options_empty_key_raises(self):
            with self.assertRaises(CommandLineError):
                parse_options(["--=value"])

        def test_split_then_parse_options(self):
            tokens = split_command('deploy --env=staging --dry-run service-a')
            self.assertEqual(parse_options(tokens), {"env": "staging", "dry-run": True, "_positional": ["deploy", "service-a"]})

    unittest.main()
~~~

## 工程思考

`shlex.split` 和 `str.split` 的本质区别是前者实现了引号状态机：进入引号后空格不再是分隔符，反斜杠会转义下一个字符。这也是为什么不要手写正则去切命令行——引号嵌套、转义、空引号这些边界自己实现很容易漏。

为什么 `--flag` 不吃后面的参数？「带值选项」和「布尔开关」在语法上无法区分（`--dry-run script.py` 里的 `script.py` 到底是值还是位置参数？），除非维护一张选项表。这里选择更简单且不会误吞参数的规则：要传值就写 `--key=value`。需要空格分隔写法时，可以在上层加一个已知布尔选项集合，再决定是否吸收下一个 token。

安全提示：`shlex.join` 拼出来的字符串适合「给人看」或交给 `shell=True` 的命令，但更好的做法是**根本不用 shell**——直接 `subprocess.run(args_list)` 传参数列表，`shlex.join` 只用于日志和展示。如果必须拼命令字符串，`shlex.quote`（`join` 内部就在用）会给每个参数加单引号包裹，防止 `;`、`|`、`$()` 被 shell 解释。

## 升级方向

可以支持短选项 `-j4` 和 `-j 4` 的解析、按选项表区分带值/布尔选项、从环境变量展开 `$VAR`（`shlex` 的 `posix=False` 保留引号的行为在 Windows 路径场景有用），以及把解析结果渲染回可读的命令行字符串。

## 参考资料

- [Python shlex — Simple lexical analysis](https://docs.python.org/3/library/shlex.html)
- [Python subprocess — Security considerations](https://docs.python.org/3/library/subprocess.html#security-considerations)
- [POSIX Shell Command Language](https://pubs.opengroup.org/onlinepubs/9699919799/utilities/V3_chap02.html)
