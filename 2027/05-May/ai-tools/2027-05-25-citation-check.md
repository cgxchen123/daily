---
title: "模型说“根据资料 3”但资料只有 2 条：RAG 答案引用校验"
date: 2027-05-25
category: ai-tools
tags: [ai-tools, rag, citation, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 模型说“根据资料 3”但资料只有 2 条：RAG 答案引用校验

## 真实痛点

让模型在 RAG 回答里标注引用来源（`[1]`、`[2, 3]`），上线后总会遇到几种翻车：引用了不存在的编号（资料只有 2 条却写 `[5]`）、把编号写成 `[0]`、或者干脆一条都没引用。更隐蔽的是「引用了但没覆盖」——检索回来 3 篇文档，模型只用了 1 篇，另外两篇是不是白检索了？人工逐条核对不现实。本文写一个后处理校验器：提取答案中的数字引用，与来源列表比对，输出越界编号、未被引用的来源和整体状态，校验不过的答案可以打回重生成或降级展示。

## 核心原理

- **`extract_citations(answer)`**：正则 `\[(\d+(?:\s*,\s*\d+)*)\]` 匹配 `[1]`、`[1][2]`（两个独立匹配）和 `[1, 2]`（逗号分隔展开为 `1`、`2`），按出现顺序返回，保留重复；`[abc]`、`[1a]`、`[1.5]` 这类非纯数字方括号不算引用。
- **`check_citations(answer, sources)`**：
  - `cited`：所有引用编号（含重复，按出现顺序）；
  - `used`：去重排序后的合法编号（`1 <= n <= len(sources)`）；
  - `invalid`：越界编号（`< 1` 或 `> len(sources)`），去重排序；
  - `unused`：来源列表里没被任何合法引用指向的 1-based 编号；
  - `ok`：有 `invalid` 为 `False`；`sources` 非空却一条都没引用也为 `False`；其余为 `True`。
- **`strip_citations(answer)`**：去掉所有引用标记，用于「只给结论不给编号」的展示模式。
- **`format_report(result)`**：多行文本摘要，列出 `citations`、`used`、`invalid`、`unused` 和最终 `status`。

## 完整可运行代码

保存为 `citation_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖单引用、相邻 `[1][2]`、逗号分隔、顺序与重复保留、非数字方括号忽略、空答案、全部合法、越界编号、零编号、未引用来源、无引用有来源失败、无引用无来源通过、有引用无来源判非法、混合合法与越界、重复引用去重、`strip_citations`、报表含问题与通过两种输出，共 18 个用例。

~~~bash
python -m unittest -v citation_check
~~~

完整代码如下：

~~~python
"""Validate numeric citations like [1] or [1, 2] in RAG answers."""

from __future__ import annotations

import re

CITATION_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def extract_citations(answer: str) -> list[int]:
    numbers: list[int] = []
    for match in CITATION_RE.finditer(answer):
        for part in match.group(1).split(","):
            numbers.append(int(part.strip()))
    return numbers


def strip_citations(answer: str) -> str:
    return CITATION_RE.sub("", answer)


def check_citations(answer: str, sources: list[str]) -> dict:
    cited = extract_citations(answer)
    invalid = sorted({number for number in cited if number < 1 or number > len(sources)})
    used = sorted({number for number in cited if 1 <= number <= len(sources)})
    unused = [index + 1 for index in range(len(sources)) if (index + 1) not in used]
    if invalid:
        ok = False
    elif sources and not used:
        ok = False
    else:
        ok = True
    return {"cited": cited, "used": used, "invalid": invalid, "unused": unused, "ok": ok}


def format_report(result: dict) -> str:
    lines = [f"citations: {result['cited']}", f"used: {result['used']}"]
    if result["invalid"]:
        lines.append(f"invalid (out of range): {result['invalid']}")
    if result["unused"]:
        lines.append(f"unused sources: {result['unused']}")
    lines.append("status: ok" if result["ok"] else "status: needs review")
    return "\n".join(lines)


if __name__ == "__main__":
    import unittest

    class CitationCheckTests(unittest.TestCase):
        def test_extract_single(self):
            self.assertEqual(extract_citations("答案来自资料 [1]。"), [1])

        def test_extract_adjacent_markers(self):
            self.assertEqual(extract_citations("见 [1][2] 两处。"), [1, 2])

        def test_extract_comma_separated(self):
            self.assertEqual(extract_citations("综合 [1, 2] 的说法。"), [1, 2])

        def test_extract_preserves_order_and_duplicates(self):
            self.assertEqual(extract_citations("[2] 先说，[1] 后说，再 [2]"), [2, 1, 2])

        def test_non_numeric_brackets_ignored(self):
            self.assertEqual(extract_citations("[abc] [1a] [ ] [1.5]"), [])

        def test_empty_answer(self):
            self.assertEqual(extract_citations(""), [])

        def test_check_all_valid(self):
            result = check_citations("答案 [1] 和 [2]", ["a", "b"])
            self.assertTrue(result["ok"])
            self.assertEqual(result["unused"], [])
            self.assertEqual(result["invalid"], [])

        def test_out_of_range_marks_invalid(self):
            result = check_citations("答案 [5]", ["a", "b"])
            self.assertFalse(result["ok"])
            self.assertEqual(result["invalid"], [5])

        def test_zero_is_invalid(self):
            result = check_citations("答案 [0]", ["a"])
            self.assertEqual(result["invalid"], [0])
            self.assertFalse(result["ok"])

        def test_unused_sources_listed(self):
            result = check_citations("只引用 [2]", ["a", "b", "c"])
            self.assertTrue(result["ok"])
            self.assertEqual(result["unused"], [1, 3])

        def test_no_citations_with_sources_fails(self):
            result = check_citations("没有引用", ["a", "b"])
            self.assertFalse(result["ok"])
            self.assertEqual(result["unused"], [1, 2])

        def test_no_citations_no_sources_ok(self):
            result = check_citations("没有引用", [])
            self.assertTrue(result["ok"])
            self.assertEqual(result["unused"], [])

        def test_citations_without_sources_invalid(self):
            result = check_citations("答案 [1]", [])
            self.assertFalse(result["ok"])
            self.assertEqual(result["invalid"], [1])

        def test_mixed_valid_and_invalid(self):
            result = check_citations("[1] 和 [4]", ["a", "b"])
            self.assertEqual(result["used"], [1])
            self.assertEqual(result["invalid"], [4])
            self.assertEqual(result["unused"], [2])
            self.assertFalse(result["ok"])

        def test_duplicate_citations_deduplicated_in_used(self):
            result = check_citations("[1] 再 [1, 1]", ["a"])
            self.assertEqual(result["cited"], [1, 1, 1])
            self.assertEqual(result["used"], [1])

        def test_strip_citations(self):
            self.assertEqual(strip_citations("答案来自资料 [1]，另见 [2, 3]。"), "答案来自资料 ，另见 。")

        def test_format_report_with_issues(self):
            report = format_report(check_citations("[4]", ["a"]))
            self.assertIn("invalid (out of range): [4]", report)
            self.assertIn("unused sources: [1]", report)
            self.assertIn("status: needs review", report)

        def test_format_report_ok(self):
            report = format_report(check_citations("[1]", ["a"]))
            self.assertIn("status: ok", report)
            self.assertNotIn("invalid", report)

    unittest.main()
~~~

## 工程思考

为什么用「编号对应来源位置」而不是让模型直接输出文档 ID？编号短、模型不容易写错，而且来源列表本来就在上下文里按顺序编号。但模型仍然可能编造编号——所以 `invalid` 必须单独列出来，而不是简单过滤掉：出现越界引用通常说明模型在「硬凑引用」，这条答案的可信度本身就存疑。

`ok` 的判定为什么把「有来源却零引用」算失败？如果检索到了资料，提示词也要求标注引用，模型一个编号都没写，要么是提示词没遵守，要么是答案根本没用到资料（可能凭记忆瞎答）。两种都值得人工看一眼。反过来，如果这次请求本来就没有检索来源，答案里也不该出现引用——出现了就进 `invalid`。

`unused` 不直接判失败：模型只挑最相关的 1~2 篇引用是正常的，但把未引用的来源列出来，方便排查「检索召回了一堆无关文档」或者「答案漏掉了关键资料」。和上下文裁剪、重排序配合起来看很有价值。

## 升级方向

可以支持 `[1-3]` 范围写法、把引用编号渲染成带链接的角标、把 `invalid` 的答案自动触发一次重生成，或者结合句子级切分统计「每句话的引用覆盖率」。

## 参考资料

- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
- [Enabling Large Language Models to Generate Text with Citations (arXiv:2305.14627)](https://arxiv.org/abs/2305.14627)
- [Lost in the Middle: How Language Models Use Long Contexts (arXiv:2307.03172)](https://arxiv.org/abs/2307.03172)
