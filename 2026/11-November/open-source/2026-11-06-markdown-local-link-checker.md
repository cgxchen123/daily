---
title: "提交代码前先检查 Markdown 本地链接：给开源仓库加一个轻量守门器"
date: 2026-11-06
category: open-source
tags: [open-source, markdown, documentation, link-checker, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "开源项目维护工具箱"
---

# 提交代码前先检查 Markdown 本地链接：给开源仓库加一个轻量守门器

> 补档说明：本文归档日期为 2026-11-06；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

开源项目的文档链接会随着目录调整、文件改名和版本分支变化逐渐失效。README 里一个失效链接，可能让新贡献者找不到安装说明；文档中的图片路径断开，会让使用者误以为项目没有提供示例。问题通常不是写作时造成的，而是后续重构只更新了代码，没有同步更新文档。

人工检查很容易漏掉深层目录、大小写差异和 URL 编码路径。只在浏览器里点开 README 也不够：项目可能有几十份 Markdown，链接散落在不同目录。把检查放进贡献者本地流程，能在提交前给出文件名和行号，修复成本远低于合并后才收到报告。

## 核心原理

相对链接的基准不是仓库根目录，而是**包含链接的 Markdown 文件所在目录**。例如 docs/guide.md 中的 ../README.md，应解析为仓库根目录的 README.md。检查器先解析链接地址，忽略 http、https、mailto 等外部地址，再去掉查询字符串和片段，只对本地路径做存在性检查。

路径还必须限制在仓库根目录内。若链接通过 ../ 越过根目录，工具应报告越界，而不是读取仓库外的文件。URL 中的 %20 等编码要先解码，否则带空格的真实文件会被误报。代码围栏和行内代码里的示例不是实际链接，因此检查前先排除这些片段，同时保留原始换行，确保报错行号仍指向源文件。

这个小工具只检查常见 Markdown 行内链接的本地目标是否存在，不验证网页可访问性，也不检查标题片段是否真的存在。它不依赖 GitHub API，适合在本地或贡献者工作流中运行。

## 完整可运行代码

保存为 check_md_links.py。要求 Python 3.11 或更高版本，只使用标准库，无需安装第三方包。运行命令：

~~~bash
python check_md_links.py .
python -m unittest -v check_md_links
~~~

第一条命令扫描当前仓库的 Markdown 文件；发现缺失目标返回退出码 1，根目录无效或文件无法读取返回退出码 2，全部通过返回 0。完整代码如下：

~~~python
from __future__ import annotations

import argparse
import re
import sys
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

BACKTICK = chr(96)
LINK_RE = re.compile(
    r"(?<!!)\[[^\]]*\]\((<[^>]+>|[^)\s]+)(?:\s+['\"][^)]*['\"])?\)"
)


def resolve_local_target(markdown_file: Path, raw_target: str, root: Path) -> Path | None:
    target = raw_target[1:-1] if raw_target.startswith("<") and raw_target.endswith(">") else raw_target
    parsed = urlsplit(target)
    if parsed.scheme or parsed.netloc:
        return None
    if not parsed.path:
        return markdown_file.resolve()
    decoded = unquote(parsed.path)
    candidate = (markdown_file.parent / decoded).resolve()
    root_resolved = root.resolve()
    if not candidate.is_relative_to(root_resolved):
        raise ValueError("link escapes repository root")
    return candidate


def without_code(content: str) -> str:
    kept: list[str] = []
    fence_char: str | None = None
    fence_size = 0
    fence_re = re.compile(r"^\s{0,3}(" + re.escape(BACKTICK) + r"{3,}|~{3,})")
    inline_re = re.compile(re.escape(BACKTICK) + r"[^" + re.escape(BACKTICK) + r"]*" + re.escape(BACKTICK))
    for line in content.splitlines():
        marker = fence_re.match(line)
        if marker:
            token = marker.group(1)
            if fence_char is None:
                fence_char, fence_size = token[0], len(token)
                kept.append("")
                continue
            if token[0] == fence_char and len(token) >= fence_size:
                fence_char, fence_size = None, 0
                kept.append("")
                continue
        if fence_char is None:
            kept.append(line)
        else:
            kept.append("")
    return inline_re.sub("", "\n".join(kept))


def check_markdown_file(markdown_file: Path, root: Path) -> list[str]:
    errors: list[str] = []
    content = without_code(markdown_file.read_text(encoding="utf-8"))
    for match in LINK_RE.finditer(content):
        raw = match.group(1)
        try:
            target = resolve_local_target(markdown_file, raw, root)
        except ValueError as exc:
            line = content.count("\n", 0, match.start()) + 1
            errors.append(f"{markdown_file}:{line}: {raw}: {exc}")
            continue
        if target is None:
            continue
        if not target.exists():
            line = content.count("\n", 0, match.start()) + 1
            errors.append(f"{markdown_file}:{line}: missing target {raw}")
    return errors


def scan_repository(root: Path) -> list[str]:
    root = root.resolve()
    if not root.is_dir():
        raise ValueError(f"not a directory: {root}")
    errors: list[str] = []
    for markdown_file in sorted(root.rglob("*.md")):
        errors.extend(check_markdown_file(markdown_file, root))
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check local Markdown links.")
    parser.add_argument("root", nargs="?", type=Path, default=Path("."))
    args = parser.parse_args(argv)
    try:
        errors = scan_repository(args.root)
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if errors:
        print("\n".join(errors))
        print(f"broken links: {len(errors)}")
        return 1
    print("all local Markdown links exist")
    return 0


class LinkCheckerTests(unittest.TestCase):
    def setUp(self) -> None:
        import tempfile
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "docs").mkdir()
        (self.root / "docs" / "guide.md").write_text("# Guide\n", encoding="utf-8")
        (self.root / "README.md").write_text("# Root\n", encoding="utf-8")
        self.source = self.root / "README.md"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_existing_relative_file(self) -> None:
        self.source.write_text("[guide](docs/guide.md)\n", encoding="utf-8")
        self.assertEqual(check_markdown_file(self.source, self.root), [])

    def test_missing_target_reports_line(self) -> None:
        self.source.write_text("first\n[missing](docs/no.md)\n", encoding="utf-8")
        errors = check_markdown_file(self.source, self.root)
        self.assertEqual(len(errors), 1)
        self.assertIn(":2:", errors[0])

    def test_external_url_is_ignored(self) -> None:
        self.source.write_text("[site](https://example.com/a)\n", encoding="utf-8")
        self.assertEqual(check_markdown_file(self.source, self.root), [])

    def test_fragment_only_targets_current_file(self) -> None:
        self.source.write_text("# Heading\n[section](#heading)\n", encoding="utf-8")
        self.assertEqual(check_markdown_file(self.source, self.root), [])

    def test_parent_directory_link_inside_root(self) -> None:
        nested = self.root / "docs" / "nested.md"
        nested.write_text("[root](../README.md)\n", encoding="utf-8")
        self.assertEqual(check_markdown_file(nested, self.root), [])

    def test_path_escape_is_rejected(self) -> None:
        self.source.write_text("[escape](../outside.md)\n", encoding="utf-8")
        errors = check_markdown_file(self.source, self.root)
        self.assertEqual(len(errors), 1)
        self.assertIn("escapes repository root", errors[0])

    def test_encoded_space_is_decoded(self) -> None:
        (self.root / "docs" / "release notes.md").write_text("ok\n", encoding="utf-8")
        self.source.write_text("[notes](docs/release%20notes.md)\n", encoding="utf-8")
        self.assertEqual(check_markdown_file(self.source, self.root), [])

    def test_code_examples_are_not_scanned_as_links(self) -> None:
        self.source.write_text("~~~md\n[example](missing.md)\n~~~\n", encoding="utf-8")
        self.assertEqual(check_markdown_file(self.source, self.root), [])

    def test_line_number_is_preserved_after_code_fence(self) -> None:
        self.source.write_text("~~~text\nexample\n~~~\n[missing](gone.md)\n", encoding="utf-8")
        errors = check_markdown_file(self.source, self.root)
        self.assertIn(":4:", errors[0])


