---
title: "模型和 API 都有退役日期：弃用日历检查"
date: 2027-02-06
category: trends
tags: [trends, deprecation, models, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 模型和 API 都有退役日期：弃用日历检查

## 真实痛点

模型提供方会先宣布弃用（deprecated），再在一个日期后退役（retired）：旧模型名直接调不通，API 版本被移除。项目里往往同时用着好几家的模型，每个模型的日期散落在不同公告里，没人记得住。等到某天线上报 `model_not_found` 才慌忙切换，测试、提示词和计费都可能来不及验证。把用到的模型整理成一份清单，定期算一遍「离退役还有几天」，就能提前一个月安排迁移。

## 核心原理

- **`parse_entries(items)`**：校验每条记录：`model` 与 `provider` 必填；`deprecated_on` 与 `retire_on` 至少有一个，格式为 `YYYY-MM-DD`（用 `date.fromisoformat` 解析，非法抛 `DeprecationError`）；两者都有时 `retire_on` 不能早于 `deprecated_on`；保留可选的 `replacement`（推荐替代模型）。
- **`classify(entry, today, warn_days=30)`**：`today >= retire_on` → `retired`；`retire_on` 在 `warn_days` 天以内（含正好 30 天）→ `retiring_soon`；`today >= deprecated_on` → `deprecated`；否则 `active`。
- **`audit_calendar(items, today, warn_days=30)`**：对每条记录计算状态与 `days_left`（优先按 `retire_on` 算，没有则按 `deprecated_on`），按「retired → retiring_soon → deprecated → active」排序，同状态按 `days_left` 升序、再按模型名排序。
- **`summary(rows)`**：统计各状态数量，方便在日报或 CI 输出里展示。

## 完整可运行代码

保存为 `deprecation_radar.py`，要求 Python 3.11+，只使用标准库。测试覆盖合法条目解析、缺字段报错、非法日期与错误类型报错、`retire_on` 早于 `deprecated_on` 报错、两个日期都缺报错、四种状态分类、正好 30 天的边界、`days_left` 的计算优先级，以及排序与汇总。

~~~bash
python -m unittest -v deprecation_radar
~~~

完整代码如下：

~~~python
"""检查模型与 API 的弃用日历：解析日期、分级状态并按紧急程度排序。"""

from datetime import date


class DeprecationError(ValueError):
    """弃用条目字段缺失或日期格式不合法。"""


def _parse_date(value, field):
    if value is None:
        return None
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise DeprecationError(f"{field} must be YYYY-MM-DD: {value!r}")
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise DeprecationError(f"{field} must be YYYY-MM-DD: {value!r}") from error


def parse_entries(items):
    entries = []
    for item in items:
        model = item.get("model")
        provider = item.get("provider")
        if not model or not provider:
            raise DeprecationError(f"model and provider are required: {item!r}")
        deprecated_on = _parse_date(item.get("deprecated_on"), "deprecated_on")
        retire_on = _parse_date(item.get("retire_on"), "retire_on")
        if deprecated_on is None and retire_on is None:
            raise DeprecationError(f"needs deprecated_on or retire_on: {model}")
        if deprecated_on and retire_on and retire_on < deprecated_on:
            raise DeprecationError(f"retire_on before deprecated_on: {model}")
        entries.append(
            {
                "model": model,
                "provider": provider,
                "deprecated_on": deprecated_on,
                "retire_on": retire_on,
                "replacement": item.get("replacement"),
            }
        )
    return entries


def classify(entry, today, warn_days=30):
    retire_on = entry.get("retire_on")
    deprecated_on = entry.get("deprecated_on")
    if retire_on and today >= retire_on:
        return "retired"
    if retire_on and (retire_on - today).days <= warn_days:
        return "retiring_soon"
    if deprecated_on and today >= deprecated_on:
        return "deprecated"
    return "active"


_ORDER = {"retired": 0, "retiring_soon": 1, "deprecated": 2, "active": 3}


def audit_calendar(items, today, warn_days=30):
    rows = []
    for entry in parse_entries(items):
        status = classify(entry, today, warn_days)
        target = entry.get("retire_on") or entry.get("deprecated_on")
        rows.append(
            {
                "model": entry["model"],
                "provider": entry["provider"],
                "status": status,
                "days_left": (target - today).days,
                "replacement": entry.get("replacement"),
            }
        )
    rows.sort(key=lambda row: (_ORDER[row["status"]], row["days_left"], row["model"]))
    return rows


def summary(rows):
    counts = {"retired": 0, "retiring_soon": 0, "deprecated": 0, "active": 0}
    for row in rows:
        status = row.get("status")
        if status in counts:
            counts[status] += 1
    return counts


if __name__ == "__main__":
    import unittest

    TODAY = date(2027, 2, 6)

    class DeprecationRadarTest(unittest.TestCase):
        def test_parse_valid_entries(self):
            entries = parse_entries(
                [
                    {
                        "model": "old-model",
                        "provider": "openai",
                        "deprecated_on": "2027-01-15",
                        "retire_on": "2027-03-01",
                        "replacement": "new-model",
                    }
                ]
            )
            self.assertEqual(entries[0]["deprecated_on"], date(2027, 1, 15))
            self.assertEqual(entries[0]["retire_on"], date(2027, 3, 1))
            self.assertEqual(entries[0]["replacement"], "new-model")

        def test_parse_rejects_missing_fields(self):
            with self.assertRaises(DeprecationError):
                parse_entries([{"model": "m", "retire_on": "2027-03-01"}])
            with self.assertRaises(DeprecationError):
                parse_entries([{"provider": "p", "retire_on": "2027-03-01"}])

        def test_parse_rejects_bad_date(self):
            with self.assertRaises(DeprecationError):
                parse_entries([{"model": "m", "provider": "p", "retire_on": "2027/03/01"}])
            with self.assertRaises(DeprecationError):
                parse_entries([{"model": "m", "provider": "p", "retire_on": 20270301}])

        def test_parse_rejects_retire_before_deprecated(self):
            with self.assertRaises(DeprecationError):
                parse_entries(
                    [
                        {
                            "model": "m",
                            "provider": "p",
                            "deprecated_on": "2027-03-01",
                            "retire_on": "2027-02-01",
                        }
                    ]
                )

        def test_parse_requires_deprecated_or_retire_date(self):
            with self.assertRaises(DeprecationError):
                parse_entries([{"model": "m", "provider": "p"}])

        def test_classify_retired(self):
            entry = {"retire_on": date(2027, 1, 1), "deprecated_on": date(2026, 12, 1)}
            self.assertEqual(classify(entry, TODAY), "retired")

        def test_classify_retiring_soon(self):
            entry = {"retire_on": date(2027, 2, 20), "deprecated_on": date(2027, 1, 1)}
            self.assertEqual(classify(entry, TODAY), "retiring_soon")

        def test_classify_deprecated(self):
            entry = {"retire_on": date(2027, 6, 1), "deprecated_on": date(2027, 1, 1)}
            self.assertEqual(classify(entry, TODAY), "deprecated")

        def test_classify_active(self):
            entry = {"retire_on": date(2027, 6, 1), "deprecated_on": date(2027, 6, 1)}
            self.assertEqual(classify(entry, TODAY), "active")

        def test_boundary_exactly_warn_days_is_soon(self):
            soon = {"retire_on": date(2027, 3, 8)}
            self.assertEqual((soon["retire_on"] - TODAY).days, 30)
            self.assertEqual(classify(soon, TODAY, warn_days=30), "retiring_soon")
            later = {"retire_on": date(2027, 3, 9)}
            self.assertEqual(classify(later, TODAY, warn_days=30), "active")

        def test_days_left_uses_retire_then_deprecated(self):
            rows = audit_calendar(
                [
                    {"model": "a", "provider": "p", "retire_on": "2027-02-16"},
                    {"model": "b", "provider": "p", "deprecated_on": "2027-02-01"},
                ],
                TODAY,
            )
            by_model = {row["model"]: row for row in rows}
            self.assertEqual(by_model["a"]["days_left"], 10)
            self.assertEqual(by_model["b"]["days_left"], -5)
            self.assertEqual(by_model["b"]["status"], "deprecated")

        def test_audit_calendar_sorts_and_summarizes(self):
            rows = audit_calendar(
                [
                    {"model": "active-one", "provider": "p", "deprecated_on": "2027-06-01"},
                    {"model": "deprecated-one", "provider": "p", "deprecated_on": "2027-01-01", "retire_on": "2027-06-01"},
                    {"model": "soon-later", "provider": "p", "retire_on": "2027-02-28"},
                    {"model": "soon-earlier", "provider": "p", "retire_on": "2027-02-10"},
                    {"model": "retired-one", "provider": "p", "retire_on": "2027-01-01"},
                ],
                TODAY,
            )
            self.assertEqual(
                [row["model"] for row in rows],
                ["retired-one", "soon-earlier", "soon-later", "deprecated-one", "active-one"],
            )
            self.assertEqual(
                summary(rows),
                {"retired": 1, "retiring_soon": 2, "deprecated": 1, "active": 1},
            )

    unittest.main()
~~~

## 工程思考

这份清单应该放进版本库（例如 `models.yaml` 或 JSON），每次新增模型时一起登记 `deprecated_on`、`retire_on` 和 `replacement`；定期跑 `audit_calendar` 并把 `retiring_soon` 与 `retired` 的条目发到告警渠道。`today` 作为参数传入而不是在函数里调用 `date.today()`，测试才能用固定日期验证边界。

日期只精确到天，时区问题不用考虑；但如果提供方公告写的是「某日 00:00 UTC 之后不可用」，最好把 `retire_on` 记成提前一天，避免最后一天踩线。清单里不要只记模型名——`provider` 与 `replacement` 同样重要，迁移时能直接知道去哪家换哪个模型。

## 升级方向

可以加从 YAML/JSON 文件加载清单、按 provider 分组输出、把 `retiring_soon` 接入 CI 告警、计算「建议最晚开始迁移日期」（提前 14 天），以及跟踪 API 版本号而不只是模型名。

## 参考资料

- [Python datetime — date.fromisoformat](https://docs.python.org/3/library/datetime.html)
- [OpenAI: Deprecations](https://platform.openai.com/docs/deprecations)
- [RFC 3339: Date and Time on the Internet](https://www.rfc-editor.org/rfc/rfc3339)
- [Wikipedia: Deprecation](https://en.wikipedia.org/wiki/Deprecation)
