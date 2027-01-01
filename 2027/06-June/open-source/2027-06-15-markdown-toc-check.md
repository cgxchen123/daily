---
title: "README 目录别和标题对不上：Markdown 锚点检查"
date: 2027-06-15
category: open-source
tags: [open-source, markdown, toc, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# README 目录别和标题对不上：Markdown 锚点检查

## 真实痛点

长 README 开头放一个目录：`- [安装](#安装)`、`- [Quick Start](#quick-start)`——点进去能跳到对应章节。但改标题的时候很容易忘了同步目录：把 `## Quick Start` 改成 `## Quickstart`，目录里的 `#quick-start` 就变成了死链接；或者目录里的锚点写错了大小写、少了连字符。GitHub 的锚点规则说简单也简单（小写、空格转 `-`、去标点），说麻烦也麻烦（中文标题、内联代码、重复标题加后缀）。本文写一个静态检查器：从 Markdown 提取标题、按 GitHub 规则算锚点，再和「目录」章节里的链接比对，报出指向不存在标题的锚点。

## 核心原理

- **`extract_headings(markdown)`**：逐行匹配 `^(#{1,6})\s+(.+?)\s*#*\s*$`，记录 `level` 和 `text`；跟踪 ```` ``` ```` 和 `~~~` 代码围栏，围栏里的 `# 注释` 不算标题。
- **`github_slug(text)`**：
  - 转小写；去掉内联代码的反引号（`The \`config\` file` → `the-config-file`）；链接 `[text](url)` 取文字部分；
  - 逐字符：字母数字（含中文）、`-`、`_` 保留；空白转 `-`；其他标点丢弃。
- **`heading_slugs(headings)`**：按出现顺序生成锚点，重复的标题加 `-1`、`-2` 后缀（GitHub 的行为）。
- **`parse_toc_anchors(markdown, toc_heading="目录")`**：找到标题文字为「目录」的章节，收集其下（直到下一个标题为止）所有 `[text](#anchor)` 链接的锚点；没有目录章节返回空列表。
- **`check_toc(markdown)`**：返回问题列表 `toc anchor not found: #xxx`——目录里每个锚点都必须在文档标题的锚点集合里。

## 完整可运行代码

保存为 `markdown_toc_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖标题级别提取、反引号围栏与波浪线围栏内的 `#` 忽略、slug 小写与空格替换、去标点、保留中文、去内联代码反引号、链接取文字、重复标题加后缀、目录链接的 `-` 与 `*` 写法、合法目录无问题、坏锚点报告、没有目录章节返回空、目录区段在下一个标题处结束、空文档，共 16 个用例。

~~~bash
python -m unittest -v markdown_toc_check
~~~

完整代码如下：

~~~python
"""Check that a Markdown table of contents links to real heading anchors."""

from __future__ import annotations

import re

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
LINK_RE = re.compile(r"\[([^\]]+)\]\(#([^)]+)\)")


def extract_headings(markdown: str) -> list[dict]:
    headings: list[dict] = []
    in_fence = False
    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = HEADING_RE.match(line)
        if match:
            headings.append({"level": len(match.group(1)), "text": match.group(2).strip()})
    return headings


def github_slug(text: str) -> str:
    text = text.strip().lower()
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    chars: list[str] = []
    for ch in text:
        if ch.isalnum() or ch in ("-", "_"):
            chars.append(ch)
        elif ch.isspace():
            chars.append("-")
    return "".join(chars)


def heading_slugs(headings: list[dict]) -> list[str]:
    seen: dict[str, int] = {}
    slugs: list[str] = []
    for heading in headings:
        base = github_slug(heading["text"])
        count = seen.get(base, 0)
        seen[base] = count + 1
        slugs.append(base if count == 0 else f"{base}-{count}")
    return slugs


def parse_toc_anchors(markdown: str, toc_heading: str = "目录") -> list[str]:
    lines = markdown.splitlines()
    start = None
    for index, line in enumerate(lines):
        match = HEADING_RE.match(line)
        if match and match.group(2).strip() == toc_heading:
            start = index + 1
            break
    if start is None:
        return []
    anchors: list[str] = []
    for line in lines[start:]:
        match = HEADING_RE.match(line)
        if match:
            break
        for link in LINK_RE.finditer(line):
            anchors.append(link.group(2))
    return anchors


def check_toc(markdown: str, toc_heading: str = "目录") -> list[str]:
    anchors = parse_toc_anchors(markdown, toc_heading)
    valid = set(heading_slugs(extract_headings(markdown)))
    issues: list[str] = []
    for anchor in anchors:
        if anchor not in valid:
            issues.append(f"toc anchor not found: #{anchor}")
    return issues


if __name__ == "__main__":
    import unittest

    SAMPLE = (
        "# Project\n"
        "\n"
        "## 目录\n"
        "\n"
        "- [安装](#安装)\n"
        "- [Quick Start](#quick-start)\n"
        "\n"
        "## 安装\n"
        "\n"
        "```bash\n"
        "# not a heading\n"
        "pip install project\n"
        "```\n"
        "\n"
        "## Quick Start\n"
        "\n"
        "Run it.\n"
    )

    class MarkdownTocCheckTests(unittest.TestCase):
        def test_extract_heading_levels(self):
            headings = extract_headings("# A\n## B\n### C\n")
            self.assertEqual([h["level"] for h in headings], [1, 2, 3])

        def test_code_fence_hash_ignored(self):
            markdown = "## Real\n```\n# not a heading\n```\n## After\n"
            self.assertEqual([h["text"] for h in extract_headings(markdown)], ["Real", "After"])

        def test_tilde_fence_hash_ignored(self):
            markdown = "~~~\n# comment\n~~~\n## After\n"
            self.assertEqual([h["text"] for h in extract_headings(markdown)], ["After"])

        def test_slug_lowercases_and_replaces_spaces(self):
            self.assertEqual(github_slug("Quick Start"), "quick-start")

        def test_slug_strips_punctuation(self):
            self.assertEqual(github_slug("Hello, World!"), "hello-world")

        def test_slug_keeps_chinese(self):
            self.assertEqual(github_slug("安装 指南"), "安装-指南")

        def test_slug_strips_inline_code_backticks(self):
            self.assertEqual(github_slug("The `config` file"), "the-config-file")

        def test_slug_uses_link_text(self):
            self.assertEqual(github_slug("See [docs](https://example.com)"), "see-docs")

        def test_duplicate_headings_get_suffix(self):
            headings = [{"level": 2, "text": "Notes"}, {"level": 2, "text": "Notes"}, {"level": 2, "text": "Notes"}]
            self.assertEqual(heading_slugs(headings), ["notes", "notes-1", "notes-2"])

        def test_parse_toc_dash_links(self):
            self.assertEqual(parse_toc_anchors(SAMPLE), ["安装", "quick-start"])

        def test_parse_toc_star_links(self):
            markdown = "## 目录\n\n* [A](#a)\n\n## A\n"
            self.assertEqual(parse_toc_anchors(markdown), ["a"])

        def test_sample_toc_is_valid(self):
            self.assertEqual(check_toc(SAMPLE), [])

        def test_broken_anchor_reported(self):
            markdown = "## 目录\n\n- [Missing](#missing-section)\n\n## Real\n"
            self.assertEqual(check_toc(markdown), ["toc anchor not found: #missing-section"])

        def test_missing_toc_section_returns_empty(self):
            self.assertEqual(parse_toc_anchors("# Title\n\n## A\n"), [])
            self.assertEqual(check_toc("# Title\n\n## A\n"), [])

        def test_toc_stops_at_next_heading(self):
            markdown = "## 目录\n\n- [A](#a)\n\n## A\n\n- [Fake](#fake)\n"
            self.assertEqual(parse_toc_anchors(markdown), ["a"])
            self.assertEqual(check_toc(markdown), [])

        def test_empty_document(self):
            self.assertEqual(extract_headings(""), [])
            self.assertEqual(check_toc(""), [])

    unittest.main()
~~~

## 工程思考

为什么 slug 要处理内联代码和链接？GitHub 生成锚点时用的是标题渲染后的纯文本：``## The `config` file`` 渲染成「The config file」，锚点是 `the-config-file`——如果直接对原始 Markdown 字符串做小写替换，反引号会变成 `-` 或者被保留，算出来的锚点就对不上。链接 `[docs](url)` 同理，锚点只看链接文字。

为什么重复标题要加后缀？GitHub 对同名标题按出现顺序生成 `notes`、`notes-1`、`notes-2`，这样每个标题都有唯一锚点。检查器必须复刻这个规则，否则「有两个 `## Notes` 标题、目录链接 `#notes-1`」会被误判为坏锚点。

这个检查器的适用范围：GitHub、GitLab、大多数静态站点生成器的锚点规则都类似（小写 + 连字符），但细节可能不同（有的保留 Unicode 标点、有的用下划线）。如果文档主要发布在 GitHub，按本文规则检查就够了；发现平台差异时，把 `github_slug` 换成对应平台的实现即可。

## 升级方向

可以反向检查「有标题但目录里没列出」的遗漏、检查目录链接的文字和标题文字是否一致，或者把它集成进 markdown-link-check 之类的 CI 步骤。

## 参考资料

- [GitHub Docs — Basic writing and formatting syntax: Headings](https://docs.github.com/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax#headings)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
