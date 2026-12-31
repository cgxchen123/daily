---
title: "RAG 切分要可复现：固定窗口、重叠与句子边界规则"
date: 2026-11-13
category: trends
tags: [trends, rag, chunking, reproducibility, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# RAG 切分要可复现：固定窗口、重叠与句子边界规则

> 补档说明：本文归档日期为 2026-11-13；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

RAG 回答不准时，很多人第一反应是换模型或换嵌入模型，却忽略了最前面的文档切分：同一份文档今天按 500 字切、明天按 800 字切；换行符从 CRLF 变成 LF 后块边界全变；重叠窗口随手写成 `size // 3`，导致相邻块重复内容忽多忽少。切分规则不稳定，召回评测就没法复现，调参也不知道是哪一步变好了。

另一个常见问题是切在句子中间：答案“年假 15 天”被切成上一块结尾“年假 1”和下一块开头“5 天”，单看任何一块都答不对。需要一套确定、可解释、可测试的切分规则：固定窗口大小、固定重叠长度、优先在句子边界结束，并为每块记录位置与校验值，方便回归对比。

## 核心原理

把切分规则写成纯函数，输入只有文本与三个参数：

1. **统一换行**：先把 `\r\n` 与 `\r` 归一化为 `\n`，避免平台差异影响块边界。
2. **固定窗口与重叠**：每块最长 `size` 个字符；下一块起点是 `end - overlap`，保证相邻块最多重叠 `overlap` 个字符，且不丢失、不跳过任何文本。
3. **句子边界对齐**：默认在窗口后半段寻找最近的句末标点（`。！？.!?` 或换行），找到就把块结束位置移到标点之后；如果后半段没有标点，就按窗口硬切。这样既避免切碎句子，又不会让块短得离谱。
4. **可复现记录**：每块记录 `index`、`start`、`end`、`checksum`（文本 SHA-256 前 16 位）与文本本身。同样的输入与参数必须得到完全相同的块与校验值，可以直接放进回归测试。
5. **参数校验**：`size <= 0`、`overlap < 0`、`overlap >= size` 都直接报错，避免死循环或空步长。

## 完整可运行代码

保存为 `chunk_text.py`，要求 Python 3.11+，只使用标准库。直接运行会演示一篇小文档的切分结果；测试覆盖空文本、短文本、无标点长文本、重叠为 0、句子边界对齐、可复现性与非法参数。

~~~bash
python chunk_text.py
python -m unittest -v chunk_text
~~~

完整代码如下：

~~~python
from __future__ import annotations

import hashlib
import unittest
from dataclasses import dataclass

SENTENCE_ENDINGS = "。！？.!?\n"


@dataclass(frozen=True)
class Chunk:
    index: int
    start: int
    end: int
    text: str
    checksum: str


def _checksum(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def split_chunks(text: str, *, size: int, overlap: int = 0, prefer_sentence_end: bool = True) -> list[Chunk]:
    if size <= 0:
        raise ValueError("size must be positive")
    if overlap < 0 or overlap >= size:
        raise ValueError("overlap must be between 0 and size - 1")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        return []
    chunks: list[Chunk] = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if prefer_sentence_end and end < len(text):
            window = text[start:end]
            floor = len(window) // 2
            best = max(window.rfind(mark) for mark in SENTENCE_ENDINGS)
            if best >= floor:
                end = start + best + 1
        piece = text[start:end]
        if piece.strip():
            chunks.append(Chunk(len(chunks), start, end, piece, _checksum(piece)))
        if end >= len(text):
            break
        start = end - overlap
    return chunks


class ChunkTextTests(unittest.TestCase):
    def test_empty_and_whitespace_text_returns_no_chunks(self) -> None:
        self.assertEqual(split_chunks("", size=10), [])
        self.assertEqual(split_chunks(" \n\r\n ", size=10), [])

    def test_short_text_is_single_chunk(self) -> None:
        chunks = split_chunks("你好，世界。", size=50)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].text, "你好，世界。")
        self.assertEqual((chunks[0].start, chunks[0].end), (0, 6))

    def test_long_text_without_punctuation_is_covered(self) -> None:
        text = "abcdefghij" * 5
        chunks = split_chunks(text, size=12, overlap=4, prefer_sentence_end=False)
        self.assertEqual(chunks[0].start, 0)
        self.assertEqual(chunks[-1].end, len(text))
        for left, right in zip(chunks, chunks[1:]):
            self.assertEqual(left.end - right.start, 4)
            self.assertLessEqual(len(left.text), 12)
            self.assertLessEqual(len(right.text), 12)
        for chunk in chunks:
            self.assertEqual(text[chunk.start:chunk.end], chunk.text)

    def test_zero_overlap_does_not_repeat_text(self) -> None:
        text = "abcdefghij" * 3
        chunks = split_chunks(text, size=10, overlap=0, prefer_sentence_end=False)
        self.assertEqual("".join(chunk.text for chunk in chunks), text)

    def test_sentence_boundary_ends_chunk_after_punctuation(self) -> None:
        text = "第一句很长很长很长。第二句也很长很长。第三句收尾。"
        chunks = split_chunks(text, size=18, overlap=4)
        self.assertTrue(chunks[0].text.endswith("。"))
        self.assertLessEqual(len(chunks[0].text), 18)

    def test_crlf_is_normalized_and_output_is_reproducible(self) -> None:
        text = "第一段内容。\r\n第二段内容。\r\n第三段内容。"
        first = split_chunks(text, size=10, overlap=2)
        second = split_chunks(text, size=10, overlap=2)
        self.assertEqual(first, second)
        for chunk in first:
            self.assertNotIn("\r", chunk.text)
        self.assertTrue(all(len(chunk.checksum) == 16 for chunk in first))

    def test_invalid_parameters_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            split_chunks("text", size=0)
        with self.assertRaises(ValueError):
            split_chunks("text", size=10, overlap=-1)
        with self.assertRaises(ValueError):
            split_chunks("text", size=10, overlap=10)


