---
title: "看起来一样的字符为什么不相等：比较与存储前先做 Unicode 规范化"
date: 2026-12-31
category: python
tags: [python, unicode, 文本处理, 规范化]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 看起来一样的字符为什么不相等：比较与存储前先做 Unicode 规范化

> 补档说明：本文归档日期为 2026-12-31；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

用户输入的名字 `Café`，从网页表单复制来的是预组合字符 `\u00e9`（一个码点），从 macOS 文件名或某些输入法来的是 `e` 加组合重音 `\u0301`（两个码点）。人眼看起来一模一样，Python 里 `"Caf\u00e9" == "Cafe\u0301"` 却是 `False`，长度也不一样（4 对 5）。同样的坑还有全角 `ＡＢＣ` 与半角 `ABC`、`Straße` 与 `STRASSE`。

后果很具体：登录名重复注册、数据库唯一索引冲突、搜索去重漏掉同一条记录、缓存键命中不了。解决办法不是到处写 `lower()`，而是先统一 Unicode 规范化形式，再把“展示”和“比较”分开处理。

## 核心原理

- **四种规范化形式**：NFC 先规范分解再按规范顺序合成（展示与存储最常用）；NFD 只做规范分解（macOS 文件系统常用）；NFKC、NFKD 在分解时还会折叠兼容字符，比如全角 `Ａ` 变成 `A`、`①` 变成 `1`、`ﬁ` 变成 `fi`。
- **`unicodedata.normalize(form, text)`**：按指定形式转换；`unicodedata.is_normalized(form, text)` 判断文本是否已经是该形式，可以拿来做脏数据巡检。
- **`casefold()` 而不是 `lower()`**：`"Straße".lower()` 还是 `straße`，`casefold()` 得到 `strasse`，跨语言大小写比较更彻底。
- **展示与比较分离**：`display_name()` 用 NFC，保留全角字符的原样外观；`fold_identifier()` 用 NFKC 加 casefold 生成比较键，只用于比较不用于展示；`search_key()` 在比较键基础上再折叠空白，把全角空格、连续空格统一成一个空格。
- **组合字符检查**：`unicodedata.combining(ch)` 返回非零表示这是组合字符，`has_combining_marks()` 可以快速发现还没合成的分解形式文本。
- **NFKC 的边界**：它会改变可见字符，不能直接拿来做展示、密码哈希或签名原文；比较键单独存一列，原文照原样保存。

## 完整可运行代码

保存为 `unicode_norm.py`，要求 Python 3.11+，只使用标准库。测试覆盖 NFC 合成、NFD 分解、非法形式报错、`is_normalized` 判断、NFKC 兼容折叠、展示保留全角、`casefold` 展开 `ß`、跨形式标识符比较、搜索键空白折叠和组合字符检测。

~~~bash
python -m unittest -v unicode_norm
~~~

完整代码如下：

~~~python
"""Unicode 规范化：比较、搜索与展示前统一文本形式。"""

import unicodedata

FORM_CHOICES = ("NFC", "NFD", "NFKC", "NFKD")


def normalize_text(text: str, form: str = "NFC") -> str:
    if form not in FORM_CHOICES:
        raise ValueError(f"unsupported normalization form: {form}")
    return unicodedata.normalize(form, text)


def is_normalized(text: str, form: str = "NFC") -> bool:
    return unicodedata.is_normalized(form, text)


def display_name(text: str) -> str:
    return normalize_text(text, "NFC")


def fold_identifier(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold()


def same_identifier(left: str, right: str) -> bool:
    return fold_identifier(left) == fold_identifier(right)


def search_key(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(folded.split())


def has_combining_marks(text: str) -> bool:
    return any(unicodedata.combining(ch) for ch in text)


if __name__ == "__main__":
    import unittest

    class UnicodeNormTest(unittest.TestCase):
        def test_nfc_composes_combining_mark(self):
            composed = normalize_text("e\u0301")
            self.assertEqual(composed, "\u00e9")
            self.assertEqual(len(composed), 1)

        def test_nfd_decomposes_precomposed(self):
            decomposed = normalize_text("\u00e9", "NFD")
            self.assertEqual(decomposed, "e\u0301")
            self.assertEqual(len(decomposed), 2)

        def test_unknown_form_raises(self):
            with self.assertRaises(ValueError):
                normalize_text("abc", "NFX")

        def test_is_normalized_detects_decomposed_text(self):
            self.assertFalse(is_normalized("e\u0301", "NFC"))
            self.assertTrue(is_normalized("\u00e9", "NFC"))

        def test_nfkc_folds_compatibility_characters(self):
            self.assertEqual(
                normalize_text("\uff21\uff22\uff23\uff11\uff12", "NFKC"), "ABC12"
            )
            self.assertEqual(normalize_text("\u2460", "NFKC"), "1")

        def test_display_name_keeps_fullwidth(self):
            self.assertEqual(display_name("\uff21\uff22\uff23"), "\uff21\uff22\uff23")

        def test_casefold_expands_sharp_s(self):
            self.assertEqual(fold_identifier("Stra\u00dfe"), "strasse")

        def test_same_identifier_across_forms(self):
            self.assertTrue(same_identifier("Caf\u00e9", "Cafe\u0301"))
            self.assertTrue(
                same_identifier(
                    "USER@Example.COM", "\uff55\uff53\uff45\uff52@example.com"
                )
            )
            self.assertFalse(same_identifier("user1", "user2"))

        def test_search_key_collapses_whitespace(self):
            self.assertEqual(search_key("  Hello\u3000  World  "), "hello world")

        def test_has_combining_marks(self):
            self.assertTrue(has_combining_marks("cafe\u0301"))
            self.assertFalse(has_combining_marks(display_name("cafe\u0301")))

    unittest.main()
~~~

## 工程思考

落地时最稳的做法是“原文加比较键”：数据库里原文列照原样存（展示时用 NFC 统一外观），另加一列 `normalized` 存 `fold_identifier()` 的结果，唯一索引建在它上面。这样用户不管从哪个系统粘贴全角、分解形式还是不同大小写，都会被识别为同一个标识符，而展示出来的名字不会被悄悄改掉。

密码不要做 NFKC 折叠。规范化会把全角、`ﬁ` 之类的兼容字符折叠成别的字符，相当于悄悄降低了口令空间，还会让“密码里有个特殊符号”变得不可预期；密码只做原样哈希（或至少只做 NFC），比较时用恒定时间比较。

跨平台文件名也是重灾区：macOS 的 HFS+/APFS 倾向返回 NFD 形式，Linux 和 Windows 多是 NFC。同步或去重前统一 `display_name()`，否则同一份文件会被当成两份。另外，NFKC 折不掉西里尔字母 `а` 和拉丁字母 `a` 这种同形异义字符，做用户名或域名校验时要单独限制字符集，不能只靠规范化。

## 升级方向

可以加入同形异义字符检测（用 `unicodedata.name()` 判断西里尔、希腊字母与 ASCII 的视觉混淆）、按语言环境排序（`locale.strxfrm`）、按字形簇计算可见长度（`grapheme` 库），以及在导入数据时用 `is_normalized()` 生成脏数据巡检报告。

## 参考资料

- [Python unicodedata](https://docs.python.org/3/library/unicodedata.html)
- [Unicode Standard Annex #15: Unicode Normalization Forms](https://unicode.org/reports/tr15/)
- [Python str.casefold](https://docs.python.org/3/library/stdtypes.html#str.casefold)
- [Unicode FAQ: Normalization](https://www.unicode.org/faq/normalization.html)
