---
title: "cron 表达式解析：算出下一次运行时间"
date: 2027-03-05
category: automation
tags: [automation, cron, scheduling, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# cron 表达式解析：算出下一次运行时间

## 真实痛点

定时任务写好了 cron 表达式，却说不清它下一次到底什么时候跑：`0 9 * * 1-5` 是不是只在工作日？`*/15` 和 `15/15` 有什么区别？`0 0 29 2 *` 要等到哪一年？手算容易错，线上排错时又没法直接问 crontab。写一个解析器：把 5 字段 cron 展开成集合，再实现「下一个匹配时间」的计算——支持列表、范围、步长、闰年，以及 Vixie cron 的「日与周同时限制时取并集」语义。

## 核心原理

- **`_parse_field(field, low, high)`**：解析单个字段。支持 `*`、列表 `a,b`、范围 `a-b`、步长 `*/n` 与 `a/n`（从 a 开始到上限每 n 取一个）；数值越界、步长为 0、空段、非法范围都抛 `CronError`。
- **`parse_cron(expression)`**：要求正好 5 个字段（分、时、日、月、周），周字段允许 `0-7` 并把 `7` 映射回周日 `0`；同时记录 `day_any` / `weekday_any`，用于判断是否写了 `*`。
- **`_day_matches(spec, current)`**：模拟 Vixie cron 的日匹配——日和星期都写成 `*` 时恒真；只有星期受限看星期；只有日受限看日；两者都受限时取「或」（`0 0 15 * 1` 表示每月 15 日**或**每个周一）。
- **`next_run(cron, after)`**：从 `after` 的下一分钟开始，按「月 → 日 → 小时 → 分钟」逐级跳过不匹配的时间：月份不匹配直接跳到下月 1 日零点；日不匹配跳到次日零点；小时不匹配跳到下一小时整点；分钟不匹配取当前小时内下一个匹配分钟，没有就跳到下一小时。最多向后找 8 年，找不到（如 2 月 31 日）返回 `None`。

## 完整可运行代码

保存为 `cron_next_run.py`，要求 Python 3.11+，只使用标准库。测试覆盖 `* * * * *` 展开、列表/范围/步长、非法表达式、周字段 `7` 映射到周日、下一分钟、`*/15` 步长、工作日早上、每月 1 日、闰年 2 月 29 日、日与周的或语义、跨年，以及永不匹配返回 `None`。

~~~bash
python -m unittest -v cron_next_run
~~~

完整代码如下：

~~~python
"""解析 5 字段 cron 表达式并计算下一次运行时间。"""

from datetime import datetime, timedelta


class CronError(ValueError):
    """cron 表达式不合法。"""


def _parse_field(field, low, high):
    values = set()
    for part in field.split(","):
        part = part.strip()
        if not part:
            raise CronError(f"empty segment in {field!r}")
        step = 1
        base = part
        if "/" in part:
            base, step_text = part.split("/", 1)
            if not step_text.isdigit() or int(step_text) == 0:
                raise CronError(f"invalid step in {field!r}")
            step = int(step_text)
        if base == "*":
            start, end = low, high
        elif "-" in base:
            start_text, end_text = base.split("-", 1)
            if not (start_text.isdigit() and end_text.isdigit()):
                raise CronError(f"invalid range in {field!r}")
            start, end = int(start_text), int(end_text)
        elif base.isdigit():
            start = int(base)
            end = high if step != 1 else start
        else:
            raise CronError(f"invalid value in {field!r}")
        if start < low or end > high or start > end:
            raise CronError(f"value out of range in {field!r}")
        values.update(range(start, end + 1, step))
    return values


def parse_cron(expression):
    fields = expression.split()
    if len(fields) != 5:
        raise CronError(f"expected 5 fields, got {len(fields)}")
    minute, hour, day, month, weekday = fields
    weekdays = _parse_field(weekday, 0, 7)
    if 7 in weekdays:
        weekdays.discard(7)
        weekdays.add(0)
    return {
        "minute": _parse_field(minute, 0, 59),
        "hour": _parse_field(hour, 0, 23),
        "day": _parse_field(day, 1, 31),
        "month": _parse_field(month, 1, 12),
        "weekday": weekdays,
        "day_any": day == "*",
        "weekday_any": weekday == "*",
    }


def _day_matches(spec, current):
    dom = current.day in spec["day"]
    dow = (current.weekday() + 1) % 7 in spec["weekday"]
    if spec["day_any"] and spec["weekday_any"]:
        return True
    if spec["day_any"]:
        return dow
    if spec["weekday_any"]:
        return dom
    return dom or dow


def next_run(cron, after):
    spec = parse_cron(cron) if isinstance(cron, str) else cron
    current = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    limit = current + timedelta(days=366 * 8)
    while current <= limit:
        if current.month not in spec["month"]:
            current = (current.replace(day=1, hour=0, minute=0) + timedelta(days=32)).replace(day=1)
            continue
        if not _day_matches(spec, current):
            current = (current + timedelta(days=1)).replace(hour=0, minute=0)
            continue
        if current.hour not in spec["hour"]:
            current = (current + timedelta(hours=1)).replace(minute=0)
            continue
        if current.minute not in spec["minute"]:
            later = [minute for minute in sorted(spec["minute"]) if minute > current.minute]
            if later:
                return current.replace(minute=later[0])
            current = (current + timedelta(hours=1)).replace(minute=0)
            continue
        return current
    return None


if __name__ == "__main__":
    import unittest

    class CronNextRunTest(unittest.TestCase):
        def test_parse_star(self):
            spec = parse_cron("* * * * *")
            self.assertEqual(len(spec["minute"]), 60)
            self.assertEqual(len(spec["hour"]), 24)
            self.assertTrue(spec["day_any"])
            self.assertTrue(spec["weekday_any"])

        def test_parse_lists_ranges_steps(self):
            spec = parse_cron("*/15 9-17 * * 1-5")
            self.assertEqual(sorted(spec["minute"]), [0, 15, 30, 45])
            self.assertEqual(sorted(spec["hour"]), list(range(9, 18)))
            self.assertEqual(sorted(spec["weekday"]), [1, 2, 3, 4, 5])
            self.assertFalse(spec["weekday_any"])

        def test_parse_rejects_bad_expressions(self):
            for bad in ("* * * *", "60 * * * *", "*/0 * * * *", "* * * * 8", "* * , * *"):
                with self.assertRaises(CronError):
                    parse_cron(bad)

        def test_weekday_seven_maps_to_sunday(self):
            self.assertEqual(parse_cron("0 0 * * 7")["weekday"], {0})

        def test_next_minute(self):
            self.assertEqual(next_run("* * * * *", datetime(2027, 3, 5, 10, 30, 45)), datetime(2027, 3, 5, 10, 31))

        def test_next_step_minute(self):
            self.assertEqual(next_run("*/15 * * * *", datetime(2027, 3, 5, 10, 31)), datetime(2027, 3, 5, 10, 45))

        def test_next_weekday_morning(self):
            self.assertEqual(next_run("0 9 * * 1-5", datetime(2027, 3, 5, 10, 0)), datetime(2027, 3, 8, 9, 0))

        def test_next_first_of_month(self):
            self.assertEqual(next_run("0 0 1 * *", datetime(2027, 3, 5)), datetime(2027, 4, 1, 0, 0))

        def test_next_leap_day(self):
            self.assertEqual(next_run("0 0 29 2 *", datetime(2027, 3, 5)), datetime(2028, 2, 29, 0, 0))

        def test_day_or_weekday_semantics(self):
            self.assertEqual(next_run("0 0 15 * 1", datetime(2027, 3, 5)), datetime(2027, 3, 8, 0, 0))

        def test_next_year(self):
            self.assertEqual(next_run("0 0 1 1 *", datetime(2027, 3, 5)), datetime(2028, 1, 1, 0, 0))

        def test_impossible_date_returns_none(self):
            self.assertIsNone(next_run("0 0 31 2 *", datetime(2027, 3, 5)))

    unittest.main()
~~~

## 工程思考

`next_run` 只处理本地时间，不带时区与夏令时——生产里跨时区调度应该用带时区的 `datetime` 或在调用方换算。另一个细节是 `day` 与 `weekday` 都受限时的「或」语义，这是 Vixie cron 的行为，不同实现（如 systemd timer、部分云厂商）可能不同，移植表达式前要确认目标平台的规则。步长写法 `5/10` 在标准 cron 里表示「从 5 开始到字段上限」，等价于 `5-59/10`，不是「5 的倍数」。

性能上，按天跳过让 8 年的搜索也只需要几千次迭代；如果要做「列出未来 N 次运行时间」，循环调用 `next_run` 即可，注意把上次结果作为 `after`。

## 升级方向

可以支持 6 字段（带秒）、`@daily` 等别名、时区与夏令时处理、列出未来 N 次运行时间、检查表达式是否永不触发（如 2 月 31 日）。

## 参考资料

- [crontab(5) — Linux manual page](https://man7.org/linux/man-pages/man5/crontab.5.html)
- [Cron — Wikipedia](https://en.wikipedia.org/wiki/Cron)
- [Python datetime — Basic date and time types](https://docs.python.org/3/library/datetime.html)
- [Vixie cron source (cronie)](https://github.com/cronie-crond/cronie)
