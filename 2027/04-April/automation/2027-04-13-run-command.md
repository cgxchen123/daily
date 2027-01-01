---
title: "执行子进程别忘超时：subprocess.run 封装与输出截断"
date: 2027-04-13
category: automation
tags: [automation, subprocess, timeout, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 执行子进程别忘超时：subprocess.run 封装与输出截断

## 真实痛点

自动化脚本调用外部命令（备份、构建、ffmpeg、git）时，最常见的三个坑：命令卡死没有超时，脚本永远挂在那里；子进程输出几百 MB，`capture_output=True` 全塞进内存；命令不存在或返回非零退出码，异常直接炸掉整个流程。用 `subprocess.run(..., timeout=..., capture_output=True)` 封装一个统一的 `run_command`：返回结构化的 `returncode`/`stdout`/`stderr`/`timed_out`，超时与启动失败都变成可判断的字段，输出超过上限自动截断。

## 核心原理

- **`run_command(args, timeout=None, cwd=None, max_output=10000)`**：
  - 调 `subprocess.run(args, capture_output=True, text=True, timeout=timeout, cwd=cwd)`；
  - 捕获 `subprocess.TimeoutExpired`：返回 `timed_out=True`、`returncode=None`，`stdout`/`stderr` 从异常对象里取（可能是 `bytes` 也可能是 `str`，用 `_as_text` 统一解码）并截断；
  - 捕获 `OSError`（可执行文件不存在、无权限）：`returncode=None`、`timed_out=False`、`stderr` 记录错误信息；
  - 正常返回：`returncode`、`stdout`、`stderr`、`timed_out=False`。
- **`_truncate(text, limit)`**：超过 `max_output` 字符时截断并追加 `...[truncated]`；`limit=None` 不截断。
- 用参数列表（`["git", "status"]`）而不是 `shell=True`，从根上避免 shell 注入。

## 完整可运行代码

保存为 `run_command.py`，要求 Python 3.11+，只使用标准库。测试用 `sys.executable -c ...` 构造子进程，覆盖成功命令、非零退出码、stderr 捕获、超时标记、输出截断、`max_output=None` 不截断、`cwd` 生效、可执行文件不存在、短输出不截断，以及超时时已有输出的类型安全。

~~~bash
python -m unittest -v run_command
~~~

完整代码如下：

~~~python
"""执行子进程并处理超时、输出捕获与退出码。"""

import subprocess


def _truncate(text, limit):
    if limit is None or len(text) <= limit:
        return text
    return text[:limit] + "...[truncated]"


def _as_text(value):
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def run_command(args, timeout=None, cwd=None, max_output=10000):
    try:
        completed = subprocess.run(args, capture_output=True, text=True, timeout=timeout, cwd=cwd)
    except subprocess.TimeoutExpired as error:
        return {
            "returncode": None,
            "stdout": _truncate(_as_text(error.stdout), max_output),
            "stderr": _truncate(_as_text(error.stderr), max_output),
            "timed_out": True,
        }
    except OSError as error:
        return {
            "returncode": None,
            "stdout": "",
            "stderr": str(error),
            "timed_out": False,
        }
    return {
        "returncode": completed.returncode,
        "stdout": _truncate(completed.stdout, max_output),
        "stderr": _truncate(completed.stderr, max_output),
        "timed_out": False,
    }


if __name__ == "__main__":
    import os
    import sys
    import tempfile
    import unittest

    class RunCommandTest(unittest.TestCase):
        def test_successful_command(self):
            result = run_command([sys.executable, "-c", "print('hello')"])
            self.assertEqual(result["returncode"], 0)
            self.assertEqual(result["stdout"].strip(), "hello")
            self.assertEqual(result["stderr"], "")
            self.assertFalse(result["timed_out"])

        def test_non_zero_exit_code(self):
            result = run_command([sys.executable, "-c", "import sys; sys.exit(3)"])
            self.assertEqual(result["returncode"], 3)
            self.assertFalse(result["timed_out"])

        def test_stderr_captured(self):
            result = run_command([sys.executable, "-c", "import sys; sys.stderr.write('oops')"])
            self.assertEqual(result["stderr"].strip(), "oops")

        def test_timeout_sets_flag(self):
            result = run_command([sys.executable, "-c", "import time; time.sleep(5)"], timeout=0.3)
            self.assertTrue(result["timed_out"])
            self.assertIsNone(result["returncode"])

        def test_output_truncated(self):
            result = run_command([sys.executable, "-c", "print('x' * 100)"], max_output=10)
            self.assertEqual(result["stdout"], "x" * 10 + "...[truncated]")

        def test_no_truncation_when_limit_none(self):
            result = run_command([sys.executable, "-c", "print('x' * 100)"], max_output=None)
            self.assertEqual(len(result["stdout"].strip()), 100)

        def test_cwd_used(self):
            with tempfile.TemporaryDirectory() as directory:
                result = run_command([sys.executable, "-c", "import os; print(os.getcwd())"], cwd=directory)
            self.assertEqual(os.path.realpath(result["stdout"].strip()), os.path.realpath(directory))

        def test_missing_executable(self):
            result = run_command(["definitely-not-a-real-command-xyz"])
            self.assertIsNone(result["returncode"])
            self.assertFalse(result["timed_out"])
            self.assertTrue(result["stderr"])

        def test_short_output_not_truncated(self):
            result = run_command([sys.executable, "-c", "print('ok')"], max_output=100)
            self.assertEqual(result["stdout"].strip(), "ok")

        def test_timeout_with_output_does_not_crash(self):
            result = run_command(
                [sys.executable, "-c", "print('partial', flush=True); import time; time.sleep(5)"],
                timeout=0.4,
            )
            self.assertTrue(result["timed_out"])
            self.assertIsInstance(result["stdout"], str)

    unittest.main()
~~~

## 工程思考

`subprocess.run` 超时后会杀掉子进程，但**不会杀掉子进程自己再派生的孙进程**——超时后管道可能被子进程的后代占着导致读取卡住，复杂场景要用进程组（POSIX 的 `start_new_session=True` + `os.killpg`）或 `psutil` 清理进程树。`shell=True` 只在确实需要 shell 特性（管道、通配符）时用，并且命令字符串必须由可信输入拼成——用户输入一律走参数列表。

输出截断是防内存爆炸的兜底，但被截断的输出可能丢掉关键错误信息：更好的做法是把完整输出写进日志文件，返回里只放尾部（错误通常出现在最后几行）或头尾各保留一段。`timeout=None` 适合交互式命令，自动化流程里应该总是传一个明确的上限。

## 升级方向

可以加进程组清理、保留头尾的截断策略、实时流式输出回调、环境变量白名单、输入（stdin）传入，以及重试与重定向到日志文件。

## 参考资料

- [Python subprocess — Subprocess management](https://docs.python.org/3/library/subprocess.html)
- [Python subprocess.TimeoutExpired](https://docs.python.org/3/library/subprocess.html#subprocess.TimeoutExpired)
- [Python sys.executable](https://docs.python.org/3/library/sys.html#sys.executable)
- [OWASP OS Command Injection Defense Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/OS_Command_Injection_Defense_Cheat_Sheet.html)
