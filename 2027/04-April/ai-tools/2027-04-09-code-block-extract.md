---
title: "提取模型输出里的代码块：语言标签、嵌套围栏与未闭合处理"
date: 2027-04-09
category: ai-tools
tags: [ai-tools, markdown, code-block, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 提取模型输出里的代码块：语言标签、嵌套围栏与未闭合处理

## 真实痛点

让模型写代码，它回一段带说明的 Markdown：`这是实现：` + 三个反引号包起来的 Python 代码 + `希望有帮助`。要把代码存成文件或拿去执行，得先把代码块从文本里拆出来——但细节不少：语言标签可能带空格或额外信息（`` ```python title=demo ``）；模型讲 Markdown 语法时会用四个反引号包住三个反引号（嵌套围栏）；输出被 token 上限截断时最后一个代码块可能没闭合。写一个提取器返回每个块的语言、内容、起始行号与是否闭合。

## 核心原理

- **扫描**：逐行遍历 `text.splitlines()`；行首（去掉前导空白后）以三个反引号开头时进入代码块：
  - 若以四个反引号开头，围栏长度记为 4，否则为 3——闭合行必须与围栏完全相同（`line.strip() == fence`），所以四个反引号的块里可以安全包含三个反引号；
  - 语言标签取围栏后剩余的文本并 `strip`，空则为 `None`；
  - 从下一行开始收集内容直到遇到闭合围栏；到结尾都没遇到则 `closed=False`，内容保留到文本末尾。
- **`extract_code_blocks(text)`** 返回 `[{"language", "content", "start_line", "closed"}]`，`start_line` 是围栏所在行号（从 1 开始）。
- 行内单反引号（`` `code` ``）不触发代码块；块内缩进与空行原样保留。

## 完整可运行代码

保存为 `code_block_extract.py`，要求 Python 3.11+，只使用标准库。测试覆盖单代码块、无语言标签、多代码块与行号、四反引号嵌套三反引号、未闭合块、空块、语言标签去空白、行内反引号忽略、空文本、内容缩进与空行保留、块前后说明文字，以及带额外信息的语言标签。

~~~bash
python -m unittest -v code_block_extract
~~~

完整代码如下：

~~~python
"""从 Markdown 文本中提取代码块：语言标签、内容与位置。"""


def extract_code_blocks(text):
    blocks = []
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        stripped = lines[index].lstrip()
        if stripped.startswith("```"):
            fence = "````" if stripped.startswith("````") else "```"
            language = stripped[len(fence):].strip() or None
            start_line = index + 1
            content = []
            index += 1
            closed = False
            while index < len(lines):
                if lines[index].strip() == fence:
                    closed = True
                    break
                content.append(lines[index])
                index += 1
            blocks.append(
                {
                    "language": language,
                    "content": "\n".join(content),
                    "start_line": start_line,
                    "closed": closed,
                }
            )
            index += 1
        else:
            index += 1
    return blocks


if __name__ == "__main__":
    import unittest

    class CodeBlockExtractTest(unittest.TestCase):
        def test_single_block(self):
            text = "```python\nprint(1)\n```"
            self.assertEqual(
                extract_code_blocks(text),
                [{"language": "python", "content": "print(1)", "start_line": 1, "closed": True}],
            )

        def test_no_language(self):
            blocks = extract_code_blocks("```\nhello\n```")
            self.assertIsNone(blocks[0]["language"])
            self.assertEqual(blocks[0]["content"], "hello")

        def test_multiple_blocks_with_positions(self):
            text = "intro\n```bash\nls\n```\nmiddle\n```python\nx = 1\n```\n"
            blocks = extract_code_blocks(text)
            self.assertEqual(len(blocks), 2)
            self.assertEqual(blocks[0]["start_line"], 2)
            self.assertEqual(blocks[1]["start_line"], 6)
            self.assertEqual(blocks[1]["language"], "python")

        def test_four_backtick_fence_contains_triple(self):
            text = "````markdown\n```python\nx = 1\n```\n````"
            blocks = extract_code_blocks(text)
            self.assertEqual(len(blocks), 1)
            self.assertEqual(blocks[0]["language"], "markdown")
            self.assertEqual(blocks[0]["content"], "```python\nx = 1\n```")
            self.assertTrue(blocks[0]["closed"])

        def test_unclosed_block(self):
            blocks = extract_code_blocks("```python\nx = 1\ny = 2\n")
            self.assertEqual(len(blocks), 1)
            self.assertFalse(blocks[0]["closed"])
            self.assertEqual(blocks[0]["content"], "x = 1\ny = 2")

        def test_empty_block(self):
            blocks = extract_code_blocks("```\n```")
            self.assertEqual(blocks[0]["content"], "")
            self.assertTrue(blocks[0]["closed"])

        def test_language_whitespace_trimmed(self):
            self.assertEqual(extract_code_blocks("``` python \nx\n```")[0]["language"], "python")

        def test_inline_backticks_ignored(self):
            self.assertEqual(extract_code_blocks("use `code` here"), [])

        def test_empty_text(self):
            self.assertEqual(extract_code_blocks(""), [])

        def test_content_keeps_indentation_and_blank_lines(self):
            text = "```python\ndef f():\n    return 1\n\n# end\n```"
            self.assertEqual(extract_code_blocks(text)[0]["content"], "def f():\n    return 1\n\n# end")

        def test_text_around_blocks(self):
            text = "Here is the result:\n```json\n{\"ok\": true}\n```\nThanks."
            blocks = extract_code_blocks(text)
            self.assertEqual(blocks[0]["content"], '{"ok": true}')
            self.assertEqual(blocks[0]["start_line"], 2)

        def test_fence_with_extra_info_string(self):
            self.assertEqual(extract_code_blocks("```python title=demo\nx\n```")[0]["language"], "python title=demo")

    unittest.main()
~~~

## 工程思考

CommonMark 的围栏代码块规则更细：围栏可以缩进最多 3 个空格、可以用反引号或波浪线、信息字符串里反引号不能出现等；这个提取器只处理最常见的反引号围栏，并且用「去前导空白后 startswith」放宽了缩进限制。真实执行模型生成的代码前必须做沙箱或人工审查——提取只是第一步，千万别把 `extract_code_blocks` 的输出直接 `exec`。未闭合的块（`closed=False`）通常意味着输出被截断，可以据此触发「继续生成」或提示用户重试。

把代码保存成文件时用 `language` 映射扩展名（`python` → `.py`、`bash` → `.sh`），未知语言给 `.txt`；多个块按 `start_line` 可以定位到原文位置，方便在 UI 里高亮。

## 升级方向

可以支持波浪线围栏与缩进规则、解析信息字符串里的键值对、把语言映射到文件扩展名、检测未闭合块并触发续写、提取块内首个错误行号，以及配合沙箱执行做安全校验。

## 参考资料

- [CommonMark Spec: Fenced code blocks](https://spec.commonmark.org/0.31.2/#fenced-code-blocks)
- [GitHub Flavored Markdown Spec: Fenced code blocks](https://github.github.com/gfm/#fenced-code-blocks)
- [GitHub Docs: Creating and highlighting code blocks](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/creating-and-highlighting-code-blocks)
- [Python str.splitlines()](https://docs.python.org/3/library/stdtypes.html#str.splitlines)
