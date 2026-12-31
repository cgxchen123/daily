---
title: "主模型限流了别整个请求失败：按优先级回退到备用模型并记录尝试"
date: 2027-01-09
category: ai-tools
tags: [ai-tools, 模型调用, 容错, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 主模型限流了别整个请求失败：按优先级回退到备用模型并记录尝试

## 真实痛点

调用大模型接口时，主模型偶尔限流（429）、超时或 5xx。如果代码只认一个端点，这些瞬时故障就会直接变成用户可见的失败。配一个备用模型按优先级回退能提高可用性，但回退不能无脑做：请求参数错误（400）、内容策略拒绝、鉴权失败换哪个模型都一样失败，甚至换模型会绕过本应拒绝的策略；每次尝试了谁、为什么失败，也要记录下来，否则线上出问题根本不知道请求最后是谁答的。

## 核心原理

- **`CallFailure(code, message)`**：调用方把底层 SDK 的异常转成带错误码的失败，错误码如 `rate_limit`、`timeout`、`server_error`、`invalid_request`、`content_policy`、`auth_error`。
- **错误分类 `classify_error(code)`**：`rate_limit`、`timeout`、`server_error` 属于 `fallback`，可以换下一个端点；其余属于 `fatal`，立刻停止并抛出，不再尝试备用模型。
- **`Endpoint(name, priority)`**：端点带优先级，`run_with_fallback()` 先按 `(priority, name)` 排序，保证调用顺序确定。
- **`run_with_fallback(prompt, endpoints, call_fn)`**：依次尝试端点，`call_fn(name, prompt)` 返回结果或抛 `CallFailure`。成功时返回 `(result, attempts)`；可回退失败记录一条 `Attempt(endpoint, "fallback", "code: message")` 继续下一个；不可回退失败记录 `fatal` 后立即抛 `ModelCallError`。
- **`ModelCallError`**：带 `attempts` 列表和 `last_error`，全部端点失败（或空列表）时抛出，上层可以据此降级到缓存、人工或直接报错。

## 完整可运行代码

保存为 `model_fallback.py`，要求 Python 3.11+，只使用标准库。测试覆盖第一个端点成功、限流后回退、超时与 5xx 连续回退、致命错误立即停止且不调用后续端点、全部失败抛出并携带尝试记录、优先级排序、同优先级按名称排序、错误分类、空端点列表，以及尝试记录保留错误详情。

~~~bash
python -m unittest -v model_fallback
~~~

完整代码如下：

~~~python
"""模型调用回退链：按优先级尝试多个端点，区分可回退与不可回退错误。"""

from dataclasses import dataclass

RETRYABLE = frozenset({"rate_limit", "timeout", "server_error"})


class CallFailure(Exception):
    def __init__(self, code, message=""):
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}" if message else code)


class ModelCallError(Exception):
    def __init__(self, attempts, last_error):
        self.attempts = attempts
        self.last_error = last_error
        detail = last_error if last_error is not None else "no endpoints configured"
        super().__init__(f"all {len(attempts)} endpoints failed: {detail}")


@dataclass(frozen=True)
class Endpoint:
    name: str
    priority: int = 0


@dataclass
class Attempt:
    endpoint: str
    status: str
    error: str = ""


def classify_error(error_code):
    return "fallback" if error_code in RETRYABLE else "fatal"


def run_with_fallback(prompt, endpoints, call_fn):
    ordered = sorted(endpoints, key=lambda endpoint: (endpoint.priority, endpoint.name))
    attempts = []
    last_error = None
    for endpoint in ordered:
        try:
            result = call_fn(endpoint.name, prompt)
        except CallFailure as failure:
            last_error = failure
            status = classify_error(failure.code)
            attempts.append(
                Attempt(endpoint.name, status, f"{failure.code}: {failure.message}".strip(": "))
            )
            if status == "fatal":
                raise ModelCallError(attempts, failure) from failure
            continue
        attempts.append(Attempt(endpoint.name, "ok"))
        return result, attempts
    raise ModelCallError(attempts, last_error)


