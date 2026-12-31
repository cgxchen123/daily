---
title: "大文件下载断了别从头来：用 HTTP Range 与 Content-Range 做断点续传"
date: 2027-01-13
category: automation
tags: [automation, http, range, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 大文件下载断了别从头来：用 HTTP Range 与 Content-Range 做断点续传

## 真实痛点

自动化任务下载几百 MB 的模型权重、安装包或数据集，网络一抖断在第 80%，重跑又从 0 开始。HTTP 早就支持断点续传：请求头带 `Range: bytes=400000000-`，服务器返回 206 和从该偏移开始的内容，把新数据追加到本地文件即可。但细节不少：服务器可能忽略 Range 直接返回 200（这时必须从头写，不能追加，否则文件会损坏）；`Content-Range` 的起点对不上本地进度要报错；本地文件比远端还大说明远端文件变了；416 表示范围越界。把这些判断写成纯函数，续传逻辑才可靠。

## 核心原理

- **`parse_content_range(header)`**：解析 `bytes 200-999/1000` 这种 `Content-Range` 头，返回 `(start, end, total)`；总大小可能是 `*`（未知，返回 `None`）；格式不对或 `end < start` 抛 `RangeError`。
- **`resume_plan(local_size, total_size)`**：本地大小等于总大小 → `{"complete": True, "range": None}`；小于 → `{"complete": False, "range": "bytes=<local_size>-"}`；本地比远端大、总大小非正或负数抛 `RangeError`。
- **`validate_response(status, content_range, local_size)`**：状态 200 表示服务器忽略 Range，返回 `"restart"`（截断本地文件从头写）；206 要校验 `Content-Range` 起点等于本地进度且 `end` 不超过总大小，返回 `"append"`；其他状态码（如 416）抛 `RangeError`。
- **为什么状态码判断不能省**：服务器返回 200 时响应体是完整文件，如果直接追加到已有片段后面，文件会被拼坏；先判断再决定 `wb` 还是 `ab`。

## 完整可运行代码

保存为 `range_download.py`，要求 Python 3.11+，只使用标准库。测试覆盖 `Content-Range` 解析、未知总大小、非法头与反向范围、全新下载、部分续传、已完成、非法大小、206 追加、200 重启，以及起点不匹配、416、结束超过总大小等拒绝路径。

~~~bash
python -m unittest -v range_download
~~~

完整代码如下：

~~~python
"""HTTP 断点续传：解析 Content-Range、计算续传偏移并校验响应。"""

import re

CONTENT_RANGE_RE = re.compile(r"^bytes (\d+)-(\d+)/(\d+|\*)$")


class RangeError(ValueError):
    """响应与本地进度不匹配。"""


def parse_content_range(header):
    match = CONTENT_RANGE_RE.match(header.strip())
    if not match:
        raise RangeError(f"invalid Content-Range: {header!r}")
    start, end, total = match.groups()
    start, end = int(start), int(end)
    if end < start:
        raise RangeError(f"invalid range: {start}-{end}")
    return start, end, None if total == "*" else int(total)


def resume_plan(local_size, total_size):
    if total_size <= 0:
        raise RangeError("total size must be positive")
    if local_size < 0:
        raise RangeError("local size must not be negative")
    if local_size > total_size:
        raise RangeError("local file is larger than remote total size")
    if local_size == total_size:
        return {"complete": True, "range": None}
    return {"complete": False, "range": f"bytes={local_size}-"}


def validate_response(status, content_range, local_size):
    if status == 200:
        return "restart"
    if status != 206:
        raise RangeError(f"unexpected status: {status}")
    start, end, total = parse_content_range(content_range)
    if start != local_size:
        raise RangeError(f"server returned range starting at {start}, expected {local_size}")
    if total is not None and end >= total:
        raise RangeError(f"range end {end} exceeds total {total}")
    return "append"


if __name__ == "__main__":
    import unittest

    class RangeDownloadTest(unittest.TestCase):
        def test_parse_content_range(self):
            self.assertEqual(parse_content_range("bytes 200-999/1000"), (200, 999, 1000))

        def test_parse_content_range_unknown_total(self):
            self.assertEqual(parse_content_range("bytes 0-99/*"), (0, 99, None))

        def test_parse_content_range_rejects_bad_headers(self):
            with self.assertRaises(RangeError):
                parse_content_range("items 0-1/2")
            with self.assertRaises(RangeError):
                parse_content_range("bytes abc")
            with self.assertRaises(RangeError):
                parse_content_range("bytes 10-5/100")

        def test_resume_plan_fresh_download(self):
            self.assertEqual(
                resume_plan(0, 1000), {"complete": False, "range": "bytes=0-"}
            )

        def test_resume_plan_partial(self):
            self.assertEqual(
                resume_plan(400, 1000), {"complete": False, "range": "bytes=400-"}
            )

        def test_resume_plan_complete(self):
            self.assertEqual(resume_plan(1000, 1000), {"complete": True, "range": None})

        def test_resume_plan_rejects_invalid_sizes(self):
            with self.assertRaises(RangeError):
                resume_plan(1001, 1000)
            with self.assertRaises(RangeError):
                resume_plan(0, 0)
            with self.assertRaises(RangeError):
                resume_plan(-1, 100)

        def test_validate_response_206_append(self):
            self.assertEqual(
                validate_response(206, "bytes 400-999/1000", 400), "append"
            )

        def test_validate_response_200_restart(self):
            self.assertEqual(validate_response(200, None, 400), "restart")

        def test_validate_response_rejects_bad_ranges(self):
            with self.assertRaises(RangeError):
                validate_response(206, "bytes 0-999/1000", 400)
            with self.assertRaises(RangeError):
                validate_response(416, None, 400)
            with self.assertRaises(RangeError):
                validate_response(206, "bytes 400-1200/1000", 400)

    unittest.main()
~~~

## 工程思考

实际下载循环大致是：先拿到远端总大小（首次请求的 `Content-Length` 或 `HEAD`），读本地已下载文件大小，调用 `resume_plan()` 决定是否已完成、是否带 `Range` 头；收到响应后调用 `validate_response()`：返回 `"append"` 用 `open(path, "ab")` 追加写入，返回 `"restart"` 用 `"wb"` 截断重写。本地文件比远端大通常是远端文件更新变小了，`resume_plan()` 会报错，这时应该删掉旧文件重新下载。

还有一个隐蔽问题：续传期间远端文件如果被替换，本地已有片段和新片段就拼不到一起。生产做法是记住首次响应的 `ETag` 或 `Last-Modified`，续传请求带上 `If-Range: <etag>`：文件没变服务器返回 206，变了返回 200 完整内容，正好对应 `"restart"` 分支。下载完成后别只信大小，最好用 SHA-256 校验（前面写过校验和脚本），分片并行下载是进一步的升级。

## 升级方向

可以补上完整的下载循环与重试、`If-Range` 与 ETag 校验、多 Range 分片并行下载、断点进度持久化、SHA-256 完整性校验，以及下载限速。

## 参考资料

- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html)
- [MDN: Range](https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Range)
- [MDN: Content-Range](https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Content-Range)
- [Python urllib.request](https://docs.python.org/3/library/urllib.request.html)
