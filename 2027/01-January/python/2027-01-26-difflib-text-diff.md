---
title: "配置改了什么一眼看清：用 difflib 生成统一差异与相似度"
date: 2027-01-26
category: python
tags: [python, difflib, diff, 文本处理]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 配置改了什么一眼看清：用 difflib 生成统一差异与相似度

## 真实痛点

配置变更、生成文件漂移、文档修订，光看新旧两份文本很难看出改了哪几行；自己逐行比对又容易漏掉插入和删除。标准库 `difflib` 提供了现成的工具：`unified_diff` 生成和 `git diff` 同格式的统一差异，`ndiff` 统计新增与删除行数，`SequenceMatcher` 算相似度、给出变更块的位置。把这几样封装成小函数，变更预览、漂移检查、审计日志都能直接用。

## 核心原理

- **`unified_diff_text(old, new, fromfile, tofile, context)`**：按行切分后用 `difflib.unified_diff` 生成 `---`、`+++`、`@@` 与 `+`/`-` 行的统一差异；`lineterm=""` 避免每行多出换行，`context` 控制上下文行数（0 表示只显示变更行）。
- **`diff_summary(old, new)`**：用 `ndiff` 逐行比对，统计 `+ ` 开头的新增行数与 `- ` 开头的删除行数，返回 `{"added": ..., "removed": ...}`。
- **`similarity_ratio(old, new)`**：用 `SequenceMatcher(None, old, new).ratio()` 算字符级相似度，范围 0 到 1；两边都为空时返回 1.0（完全相同）。
- **`changed_blocks(old, new)`**：按行比较后取 `get_opcodes()` 中非 `equal` 的块，返回 `(tag, old_start, old_end, new_start, new_end)`，`tag` 是 `replace`、`delete` 或 `insert`，方便定位具体行范围。

## 完整可运行代码

保存为 `text_diff.py`，要求 Python 3.11+，只使用标准库。测试覆盖相同文本空差异、统一差异包含增删行与文件头、增删行数统计、相同文本零统计、相似度 1.0 与空文本、部分相似与完全不同、replace 块、insert 与 delete 块、自定义标签与上下文行数。

~~~bash
python -m unittest -v text_diff
~~~

完整代码如下：

~~~python
"""文本差异：统一 diff、变更摘要与相似度。"""

import difflib


def unified_diff_text(old, new, fromfile="old", tofile="new", context=3):
    return "\n".join(
        difflib.unified_diff(
            old.splitlines(),
            new.splitlines(),
            fromfile=fromfile,
            tofile=tofile,
            lineterm="",
            n=context,
        )
    )


def diff_summary(old, new):
    added = 0
    removed = 0
    for line in difflib.ndiff(old.splitlines(), new.splitlines()):
        if line.startswith("+ "):
            added += 1
        elif line.startswith("- "):
            removed += 1
    return {"added": added, "removed": removed}


def similarity_ratio(old, new):
    if not old and not new:
        return 1.0
    return difflib.SequenceMatcher(None, old, new).ratio()


def changed_blocks(old, new):
    matcher = difflib.SequenceMatcher(None, old.splitlines(), new.splitlines())
    return [op for op in matcher.get_opcodes() if op[0] != "equal"]


if __name__ == "__main__":
    import unittest

    class TextDiffTest(unittest.TestCase):
        def test_identical_texts_have_empty_diff(self):
            self.assertEqual(unified_diff_text("a\nb\n", "a\nb\n"), "")

        def test_unified_diff_shows_added_and_removed_lines(self):
            diff = unified_diff_text("a\nb\n", "a\nc\n")
            self.assertIn("--- old", diff)
            self.assertIn("+++ new", diff)
            self.assertIn("@@", diff)
            self.assertIn("-b", diff)
            self.assertIn("+c", diff)

        def test_diff_summary_counts(self):
            summary = diff_summary("a\nb\nc", "a\nc\nd\ne")
            self.assertEqual(summary, {"added": 2, "removed": 1})

        def test_diff_summary_identical_is_zero(self):
            self.assertEqual(diff_summary("a\nb", "a\nb"), {"added": 0, "removed": 0})

        def test_similarity_identical_is_one(self):
            self.assertEqual(similarity_ratio("abc", "abc"), 1.0)

        def test_similarity_empty_both_is_one(self):
            self.assertEqual(similarity_ratio("", ""), 1.0)

        def test_similarity_partial_and_different(self):
            self.assertAlmostEqual(similarity_ratio("abc", "abd"), 2 / 3)
            self.assertEqual(similarity_ratio("abcdef", "xyz"), 0.0)

        def test_changed_blocks_replace(self):
            self.assertEqual(
                changed_blocks("a\nb\nc", "a\nx\nc"), [("replace", 1, 2, 1, 2)]
            )

        def test_changed_blocks_insert_and_delete(self):
            self.assertEqual(
                changed_blocks("a\nc", "a\nb\nc"), [("insert", 1, 1, 1, 2)]
            )
            self.assertEqual(
                changed_blocks("a\nb\nc", "a\nc"), [("delete", 1, 2, 1, 1)]
            )

        def test_unified_diff_custom_labels_and_context(self):
            diff = unified_diff_text(
                "a\nb\nc\nd", "a\nb\nc\ne", fromfile="config.old", tofile="config.new", context=0
            )
            self.assertIn("--- config.old", diff)
            self.assertIn("+++ config.new", diff)
            self.assertNotIn(" a", diff)
            self.assertIn("-d", diff)
            self.assertIn("+e", diff)
            self.assertEqual(changed_blocks("a\nb", "a\nb"), [])

    unittest.main()
~~~

## 工程思考

`splitlines()` 会把末尾换行吃掉，所以“只改了文件末尾有没有换行”这种情况这里的 diff 看不出来；需要的话用 `splitlines(keepends=True)`，或者单独检查末尾换行。`SequenceMatcher.ratio()` 是 `2 * 匹配字符数 / 两边总长` 的近似相似度，不是编辑距离，适合快速判断“改动大不大”，不适合精确度量。

`ndiff` 和 `SequenceMatcher` 在纯 Python 里实现，大文件会比较慢，`unified_diff` 是生成器更省内存；几百行以内的配置文件和文档用它们完全够用，超大文件还是交给 `git diff`。把 `unified_diff_text()` 的输出贴进变更通知或 PR 评论，`changed_blocks()` 的结果用于精确定位哪几行被改，两者配合就能把“配置改了什么”讲清楚。

## 升级方向

可以保留末尾换行标记、按词而不是按行比较（`split()` 后比较词序列）、支持忽略空白差异、输出 HTML 高亮 diff，以及给大文件分段比较。

## 参考资料

- [Python difflib](https://docs.python.org/3/library/difflib.html)
- [Python difflib.unified_diff](https://docs.python.org/3/library/difflib.html#difflib.unified_diff)
- [Python difflib.SequenceMatcher](https://docs.python.org/3/library/difflib.html#difflib.SequenceMatcher)
- [GNU diffutils: Unified Format](https://www.gnu.org/software/diffutils/manual/html_node/Unified-Format.html)