if __name__ == "__main__":
    import unittest

    class ModelFallbackTest(unittest.TestCase):
        def test_first_endpoint_succeeds(self):
            calls = []

            def call_fn(name, prompt):
                calls.append(name)
                return f"{name}: {prompt}"

            endpoints = [Endpoint("primary", 0), Endpoint("backup", 1)]
            result, attempts = run_with_fallback("hi", endpoints, call_fn)
            self.assertEqual(result, "primary: hi")
            self.assertEqual(calls, ["primary"])
            self.assertEqual([(a.endpoint, a.status) for a in attempts], [("primary", "ok")])

        def test_fallback_on_rate_limit(self):
            def call_fn(name, prompt):
                if name == "primary":
                    raise CallFailure("rate_limit", "too many requests")
                return "ok"

            endpoints = [Endpoint("primary", 0), Endpoint("backup", 1)]
            result, attempts = run_with_fallback("hi", endpoints, call_fn)
            self.assertEqual(result, "ok")
            self.assertEqual(
                [(a.endpoint, a.status) for a in attempts],
                [("primary", "fallback"), ("backup", "ok")],
            )

        def test_fallback_on_timeout_and_server_error(self):
            def call_fn(name, prompt):
                if name == "a":
                    raise CallFailure("timeout")
                if name == "b":
                    raise CallFailure("server_error", "503")
                return "c-result"

            endpoints = [Endpoint("a", 0), Endpoint("b", 1), Endpoint("c", 2)]
            result, attempts = run_with_fallback("hi", endpoints, call_fn)
            self.assertEqual(result, "c-result")
            self.assertEqual([a.status for a in attempts], ["fallback", "fallback", "ok"])

        def test_fatal_error_stops_immediately(self):
            calls = []

            def call_fn(name, prompt):
                calls.append(name)
                raise CallFailure("invalid_request", "bad schema")

            endpoints = [Endpoint("primary", 0), Endpoint("backup", 1)]
            with self.assertRaises(ModelCallError) as ctx:
                run_with_fallback("hi", endpoints, call_fn)
            self.assertEqual(calls, ["primary"])
            self.assertEqual([a.status for a in ctx.exception.attempts], ["fatal"])

        def test_all_fallbacks_raise_with_attempts(self):
            def call_fn(name, prompt):
                raise CallFailure("rate_limit")

            endpoints = [Endpoint("a", 0), Endpoint("b", 1)]
            with self.assertRaises(ModelCallError) as ctx:
                run_with_fallback("hi", endpoints, call_fn)
            self.assertEqual(len(ctx.exception.attempts), 2)
            self.assertEqual(ctx.exception.last_error.code, "rate_limit")

        def test_priority_order(self):
            calls = []

            def call_fn(name, prompt):
                calls.append(name)
                if name == "first":
                    raise CallFailure("timeout")
                return "ok"

            endpoints = [
                Endpoint("third", 2),
                Endpoint("second", 1),
                Endpoint("first", 0),
            ]
            result, _ = run_with_fallback("hi", endpoints, call_fn)
            self.assertEqual(result, "ok")
            self.assertEqual(calls, ["first", "second"])

        def test_same_priority_sorted_by_name(self):
            calls = []

            def call_fn(name, prompt):
                calls.append(name)
                raise CallFailure("timeout")

            endpoints = [Endpoint("b", 0), Endpoint("a", 0)]
            with self.assertRaises(ModelCallError):
                run_with_fallback("hi", endpoints, call_fn)
            self.assertEqual(calls, ["a", "b"])

        def test_classify_error(self):
            for code in ("rate_limit", "timeout", "server_error"):
                self.assertEqual(classify_error(code), "fallback")
            for code in ("invalid_request", "content_policy", "auth_error"):
                self.assertEqual(classify_error(code), "fatal")

        def test_empty_endpoints_raises(self):
            with self.assertRaises(ModelCallError) as ctx:
                run_with_fallback("hi", [], lambda name, prompt: "ok")
            self.assertEqual(ctx.exception.attempts, [])
            self.assertIsNone(ctx.exception.last_error)

        def test_attempts_keep_error_detail(self):
            def call_fn(name, prompt):
                raise CallFailure("rate_limit", "too many requests")

            with self.assertRaises(ModelCallError) as ctx:
                run_with_fallback("hi", [Endpoint("a", 0)], call_fn)
            self.assertEqual(
                ctx.exception.attempts[0].error, "rate_limit: too many requests"
            )

    unittest.main()
~~~

## 工程思考

回退和重试是两件事：同一个端点限流后等一会儿再试是重试（用退避加抖动），换一个端点立刻试是回退。回退链里每个端点只尝试一次，避免“三个端点各重试三次”把总延迟放大九倍；如果要组合，先给每个端点设独立的超时预算，再决定重试次数。连续失败的端点可以配合断路器暂时跳过，避免每次请求都先撞一次已知挂掉的端点。

错误分类直接决定行为：`content_policy` 和 `invalid_request` 必须是 `fatal`，否则回退到策略更宽松的模型等于绕过安全策略；`auth_error` 也是致命配置问题，换端点只会掩盖。还要注意备用模型可能是不同供应商，数据合规、日志留存、输出格式都不同：回退链的端点必须事先过合规白名单，下游的结构化校验要能兼容所有端点的输出。成功时 `attempts` 里最后一条 `ok` 就是实际作答的端点，把它记进日志或响应元数据，排查问题时能回答“这条回答是谁生成的”。

## 升级方向

可以给每个端点加独立超时与重试、与断路器结合跳过连续失败的端点、按延迟或成本动态调整优先级、异步并发发起对冲请求（hedged requests）、把实际端点与尝试记录写入结构化日志，以及把回退结果标记为缓存键的一部分。

## 参考资料

- [OpenAI API: Error codes](https://platform.openai.com/docs/guides/error-codes)
- [Anthropic API: Errors](https://docs.anthropic.com/en/api/errors)
- [Microsoft Azure Architecture Center: Retry pattern](https://learn.microsoft.com/en-us/azure/architecture/patterns/retry)
- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)
