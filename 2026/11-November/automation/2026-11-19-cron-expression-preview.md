---
title: "cron 表达式别写错：写一个校验器与下次执行时间预览"
date: 2026-11-19
category: automation
tags: [automation, cron, scheduling, python, validation]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# cron 表达式别写错：写一个校验器与下次执行时间预览

> 补档说明：本文归档日期为 2026-11-19；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

定时任务最常见的配置错误都在 cron 表达式里：把小时写成 24、把星期写成 8、步长写成 `*/0`、字段只写了 4 段或 6 段、想写“每月 31 日”却在 2 月永远不触发。这些错误在部署时往往不会报错，等到该执行的时间没执行、或者执行频率完全不对才发现。

另一个问题是“看不出来下一次什么时候跑”：`0 9 * * 1-5` 到底是每天 9 点还是工作日 9 点？`0 0 13 * 5` 是每月 13 日还是每周五？把表达式解析成字段集合，并直接算出下一次执行时间，配置时就能核对。

## 核心原理

标准 5 段 cron 依次是：分钟（0–59）、小时（0–23）、日（1–31）、月（1–12）、星期（0–7，0 和 7 都表示周日）。

每段支持：`*`、单值 `5`、区间 `1-5`、步长 `*/15`、从某值开始步长 `5/15`、逗号列表 `1,15,30`。解析时把每段展开成集合，同时校验范围、步长大于 0、区间起点不大于终点，字段数量必须是 5 段，不支持字母与 `L`、`W`、`#` 等扩展语法（遇到就报错，而不是悄悄忽略）。

计算下一次执行时间时，从 `after` 的下一分钟开始逐级推进：月份不匹配就跳到下个月 1 日 0 点；日期不匹配就跳到下一天 0 点；小时不匹配就跳到下一小时 0 分；分钟不匹配就加一分钟。标准 cron 还有一个细节：**日与星期同时受限时是“或”关系**（匹配任意一个即可），只受限一个时按受限字段判断，两者都是 `*` 则每天都匹配。示例实现了这个规则，并设置 5 年搜索上限，像 `0 0 31 2 *` 这种永远不会触发的表达式会直接报错。

## 完整可运行代码

保存为 `cron_next.py`，要求 Python 3.11+，只使用标准库。用法：`python cron_next.py "*/15 * * * *" --after "2026-11-19T10:07"`，成功打印下一次执行时间并返回 0，表达式非法返回 2。

~~~bash
python cron_next.py "*/15 * * * *" --after "2026-11-19T10:07"
python cron_next.py "0 9 * * 1-5" --after "2026-11-20T10:00"
python -m unittest -v cron_next
~~~

完整代码如下：

~~~python
from __future__ import annotations

import argparse
import sys
import unittest
from dataclasses import dataclass
from datetime import datetime, timedelta


def parse_field(text: str, low: int, high: int) -> frozenset[int]:
    if not text:
        raise ValueError("empty cron field")
    values: set[int] = set()
    for part in text.split(","):
        if not part:
            raise ValueError(f"empty list item in {text!r}")
        step = 1
        base = part
        if "/" in part:
            base, step_text = part.split("/", 1)
            if not step_text.isdigit() or int(step_text) <= 0:
                raise ValueError(f"invalid step in {part!r}")
            step = int(step_text)
        if base == "*":
            start, end = low, high
        elif "-" in base:
            start_text, end_text = base.split("-", 1)
            if not start_text.isdigit() or not end_text.isdigit():
                raise ValueError(f"invalid range in {part!r}")
            start, end = int(start_text), int(end_text)
        elif base.isdigit():
            start = int(base)
            end = start if step == 1 else high
        else:
            raise ValueError(f"invalid field value {part!r}")
        if start < low or end > high or start > end:
            raise ValueError(f"value out of range in {part!r} (allowed {low}-{high})")
        values.update(range(start, end + 1, step))
    return frozenset(values)


@dataclass(frozen=True)
class CronExpr:
    minutes: frozenset[int]
    hours: frozenset[int]
    days: frozenset[int]
    months: frozenset[int]
    weekdays: frozenset[int]


def parse_cron(expression: str) -> CronExpr:
    parts = expression.split()
    if len(parts) != 5:
        raise ValueError(f"expected 5 fields, got {len(parts)}")
    minutes = parse_field(parts[0], 0, 59)
    hours = parse_field(parts[1], 0, 23)
    days = parse_field(parts[2], 1, 31)
    months = parse_field(parts[3], 1, 12)
    weekdays = frozenset(0 if value == 7 else value for value in parse_field(parts[4], 0, 7))
    return CronExpr(minutes, hours, days, months, weekdays)


def matches_day(cron: CronExpr, moment: datetime) -> bool:
    dom_restricted = len(cron.days) != 31
    dow_restricted = len(cron.weekdays) != 7
    dom_ok = moment.day in cron.days
    dow_ok = ((moment.weekday() + 1) % 7) in cron.weekdays
    if dom_restricted and dow_restricted:
        return dom_ok or dow_ok
    if dom_restricted:
        return dom_ok
    if dow_restricted:
        return dow_ok
    return True


