---
title: "工具结果回填上下文前，先脱敏并设置输出预算"
date: 2026-11-03
category: ai-tools
tags: [ai-tools, tool-calling, data-minimization, redaction, context-budget]
difficulty: intermediate
reading_time: 10
python_version: "3.11+"
dependencies: ["Python standard library"]
series: "Daily-Tech-Share"
---

# 工具结果回填上下文前，先脱敏并设置输出预算

> 补档说明：本文归档日期为 2026-11-03；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

模型调用工具后，应用通常会把工具返回值再次放进对话上下文，让模型据此组织回答。问题在于，工具结果不一定是为模型准备的：订单接口可能返回客户邮箱、内部备注和访问令牌；日志查询可能返回几千行堆栈；检索服务可能返回包含原始附件内容的长字段。把整个对象直接序列化回填，会同时带来三类风险：秘密进入模型上下文、无关数据挤占上下文窗口，以及超长结果让后续推理成本和延迟不可预测。

只在提示词里写“不要泄露秘密”不能解决这个边界问题。模型看到的内容已经由应用发送出去，事后要求模型忽略并不能撤回数据。正确位置是在工具结果进入模型之前，由应用代码执行确定性的最小化处理。这个处理不等于完整的数据防泄漏系统，也不能替代上游权限控制；它只负责把已获得的结果转换成受约束、可审计的上下文片段。

## 核心原理

把工具结果处理拆成三个阶段：先按字段名称递归脱敏，再限制结构复杂度，最后检查序列化后的 UTF-8 字节数。顺序很重要：如果先截断字符串或列表，再做脱敏，秘密字段可能恰好留在被保留的片段里；先脱敏能让后续裁剪只面对已经替换过敏感值的数据。

字段名匹配只能作为保守的启发式规则。例如 `apiKey`、`access_token`、`password` 和 `Authorization` 都应被识别，但业务系统可能使用 `credential_blob` 等自定义名称，因此必须允许项目扩展敏感字段集合。更重要的是，脱敏不是权限判断：若某个调用本来就不应读取客户数据，应在工具执行前阻止它，而不是指望结果清洗补救。

结构限制包括最大嵌套深度、每个对象最多保留的字段数、每个列表最多保留的元素数，以及单个字符串的最大字符数。超过列表或字段上限时添加省略标记，避免读者误以为结果完整。最后用 `json.dumps(..., allow_nan=False)` 生成确定的 JSON 文本，再按 UTF-8 字节数检查预算。字节数不是模型 token 数；不同模型的分词方式不同，应用可以把字节预算作为稳定的第一道上限，再由模型适配层按实际 tokenizer 估算 token。

如果清洗后的结果仍超过字节预算，不要简单切片 JSON 字符串，因为切片可能产生无效 JSON，也可能破坏字段边界。示例选择返回一个很小的“结果省略”信封，调用方可以据此提示模型结果过大，或改用分页、摘要、按需读取等后续策略。这里限制的是回填内容，不会减少工具本身已经下载或载入内存的数据；大响应还应在工具层设置分页和响应体上限。

## 完整可运行代码

保存为 `tool_result.py`。代码只使用 Python 3.11+ 标准库。它接受已经由工具适配器解析出的 Python 基本对象，不负责执行模型提出的工具，也不调用外部服务。默认限制为 8 KiB、嵌套深度 6、每个容器最多 50 项、字符串最多 2000 个字符。最小字节预算设为 64，是为了保证超限时返回的省略信封本身能放得下。

```python
from __future__ import annotations

import json
import math
import re
from typing import Any


SENSITIVE_NAMES = {
    "password", "passwd", "secret", "api_key", "apikey",
    "access_token", "refresh_token", "authorization", "cookie",
    "set_cookie", "private_key", "client_secret",
}
SENSITIVE_SUFFIXES = (
    "_password", "_passwd", "_secret", "_token", "_api_key",
    "_authorization", "_cookie", "_private_key",
)


def _normalized_key(key: str) -> str:
    with_underscores = re.sub(r"(?<!^)(?=[A-Z])", "_", key)
    return re.sub(r"[^a-z0-9]+", "_", with_underscores.lower()).strip("_")


def _is_sensitive_key(key: str) -> bool:
    normalized = _normalized_key(key)
    return normalized in SENSITIVE_NAMES or normalized.endswith(SENSITIVE_SUFFIXES)


def _sanitize(
    value: Any,
    *,
    depth: int,
    max_depth: int,
    max_items: int,
    max_string_chars: int,
) -> Any:
    if depth > max_depth:
        return "[DEPTH_LIMIT]"
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        if len(value) <= max_string_chars:
            return value
        return value[:max_string_chars] + "…[TRUNCATED]"
    if isinstance(value, int):
        if value.bit_length() > 1024:
            return "[INTEGER_LIMIT]"
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("non-finite numbers are not valid JSON results")
        return value
    if isinstance(value, dict):
        output: dict[str, Any] = {}
        items = sorted(value.items(), key=lambda item: str(item[0]))
        for index, (key, item) in enumerate(items):
            if index >= max_items:
                output["_omitted_fields"] = len(items) - max_items
                break
            if not isinstance(key, str):
                raise ValueError("result object keys must be strings")
            if len(key) > 128:
                raise ValueError("result object key exceeds 128 characters")
            output[key] = "[REDACTED]" if _is_sensitive_key(key) else _sanitize(
                item,
                depth=depth + 1,
                max_depth=max_depth,
                max_items=max_items,
                max_string_chars=max_string_chars,
            )
        return output
    if isinstance(value, (list, tuple)):
        output = [
            _sanitize(
                item,
                depth=depth + 1,
                max_depth=max_depth,
                max_items=max_items,
                max_string_chars=max_string_chars,
            )
            for item in value[:max_items]
        ]
        if len(value) > max_items:
            output.append({"_omitted_items": len(value) - max_items})
        return output
    raise ValueError(f"unsupported result type: {type(value).__name__}")


def prepare_for_model(
    result: Any,
    *,
    max_bytes: int = 8192,
    max_depth: int = 6,
    max_items: int = 50,
    max_string_chars: int = 2000,
) -> str:
    """Return a bounded, redacted JSON string suitable for model context."""
    limits = (max_bytes, max_depth, max_items, max_string_chars)
    if any(not isinstance(limit, int) or isinstance(limit, bool) or limit < 1 for limit in limits):
        raise ValueError("all limits must be positive integers")
    if max_bytes < 64:
        raise ValueError("max_bytes must be at least 64 to fit the omission envelope")

    safe_value = _sanitize(
        result,
        depth=0,
        max_depth=max_depth,
        max_items=max_items,
        max_string_chars=max_string_chars,
    )
    encoded = json.dumps(safe_value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > max_bytes:
        encoded = json.dumps(
            {"status": "omitted", "reason": "byte_budget_exceeded"},
            ensure_ascii=False,
            separators=(",", ":"),
        )
    return encoded
```