if __name__ == "__main__":
    raise SystemExit(main())
~~~

## 工程思考

检查器有意保持保守：外部 URL 不发起网络请求，因此不会把网络波动误判成仓库缺陷；它只验证本地目标存在，不推测 GitHub Pages、相对 URL 重写或版本化文档站点的最终路由。对于大型仓库，可以先把扫描范围限定到 docs、README 和变更文件，减少每次运行的时间。

当前正则表达式覆盖常见行内链接，不完整支持嵌套括号、引用式链接和所有 Markdown 方言。项目若使用复杂 Markdown，可换成成熟解析器，并在测试中明确支持的语法范围。路径检查也不等于权限检查：不要让工具跟随不可信仓库中的链接去读取或执行目标内容。

## 升级方向

下一步可以增加引用式链接解析、锚点存在性检查、忽略目录配置和 JSON 报告，再把命令接入 pre-commit 或 Pull Request 检查。建议先在仓库现有文档上运行，审查误报后再设为必过门禁；不要在没有验证历史文档语法兼容性的情况下直接阻断所有贡献者。

## 参考资料

- [Python pathlib](https://docs.python.org/3/library/pathlib.html)
- [Python urllib.parse](https://docs.python.org/3/library/urllib.parse.html)
- [Python re](https://docs.python.org/3/library/re.html)
