---
title: "流式响应别用 split 硬切：按规范解析 SSE 事件流"
date: 2026-12-06
category: ai-tools
tags: [ai-tools, streaming, sse, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 流式响应别用 split 硬切：按规范解析 SSE 事件流

> 补档说明：本文归档日期为 2026-12-06；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

调用流式模型接口时，响应是 `text/event-stream`，正文长这样：

~~~text
event: delta
data: {"text": "你"}

data: {"text": "好"}

: keep-alive
~~~

常见解析写法是 `for line in resp.iter_lines(): if line.startswith("data:"): json.loads(line[5:])`。能跑通简单场景，但很快会遇到问题：同一个事件拆成多行 `data:` 时被当成多个 JSON 解析失败；注释心跳行 `: keep-alive` 被忽略得莫名其妙；`\r\n` 换行让值末尾残留 `\r`；`event:` 指定的类型没读到；`data:  two` 和 `data: two` 的去空格规则记不清；流在事件中间断开时把半截 JSON 当完整数据。

SSE 的格式其实很小，按规范写一个几十行的解析器，就能把这些情况一次处理清楚。

## 核心原理

- **按行解析**：先把 `\r\n` 和 `\r` 统一成 `\n` 再切行。每行要么是空行，要么以 `:` 开头（注释，忽略），要么是 `字段: 值`；没有冒号时字段就是整行、值为空字符串。
- **字段值去掉一个前导空格**：`data: hello` 的值是 `hello`，`data:  two` 的值是 ` two`，只去掉一个空格。
- **`data` 多行拼接**：同一事件里的多行 `data` 用 `\n` 连接成一个字符串。
- **空行分发事件**：累积到空行时，如果 `data` 非空就生成 `Event(event, data, event_id, retry)`；没有 `data` 的事件（比如只有 `event: ping`）不分发。分发后 `event` 恢复为 `message`，`id`、`retry` 清空。
- **`event` 默认 `message`**：`event: delta` 会体现在 `Event.event` 上。
- **`id` 与 `retry`**：`id` 包含 NUL 字符（`\x00`）时忽略；`retry` 只接受纯数字字符串，否则忽略。
- **流结束**：按规范，文件末尾没有以空行结束的半截事件会被丢弃——所以测试里所有完整事件都以空行结尾，`data: incomplete` 返回空列表。

## 完整可运行代码

保存为 `sse.py`，要求 Python 3.11+，只使用标准库。测试覆盖简单事件、多行 data、自定义事件类型、注释、多事件分隔、`id`/`retry`、非法值忽略、CRLF 与 CR 换行、前导空格规则、无冒号字段、无 data 不分发、末尾半截事件丢弃、未知字段忽略和分发后状态重置。

~~~bash
python -m unittest -v sse
~~~

完整代码如下：

~~~python
from __future__ import annotations

import json
import unittest
from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    event: str = "message"
    data: str = ""
    event_id: str | None = None
    retry: int | None = None


def parse_events(text: str) -> list[Event]:
    events: list[Event] = []
    event_type = "message"
    data_lines: list[str] = []
    event_id: str | None = None
    retry: int | None = None

    def dispatch() -> None:
        nonlocal event_type, data_lines, event_id, retry
        if data_lines:
            events.append(Event(event=event_type, data="\n".join(data_lines), event_id=event_id, retry=retry))
        event_type = "message"
        data_lines = []
        event_id = None
        retry = None

    for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw_line == "":
            dispatch()
            continue
        if raw_line.startswith(":"):
            continue
        if ":" in raw_line:
            field, value = raw_line.split(":", 1)
            if value.startswith(" "):
                value = value[1:]
        else:
            field, value = raw_line, ""
        if field == "data":
            data_lines.append(value)
        elif field == "event":
            event_type = value
        elif field == "id":
            if "\x00" not in value:
                event_id = value
        elif field == "retry":
            if value.isdigit():
                retry = int(value)
    return events


class SseTests(unittest.TestCase):
    def test_simple_event(self) -> None:
        events = parse_events("data: hello\n\n")
        self.assertEqual(events, [Event(event="message", data="hello")])

    def test_multiline_data_is_joined_with_newline(self) -> None:
        events = parse_events("data: line1\ndata: line2\n\n")
        self.assertEqual(events, [Event(event="message", data="line1\nline2")])

    def test_named_event_type(self) -> None:
        events = parse_events("event: delta\ndata: {\"text\": \"hi\"}\n\n")
        self.assertEqual(events[0].event, "delta")
        self.assertEqual(json.loads(events[0].data), {"text": "hi"})

    def test_comments_are_ignored(self) -> None:
        self.assertEqual(parse_events(": keep-alive\n\n"), [])
        self.assertEqual(parse_events(": comment\ndata: x\n\n"), [Event(event="message", data="x")])

    def test_multiple_events_are_separated_by_blank_line(self) -> None:
        events = parse_events("data: a\n\ndata: b\n\n")
        self.assertEqual([event.data for event in events], ["a", "b"])

    def test_id_and_retry_fields(self) -> None:
        events = parse_events("id: 42\nretry: 3000\ndata: x\n\n")
        self.assertEqual(events, [Event(event="message", data="x", event_id="42", retry=3000)])

    def test_invalid_retry_and_id_values_are_ignored(self) -> None:
        events = parse_events("retry: soon\nid: a\x00b\ndata: x\n\n")
        self.assertEqual(events, [Event(event="message", data="x", event_id=None, retry=None)])

    def test_crlf_and_cr_line_endings(self) -> None:
        events = parse_events("data: a\r\n\r\ndata: b\r\r")
        self.assertEqual([event.data for event in events], ["a", "b"])

    def test_only_one_leading_space_is_removed(self) -> None:
        self.assertEqual(parse_events("data:  two spaces\n\n")[0].data, " two spaces")
        self.assertEqual(parse_events("data:nospace\n\n")[0].data, "nospace")

    def test_field_without_colon_has_empty_value(self) -> None:
        self.assertEqual(parse_events("data\n\n"), [Event(event="message", data="")])

    def test_event_without_data_is_not_dispatched(self) -> None:
        self.assertEqual(parse_events("event: ping\n\n"), [])

    def test_incomplete_final_event_is_dropped(self) -> None:
        self.assertEqual(parse_events("data: incomplete"), [])
        self.assertEqual(parse_events("data: complete\n\n")[0].data, "complete")

    def test_unknown_fields_are_ignored(self) -> None:
        events = parse_events("foo: bar\ndata: x\n\n")
        self.assertEqual(events, [Event(event="message", data="x")])

    def test_state_is_reset_after_dispatch(self) -> None:
        events = parse_events("id: 1\nretry: 100\nevent: delta\ndata: a\n\ndata: b\n\n")
        self.assertEqual(events[0], Event(event="delta", data="a", event_id="1", retry=100))
        self.assertEqual(events[1], Event(event="message", data="b", event_id=None, retry=None))


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

真实网络流按字节块到达，一个 UTF-8 字符或一行可能被拆在两个块里。生产代码里不要对每个块直接 `parse_events(chunk)`，而应先用增量解码器（`codecs.getincrementaldecoder("utf-8")()`）把字节转成文本，再维护一个行缓冲：按 `\n`、`\r\n`、`\r` 切出完整行，把“当前事件”的状态保存在对象里，每读到一个完整行就推进状态机。本文的 `parse_events(text)` 适合已经拿到完整文本的场景（比如测试、回放日志），状态机拆法可以按同样规则实现。

模型流式响应通常在最后发送 `data: [DONE]`，解析到它就可以停止读取；有些服务会周期性发送 `: keep-alive` 注释保持连接，解析器自动忽略即可。`retry` 字段是服务端建议的重连等待毫秒数，`id` 用于断线重连时通过 `Last-Event-ID` 请求头续传——本文的解析器把这两个值附在事件上，跨事件保留连接状态则需要调用方自己维护。

解析出的 `data` 仍是字符串，业务层再 `json.loads(event.data)`；如果 JSON 本身也可能被拆成多块，应该先按事件聚合再解析，而不是按行解析。

## 升级方向

可以把解析器改成增量状态机：`feed(line)` 返回本次产生的事件列表，`close()` 处理流结束；加上 `Last-Event-ID` 与 `retry` 的连接级状态；为 `data` 提供 JSON 自动解析选项；以及处理 UTF-8 BOM（首行开头可能有 `\ufeff`）。

## 参考资料

- [WHATWG HTML Standard: Server-sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html)
- [MDN: Using server-sent events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events)
- [Python json](https://docs.python.org/3/library/json.html)
- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