运行测试：将下面内容保存为 `test_tool_result.py`，与 `tool_result.py` 放在同一目录，然后执行 `python -m unittest -v`。

```python
import json
import unittest

from tool_result import prepare_for_model


class ToolResultTests(unittest.TestCase):
    def test_redacts_sensitive_fields_recursively(self):
        result = {"profile": {"name": "Ada", "apiKey": "hidden", "access_token": "secret"}}
        output = json.loads(prepare_for_model(result))
        self.assertEqual(output["profile"]["name"], "Ada")
        self.assertEqual(output["profile"]["apiKey"], "[REDACTED]")
        self.assertEqual(output["profile"]["access_token"], "[REDACTED]")

    def test_limits_list_items(self):
        output = json.loads(prepare_for_model({"items": [1, 2, 3]}, max_items=2))
        self.assertEqual(output["items"], [1, 2, {"_omitted_items": 1}])

    def test_limits_string_length(self):
        output = json.loads(prepare_for_model({"text": "abcdef"}, max_string_chars=3))
        self.assertEqual(output["text"], "abc…[TRUNCATED]")

    def test_limits_nesting_depth(self):
        output = json.loads(prepare_for_model({"a": {"b": {"c": 1}}}, max_depth=1))
        self.assertEqual(output["a"]["b"], "[DEPTH_LIMIT]")

    def test_oversized_result_becomes_small_envelope(self):
        output = json.loads(prepare_for_model({"text": "x" * 1000}, max_bytes=64))
        self.assertEqual(output, {"status": "omitted", "reason": "byte_budget_exceeded"})

    def test_rejects_non_finite_float(self):
        with self.assertRaisesRegex(ValueError, "non-finite"):
            prepare_for_model({"value": float("nan")})

    def test_rejects_non_string_key(self):
        with self.assertRaisesRegex(ValueError, "keys must be strings"):
            prepare_for_model({1: "value"})

    def test_rejects_unsupported_object(self):
        with self.assertRaisesRegex(ValueError, "unsupported result type"):
            prepare_for_model({"value": object()})

    def test_deterministic_key_order(self):
        first = prepare_for_model({"z": 1, "a": 2})
        second = prepare_for_model({"a": 2, "z": 1})
        self.assertEqual(first, second)

    def test_rejects_too_small_byte_budget(self):
        with self.assertRaisesRegex(ValueError, "at least 64"):
            prepare_for_model({"x": 1}, max_bytes=32)

    def test_rejects_boolean_limit(self):
        with self.assertRaisesRegex(ValueError, "positive integers"):
            prepare_for_model({"x": 1}, max_bytes=True)


if __name__ == "__main__":
    unittest.main()
```

## 工程思考

清洗规则要和数据分类一起维护。仅凭字段名无法识别所有秘密：`session`、`credential_blob`、`signed_url` 等字段可能同样敏感。生产项目应把敏感字段名单放进版本控制，并由数据所有者审查；对无法识别的高风险来源，可以采用字段白名单，只保留模型回答任务确实需要的字段。默认“全部保留，命中关键词才遮盖”比“只允许必要字段”更容易漏掉秘密。

省略标记也必须被下游理解。若工具结果被截断，模型不能把部分列表当作完整结果。建议在外层协议增加 `complete: false`、`omitted_items` 或分页游标等明确元数据；如果任务要求精确统计，就应该重新调用带分页参数的工具，而不是让模型根据不完整样本猜总数。

此外，字节预算只是上下文治理的一层。它不验证工具结果是否真实，不判断用户是否有权看到字段，也不防止工具服务在网络层返回超大响应。完整方案需要在工具权限、服务端分页、字段级授权、脱敏、结果预算和审计日志之间建立分层边界。日志中也不应记录脱敏前的完整对象，否则风险只是从模型上下文转移到了日志系统。

## 升级方向

可以为每个工具定义独立的输出契约：允许字段、敏感字段、最大列表长度和最大文本长度均由工具适配器声明，而不是所有工具共享一套宽松默认值。再把清洗后的 JSON 作为工具结果的唯一回填入口，禁止业务代码绕过处理函数直接拼接原始返回值。对于支持 token 计数的模型适配器，可在字节预算后追加 tokenizer 预算；对于大型结果，则返回稳定的分页引用，让模型按需请求下一页。每次规则调整都应使用包含秘密字段、深层对象、超长列表和超预算文本的固定回归样例，确保减少上下文并没有意外丢失回答所需的业务字段。
