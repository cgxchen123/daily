---
title: "别等月底账单才发现：模型调用费用预算熔断"
date: 2027-02-09
category: ai-tools
tags: [ai-tools, cost, budget, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 别等月底账单才发现：模型调用费用预算熔断

## 真实痛点

AI 功能的成本是「按 token 计费、随调用量线性增长」：一个死循环里的 Agent 一晚上能烧掉几百美元，一次把 10 万 token 上下文塞给最贵的模型就可能花掉几美元。等到月底账单出来才发现，已经来不及了。常见做法是只统计事后用量，但没有在调用前拦截。预算熔断要做的很简单：每次调用前按「提示词长度 + 最大输出长度」估算最坏费用，超过剩余预算就抛异常，不让这次调用发出去。

## 核心原理

- **`PRICES`**：示例单价表（美元 / 百万 token），分 `cheap`、`standard`、`reasoning` 三档，每档有 `input` 与 `output` 单价；实际项目应替换成自己用的模型报价。
- **`cost_of(usage, price)`**：按实际用量算费用 `(input_tokens * input_price + output_tokens * output_price) / 1_000_000`；token 数为负抛 `ValueError`。
- **`estimate_cost(prompt_tokens, max_output_tokens, price)`**：调用前按最坏情况（输出用满 `max_tokens`）估算，宁可高估也不低估。
- **`BudgetTracker(limit_usd, prices=PRICES)`**：`check(model, prompt_tokens, max_output_tokens)` 把已花费与本次最坏估算相加，超过 `limit_usd`（容差 `1e-9`）抛 `BudgetExceeded`；`record(model, usage)` 记录实际用量、累加费用（`round(..., 6)` 避免浮点漂移）并返回本次费用；`remaining()` 返回剩余预算且不为负；未知模型抛 `KeyError`。

## 完整可运行代码

保存为 `cost_budget.py`，要求 Python 3.11+，只使用标准库。测试覆盖费用计算、负数 token 报错、最坏估算、多次记录累加、预算内放行、超出抛异常、正好等于预算的边界、已花费计入检查、未知模型报错、剩余预算不为负、浮点累加稳定与负预算报错。

~~~bash
python -m unittest -v cost_budget
~~~

完整代码如下：

~~~python
"""跟踪模型调用费用并在超出预算前拦截：按单价计费、累计与调用前预估。"""

PRICES = {
    "cheap": {"input": 0.15, "output": 0.60},
    "standard": {"input": 3.00, "output": 15.00},
    "reasoning": {"input": 15.00, "output": 60.00},
}


class BudgetExceeded(Exception):
    """预估费用将超过预算。"""


def cost_of(usage, price):
    input_tokens = usage.get("input_tokens", 0)
    output_tokens = usage.get("output_tokens", 0)
    if input_tokens < 0 or output_tokens < 0:
        raise ValueError("token counts must be non-negative")
    return (input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000


def estimate_cost(prompt_tokens, max_output_tokens, price):
    return (prompt_tokens * price["input"] + max_output_tokens * price["output"]) / 1_000_000


class BudgetTracker:
    def __init__(self, limit_usd, prices=PRICES):
        if limit_usd < 0:
            raise ValueError("limit must be non-negative")
        self.limit_usd = limit_usd
        self.prices = prices
        self.spent_usd = 0.0
        self.calls = 0

    def check(self, model, prompt_tokens, max_output_tokens):
        price = self._price(model)
        projected = self.spent_usd + estimate_cost(prompt_tokens, max_output_tokens, price)
        if projected > self.limit_usd + 1e-9:
            raise BudgetExceeded(
                f"projected ${projected:.4f} exceeds limit ${self.limit_usd:.4f}"
            )

    def record(self, model, usage):
        price = self._price(model)
        cost = cost_of(usage, price)
        self.spent_usd = round(self.spent_usd + cost, 6)
        self.calls += 1
        return cost

    def remaining(self):
        return max(0.0, round(self.limit_usd - self.spent_usd, 6))

    def _price(self, model):
        if model not in self.prices:
            raise KeyError(f"unknown model: {model}")
        return self.prices[model]


if __name__ == "__main__":
    import unittest

    class CostBudgetTest(unittest.TestCase):
        def test_cost_of(self):
            cost = cost_of({"input_tokens": 1000, "output_tokens": 500}, PRICES["standard"])
            self.assertAlmostEqual(cost, 0.0105, places=9)

        def test_cost_of_rejects_negative_tokens(self):
            with self.assertRaises(ValueError):
                cost_of({"input_tokens": -1}, PRICES["cheap"])
            with self.assertRaises(ValueError):
                cost_of({"output_tokens": -5}, PRICES["cheap"])

        def test_estimate_cost_worst_case(self):
            cost = estimate_cost(1000, 1000, PRICES["standard"])
            self.assertAlmostEqual(cost, 0.018, places=9)

        def test_record_accumulates(self):
            tracker = BudgetTracker(1.0)
            first = tracker.record("standard", {"input_tokens": 1000, "output_tokens": 500})
            second = tracker.record("cheap", {"input_tokens": 10000, "output_tokens": 10000})
            self.assertAlmostEqual(first, 0.0105, places=9)
            self.assertAlmostEqual(second, 0.0075, places=9)
            self.assertAlmostEqual(tracker.spent_usd, 0.018, places=9)
            self.assertEqual(tracker.calls, 2)

        def test_check_allows_within_budget(self):
            tracker = BudgetTracker(0.05)
            tracker.check("standard", 1000, 1000)
            self.assertEqual(tracker.spent_usd, 0.0)

        def test_check_raises_when_projected_exceeds(self):
            tracker = BudgetTracker(0.01)
            with self.assertRaises(BudgetExceeded):
                tracker.check("standard", 1000, 1000)

        def test_check_boundary_exactly_limit_allowed(self):
            tracker = BudgetTracker(0.018)
            tracker.check("standard", 1000, 1000)
            self.assertEqual(tracker.calls, 0)

        def test_check_accounts_for_spent(self):
            tracker = BudgetTracker(0.02)
            tracker.record("standard", {"input_tokens": 1000, "output_tokens": 500})
            with self.assertRaises(BudgetExceeded):
                tracker.check("standard", 1000, 1000)
            tracker.check("cheap", 100, 100)

        def test_unknown_model_raises(self):
            tracker = BudgetTracker(1.0)
            with self.assertRaises(KeyError):
                tracker.record("missing-model", {"input_tokens": 1})
            with self.assertRaises(KeyError):
                tracker.check("missing-model", 1, 1)

        def test_remaining_never_negative(self):
            tracker = BudgetTracker(0.01)
            tracker.record("standard", {"input_tokens": 10000, "output_tokens": 10000})
            self.assertEqual(tracker.remaining(), 0.0)

        def test_rounding_keeps_totals_stable(self):
            tracker = BudgetTracker(1.0)
            for _ in range(10):
                tracker.record("cheap", {"input_tokens": 1000})
            self.assertEqual(tracker.spent_usd, 0.0015)

        def test_negative_limit_rejected(self):
            with self.assertRaises(ValueError):
                BudgetTracker(-1.0)

    unittest.main()
~~~

## 工程思考

调用顺序应该是「先 `check` 再请求、拿到响应后 `record`」：`check` 用最坏情况估算防止单次调用把预算打穿，`record` 用实际 usage 记账。`BudgetTracker` 是单进程内存对象，多实例部署时各自记账会超卖——生产环境要么把预算按实例均分，要么把累计费用放到 Redis 等共享存储，并接受并发下的少量超额（例如预留 10% 余量）。

预算应按任务或用户维度设置：一个 Agent 任务 0.5 美元、一个租户每天 10 美元。超预算时抛异常而不是静默返回空结果，让调用方能捕获并给用户提示「已达到本次预算上限」。单价表要能配置，不要写死在代码里——模型价格会变，账单还会涉及缓存折扣与批量折扣。

## 升级方向

可以加按用户/任务维度的多级预算、共享存储的分布式计数、缓存命中与批量折扣单价、超预算时的降级模型回退，以及把 `spent_usd` 上报到监控指标。

## 参考资料

- [OpenAI API Pricing](https://openai.com/api/pricing/)
- [Anthropic Pricing](https://www.anthropic.com/pricing)
- [Google Cloud Vertex AI Generative AI Pricing](https://cloud.google.com/vertex-ai/generative-ai/pricing)
- [Python Built-in Exceptions](https://docs.python.org/3/library/exceptions.html)
