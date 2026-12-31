---
title: "提示词缓存别假设命中：从 usage 字段统计缓存命中率与节省"
date: 2026-11-23
category: trends
tags: [trends, prompt-caching, cost, llm-usage, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 提示词缓存别假设命中：从 usage 字段统计缓存命中率与节省

> 补档说明：本文归档日期为 2026-11-23；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

很多模型接口提供提示词缓存（prompt caching）：相同的系统提示词、长文档前缀可以复用，缓存读取的 token 价格远低于普通输入。但开启缓存不等于省钱——如果每次请求在开头插入当前时间、用户 ID 或随机排序的工具列表，前缀每次都变，缓存永远不命中，反而可能因为缓存写入产生额外开销。

更麻烦的是不同厂商的 usage 字段语义不同：OpenAI 的 `prompt_tokens_details.cached_tokens` 是 `prompt_tokens` 的一部分；Anthropic 则把 `cache_read_input_tokens` 与 `cache_creation_input_tokens` 单独列出。直接拿这些字段相加，不是重复计算就是漏算，算出来的命中率和成本都不对。

## 核心原理

先把不同厂商的 usage 归一化成同一个结构：`input_tokens`（未命中缓存的输入）、`cached_input_tokens`（缓存读取）、`cache_write_tokens`（缓存写入）、`output_tokens`。

- **OpenAI 风格**：`prompt_tokens` 包含 `prompt_tokens_details.cached_tokens`，所以 `input_tokens = prompt_tokens - cached_tokens`。
- **Anthropic 风格**：`input_tokens` 本身就是未缓存的输入，`cache_read_input_tokens` 与 `cache_creation_input_tokens` 直接作为缓存读取与写入。
- **命中率**：`cached_input_tokens / (input_tokens + cached_input_tokens)`，总输入为 0 时返回 0。
- **成本**：分别按输入、缓存读取、输出单价计算；缓存写入按输入单价计（不同厂商可能有倍率，可以在价格配置里调整）；金额用 `Decimal` 避免浮点误差。
- **节省**：`cached_input_tokens × (输入单价 − 缓存读取单价)`，即相对全部按普通输入计费少花的钱。

## 完整可运行代码

保存为 `cache_usage.py`，要求 Python 3.11+，只使用标准库。直接运行会演示两次请求的解析与汇总；测试覆盖两种厂商格式、缺失字段、非法输入、命中率、成本与节省计算。

~~~bash
python cache_usage.py
python -m unittest -v cache_usage
~~~

完整代码如下：

~~~python
from __future__ import annotations

import unittest
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    cached_input_tokens: int
    cache_write_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class Prices:
    input_per_million: Decimal
    output_per_million: Decimal
    cached_input_per_million: Decimal


@dataclass(frozen=True)
class Report:
    requests: int
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    hit_rate: float
    cost: Decimal
    saved: Decimal


def _int_field(data: dict[str, Any], key: str) -> int:
    value = data.get(key, 0)
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{key} must be a non-negative integer")
    return value


def parse_usage(payload: dict[str, Any]) -> Usage:
    if "prompt_tokens" in payload or "completion_tokens" in payload:
        prompt = _int_field(payload, "prompt_tokens")
        output = _int_field(payload, "completion_tokens")
        details = payload.get("prompt_tokens_details", {})
        if details is None:
            details = {}
        if not isinstance(details, dict):
            raise ValueError("prompt_tokens_details must be an object")
        cached = _int_field(details, "cached_tokens")
        if cached > prompt:
            raise ValueError("cached_tokens cannot exceed prompt_tokens")
        return Usage(prompt - cached, cached, 0, output)
    if "input_tokens" in payload or "output_tokens" in payload:
        return Usage(
            _int_field(payload, "input_tokens"),
            _int_field(payload, "cache_read_input_tokens"),
            _int_field(payload, "cache_creation_input_tokens"),
            _int_field(payload, "output_tokens"),
        )
    raise ValueError("unrecognized usage payload")


def hit_rate(usage: Usage) -> float:
    total = usage.input_tokens + usage.cached_input_tokens
    if total == 0:
        return 0.0
    return usage.cached_input_tokens / total


def estimate_cost(usage: Usage, prices: Prices) -> tuple[Decimal, Decimal]:
    normal = Decimal(usage.input_tokens) * prices.input_per_million / MILLION
    cached = Decimal(usage.cached_input_tokens) * prices.cached_input_per_million / MILLION
    writes = Decimal(usage.cache_write_tokens) * prices.input_per_million / MILLION
    output = Decimal(usage.output_tokens) * prices.output_per_million / MILLION
    cost = normal + cached + writes + output
    saved = Decimal(usage.cached_input_tokens) * (prices.input_per_million - prices.cached_input_per_million) / MILLION
    return cost, saved


def summarize(usages: list[Usage], prices: Prices) -> Report:
    total_input = sum(usage.input_tokens for usage in usages)
    total_cached = sum(usage.cached_input_tokens for usage in usages)
    total_output = sum(usage.output_tokens for usage in usages)
    total_cost = Decimal(0)
    total_saved = Decimal(0)
    for usage in usages:
        cost, saved = estimate_cost(usage, prices)
        total_cost += cost
        total_saved += saved
    combined = Usage(total_input, total_cached, 0, total_output)
    return Report(
        requests=len(usages),
        input_tokens=total_input,
        cached_input_tokens=total_cached,
        output_tokens=total_output,
        hit_rate=hit_rate(combined),
        cost=total_cost,
        saved=total_saved,
    )


class CacheUsageTests(unittest.TestCase):
    PRICES = Prices(Decimal("2"), Decimal("8"), Decimal("0.5"))

    def test_parse_openai_style(self) -> None:
        usage = parse_usage({
            "prompt_tokens": 1000,
            "completion_tokens": 200,
            "prompt_tokens_details": {"cached_tokens": 800},
        })
        self.assertEqual(usage, Usage(200, 800, 0, 200))

    def test_parse_anthropic_style(self) -> None:
        usage = parse_usage({
            "input_tokens": 150,
            "output_tokens": 60,
            "cache_read_input_tokens": 900,
            "cache_creation_input_tokens": 50,
        })
        self.assertEqual(usage, Usage(150, 900, 50, 60))

    def test_missing_optional_fields_default_to_zero(self) -> None:
        self.assertEqual(parse_usage({"prompt_tokens": 10, "completion_tokens": 5}), Usage(10, 0, 0, 5))
        self.assertEqual(parse_usage({"input_tokens": 10, "output_tokens": 5}), Usage(10, 0, 0, 5))

    def test_invalid_payloads_are_rejected(self) -> None:
        bad = [
            {},
            {"prompt_tokens": -1, "completion_tokens": 1},
            {"prompt_tokens": 10, "completion_tokens": 1, "prompt_tokens_details": {"cached_tokens": 11}},
            {"prompt_tokens": "10", "completion_tokens": 1},
            {"prompt_tokens": 10, "completion_tokens": 1, "prompt_tokens_details": []},
        ]
        for payload in bad:
            with self.subTest(payload=payload):
                with self.assertRaises(ValueError):
                    parse_usage(payload)

    def test_hit_rate(self) -> None:
        self.assertAlmostEqual(hit_rate(Usage(200, 800, 0, 0)), 0.8)
        self.assertEqual(hit_rate(Usage(100, 0, 0, 0)), 0.0)
        self.assertEqual(hit_rate(Usage(0, 0, 0, 0)), 0.0)
        self.assertEqual(hit_rate(Usage(0, 100, 0, 0)), 1.0)

    def test_cost_and_savings(self) -> None:
        cost, saved = estimate_cost(Usage(200, 800, 0, 500), self.PRICES)
        self.assertEqual(cost, Decimal("0.0048"))
        self.assertEqual(saved, Decimal("0.0012"))

    def test_summarize_multiple_requests(self) -> None:
        usages = [Usage(200, 800, 0, 500), Usage(1000, 0, 0, 100)]
        report = summarize(usages, self.PRICES)
        self.assertEqual(report.requests, 2)
        self.assertEqual(report.input_tokens, 1200)
        self.assertEqual(report.cached_input_tokens, 800)
        self.assertAlmostEqual(report.hit_rate, 800 / 2000)
        self.assertEqual(report.cost, Decimal("0.0048") + Decimal("0.0028"))
        self.assertEqual(report.saved, Decimal("0.0012"))


def demo() -> None:
    prices = Prices(Decimal("2"), Decimal("8"), Decimal("0.5"))
    first = parse_usage({"prompt_tokens": 1000, "completion_tokens": 200, "prompt_tokens_details": {"cached_tokens": 800}})
    second = parse_usage({"input_tokens": 150, "output_tokens": 60, "cache_read_input_tokens": 900, "cache_creation_input_tokens": 50})
    report = summarize([first, second], prices)
    print(report)
    print(f"hit rate: {report.hit_rate:.1%}, saved: {report.saved}")


if __name__ == "__main__":
    demo()
~~~

## 工程思考

解析层要把厂商差异消化掉，业务层只面对统一结构，否则每个报表都要写一遍 `if openai else anthropic`。OpenAI 风格里 `cached_tokens` 已经包含在 `prompt_tokens` 中，示例先做减法再入库，避免把同一批 token 既算普通输入又算缓存读取；如果字段缺失就按 0 处理，但类型错误、负数、缓存大于总输入这类明显异常要直接报错，不要悄悄吞掉。

命中率低时先检查提示词结构：固定不变的系统提示词、工具定义、长文档放在最前面，把时间戳、随机 ID、用户输入放在后面；确认缓存 TTL 与请求间隔，避免隔太久缓存过期。缓存写入 token 突然升高通常意味着前缀频繁变化，值得单独监控。

成本估算用的是配置里的单价，真实账单可能包含缓存写入倍率、批处理折扣或阶梯价格；把估算值与账单定期对账，再调整 `Prices` 配置。金额用 `Decimal` 计算，避免浮点累加出现 `0.004800000000000001` 这类数字。

## 升级方向

可以按模型、租户、功能模块分组汇总，输出 JSON 或 Prometheus 指标；在请求前根据历史命中率估算成本，超过预算时降级（例如缩短上下文或换更便宜的模型）。如果使用多厂商网关，建议在网关层统一记录归一化后的 usage 与单价版本，方便跨模型对比。

## 参考资料

- [OpenAI Prompt Caching](https://platform.openai.com/docs/guides/prompt-caching)
- [Anthropic Prompt Caching](https://docs.anthropic.com/en/docs/build-with-claude/prompt-caching)
- [Python decimal](https://docs.python.org/3/library/decimal.html)
