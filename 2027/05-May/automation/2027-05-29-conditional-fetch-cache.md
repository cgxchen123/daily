---
title: "定时抓取别每次全量下载：If-None-Match 与 304 条件请求缓存"
date: 2027-05-29
category: automation
tags: [automation, http, caching, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 定时抓取别每次全量下载：If-None-Match 与 304 条件请求缓存

## 真实痛点

一个每小时跑一次的同步任务，每次都把几十 MB 的订阅源、配置清单或 JSON 数据完整下载一遍——大部分时候内容根本没变，流量和时间都白花。HTTP 早就提供了条件请求：第一次响应里记下 `ETag`（内容指纹）或 `Last-Modified`（最后修改时间），下次请求带上 `If-None-Match` / `If-Modified-Since`，服务器发现没变就回一个空体的 `304 Not Modified`，客户端继续用本地旧数据。但自己写这段逻辑时容易踩几个坑：304 收到时没有缓存条目怎么办？响应头大小写不统一（`ETag` vs `etag`）？2xx 里没有缓存头要不要清空旧条目？本文把这段状态转换写成两个纯函数。

## 核心原理

- **缓存条目**：`{"etag": str | None, "last_modified": str | None}`，第一次请求前是 `None`。
- **`conditional_headers(entry)`**：有条目时按需生成 `If-None-Match` 和 `If-Modified-Since`，空字符串或 `None` 不发送；没有条目返回空字典——首次请求就是普通 GET。
- **`apply_response(entry, status, headers)`**：先把响应头键名全部小写化，再按状态码分支：
  - `304`：必须有缓存条目，否则抛 `ConditionalCacheError`（没发条件头却收到 304 说明服务器或代理行为异常）；返回原条目的拷贝，`action="not_modified"`、`changed=False`；
  - `2xx`：从 `etag`/`last-modified` 响应头生成新条目（没有就是 `None`），`action="updated"`、`changed=True`；
  - 其他状态：`action="error"`、`changed=False`，保留旧条目不动，下次仍可用它做条件请求。
- 返回值统一为 `{"entry", "changed", "action"}`，调用方按 `action` 决定是否重新解析响应体、是否告警。

## 完整可运行代码

保存为 `conditional_fetch_cache.py`，要求 Python 3.11+，只使用标准库。测试覆盖无条目空头、仅 ETag、仅 Last-Modified、两者都有、空值不发送、304 返回未变条目与拷贝、304 无条目报错、200 更新条目、响应头大小写不敏感、200 无缓存头、201 算更新、404/500 保留旧条目、错误时无条目、以及「200 → 条件头 → 304 → 200 换新」完整循环，共 16 个用例。

~~~bash
python -m unittest -v conditional_fetch_cache
~~~

完整代码如下：

~~~python
"""Conditional request helpers for scheduled fetches (ETag / Last-Modified)."""

from __future__ import annotations


class ConditionalCacheError(ValueError):
    pass


def conditional_headers(entry: dict | None) -> dict:
    headers: dict[str, str] = {}
    if not entry:
        return headers
    etag = entry.get("etag")
    last_modified = entry.get("last_modified")
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified
    return headers


def apply_response(entry: dict | None, status: int, headers: dict) -> dict:
    lower = {key.lower(): value for key, value in headers.items()}
    if status == 304:
        if not entry:
            raise ConditionalCacheError("304 received without a cached entry")
        return {"entry": dict(entry), "changed": False, "action": "not_modified"}
    if 200 <= status < 300:
        new_entry = {"etag": lower.get("etag"), "last_modified": lower.get("last-modified")}
        return {"entry": new_entry, "changed": True, "action": "updated"}
    return {"entry": dict(entry) if entry else None, "changed": False, "action": "error"}


if __name__ == "__main__":
    import unittest

    class ConditionalFetchCacheTests(unittest.TestCase):
        def test_no_entry_no_headers(self):
            self.assertEqual(conditional_headers(None), {})

        def test_etag_only(self):
            self.assertEqual(conditional_headers({"etag": '"abc"', "last_modified": None}), {"If-None-Match": '"abc"'})

        def test_last_modified_only(self):
            headers = conditional_headers({"etag": None, "last_modified": "Wed, 21 Oct 2015 07:28:00 GMT"})
            self.assertEqual(headers, {"If-Modified-Since": "Wed, 21 Oct 2015 07:28:00 GMT"})

        def test_both_headers(self):
            headers = conditional_headers({"etag": '"v1"', "last_modified": "Wed, 21 Oct 2015 07:28:00 GMT"})
            self.assertEqual(headers, {"If-None-Match": '"v1"', "If-Modified-Since": "Wed, 21 Oct 2015 07:28:00 GMT"})

        def test_empty_values_not_sent(self):
            self.assertEqual(conditional_headers({"etag": "", "last_modified": ""}), {})

        def test_304_returns_unchanged_entry(self):
            entry = {"etag": '"v1"', "last_modified": None}
            result = apply_response(entry, 304, {})
            self.assertEqual(result["action"], "not_modified")
            self.assertFalse(result["changed"])
            self.assertEqual(result["entry"], entry)

        def test_304_returns_copy_not_same_object(self):
            entry = {"etag": '"v1"', "last_modified": None}
            result = apply_response(entry, 304, {})
            self.assertIsNot(result["entry"], entry)

        def test_304_without_entry_raises(self):
            with self.assertRaises(ConditionalCacheError):
                apply_response(None, 304, {})

        def test_200_updates_entry(self):
            result = apply_response(
                {"etag": '"old"', "last_modified": None},
                200,
                {"ETag": '"new"', "Last-Modified": "Thu, 01 Jan 2026 00:00:00 GMT"},
            )
            self.assertEqual(result["action"], "updated")
            self.assertTrue(result["changed"])
            self.assertEqual(result["entry"], {"etag": '"new"', "last_modified": "Thu, 01 Jan 2026 00:00:00 GMT"})

        def test_200_header_names_case_insensitive(self):
            result = apply_response(None, 200, {"etag": '"x"', "last-modified": "Mon, 01 Jan 2026 00:00:00 GMT"})
            self.assertEqual(result["entry"], {"etag": '"x"', "last_modified": "Mon, 01 Jan 2026 00:00:00 GMT"})

        def test_200_without_cache_headers(self):
            result = apply_response({"etag": '"old"', "last_modified": None}, 200, {})
            self.assertEqual(result["entry"], {"etag": None, "last_modified": None})

        def test_201_counts_as_updated(self):
            result = apply_response(None, 201, {"ETag": '"created"'})
            self.assertEqual(result["action"], "updated")

        def test_404_is_error_and_keeps_entry(self):
            entry = {"etag": '"v1"', "last_modified": None}
            result = apply_response(entry, 404, {})
            self.assertEqual(result["action"], "error")
            self.assertFalse(result["changed"])
            self.assertEqual(result["entry"], entry)

        def test_500_is_error_and_keeps_entry(self):
            entry = {"etag": '"v1"', "last_modified": None}
            result = apply_response(entry, 500, {})
            self.assertEqual(result["action"], "error")
            self.assertEqual(result["entry"], entry)

        def test_error_without_entry(self):
            result = apply_response(None, 503, {})
            self.assertEqual(result["action"], "error")
            self.assertIsNone(result["entry"])

        def test_full_cycle_headers_then_304_then_200(self):
            entry = None
            first = apply_response(entry, 200, {"ETag": '"v1"'})
            entry = first["entry"]
            self.assertEqual(conditional_headers(entry), {"If-None-Match": '"v1"'})
            second = apply_response(entry, 304, {})
            self.assertEqual(second["action"], "not_modified")
            entry = second["entry"]
            third = apply_response(entry, 200, {"ETag": '"v2"'})
            self.assertEqual(third["entry"]["etag"], '"v2"')

    unittest.main()
~~~

## 工程思考

为什么把状态转换做成纯函数？定时任务里网络、磁盘、解析混在一起很难测试。把「该发什么头」「响应后条目怎么变」抽成 `dict in → dict out`，304、错误、头名大小写这些分支几行测试就能覆盖；调度器只负责把条目持久化到本地 JSON 文件。

为什么错误响应要保留旧条目？`500`、`404`、超时都说明这次没拿到新数据，旧条目仍然代表「上次成功拿到的版本」——下次带着它发条件请求，服务器恢复后若内容没变直接 304，客户端零成本跳过解析；若内容变了会回 200 带新内容。把旧条目清空反而会导致下次全量下载。

为什么 2xx 没有缓存头时要覆盖成 `None`？200 表示服务器给了完整的新内容，旧 ETag 对应的是旧内容，继续拿它去发 `If-None-Match` 可能匹配到错误的东西。新的 `None` 条目意味着下次退回普通 GET，安全。

另外注意：`If-None-Match` 的优先级高于 `If-Modified-Since`（RFC 9110 规定服务器应忽略后者），两个都带上没坏处，但 ETag 更可靠——它是内容指纹，不受时钟偏差和秒级精度影响。

## 升级方向

可以把条目持久化到磁盘并按 URL 建索引、记录最后一次 304 与 200 的时间以统计「命中率」，或者结合 `Cache-Control: max-age` 做本地新鲜度判断，减少不必要的请求。

## 参考资料

- [MDN — Conditional requests](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Conditional_requests)
- [MDN — ETag header](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/ETag)
- [RFC 9110 — HTTP Semantics: 304 Not Modified](https://www.rfc-editor.org/rfc/rfc9110.html#name-304-not-modified)
