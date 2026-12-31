---
title: "用户输入写进日志前先清洗：防换行注入伪造日志行"
date: 2027-01-14
category: security
tags: [security, logging, 注入, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 用户输入写进日志前先清洗：防换行注入伪造日志行

## 真实痛点

登录日志里打印用户名：`INFO login user=alice`。如果用户把名字注册成 `alice\nINFO password reset user=admin`，日志里就会多出一行看起来完全正常的 `INFO password reset user=admin`——审计、排错、告警规则都会被误导，这叫日志注入（log injection / CRLF injection）。类似地，`\x1b[2J` 这样的 ANSI 转义序列在终端里可能清屏或改颜色，制表符会破坏对齐，超长字段能把日志文件撑爆。

在把用户输入写进日志之前，把换行、回车、制表符和其他控制字符转义成可见的字面形式，再限制长度，就能挡住这类注入，同时保留原始信息方便排查。

## 核心原理

- **`sanitize_field(value, max_length=200)`**：把值转成字符串后逐字符处理：`\n`、`\r`、`\t` 替换成字面量 `\\n`、`\\r`、`\\t`；其他控制字符（码点小于 32 或等于 127）转成 `\\xNN`；普通字符（包括中文、emoji）原样保留。结果超过 `max_length` 时截断并加 `...`。
- **`sanitize_record(record)`**：对字典的键和值都做清洗，非字符串值先 `str()`，返回新字典，不改原对象。
- **`format_log_line(level, message, **fields)`**：拼一行日志：级别大写、消息清洗；附加字段按键名排序，值先清洗再用 `json.dumps(..., ensure_ascii=False)` 加引号转义，键名也清洗。这样任何字段都带不进真实换行。
- **输出编码按上下文选**：写日志转义控制字符，写 CSV 防公式前缀，写 HTML 转义标签——同一个输入在不同输出里要不同的编码。

## 完整可运行代码

保存为 `log_sanitize.py`，要求 Python 3.11+，只使用标准库。测试覆盖换行转义、回车与制表符、控制字符十六进制转义、普通文本与中文不变、超长截断、非字符串转字符串、记录键值清洗、日志行不含真实换行、字段按键排序，以及消息里的换行被转义。

~~~bash
python -m unittest -v log_sanitize
~~~

完整代码如下：

~~~python
"""日志字段清洗：防止换行与控制字符注入伪造日志行。"""

import json

CONTROL_ESCAPES = {"\n": "\\n", "\r": "\\r", "\t": "\\t"}


def sanitize_field(value, max_length=200):
    text = value if isinstance(value, str) else str(value)
    pieces = []
    for ch in text:
        if ch in CONTROL_ESCAPES:
            pieces.append(CONTROL_ESCAPES[ch])
        elif ord(ch) < 32 or ord(ch) == 127:
            pieces.append(f"\\x{ord(ch):02x}")
        else:
            pieces.append(ch)
    escaped = "".join(pieces)
    if len(escaped) > max_length:
        escaped = escaped[: max_length - 3] + "..."
    return escaped


def sanitize_record(record, max_length=200):
    return {
        sanitize_field(key, max_length): sanitize_field(value, max_length)
        for key, value in record.items()
    }


def format_log_line(level, message, **fields):
    parts = [f"{sanitize_field(level, 16).upper()} {sanitize_field(message)}"]
    for key in sorted(fields):
        value = json.dumps(sanitize_field(fields[key]), ensure_ascii=False)
        parts.append(f"{sanitize_field(key, 64)}={value}")
    return " ".join(parts)


if __name__ == "__main__":
    import unittest

    class LogSanitizeTest(unittest.TestCase):
        def test_newline_is_escaped(self):
            self.assertEqual(sanitize_field("alice\nadmin"), "alice\\nadmin")

        def test_crlf_and_tab_escaped(self):
            self.assertEqual(sanitize_field("a\r\nb\tc"), "a\\r\\nb\\tc")

        def test_control_chars_hex_escaped(self):
            self.assertEqual(sanitize_field("a\x00b\x1bc"), "a\\x00b\\x1bc")

        def test_plain_text_unchanged(self):
            self.assertEqual(sanitize_field("user=alice 你好"), "user=alice 你好")

        def test_long_value_truncated(self):
            result = sanitize_field("x" * 50, max_length=20)
            self.assertEqual(len(result), 20)
            self.assertEqual(result, "x" * 17 + "...")

        def test_non_string_values_stringified(self):
            self.assertEqual(sanitize_field(123), "123")
            self.assertEqual(sanitize_field(None), "None")

        def test_sanitize_record_cleans_keys_and_values(self):
            record = {"user": "a\nb", "note": 5, "bad\nkey": "v"}
            self.assertEqual(
                sanitize_record(record),
                {"user": "a\\nb", "note": "5", "bad\\nkey": "v"},
            )

        def test_format_log_line_no_real_newlines(self):
            line = format_log_line("info", "login\nINFO fake", user="a\nb")
            self.assertNotIn("\n", line)
            self.assertNotIn("\r", line)
            self.assertTrue(line.startswith("INFO login\\nINFO fake"))
            self.assertIn('user="a\\\\nb"', line)

        def test_format_log_line_sorts_keys(self):
            line = format_log_line("warn", "msg", z=1, a=2)
            self.assertLess(line.index("a="), line.index("z="))
            self.assertTrue(line.startswith("WARN msg"))

        def test_message_with_newline_sanitized_in_line(self):
            line = format_log_line("info", "login\nINFO fake")
            self.assertIn("login\\nINFO fake", line)
            self.assertEqual(len(line.splitlines()), 1)

    unittest.main()
~~~

## 工程思考

清洗只针对日志输出，不要拿清洗后的字符串去做业务判断——用户名字本身还是原始值，只是写日志时转义。和前面写过的“日志脱敏”是两件事：脱敏处理敏感信息（密码、令牌不能进日志），清洗处理控制字符（防止伪造日志行），两个都要做，顺序是先脱敏再清洗。

结构化日志（JSON Lines）也有类似问题：JSON 编码会转义换行，但如果把用户输入拼进 `message` 字符串里再整体输出，分析工具看到的仍是一行里的伪造片段；用 `format_log_line` 这种键值分离的方式，或让日志库自己序列化字段，更稳。此外，用户输入最好在入口就做格式校验（比如用户名只允许字母数字下划线），校验通过后再写日志，清洗是兜底而不是唯一防线。

## 升级方向

可以专门处理 ANSI 转义序列（`\x1b[` 开头）、输出 JSON Lines 结构化日志、按字段配置不同长度上限、把清洗与脱敏组合成管道，以及在日志分析侧检测异常换行。

## 参考资料

- [OWASP: Log Injection](https://owasp.org/www-community/attacks/Log_Injection)
- [OWASP Logging Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)
- [CWE-117: Improper Output Neutralization for Logs](https://cwe.mitre.org/data/definitions/117.html)
- [Python json](https://docs.python.org/3/library/json.html)
