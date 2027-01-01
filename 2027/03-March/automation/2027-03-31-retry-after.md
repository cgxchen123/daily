---
title: "解析 Retry-After：秒数、HTTP 日期与等待上限"
date: 2027-03-31
category: automation
tags: [automation, http, retry, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 解析 Retry-After：秒数、HTTP 日期与等待上限

## 真实痛点

调用 API 被限流（429）或服务暂时不可用（503）时，响应头里可能带 `Retry-After`：有时是秒数 `Retry-After: 120`，有时是 HTTP 日期 `Retry-After: Fri, 01 Jan 2027 00:01:00 GMT`。客户端如果不管它直接重试，可能继续被限流；如果自己写解析只认数字，遇到日期格式就会抛错或当成 0 立即重试。标准库 `email.utils.parsedate_to_datetime` 正好能解析 HTTP 日期，把两种格式统一成「等待多少秒」，并对过去的时间返回 0、非法值返回 `None`。

## 核心原理

- **`parse_retry_after(value, now=None)`**：
  - `None`、空串、纯空白 → 返回 `None`；
  - `text.isdigit()` → 返回 `int(text)`（纯数字秒数，`" 30 "` 先 `strip`）；
  - 其他尝试 `email.utils.parsedate_to_datetime(text)` 解析 HTTP 日期（RFC 5322 格式）；解析失败或返回 `None` → 返回 `None`；
  - 日期没有时区信息时按 UTC 处理；`now` 默认取当前 UTC 时间，传入的 naive `now` 也按 UTC 处理；
  - 计算 `(when - now).total_seconds()` 取整，负数（日期在过去）夹到 0——「已经过了，可以立即重试」。
- 返回值永远是 `int` 或 `None`：调用方可以直接用它做 `sleep` 时长或计算下次重试时间。

## 完整可运行代码

保存为 `retry_after.py`，要求 Python 3.11+，只使用标准库。测试覆盖秒数、0 秒、空白、负数、小数、未来 HTTP 日期、过去日期返回 0、非法字符串、空串、`None`、大秒数、naive `now` 按 UTC 处理，以及返回类型为整数。

~~~bash
python -m unittest -v retry_after
~~~

完整代码如下：

~~~python
"""解析 HTTP Retry-After 头：秒数与 HTTP 日期两种格式。"""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


def parse_retry_after(value, now=None):
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if text.isdigit():
        return int(text)
    try:
        when = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    if when is None:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    if now is None:
        now = datetime.now(timezone.utc)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    delay = int((when - now).total_seconds())
    return max(0, delay)


if __name__ == "__main__":
    import unittest

    NOW = datetime(2027, 1, 1, 0, 0, 0, tzinfo=timezone.utc)

    class RetryAfterTest(unittest.TestCase):
        def test_seconds_value(self):
            self.assertEqual(parse_retry_after("120"), 120)

        def test_zero_seconds(self):
            self.assertEqual(parse_retry_after("0"), 0)

        def test_whitespace_trimmed(self):
            self.assertEqual(parse_retry_after(" 30 "), 30)

        def test_negative_value_returns_none(self):
            self.assertIsNone(parse_retry_after("-5"))

        def test_decimal_value_returns_none(self):
            self.assertIsNone(parse_retry_after("1.5"))

        def test_http_date_in_future(self):
            self.assertEqual(parse_retry_after("Fri, 01 Jan 2027 00:01:00 GMT", now=NOW), 60)

        def test_http_date_in_past_returns_zero(self):
            self.assertEqual(parse_retry_after("Thu, 31 Dec 2026 23:59:00 GMT", now=NOW), 0)

        def test_invalid_string_returns_none(self):
            self.assertIsNone(parse_retry_after("not a date"))

        def test_empty_string_returns_none(self):
            self.assertIsNone(parse_retry_after(""))

        def test_none_returns_none(self):
            self.assertIsNone(parse_retry_after(None))

        def test_large_seconds(self):
            self.assertEqual(parse_retry_after("86400"), 86400)

        def test_naive_now_treated_as_utc(self):
            naive = datetime(2027, 1, 1, 0, 0, 0)
            self.assertEqual(parse_retry_after("Fri, 01 Jan 2027 00:01:00 GMT", now=naive), 60)

        def test_returns_integer(self):
            self.assertIsInstance(parse_retry_after("5"), int)
            self.assertIsInstance(parse_retry_after("Fri, 01 Jan 2027 00:01:00 GMT", now=NOW), int)

    unittest.main()
~~~

## 工程思考

`Retry-After` 在 RFC 9110 里定义：可以是 `delay-seconds`（非负整数）或 `HTTP-date`。真实客户端还应该给等待时间设上限（比如最多 60 秒），避免服务端返回 `Retry-After: 86400` 把线程卡死一天——上限与「超过上限就放弃重试」是业务策略，放在解析函数之外更清晰。`parsedate_to_datetime` 对 RFC 850、asctime 等老格式也兼容（HTTP-date 允许三种格式），比手写 `strptime` 稳。

与指数退避的关系：如果响应带了 `Retry-After`，应该以它为准（或取 `max(retry_after, backoff)`）；没带时才用退避计算。解析失败返回 `None` 而不是抛异常，让调用方自然回退到退避逻辑——解析器的职责是「尽量给出答案」，不是替调用方做决策。

## 升级方向

可以加上限裁剪、与指数退避组合的 `retry_delay`、解析 `X-RateLimit-Reset` 之类的厂商头、支持 `datetime` 时区边界测试，以及接入 HTTP 客户端重试中间件。

## 参考资料

- [RFC 9110: HTTP Semantics — Retry-After](https://www.rfc-editor.org/rfc/rfc9110#field.retry-after)
- [MDN: Retry-After header](https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Retry-After)
- [Python email.utils: parsedate_to_datetime](https://docs.python.org/3/library/email.utils.html#email.utils.parsedate_to_datetime)
- [Python datetime — Basic date and time types](https://docs.python.org/3/library/datetime.html)
