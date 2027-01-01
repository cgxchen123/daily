---
title: "定时任务跑得好不好：用 JSONL 运行日志算成功率与耗时分位"
date: 2027-05-21
category: automation
tags: [automation, jsonl, observability, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 定时任务跑得好不好：用 JSONL 运行日志算成功率与耗时分位

## 真实痛点

定时任务跑完只留一行日志「sync finished」，过一周想回答「这个任务成功率多少、是不是越来越慢、最慢那次多久」却只能翻文件。最省事的记录方式是一行一个 JSON 对象追加到 `runs.jsonl`：`{"job": "sync", "status": "success", "duration_s": 12.5, "ts": 1700000000}`。但日志写起来容易，统计起来容易踩坑：手算平均值会被个别超时拉偏，`p95` 到底取第几个数没有统一口径，坏行混进来是直接崩还是跳过。本文写一个只读的汇总脚本，把 JSONL 运行记录变成按任务分组的报表。

## 核心原理

- **`parse_runs(text)`**：逐行 `json.loads`，跳过空行；每行必须是对象，`job` 非空字符串、`status` 属于 `success`/`failed`/`skipped`、`duration_s` 非负数字（拒绝 `bool`）、`ts` 整数（拒绝 `bool`），出错抛带行号的 `RunLogError`。
- **`percentile(values, p)`**：nearest-rank 法——排序后取第 `ceil(p/100 * n)` 个（从 1 数），空列表或 `p` 不在 `(0, 100]` 抛 `RunLogError`。
- **`summarize(runs)`**：按任务名排序聚合 `total`、`success`、`failed`、`skipped`、`success_rate`（`success / total`，保留 4 位）、`avg_duration_s`（保留 2 位）、`p50`、`p95`、`max_duration_s`。
- **`slowest(runs, n=3)`**：按耗时降序、同耗时按 `ts` 升序，返回前 `n` 条，用来找「最慢的几次跑的是什么」。
- **`format_report(summary)`**：输出 Markdown 表格，成功率显示为百分比，耗时保留两位小数，可直接贴进周报或 PR 评论。

## 完整可运行代码

保存为 `run_log_stats.py`，要求 Python 3.11+，只使用标准库。测试覆盖 JSONL 解析与空行跳过、坏 JSON/非对象/缺 `job`/空 `job`/非法 `status`/负耗时/布尔耗时/非整数 `ts` 报错、计数与跳过项、成功率、平均耗时舍入、`p50` 奇偶个数、`p95` 单值与 nearest-rank、`percentile` 非法参数、最大耗时、空输入、多任务按名称排序、报表表头与数据行、空报表、`slowest` 排序与越界、负 `n` 报错，共 26 个用例。

~~~bash
python -m unittest -v run_log_stats
~~~

完整代码如下：

~~~python
"""Summarize scheduled job run logs stored as JSON Lines."""

from __future__ import annotations

import json
import math

VALID_STATUSES = ("success", "failed", "skipped")


class RunLogError(ValueError):
    pass


def parse_runs(text: str) -> list[dict]:
    runs: list[dict] = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise RunLogError(f"line {lineno}: invalid JSON: {exc.msg}") from exc
        if not isinstance(obj, dict):
            raise RunLogError(f"line {lineno}: expected a JSON object")
        job = obj.get("job")
        if not isinstance(job, str) or not job.strip():
            raise RunLogError(f"line {lineno}: missing or empty 'job'")
        status = obj.get("status")
        if status not in VALID_STATUSES:
            raise RunLogError(f"line {lineno}: invalid status {status!r}")
        duration = obj.get("duration_s")
        if isinstance(duration, bool) or not isinstance(duration, (int, float)) or duration < 0:
            raise RunLogError(f"line {lineno}: invalid duration_s {duration!r}")
        ts = obj.get("ts")
        if isinstance(ts, bool) or not isinstance(ts, int):
            raise RunLogError(f"line {lineno}: invalid ts {ts!r}")
        runs.append({"job": job, "status": status, "duration_s": float(duration), "ts": ts})
    return runs


def percentile(values: list[float], p: float) -> float:
    if not values or not 0 < p <= 100:
        raise RunLogError("percentile needs non-empty values and 0 < p <= 100")
    ordered = sorted(values)
    rank = max(1, math.ceil(p / 100 * len(ordered)))
    return ordered[rank - 1]


def summarize(runs: list[dict]) -> dict:
    by_job: dict[str, list[dict]] = {}
    for run in runs:
        by_job.setdefault(run["job"], []).append(run)
    summary: dict[str, dict] = {}
    for job in sorted(by_job):
        items = by_job[job]
        durations = [item["duration_s"] for item in items]
        success = sum(1 for item in items if item["status"] == "success")
        failed = sum(1 for item in items if item["status"] == "failed")
        summary[job] = {
            "total": len(items),
            "success": success,
            "failed": failed,
            "skipped": len(items) - success - failed,
            "success_rate": round(success / len(items), 4),
            "avg_duration_s": round(sum(durations) / len(durations), 2),
            "p50": percentile(durations, 50),
            "p95": percentile(durations, 95),
            "max_duration_s": max(durations),
        }
    return summary


def slowest(runs: list[dict], n: int = 3) -> list[dict]:
    if n < 0:
        raise RunLogError("n must be non-negative")
    ordered = sorted(runs, key=lambda item: (-item["duration_s"], item["ts"]))
    return ordered[:n]


def format_report(summary: dict) -> str:
    lines = [
        "| job | runs | ok | failed | skipped | success | p50(s) | p95(s) | max(s) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for job, row in summary.items():
        lines.append(
            f"| {job} | {row['total']} | {row['success']} | {row['failed']} | {row['skipped']} "
            f"| {row['success_rate']:.2%} | {row['p50']:.2f} | {row['p95']:.2f} | {row['max_duration_s']:.2f} |"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    import unittest

    class RunLogStatsTests(unittest.TestCase):
        def test_parse_valid_lines(self):
            text = (
                '{"job": "sync", "status": "success", "duration_s": 12.5, "ts": 1700000000}\n'
                '{"job": "sync", "status": "failed", "duration_s": 3, "ts": 1700003600}\n'
            )
            runs = parse_runs(text)
            self.assertEqual(len(runs), 2)
            self.assertEqual(runs[0]["duration_s"], 12.5)
            self.assertEqual(runs[1]["status"], "failed")

        def test_parse_skips_blank_lines(self):
            text = '\n{"job": "a", "status": "skipped", "duration_s": 0, "ts": 1}\n\n'
            self.assertEqual(len(parse_runs(text)), 1)

        def test_invalid_json_raises(self):
            with self.assertRaises(RunLogError):
                parse_runs("{not json}\n")

        def test_non_object_raises(self):
            with self.assertRaises(RunLogError):
                parse_runs("[1, 2, 3]\n")

        def test_missing_job_raises(self):
            with self.assertRaises(RunLogError):
                parse_runs('{"status": "success", "duration_s": 1, "ts": 1}\n')

        def test_empty_job_raises(self):
            with self.assertRaises(RunLogError):
                parse_runs('{"job": "  ", "status": "success", "duration_s": 1, "ts": 1}\n')

        def test_invalid_status_raises(self):
            with self.assertRaises(RunLogError):
                parse_runs('{"job": "a", "status": "ok", "duration_s": 1, "ts": 1}\n')

        def test_negative_duration_raises(self):
            with self.assertRaises(RunLogError):
                parse_runs('{"job": "a", "status": "success", "duration_s": -1, "ts": 1}\n')

        def test_bool_duration_raises(self):
            with self.assertRaises(RunLogError):
                parse_runs('{"job": "a", "status": "success", "duration_s": true, "ts": 1}\n')

        def test_non_integer_ts_raises(self):
            with self.assertRaises(RunLogError):
                parse_runs('{"job": "a", "status": "success", "duration_s": 1, "ts": "1"}\n')

        def test_summarize_counts(self):
            runs = [
                {"job": "sync", "status": "success", "duration_s": 10.0, "ts": 1},
                {"job": "sync", "status": "failed", "duration_s": 20.0, "ts": 2},
                {"job": "sync", "status": "skipped", "duration_s": 0.0, "ts": 3},
                {"job": "sync", "status": "success", "duration_s": 30.0, "ts": 4},
            ]
            row = summarize(runs)["sync"]
            self.assertEqual(row["total"], 4)
            self.assertEqual(row["success"], 2)
            self.assertEqual(row["failed"], 1)
            self.assertEqual(row["skipped"], 1)

        def test_success_rate(self):
            runs = [{"job": "j", "status": "success", "duration_s": 1.0, "ts": i} for i in range(3)]
            runs.append({"job": "j", "status": "failed", "duration_s": 1.0, "ts": 9})
            self.assertEqual(summarize(runs)["j"]["success_rate"], 0.75)

        def test_average_duration(self):
            runs = [
                {"job": "j", "status": "success", "duration_s": 1.0, "ts": 1},
                {"job": "j", "status": "success", "duration_s": 2.0, "ts": 2},
                {"job": "j", "status": "success", "duration_s": 4.0, "ts": 3},
            ]
            self.assertEqual(summarize(runs)["j"]["avg_duration_s"], 2.33)

        def test_p50_odd(self):
            self.assertEqual(percentile([5.0, 1.0, 3.0], 50), 3.0)

        def test_p50_even_uses_lower_middle(self):
            self.assertEqual(percentile([1.0, 2.0, 3.0, 4.0], 50), 2.0)

        def test_p95_single_value(self):
            self.assertEqual(percentile([7.5], 95), 7.5)

        def test_p95_nearest_rank(self):
            values = [float(i) for i in range(1, 21)]
            self.assertEqual(percentile(values, 95), 19.0)

        def test_percentile_invalid_p_raises(self):
            with self.assertRaises(RunLogError):
                percentile([1.0], 0)
            with self.assertRaises(RunLogError):
                percentile([], 50)

        def test_max_duration(self):
            runs = [
                {"job": "j", "status": "success", "duration_s": 2.5, "ts": 1},
                {"job": "j", "status": "failed", "duration_s": 9.0, "ts": 2},
            ]
            self.assertEqual(summarize(runs)["j"]["max_duration_s"], 9.0)

        def test_empty_summary(self):
            self.assertEqual(summarize([]), {})

        def test_multiple_jobs_sorted(self):
            runs = [
                {"job": "z", "status": "success", "duration_s": 1.0, "ts": 1},
                {"job": "a", "status": "success", "duration_s": 1.0, "ts": 2},
            ]
            self.assertEqual(list(summarize(runs)), ["a", "z"])

        def test_format_report_rows(self):
            runs = [
                {"job": "sync", "status": "success", "duration_s": 2.0, "ts": 1},
                {"job": "sync", "status": "failed", "duration_s": 4.0, "ts": 2},
            ]
            report = format_report(summarize(runs))
            lines = report.splitlines()
            self.assertEqual(len(lines), 3)
            self.assertTrue(lines[0].startswith("| job |"))
            self.assertIn("| sync | 2 | 1 | 1 | 0 | 50.00% | 2.00 | 4.00 | 4.00 |", lines[2])

        def test_format_report_empty(self):
            self.assertEqual(len(format_report({}).splitlines()), 2)

        def test_slowest_order(self):
            runs = [
                {"job": "a", "status": "success", "duration_s": 1.0, "ts": 1},
                {"job": "b", "status": "success", "duration_s": 9.0, "ts": 2},
                {"job": "c", "status": "success", "duration_s": 5.0, "ts": 3},
            ]
            self.assertEqual([run["job"] for run in slowest(runs, 2)], ["b", "c"])

        def test_slowest_n_larger_than_list(self):
            runs = [{"job": "a", "status": "success", "duration_s": 1.0, "ts": 1}]
            self.assertEqual(len(slowest(runs, 5)), 1)

        def test_slowest_negative_n_raises(self):
            with self.assertRaises(RunLogError):
                slowest([], -1)

    unittest.main()
~~~

## 工程思考

为什么用 nearest-rank 而不是线性插值？nearest-rank 的口径是「至少 95% 的样本不超过这个值」，和监控系统里 SLO 的说法一致，而且返回值一定是真实出现过的耗时，报表上不会出现「平均出来」的怪数。偶数个样本时 `p50` 取的是下中位数而不是两数平均，这一点要在文档里写清楚，否则和 `statistics.median` 对不上。

为什么坏行直接报错而不是跳过？日志是追加写的，坏行通常意味着写入方出 bug（比如手动 `echo` 追加、并发写撕裂），静默跳过会让统计悄悄少数据。带行号的错误信息能直接定位到哪一行坏了。如果确实需要容错，可以在调用方捕获 `RunLogError` 后按行重试或把坏行单独落盘。

为什么 `skipped` 计入 `total` 但不计入 `success`？跳过的运行说明调度器按时触发了但条件不满足（比如无新数据），把它算作成功会虚高成功率，直接排除又会丢失「调度是否活着」的信息。单独一列最清楚。

## 升级方向

可以支持按时间窗口过滤（`--since`/`--until`）、按天分组输出趋势、把 `slowest` 结果也渲染成表格、增加失败原因字段的分布统计，或者把报表直接输出成 HTML 邮件正文。

## 参考资料

- [Python json — JSON encoder and decoder](https://docs.python.org/3/library/json.html)
- [JSON Lines — Documentation](https://jsonlines.org/)
- [Python math — Mathematical functions](https://docs.python.org/3/library/math.html)
- [Percentile — Wikipedia](https://en.wikipedia.org/wiki/Percentile)