def demo() -> None:
    text = "第一句讲清背景。第二句给出方法，并解释为什么需要重叠窗口。第三句说明如何验证可复现性。最后一句总结。"
    chunks = split_chunks(text, size=24, overlap=6)
    for chunk in chunks:
        print(f"#{chunk.index} [{chunk.start}:{chunk.end}] {chunk.checksum} {chunk.text!r}")


if __name__ == "__main__":
    demo()
~~~

## 工程思考

切分规则必须是纯函数：相同输入与参数永远得到相同结果，不依赖当前时间、随机数或系统换行。示例里把 `checksum` 一起写进块对象，回归评测时可以直接比较“切分后的块集合是否变化”，而不是只看召回分数波动。

句子边界对齐做了一个折中：只在窗口后半段寻找标点。如果整段都在前半段找，块会越来越短，极端情况下每个句号就切一块；只在后半段找，则块长度至少是窗口的一半左右，同时大多数情况下不会切断句子。找不到标点时退回硬切，保证规则永远前进、不会死循环。

重叠长度也不是越大越好：重叠会增加索引体积和检索结果重复，通常设为 `size` 的 10%–20% 足够覆盖跨块答案。真正上线前，应把 `size`、`overlap`、`prefer_sentence_end` 与嵌入模型版本一起写入配置，并对固定问题集跑离线评测；升级切分规则后重建索引，同时保留旧索引做对比。

## 升级方向

字符数只是近似，生产环境通常按 token 计数，并结合 Markdown 标题层级做结构化切分（按章节切，再在章节内滑窗）；还可以做“小块检索、大块回填”的父子块策略。无论采用哪种策略，都建议保留块的位置与校验值，让切分规则、索引版本与评测结果能互相对照。

## 参考资料

- [LangChain Text Splitters](https://python.langchain.com/docs/concepts/text_splitters/)
- [LlamaIndex: Node Parsers / Text Splitters](https://docs.llamaindex.ai/en/stable/module_guides/loading/node_parsers/)
- [Python hashlib](https://docs.python.org/3/library/hashlib.html)