def next_run(cron: CronExpr, after: datetime) -> datetime:
    candidate = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    limit = candidate + timedelta(days=366 * 5)
    while candidate <= limit:
        if candidate.month not in cron.months:
            if candidate.month == 12:
                candidate = candidate.replace(year=candidate.year + 1, month=1, day=1, hour=0, minute=0)
            else:
                candidate = candidate.replace(month=candidate.month + 1, day=1, hour=0, minute=0)
            continue
        if not matches_day(cron, candidate):
            candidate = (candidate + timedelta(days=1)).replace(hour=0, minute=0)
            continue
        if candidate.hour not in cron.hours:
            candidate = (candidate + timedelta(hours=1)).replace(minute=0)
            continue
        if candidate.minute not in cron.minutes:
            candidate += timedelta(minutes=1)
            continue
        return candidate
    raise ValueError("cron expression has no matching time within 5 years")


class CronNextTests(unittest.TestCase):
    def next_at(self, expression: str, after: str) -> str:
        return next_run(parse_cron(expression), datetime.fromisoformat(after)).isoformat(timespec="minutes")

    def test_every_fifteen_minutes(self) -> None:
        self.assertEqual(self.next_at("*/15 * * * *", "2026-11-19T10:07"), "2026-11-19T10:15")
        self.assertEqual(self.next_at("*/15 * * * *", "2026-11-19T10:45"), "2026-11-19T11:00")

    def test_weekdays_at_nine(self) -> None:
        self.assertEqual(self.next_at("0 9 * * 1-5", "2026-11-20T10:00"), "2026-11-23T09:00")

    def test_first_day_of_month(self) -> None:
        self.assertEqual(self.next_at("0 0 1 * *", "2026-11-19T12:00"), "2026-12-01T00:00")

    def test_specific_date_and_year_rollover(self) -> None:
        self.assertEqual(self.next_at("30 6 19 11 *", "2026-11-19T06:00"), "2026-11-19T06:30")
        self.assertEqual(self.next_at("30 6 19 11 *", "2026-11-19T06:31"), "2027-11-19T06:30")

    def test_sunday_zero_and_seven_are_equivalent(self) -> None:
        self.assertEqual(self.next_at("0 12 * * 0", "2026-11-19T00:00"), "2026-11-22T12:00")
        self.assertEqual(self.next_at("0 12 * * 7", "2026-11-19T00:00"), "2026-11-22T12:00")

    def test_day_or_weekday_semantics(self) -> None:
        self.assertEqual(self.next_at("0 0 13 * 5", "2026-11-19T00:00"), "2026-11-20T00:00")

    def test_list_and_range_with_step(self) -> None:
        self.assertEqual(self.next_at("5,20-30/5 8 * * *", "2026-11-19T07:59"), "2026-11-19T08:05")
        self.assertEqual(self.next_at("5,20-30/5 8 * * *", "2026-11-19T08:25"), "2026-11-19T08:30")

    def test_invalid_expressions_are_rejected(self) -> None:
        bad = [
            "",
            "* * *",
            "60 * * * *",
            "* 24 * * *",
            "* * 32 * *",
            "* * * 13 *",
            "* * * * 8",
            "*/0 * * * *",
            "5-1 * * * *",
            "abc * * * *",
            "1,,2 * * * *",
        ]
        for expression in bad:
            with self.subTest(expression=expression):
                with self.assertRaises(ValueError):
                    parse_cron(expression)

    def test_impossible_date_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            next_run(parse_cron("0 0 31 2 *"), datetime(2026, 11, 19))

    def test_cli(self) -> None:
        self.assertEqual(main(["*/15 * * * *", "--after", "2026-11-19T10:07"]), 0)
        self.assertEqual(main(["60 * * * *", "--after", "2026-11-19T10:07"]), 2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a 5-field cron expression and preview the next run.")
    parser.add_argument("expression")
    parser.add_argument("--after", default=None, help="ISO local datetime, defaults to now")
    args = parser.parse_args(argv)
    after = datetime.fromisoformat(args.after) if args.after else datetime.now()
    try:
        cron = parse_cron(args.expression)
        result = next_run(cron, after)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(result.isoformat(timespec="minutes"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
~~~

## 工程思考

为什么不用第三方 cron 库？示例的目的是把规则讲清楚：解析成集合、校验范围、逐级推进时间，每一步都能单独测试。实际项目可以用成熟库，但仍建议在配置保存时做一次校验并预览接下来几次执行时间，而不是等调度器报错或任务不触发。

时区是另一个坑：cron 表达式本身不带时区，服务器、容器、数据库的默认时区可能不同。部署时应明确调度器的时区配置，并在文档里写明；示例使用本地时间，接入时可以传入带 `tzinfo` 的 `datetime`，但要注意夏令时切换时“跳过的时间”和“重复的时间”需要额外规则。

`0 0 31 2 *` 这类表达式在多数 cron 实现里不会报错，只是永远不触发。校验器主动搜索 5 年并报错，能把配置错误提前暴露在保存阶段；如果确实需要“每月最后一天”，应使用调度器支持的扩展语法或改成每天检查日期的逻辑。

## 升级方向

可以扩展支持 6 段（秒级）、月份与星期英文缩写、`L`/`#` 等扩展语法，并在解析后输出接下来 N 次执行时间列表用于人工核对。CI 或配置管理里也可以扫描仓库中的 cron 配置，统一做语法校验与预览，避免手写表达式直接上线。

## 参考资料

- [crontab(5) 手册](https://man7.org/linux/man-pages/man5/crontab.5.html)
- [Python datetime](https://docs.python.org/3/library/datetime.html)
- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)
