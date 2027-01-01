---
title: "指标悄悄漂移别等告警爆表：CUSUM 累积和控制图"
date: 2027-05-24
category: trends
tags: [trends, statistics, cusum, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 指标悄悄漂移别等告警爆表：CUSUM 累积和控制图

## 真实痛点

接口成功率从 99.6% 慢慢掉到 99.1%，每天只差零点几个百分点，单点阈值告警完全没反应；等掉到 95% 时已经持续了两周。这种「小幅但持续」的偏移用 Shewhart 单点控制图很难发现——每个点都在正常波动范围内，但偏差在悄悄累积。CUSUM（Cumulative Sum，累积和）控制图专门对付这类场景：它把每个点相对目标的偏差累加起来，只要累计偏差超过阈值就报警。本文实现双侧 CUSUM：`target` 是目标均值，`slack` 是允许忽略的偏差（通常取 0.5 倍标准差），`threshold` 是控制限（通常 4~5 倍标准差），同时监测向上和向下两个方向的漂移。

## 核心原理

- **递推公式**：对每个观测值 `x`，
  - 上侧：`s_hi = max(0, s_hi + (x - target - slack))`；
  - 下侧：`s_lo = max(0, s_lo + (target - slack - x))`。
  - `max(0, ...)` 让统计量在恢复目标附近时归零，只有持续同向的偏差才会累积起来。
- **报警**：`s_hi > threshold` 记一次 `up` 报警，`s_lo > threshold` 记一次 `down` 报警；`reset_on_alert=True`（默认）时报警后把两侧统计量清零重新开始，否则之后每个点都会继续报警。
- **`cusum_detect(values, target, slack, threshold, reset_on_alert=True)`**：返回 `[{"index", "direction", "value", "stat"}]`，`stat` 是触发时的累积值（保留 4 位小数）；`slack < 0` 或 `threshold <= 0` 抛 `CusumError`。
- **`estimate_sigma(values)`**：样本标准差（`n - 1` 分母），少于 2 个值抛 `CusumError`；用来按 `slack = 0.5 * sigma`、`threshold = 4 * sigma` 的经验值初始化参数。
- **`format_alerts(alerts)`**：无报警返回 `No CUSUM alerts.`，否则输出 Markdown 表格。

## 完整可运行代码

保存为 `cusum_control_chart.py`，要求 Python 3.11+，只使用标准库。测试覆盖稳定序列无报警、向上漂移报警、向下漂移报警、`slack` 吸收小幅偏移、阈值越小报警越早、`reset` 后重复报警的索引、不 `reset` 时连续报警、空输入、单值、负 `slack` 报错、非正阈值报错、`estimate_sigma` 已知值与常量序列及过短报错、报警字段、目标值不报警、单点尖峰报警、报表行与空报表，共 19 个用例。

~~~bash
python -m unittest -v cusum_control_chart
~~~

完整代码如下：

~~~python
"""Detect small persistent shifts with a two-sided CUSUM control chart."""

from __future__ import annotations

import math


class CusumError(ValueError):
    pass


def estimate_sigma(values: list[float]) -> float:
    if len(values) < 2:
        raise CusumError("at least two values are required")
    mean = sum(values) / len(values)
    variance = sum((x - mean) ** 2 for x in values) / (len(values) - 1)
    return math.sqrt(variance)


def cusum_detect(
    values: list[float],
    target: float,
    slack: float,
    threshold: float,
    reset_on_alert: bool = True,
) -> list[dict]:
    if slack < 0:
        raise CusumError("slack must be non-negative")
    if threshold <= 0:
        raise CusumError("threshold must be positive")
    alerts: list[dict] = []
    s_hi = 0.0
    s_lo = 0.0
    for index, value in enumerate(values):
        s_hi = max(0.0, s_hi + value - target - slack)
        s_lo = max(0.0, s_lo + target - slack - value)
        direction = None
        stat = 0.0
        if s_hi > threshold:
            direction = "up"
            stat = s_hi
        elif s_lo > threshold:
            direction = "down"
            stat = s_lo
        if direction:
            alerts.append({"index": index, "direction": direction, "value": value, "stat": round(stat, 4)})
            if reset_on_alert:
                s_hi = 0.0
                s_lo = 0.0
    return alerts


def format_alerts(alerts: list[dict]) -> str:
    if not alerts:
        return "No CUSUM alerts."
    lines = ["| index | direction | value | stat |", "| ---: | --- | ---: | ---: |"]
    for alert in alerts:
        lines.append(f"| {alert['index']} | {alert['direction']} | {alert['value']} | {alert['stat']} |")
    return "\n".join(lines)


if __name__ == "__main__":
    import unittest

    class CusumControlChartTests(unittest.TestCase):
        def test_stable_series_no_alerts(self):
            values = [10.0, 10.2, 9.8, 10.1, 9.9, 10.0, 10.1, 9.9]
            self.assertEqual(cusum_detect(values, target=10.0, slack=0.5, threshold=4.0), [])

        def test_upward_shift_triggers_up_alert(self):
            values = [10.0] * 5 + [11.0] * 8
            alerts = cusum_detect(values, target=10.0, slack=0.5, threshold=3.0)
            self.assertTrue(alerts)
            self.assertEqual(alerts[0]["direction"], "up")
            self.assertGreaterEqual(alerts[0]["index"], 5)

        def test_downward_shift_triggers_down_alert(self):
            values = [10.0] * 5 + [9.0] * 8
            alerts = cusum_detect(values, target=10.0, slack=0.5, threshold=3.0)
            self.assertTrue(alerts)
            self.assertEqual(alerts[0]["direction"], "down")

        def test_slack_absorbs_small_shift(self):
            values = [10.0] * 5 + [10.4] * 10
            self.assertEqual(cusum_detect(values, target=10.0, slack=0.5, threshold=3.0), [])

        def test_smaller_threshold_alerts_earlier(self):
            values = [10.0] * 3 + [11.0] * 10
            early = cusum_detect(values, target=10.0, slack=0.5, threshold=1.5)
            late = cusum_detect(values, target=10.0, slack=0.5, threshold=4.0)
            self.assertLessEqual(early[0]["index"], late[0]["index"])

        def test_reset_allows_repeated_alerts(self):
            values = [11.0] * 12
            alerts = cusum_detect(values, target=10.0, slack=0.5, threshold=1.0, reset_on_alert=True)
            self.assertGreaterEqual(len(alerts), 3)
            self.assertEqual([alert["index"] for alert in alerts], [2, 5, 8, 11])

        def test_no_reset_alerts_every_subsequent_point(self):
            values = [11.0] * 7
            alerts = cusum_detect(values, target=10.0, slack=0.5, threshold=1.0, reset_on_alert=False)
            self.assertEqual([alert["index"] for alert in alerts], [2, 3, 4, 5, 6])

        def test_empty_values(self):
            self.assertEqual(cusum_detect([], target=1.0, slack=0.1, threshold=1.0), [])

        def test_single_value_no_alert(self):
            self.assertEqual(cusum_detect([10.0], target=10.0, slack=0.5, threshold=1.0), [])

        def test_negative_slack_raises(self):
            with self.assertRaises(CusumError):
                cusum_detect([1.0], target=0.0, slack=-0.1, threshold=1.0)

        def test_non_positive_threshold_raises(self):
            with self.assertRaises(CusumError):
                cusum_detect([1.0], target=0.0, slack=0.1, threshold=0)

        def test_estimate_sigma_known_values(self):
            self.assertAlmostEqual(estimate_sigma([2, 4, 4, 4, 5, 5, 7, 9]), 2.138, places=3)

        def test_estimate_sigma_constant(self):
            self.assertEqual(estimate_sigma([3.0, 3.0, 3.0]), 0.0)

        def test_estimate_sigma_too_short_raises(self):
            with self.assertRaises(CusumError):
                estimate_sigma([1.0])

        def test_alert_fields(self):
            alerts = cusum_detect([12.0], target=10.0, slack=0.5, threshold=1.0)
            alert = alerts[0]
            self.assertEqual(set(alert), {"index", "direction", "value", "stat"})
            self.assertEqual(alert["index"], 0)
            self.assertEqual(alert["direction"], "up")
            self.assertEqual(alert["value"], 12.0)
            self.assertEqual(alert["stat"], 1.5)

        def test_target_value_produces_no_alert(self):
            self.assertEqual(cusum_detect([5.0] * 10, target=5.0, slack=0.0, threshold=1.0), [])

        def test_single_spike_triggers_alert(self):
            values = [10.0, 10.0, 10.0, 25.0, 10.0, 10.0]
            alerts = cusum_detect(values, target=10.0, slack=0.5, threshold=5.0)
            self.assertEqual(alerts[0]["index"], 3)
            self.assertEqual(alerts[0]["direction"], "up")

        def test_format_alerts_rows(self):
            report = format_alerts([{"index": 3, "direction": "up", "value": 25.0, "stat": 14.5}])
            lines = report.splitlines()
            self.assertEqual(len(lines), 3)
            self.assertEqual(lines[2], "| 3 | up | 25.0 | 14.5 |")

        def test_format_alerts_empty(self):
            self.assertEqual(format_alerts([]), "No CUSUM alerts.")

    unittest.main()
~~~

## 工程思考

为什么需要 `slack`？如果直接累积 `x - target`，正常波动也会随机游走，迟早撞上阈值——虚警率太高。`slack`（也叫 allowance 或 reference value）等于告诉算法「小于这个幅度的偏差我不在乎」，只有超过它的持续偏移才会被累积。`slack = 0.5σ`、`threshold = 4σ` 是文献里的常用默认值，对 1σ 左右的偏移检出很快。

为什么用双侧而不是跑两次单侧？一次遍历同时维护 `s_hi` 和 `s_lo` 更省事，而且两个统计量互斥（`slack >= 0` 时同一个点不可能让两边同时增长），不会出现「同一点同时报向上和向下」的怪事。

`reset_on_alert` 怎么选？监控告警场景通常希望「一次漂移报一次」而不是刷屏，所以默认重置；做离线分析想画出完整的统计量曲线时传 `False`。另外 CUSUM 对参数敏感：`target` 和 `sigma` 应该用稳定期的历史数据估计，别拿已经漂移的近期数据算。

## 升级方向

可以画 ASCII 或 SVG 的统计量曲线，支持按时间窗口计算滑动基线，接入 EWMA 控制图做对比，或者把 `estimate_sigma` 换成基于移动极差的稳健估计（对异常点更不敏感）。

## 参考资料

- [Wikipedia — CUSUM](https://en.wikipedia.org/wiki/CUSUM)
- [NIST/SEMATECH e-Handbook of Statistical Methods — CUSUM Control Charts](https://www.itl.nist.gov/div898/handbook/pmc/section3/pmc322.htm)
- [Python statistics — Mathematical statistics functions](https://docs.python.org/3/library/statistics.html)
- [Wikipedia — Control chart](https://en.wikipedia.org/wiki/Control_chart)
