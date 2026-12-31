---
title: "批处理跑完别只打一行 done：用结果报告汇总成败与耗时"
date: 2026-12-27
category: automation
tags: [automation, batch, reporting, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 批处理跑完别只打一行 done：用结果报告汇总成败与耗时

> 补档说明：本文归档日期为 2026-12-27；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

批处理脚本跑完只打印一行 `done`，或者遇到失败直接抛异常退出。运维和 CI 想知道的是：一共处理了多少条、成功多少、失败多少、超时多少、成功率多少、总共花了多久、哪一条最慢、失败原因是什么。这些信息散落在几百行日志里，只能靠人翻。

把每条任务的结果收集成 `ItemResult`，用 `summarize()` 算出汇总数字、`render_markdown()` 生成一份人能读的表格、`exit_code()` 给出 CI 能判断的退出码，再顺手把汇总 `json.dumps` 存成机器可读的文件。报告写进文件或 CI 的 job summary，跑完一眼就能看出这次批处理是否健康。

## 核心原理

- **`ItemResult(name, status, duration, error=None)`**：每条任务的名字、状态（`ok` / `error` / `timeout`）、耗时秒数与可选错误信息。
- **`summarize(results)`**：状态不在三种之内抛 `ValueError`；统计 `total`、`ok`、`error`、`timeout`、`success_rate`（空列表为 `0.0`）、`total_duration`、`max_duration`；返回的字典只含数字，可以直接 `json.dumps`。
- **`render_markdown(results)`**：输出 `# Batch Report` 标题、汇总列表（成功率格式化为一位小数的百分比）和 `| Item | Status | Duration (s) | Error |` 表格；错误信息里的 `|` 转义为 `\|`、换行替换为空格，避免破坏表格。
- **`exit_code(results)`**：全部 `ok` 返回 0（空列表也算 0），有 `error` 或 `timeout` 返回 1，供 `sys.exit()` 或 CI 判断。

## 完整可运行代码

保存为 `run_report.py`，要求 Python 3.11+，只使用标准库。测试覆盖汇总计数与耗时、空结果、未知状态、JSON 可序列化、Markdown 行内容、错误转义、成功率格式化与退出码。

~~~bash
python -m unittest -v run_report
~~~

完整代码如下：

~~~python
from __future__ import annotations

import json
import unittest
from dataclasses import dataclass

STATUSES = ("ok", "error", "timeout")


@dataclass(frozen=True)
class ItemResult:
    name: str
    status: str
    duration: float
    error: str | None = None


def summarize(results: list[ItemResult]) -> dict[str, float | int]:
    counts = {status: 0 for status in STATUSES}
    for item in results:
        if item.status not in counts:
            raise ValueError(f"unknown status: {item.status}")
        counts[item.status] += 1
    total = len(results)
    durations = [item.duration for item in results]
    return {
        "total": total,
        "ok": counts["ok"],
        "error": counts["error"],
        "timeout": counts["timeout"],
        "success_rate": counts["ok"] / total if total else 0.0,
        "total_duration": sum(durations),
        "max_duration": max(durations) if durations else 0.0,
    }


def render_markdown(results: list[ItemResult]) -> str:
    summary = summarize(results)
    lines = [
        "# Batch Report",
        "",
        f"- Total: {summary['total']}",
        f"- OK: {summary['ok']}",
        f"- Error: {summary['error']}",
        f"- Timeout: {summary['timeout']}",
        f"- Success rate: {summary['success_rate']:.1%}",
        "",
        "| Item | Status | Duration (s) | Error |",
        "| --- | --- | --- | --- |",
    ]
    for item in results:
        error = (item.error or "").replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {item.name} | {item.status} | {item.duration:.2f} | {error} |")
    return "\n".join(lines) + "\n"


def exit_code(results: list[ItemResult]) -> int:
    return 0 if all(item.status == "ok" for item in results) else 1


class RunReportTests(unittest.TestCase):
    def sample(self) -> list[ItemResult]:
        return [
            ItemResult("fetch-a", "ok", 1.5),
            ItemResult("fetch-b", "error", 0.25, "ValueError: bad input"),
            ItemResult("fetch-c", "timeout", 30.0, "task did not finish in time"),
        ]

    def test_summarize_counts_and_durations(self) -> None:
        summary = summarize(self.sample())
        self.assertEqual(summary["total"], 3)
        self.assertEqual(summary["ok"], 1)
        self.assertEqual(summary["error"], 1)
        self.assertEqual(summary["timeout"], 1)
        self.assertAlmostEqual(summary["success_rate"], 1 / 3)
        self.assertAlmostEqual(summary["total_duration"], 31.75)
        self.assertAlmostEqual(summary["max_duration"], 30.0)

    def test_empty_results(self) -> None:
        summary = summarize([])
        self.assertEqual(summary["total"], 0)
        self.assertEqual(summary["success_rate"], 0.0)
        self.assertEqual(summary["total_duration"], 0.0)
        self.assertEqual(summary["max_duration"], 0.0)
        self.assertEqual(exit_code([]), 0)

    def test_unknown_status_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            summarize([ItemResult("x", "skipped", 1.0)])

    def test_summary_is_json_serializable(self) -> None:
        payload = json.dumps(summarize(self.sample()), sort_keys=True)
        self.assertIn('"total": 3', payload)
        self.assertIn('"timeout": 1', payload)

    def test_markdown_report_contains_rows(self) -> None:
        report = render_markdown(self.sample())
        self.assertIn("# Batch Report", report)
        self.assertIn("- Success rate: 33.3%", report)
        self.assertIn("| fetch-a | ok | 1.50 |  |", report)
        self.assertIn("| fetch-b | error | 0.25 | ValueError: bad input |", report)
        self.assertIn("| fetch-c | timeout | 30.00 | task did not finish in time |", report)

    def test_markdown_escapes_pipes_and_newlines(self) -> None:
        report = render_markdown([ItemResult("a|b", "error", 1.0, "bad | value\nnext line")])
        self.assertIn("| a|b | error | 1.00 | bad \\| value next line |", report)

    def test_success_rate_formatting(self) -> None:
        report = render_markdown([ItemResult("a", "ok", 1.0), ItemResult("b", "error", 1.0)])
        self.assertIn("- Success rate: 50.0%", report)
        report = render_markdown([ItemResult("a", "ok", 1.0)])
        self.assertIn("- Success rate: 100.0%", report)

    def test_exit_code(self) -> None:
        self.assertEqual(exit_code([ItemResult("a", "ok", 1.0)]), 0)
        self.assertEqual(exit_code([ItemResult("a", "ok", 1.0), ItemResult("b", "error", 1.0)]), 1)
        self.assertEqual(exit_code([ItemResult("a", "timeout", 1.0)]), 1)


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

这个模块和前面的 `batch_pool.py` 正好配套：`batch_pool` 的 `TaskResult` 有 `index`、`status`、`value`、`error`，用任务名或索引映射成 `ItemResult`，再补上耗时（任务开始前记 `time.monotonic()`，结束后取差值）就能直接生成报告。`status` 的三种取值也保持一致：`ok`、`error`、`timeout`。

报告写到文件里作为 CI artifact 保留，或者写进 `GITHUB_STEP_SUMMARY` 环境变量指向的文件，GitHub Actions 会把它渲染在运行页面上。退出码要反映真实结果：`sys.exit(exit_code(results))`，否则 CI 会显示成功但实际有失败任务。错误信息太长时应该截断（比如前 200 个字符），否则表格会很难看；失败项很多时也可以只列出失败项，成功项只给汇总数字。

`success_rate` 用 `ok / total` 计算，超时算失败；如果业务上超时和错误要区别对待，可以在报告里分别展示数量。耗时统计里 `max_duration` 能快速发现异常慢的任务，后续可以加一个最慢 N 条的列表。

## 升级方向

可以输出 JSON 报告、按错误类型分组统计、列出最慢的 N 条任务、把报告写入 `GITHUB_STEP_SUMMARY`、给终端输出加颜色，以及和重试记录结合展示“重试后成功”的任务数。

## 参考资料

- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [Python json](https://docs.python.org/3/library/json.html)
- [Python time.monotonic](https://docs.python.org/3/library/time.html#time.monotonic)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
- [GitHub Actions: Workflow commands for GitHub Actions](https://docs.github.com/en/actions/using-workflows/workflow-commands-for-github-actions)
