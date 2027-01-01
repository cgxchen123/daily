---
title: "源码里的隐形字符：检测零宽、双向控制符与标签字符"
date: 2027-04-21
category: security
tags: [security, unicode, trojan-source, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 源码里的隐形字符：检测零宽、双向控制符与标签字符

## 真实痛点

2021 年的 Trojan Source 攻击（CVE-2021-42574）演示了怎样用 Unicode 双向控制字符让代码在编辑器里「看起来」和编译器实际执行的不一样——评审看到的注释，实际被渲染成了可执行代码。除此之外，零宽字符、BOM 和 Unicode 标签字符都能在普通文本里藏东西或制造同名标识符。肉眼几乎无法发现它们，写一个扫描器：逐字符分类、给出码点和 Unicode 名称，并提供剔除与汇总。

## 核心原理

- **`classify_char(ch)`**：把字符分成四类或返回 `None`：
  - `zero_width`：`U+200B`–`U+200D`、`U+2060`、`U+FEFF`；
  - `bidi_control`：`U+200E`、`U+200F`、`U+202A`–`U+202E`、`U+2066`–`U+2069`；
  - `tag_character`：`U+E0000`–`U+E007F`；
  - `invisible_other`：`U+00AD`、`U+180E`、`U+2061`–`U+2064`。
- **`scan_hidden_characters(text)`**：按顺序返回 `{"index", "codepoint", "name", "category"}`，码点格式 `U+XXXX`，名称取 `unicodedata.name(ch, "UNKNOWN")`。
- **`strip_hidden_characters(text)`**：只移除命中上述类别的字符，其余原样保留。
- **`has_bidi_controls(text)`**：是否含双向控制符（Trojan Source 的核心风险）。
- **`summarize_hidden_characters(text)`**：返回 `{"count", "by_category", "bidi", "safe"}`，`safe` 为没有任何命中。

## 完整可运行代码

保存为 `hidden_chars_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖普通文本安全、零宽空格带位置检测、BOM、RLO 双向控制符（名称含 `RIGHT-TO-LEFT OVERRIDE`）、PDF 与隔离符、标签字符、软连字符、带重音字母不误报、中文与 emoji 不误报、多个命中按顺序、剔除只删隐藏字符、剔除不改普通文本、只有零宽时 `has_bidi_controls` 为假、汇总按类别计数，以及普通字符分类返回 `None`。

~~~bash
python -m unittest -v hidden_chars_check
~~~

完整代码如下：

~~~python
"""Detect invisible and bidirectional control characters in text."""

from __future__ import annotations

import unicodedata

ZERO_WIDTH = frozenset({0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF})
BIDI_CONTROLS = frozenset({0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A)})
INVISIBLE_OTHER = frozenset({0x00AD, 0x180E, 0x2061, 0x2062, 0x2063, 0x2064})
TAG_START = 0xE0000
TAG_END = 0xE007F


def classify_char(ch: str) -> str | None:
    cp = ord(ch)
    if cp in ZERO_WIDTH:
        return "zero_width"
    if cp in BIDI_CONTROLS:
        return "bidi_control"
    if TAG_START <= cp <= TAG_END:
        return "tag_character"
    if cp in INVISIBLE_OTHER:
        return "invisible_other"
    return None


def scan_hidden_characters(text: str) -> list[dict]:
    findings: list[dict] = []
    for index, ch in enumerate(text):
        kind = classify_char(ch)
        if kind is None:
            continue
        findings.append(
            {
                "index": index,
                "codepoint": f"U+{ord(ch):04X}",
                "name": unicodedata.name(ch, "UNKNOWN"),
                "category": kind,
            }
        )
    return findings


def strip_hidden_characters(text: str) -> str:
    return "".join(ch for ch in text if classify_char(ch) is None)


def has_bidi_controls(text: str) -> bool:
    return any(classify_char(ch) == "bidi_control" for ch in text)


def summarize_hidden_characters(text: str) -> dict:
    findings = scan_hidden_characters(text)
    by_category: dict[str, int] = {}
    for finding in findings:
        category = finding["category"]
        by_category[category] = by_category.get(category, 0) + 1
    return {
        "count": len(findings),
        "by_category": by_category,
        "bidi": any(finding["category"] == "bidi_control" for finding in findings),
        "safe": not findings,
    }


if __name__ == "__main__":
    import unittest

    ZWSP = "\u200b"
    BOM = "\ufeff"
    RLO = "\u202e"
    PDF = "\u202c"
    LRI = "\u2066"
    PDI = "\u2069"
    SOFT_HYPHEN = "\u00ad"
    TAG_A = "\U000e0041"

    class HiddenCharsCheckTests(unittest.TestCase):
        def test_plain_text_is_safe(self):
            text = "def add(a, b):\n    return a + b\n"
            self.assertEqual(scan_hidden_characters(text), [])
            self.assertTrue(summarize_hidden_characters(text)["safe"])

        def test_zero_width_space_detected_with_index(self):
            text = f"pass{ZWSP}word"
            findings = scan_hidden_characters(text)
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0]["index"], 4)
            self.assertEqual(findings[0]["codepoint"], "U+200B")
            self.assertEqual(findings[0]["category"], "zero_width")

        def test_bom_detected(self):
            findings = scan_hidden_characters(f"{BOM}hello")
            self.assertEqual(findings[0]["codepoint"], "U+FEFF")
            self.assertEqual(findings[0]["category"], "zero_width")

        def test_rlo_detected_as_bidi(self):
            text = f"if (access_level != 'user') {{ // {RLO}check\n"
            findings = scan_hidden_characters(text)
            self.assertEqual(findings[0]["codepoint"], "U+202E")
            self.assertEqual(findings[0]["category"], "bidi_control")
            self.assertIn("RIGHT-TO-LEFT OVERRIDE", findings[0]["name"])
            self.assertTrue(has_bidi_controls(text))

        def test_pdf_and_isolates_detected(self):
            text = f"a{PDF}b{LRI}c{PDI}d"
            codes = [finding["codepoint"] for finding in scan_hidden_characters(text)]
            self.assertEqual(codes, ["U+202C", "U+2066", "U+2069"])

        def test_tag_character_detected(self):
            findings = scan_hidden_characters(f"x{TAG_A}y")
            self.assertEqual(findings[0]["category"], "tag_character")
            self.assertEqual(findings[0]["codepoint"], "U+E0041")

        def test_soft_hyphen_detected_as_invisible_other(self):
            findings = scan_hidden_characters(f"co{SOFT_HYPHEN}operate")
            self.assertEqual(findings[0]["category"], "invisible_other")
            self.assertEqual(findings[0]["codepoint"], "U+00AD")

        def test_accented_letters_not_flagged(self):
            self.assertEqual(scan_hidden_characters("café naïve"), [])

        def test_chinese_and_emoji_not_flagged(self):
            self.assertEqual(scan_hidden_characters("中文测试 🚀 完成"), [])

        def test_multiple_findings_in_order(self):
            text = f"a{ZWSP}b{RLO}c{ZWSP}"
            findings = scan_hidden_characters(text)
            self.assertEqual([f["index"] for f in findings], [1, 3, 5])
            self.assertEqual([f["category"] for f in findings], ["zero_width", "bidi_control", "zero_width"])

        def test_strip_removes_only_hidden_chars(self):
            text = f"he{ZWSP}llo{RLO} world"
            self.assertEqual(strip_hidden_characters(text), "hello world")

        def test_strip_leaves_normal_text_unchanged(self):
            text = "print('hello')\n"
            self.assertEqual(strip_hidden_characters(text), text)

        def test_has_bidi_controls_false_for_zero_width_only(self):
            self.assertFalse(has_bidi_controls(f"a{ZWSP}b"))

        def test_summarize_counts_by_category(self):
            text = f"a{ZWSP}b{BOM}c{RLO}d{SOFT_HYPHEN}"
            summary = summarize_hidden_characters(text)
            self.assertEqual(summary["count"], 4)
            self.assertEqual(summary["by_category"], {"zero_width": 2, "bidi_control": 1, "invisible_other": 1})
            self.assertTrue(summary["bidi"])
            self.assertFalse(summary["safe"])

        def test_summarize_safe_text(self):
            summary = summarize_hidden_characters("normal text")
            self.assertEqual(summary, {"count": 0, "by_category": {}, "bidi": False, "safe": True})

        def test_classify_char_returns_none_for_regular_chars(self):
            self.assertIsNone(classify_char("a"))
            self.assertIsNone(classify_char("\n"))
            self.assertIsNone(classify_char("中"))

    unittest.main()
~~~

## 工程思考

这类扫描适合放在 CI 的文本检查步骤：对变更的源码、Markdown、配置文件跑一遍，发现 `bidi_control` 直接失败（人工确认前不合并），`zero_width` 与 `tag_character` 给出警告。注意不要把检查结果直接当恶意证据——从网页或文档复制粘贴的文本里经常混入零宽空格或 BOM，很多只是格式噪音；真正危险的是**双向控制符出现在代码或注释里**，以及标识符里混入不可见字符制造视觉混淆。

`strip_hidden_characters` 可以用于清洗用户输入或导入的文本，但清洗会改变内容，建议先扫描记录再决定是否剔除。Unicode 字符集很大，本检查聚焦常见的不可见与双向控制字符，按需可以扩展变体选择符（`U+FE00`–`U+FE0F`）等类别。

## 升级方向

可以支持变体选择符与组合字符异常检测、按文件类型设置不同策略（代码严格、文档宽松）、输出带上下文的警告行号、与 pre-commit 钩子集成，以及检测同形异义字符（homoglyph）造成的标识符混淆。

## 参考资料

- [Trojan Source: Invisible Vulnerabilities](https://trojansource.codes/)
- [CVE-2021-42574](https://nvd.nist.gov/vuln/detail/CVE-2021-42574)
- [Unicode UAX #9: Unicode Bidirectional Algorithm](https://www.unicode.org/reports/tr9/)
- [Python unicodedata — Unicode Database](https://docs.python.org/3/library/unicodedata.html)
