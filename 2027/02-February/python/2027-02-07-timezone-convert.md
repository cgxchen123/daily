---
title: "别再手工加 8 小时：用 zoneinfo 处理时区与夏令时"
date: 2027-02-07
category: python
tags: [python, timezone, zoneinfo, dst]
difficulty: intermediate
reading_time: 8
python_version: "3.9+"
dependencies: [tzdata]
series: "Daily-Tech-Share"
---

# 别再手工加 8 小时：用 zoneinfo 处理时区与夏令时

## 真实痛点

「北京时间就是 UTC 加 8 小时」在只涉及中国时成立，一旦要显示纽约用户的本地时间就崩了：纽约冬天是 UTC-5，夏天是 UTC-4，差一小时。手写 `timedelta(hours=-5)` 会在三月的第二个周日悄悄错一小时；更隐蔽的是夏令时切换当天，本地时间 `02:30` 根本不存在（被跳过），`01:30` 却出现两次（回拨），`datetime.replace` 不会告诉你。Python 3.9 起标准库自带 `zoneinfo`，可以直接使用 IANA 时区数据库处理这些边界。

## 核心原理

- **`attach(local_dt, tz_name, fold=0)`**：naive 时间用 `replace(tzinfo=ZoneInfo(tz_name), fold=fold)` 本地化；已带时区的时间用 `astimezone` 转到目标时区。`fold` 用来区分回拨当天重复出现的两次本地时间（0 为第一次，1 为第二次）。
- **`convert(local_dt, from_tz, to_tz, fold=0)`**：先按 `from_tz` 本地化，再 `astimezone` 到 `to_tz`。
- **`is_nonexistent(local_dt, tz_name)`**：把本地时间当作该时区时间转成 UTC 再转回来，如果回来的时间与原来不同，说明这个本地时间在春季拨快时被跳过了。
- **`is_ambiguous(local_dt, tz_name)`**：分别用 `fold=0` 与 `fold=1` 转成 UTC，结果不同说明这个本地时间在秋季回拨时出现了两次。
- **`format_in_tz(aware_dt, tz_name)`**：转目标时区后用 `%Z` 输出时区缩写（`EST`/`EDT`/`CST`）。

## 完整可运行代码

保存为 `timezone_convert.py`，要求 Python 3.9+，只使用标准库（Windows 上没有系统时区数据库，需要 `pip install tzdata`）。测试覆盖夏季与冬季转换、aware 输入、春季不存在时间（含前后小时的反例）、秋季重复时间、`fold` 区分两次 `01:30`、无夏令时的上海、时区缩写格式化、跨日期变更线，以及无效时区名报错。

~~~bash
python -m unittest -v timezone_convert
~~~

完整代码如下：

~~~python
"""用 zoneinfo 做时区转换，并识别夏令时切换造成的不存在与重复本地时间。"""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo


def attach(local_dt, tz_name, fold=0):
    tz = ZoneInfo(tz_name)
    if local_dt.tzinfo is None:
        return local_dt.replace(tzinfo=tz, fold=fold)
    return local_dt.astimezone(tz)


def convert(local_dt, from_tz, to_tz, fold=0):
    return attach(local_dt, from_tz, fold=fold).astimezone(ZoneInfo(to_tz))


def is_ambiguous(local_dt, tz_name):
    tz = ZoneInfo(tz_name)
    first = local_dt.replace(tzinfo=tz, fold=0).astimezone(timezone.utc)
    second = local_dt.replace(tzinfo=tz, fold=1).astimezone(timezone.utc)
    return first != second


def is_nonexistent(local_dt, tz_name):
    tz = ZoneInfo(tz_name)
    aware = local_dt.replace(tzinfo=tz)
    roundtrip = aware.astimezone(timezone.utc).astimezone(tz)
    return roundtrip.replace(tzinfo=None) != local_dt


def format_in_tz(aware_dt, tz_name):
    return aware_dt.astimezone(ZoneInfo(tz_name)).strftime("%Y-%m-%d %H:%M %Z")


