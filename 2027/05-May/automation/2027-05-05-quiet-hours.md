---
title: "半夜别给用户发通知：安静时段与维护窗口判断"
date: 2027-05-05
category: automation
tags: [automation, scheduling, quiet-hours, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 半夜别给用户发通知：安静时段与维护窗口判断

## 真实痛点

告警机器人、日报推送、备份任务都需要遵守「安静时段」：晚上 10 点到早上 7 点别打扰用户，或者反过来只在维护窗口里执行清理。这个判断看似简单，写起来全是坑：窗口经常跨午夜（`22:00–07:00`），不能直接用 `start <= now < end`；`09:00` 与 `9:30` 两种写法都要认；还要算出「下一次可以执行的时间」给调度器用。本文实现一组纯函数，把安静时段判断与下一次活跃时间算清楚。

## 核心原理

- **`parse_hhmm(text)`**：把 `"HH:MM"`（也接受 `"H:MM"`）解析成 `datetime.time`；格式不对、小时超过 23 或分钟超过 59、非字符串都抛 `QuietHoursError`。
- **`in_quiet_hours(now, start, end)`**：
  - `start == end` 视为空窗口，永远返回 `False`；
  - 同日窗口（`start < end`）：`start <= now < end`（含起点不含终点）；
  - 跨午夜窗口（`start > end`）：`now >= start or now < end`；
  - `now` 带时区时先去掉 `tzinfo` 再比较，避免 naive 与 aware 比较报错。
- **`next_active_time(now, start, end)`**：不在窗口内返回 `now`；在窗口内返回窗口结束时间 `end`（跨午夜时即次日早晨那个时刻）。
- **`next_active_datetime(now, start, end)`**：不在窗口内原样返回 `now` 对象；在窗口内把日期改到 `end` 的时:分（秒与微秒归零），若该时刻不晚于 `now` 就加一天——跨午夜、跨年（`timedelta` 自动进位）都能算对。

## 完整可运行代码

保存为 `quiet_hours.py`，要求 Python 3.11+，只使用标准库。测试覆盖 `parse_hhmm` 正常与非法输入（越界、非数字、多段、空串、非字符串）、同日窗口含起点不含终点、跨午夜窗口、起止相等为空窗口、窗口内与窗口外的 `next_active_time`、同日与跨午夜（次日 / 当天早晨）的 `next_active_datetime`、窗口外返回同一对象、带秒边界、恰好等于结束时刻视为活跃、带时区时间不崩溃、跨年进位，以及非法窗口字符串报错。

~~~bash
python -m unittest -v quiet_hours
~~~

完整代码如下：

~~~python
"""Check quiet hours and compute the next active time."""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone


class QuietHoursError(ValueError):
    pass


def parse_hhmm(text: str) -> time:
    if not isinstance(text, str):
        raise QuietHoursError(f"expected HH:MM, got {text!r}")
    parts = text.split(":")
    if len(parts) != 2 or not all(part.isdigit() for part in parts):
        raise QuietHoursError(f"expected HH:MM, got {text!r}")
    hours, minutes = int(parts[0]), int(parts[1])
    if hours > 23 or minutes > 59:
        raise QuietHoursError(f"time out of range: {text!r}")
    return time(hours, minutes)


def in_quiet_hours(now: time, start: str, end: str) -> bool:
    start_time = parse_hhmm(start)
    end_time = parse_hhmm(end)
    if start_time == end_time:
        return False
    current = now.replace(tzinfo=None)
    if start_time < end_time:
        return start_time <= current < end_time
    return current >= start_time or current < end_time


def next_active_time(now: time, start: str, end: str) -> time:
    if not in_quiet_hours(now, start, end):
        return now
    return parse_hhmm(end)


def next_active_datetime(now: datetime, start: str, end: str) -> datetime:
    if not in_quiet_hours(now.time(), start, end):
        return now
    end_time = parse_hhmm(end)
    candidate = now.replace(
        hour=end_time.hour, minute=end_time.minute, second=0, microsecond=0
    )
    if candidate <= now:
        candidate += timedelta(days=1)
    return candidate


if __name__ == "__main__":
    import unittest

    class QuietHoursTests(unittest.TestCase):
        def test_parse_hhmm_valid(self):
            self.assertEqual(parse_hhmm("22:30"), time(22, 30))
            self.assertEqual(parse_hhmm("00:00"), time(0, 0))
            self.assertEqual(parse_hhmm("23:59"), time(23, 59))

        def test_parse_hhmm_accepts_single_digit_hour(self):
            self.assertEqual(parse_hhmm("9:30"), time(9, 30))

        def test_parse_hhmm_invalid(self):
            for bad in ("25:00", "22:60", "abc", "22-30", "22:30:00", "", "12:"):
                with self.assertRaises(QuietHoursError, msg=bad):
                    parse_hhmm(bad)

        def test_parse_hhmm_non_string(self):
            with self.assertRaises(QuietHoursError):
                parse_hhmm(1230)

        def test_same_day_window(self):
            self.assertTrue(in_quiet_hours(time(10, 0), "09:00", "17:00"))
            self.assertTrue(in_quiet_hours(time(9, 0), "09:00", "17:00"))
            self.assertFalse(in_quiet_hours(time(17, 0), "09:00", "17:00"))
            self.assertFalse(in_quiet_hours(time(8, 59), "09:00", "17:00"))

        def test_overnight_window(self):
            self.assertTrue(in_quiet_hours(time(23, 0), "22:00", "07:00"))
            self.assertTrue(in_quiet_hours(time(22, 0), "22:00", "07:00"))
            self.assertTrue(in_quiet_hours(time(2, 0), "22:00", "07:00"))
            self.assertTrue(in_quiet_hours(time(6, 59), "22:00", "07:00"))
            self.assertFalse(in_quiet_hours(time(7, 0), "22:00", "07:00"))
            self.assertFalse(in_quiet_hours(time(12, 0), "22:00", "07:00"))

        def test_equal_start_and_end_is_empty_window(self):
            self.assertFalse(in_quiet_hours(time(0, 0), "00:00", "00:00"))
            self.assertFalse(in_quiet_hours(time(12, 0), "08:00", "08:00"))

        def test_next_active_time_inside_window(self):
            self.assertEqual(next_active_time(time(23, 30), "22:00", "07:00"), time(7, 0))
            self.assertEqual(next_active_time(time(10, 0), "09:00", "17:00"), time(17, 0))

        def test_next_active_time_outside_window(self):
            self.assertEqual(next_active_time(time(12, 0), "22:00", "07:00"), time(12, 0))

        def test_next_active_datetime_same_day(self):
            now = datetime(2027, 5, 5, 10, 0)
            self.assertEqual(next_active_datetime(now, "09:00", "17:00"), datetime(2027, 5, 5, 17, 0))

        def test_next_active_datetime_overnight_rolls_to_next_day(self):
            now = datetime(2027, 5, 5, 23, 30)
            self.assertEqual(next_active_datetime(now, "22:00", "07:00"), datetime(2027, 5, 6, 7, 0))

        def test_next_active_datetime_overnight_early_morning_stays_same_day(self):
            now = datetime(2027, 5, 5, 2, 0)
            self.assertEqual(next_active_datetime(now, "22:00", "07:00"), datetime(2027, 5, 5, 7, 0))

        def test_next_active_datetime_outside_window_returns_same_object(self):
            now = datetime(2027, 5, 5, 12, 0)
            self.assertIs(next_active_datetime(now, "22:00", "07:00"), now)

        def test_next_active_datetime_with_seconds(self):
            now = datetime(2027, 5, 5, 6, 59, 59)
            self.assertEqual(next_active_datetime(now, "22:00", "07:00"), datetime(2027, 5, 5, 7, 0))

        def test_next_active_datetime_exact_boundary_is_active(self):
            now = datetime(2027, 5, 5, 7, 0, 0)
            self.assertIs(next_active_datetime(now, "22:00", "07:00"), now)

        def test_timezone_aware_time_does_not_crash(self):
            aware = time(23, 0, tzinfo=timezone.utc)
            self.assertTrue(in_quiet_hours(aware, "22:00", "07:00"))

        def test_year_boundary(self):
            now = datetime(2027, 12, 31, 23, 30)
            self.assertEqual(next_active_datetime(now, "22:00", "07:00"), datetime(2028, 1, 1, 7, 0))

        def test_invalid_window_raises(self):
            with self.assertRaises(QuietHoursError):
                in_quiet_hours(time(12, 0), "25:00", "07:00")

    unittest.main()
~~~

## 工程思考

为什么用 `start <= now < end` 而不是 `<= end`？因为 `07:00` 整点应该算「已经可以发通知」了，否则 07:00:00 到 07:00:59 还会被当成安静时段。同理 `22:00` 整点进入安静时段。`start == end` 定为空窗口而不是全天：配置里误填成相同值时，宁可「不静默」也不要「永远静默导致告警全丢」。

跨午夜窗口的 `next_active_datetime` 需要小心：如果现在是凌晨 2 点、窗口是 22:00–07:00，结束时刻 07:00 在今天，比 `now` 晚，所以是**当天** 07:00；如果现在是 23:30，今天 07:00 已经过去，才加一天到明天 07:00。调度器可以拿这个时间算 `sleep` 秒数，或者把任务排到下一个活跃时刻。时区方面本函数只做本地时间判断，跨时区用户的通知应按各自时区分别计算。

## 升级方向

可以支持按星期几配置不同窗口（工作日/周末）、多段安静时段合并、按用户时区转换、把窗口配置写进 YAML/JSON 并校验，以及输出「距离下次活跃还有多久」的时长函数。

## 参考资料

- [Python datetime — time objects](https://docs.python.org/3/library/datetime.html#time-objects)
- [Python datetime — Basic date and time types](https://docs.python.org/3/library/datetime.html)
- [Python unittest — Unit testing framework](https://docs.python.org/3/library/unittest.html)