if __name__ == "__main__":
    import unittest
    from datetime import timedelta
    from zoneinfo import ZoneInfoNotFoundError

    class TimezoneConvertTest(unittest.TestCase):
        def test_convert_shanghai_to_new_york_summer(self):
            result = convert(datetime(2027, 7, 1, 20, 0), "Asia/Shanghai", "America/New_York")
            self.assertEqual((result.year, result.month, result.day, result.hour), (2027, 7, 1, 8))
            self.assertEqual(result.utcoffset(), timedelta(hours=-4))
            self.assertEqual(result.tzinfo.key, "America/New_York")

        def test_convert_aware_input(self):
            aware = datetime(2027, 7, 1, 12, 0, tzinfo=timezone.utc)
            result = convert(aware, "Asia/Shanghai", "Europe/Berlin")
            self.assertEqual(result.hour, 14)
            self.assertEqual(result.utcoffset(), timedelta(hours=2))

        def test_convert_winter_offset(self):
            result = convert(datetime(2027, 1, 1, 20, 0), "Asia/Shanghai", "America/New_York")
            self.assertEqual((result.month, result.day, result.hour), (1, 1, 7))
            self.assertEqual(result.utcoffset(), timedelta(hours=-5))

        def test_is_nonexistent_spring_forward(self):
            self.assertTrue(is_nonexistent(datetime(2027, 3, 14, 2, 30), "America/New_York"))
            self.assertFalse(is_nonexistent(datetime(2027, 3, 14, 1, 30), "America/New_York"))
            self.assertFalse(is_nonexistent(datetime(2027, 3, 14, 3, 30), "America/New_York"))

        def test_is_ambiguous_fall_back(self):
            self.assertTrue(is_ambiguous(datetime(2027, 11, 7, 1, 30), "America/New_York"))
            self.assertFalse(is_ambiguous(datetime(2027, 11, 7, 0, 30), "America/New_York"))
            self.assertFalse(is_ambiguous(datetime(2027, 11, 7, 2, 30), "America/New_York"))

        def test_fold_distinguishes_ambiguous_times(self):
            local = datetime(2027, 11, 7, 1, 30)
            first = convert(local, "America/New_York", "Asia/Shanghai", fold=0)
            second = convert(local, "America/New_York", "Asia/Shanghai", fold=1)
            self.assertEqual((first.hour, first.minute), (13, 30))
            self.assertEqual((second.hour, second.minute), (14, 30))

        def test_shanghai_has_no_dst(self):
            self.assertFalse(is_nonexistent(datetime(2027, 3, 14, 2, 30), "Asia/Shanghai"))
            self.assertFalse(is_ambiguous(datetime(2027, 11, 7, 1, 30), "Asia/Shanghai"))

        def test_format_in_tz(self):
            winter = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)
            summer = datetime(2027, 7, 1, 12, 0, tzinfo=timezone.utc)
            self.assertEqual(format_in_tz(winter, "America/New_York"), "2027-01-01 07:00 EST")
            self.assertEqual(format_in_tz(summer, "America/New_York"), "2027-07-01 08:00 EDT")
            self.assertEqual(format_in_tz(winter, "Asia/Shanghai"), "2027-01-01 20:00 CST")

        def test_convert_across_date_line(self):
            result = convert(datetime(2027, 2, 7, 1, 0), "Asia/Tokyo", "America/Los_Angeles")
            self.assertEqual((result.month, result.day, result.hour), (2, 6, 8))

        def test_attach_rejects_invalid_tz(self):
            with self.assertRaises(ZoneInfoNotFoundError):
                attach(datetime(2027, 1, 1, 0, 0), "Not/AZone")

    unittest.main()
~~~

## 工程思考

存储时间统一用 UTC（数据库里存 `TIMESTAMP WITH TIME ZONE` 或 UTC 时间戳），只在展示和解析用户输入时转本地时区——这样夏令时问题只出现在边界上。解析用户输入的本地时间时，先调用 `is_nonexistent` 与 `is_ambiguous`：不存在的时间要提示用户重新输入，重复的时间要问清楚是第一次还是第二次（例如会议预约落在回拨当天）。

`zoneinfo` 依赖系统时区数据库，Linux 容器里要装 `tzdata` 系统包，Windows 要装 `tzdata` PyPI 包；容器镜像里时区数据库可能过期，基础镜像要定期更新。`%Z` 输出的是缩写（`CST` 在中国标准时间和美国中部时间里有歧义），给用户看时最好同时显示 `UTC+08:00` 这样的偏移量。

## 升级方向

可以加解析用户输入的 ISO 8601 字符串、输出带偏移量的格式（`%z`）、计算两个时区的会议重叠时间窗口，以及从环境变量读取默认时区。

## 参考资料

- [Python zoneinfo](https://docs.python.org/3/library/zoneinfo.html)
- [Python datetime](https://docs.python.org/3/library/datetime.html)
- [PEP 615: Support for the IANA Time Zone Database in the Standard Library](https://peps.python.org/pep-0615/)
- [IANA Time Zone Database](https://www.iana.org/time-zones)
- [PyPI: tzdata](https://pypi.org/project/tzdata/)
