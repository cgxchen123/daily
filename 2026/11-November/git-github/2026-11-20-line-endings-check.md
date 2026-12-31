---
title: "换行别让 diff 整文件变红：用 .gitattributes 与检查脚本统一文本换行"
date: 2026-11-20
category: git-github
tags: [git-github, line-endings, gitattributes, python, ci]
difficulty: beginner
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 换行别让 diff 整文件变红：用 .gitattributes 与检查脚本统一文本换行

> 补档说明：本文归档日期为 2026-11-20；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

Windows 和 Linux/macOS 协作时，最让人抓狂的 diff 是“只改了一行，却整个文件全红”：一边用 CRLF，一边用 LF，Git 把每一行都当成改动。合并时冲突遍地，代码评审根本看不出真正的修改。

更隐蔽的是混合换行：同一个文件里既有 `\r\n` 又有 `\n`（复制粘贴、脚本追加内容都可能造成），某些工具解析出错，diff 也乱。只靠 `.gitattributes` 能统一新检出的文件，但已有文件、历史提交和 CI 里的检查仍需要脚本兜底。

## 核心原理

分两层解决：

1. **`.gitattributes` 声明规则**：`* text=auto eol=lf` 让 Git 自动识别文本并在工作区检出为 LF；对必须用 CRLF 的脚本单独覆盖（如 `*.bat text eol=crlf`、`*.cmd text eol=crlf`）；二进制文件明确标记（`*.png binary`、`*.zip binary`），避免 Git 尝试转换。规则提交后，对已跟踪文件执行一次 `git add --renormalize .` 并按新规则提交，就能把历史文件统一。
2. **检查脚本在 CI 里拦截**：扫描仓库里的文本文件（跳过 `.git`、`node_modules`、`__pycache__` 等目录），按字节判断：含 NUL 或无法按 UTF-8 解码视为二进制；含 `\r\n` 且没有孤立 `\n` 为 CRLF；既有 `\r\n` 又有孤立 `\n` 为混合换行；只有 `\n` 为 LF。CRLF 与混合换行都算问题，CI 里 `--check` 失败；本地 `--fix` 一次性转换为 LF。

## 完整可运行代码

保存为 `line_endings.py`，要求 Python 3.11+，只使用标准库。默认 `--check` 检查当前目录；`--fix` 把 CRLF/混合换行文件重写为 LF；`--root` 可指定目录。

~~~bash
python line_endings.py --root . --check
python line_endings.py --root . --fix
python -m unittest -v line_endings
~~~

完整代码如下：

~~~python
from __future__ import annotations

import argparse
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "build", "dist"}


@dataclass(frozen=True)
class Issue:
    path: str
    kind: str


def classify(data: bytes) -> str:
    if b"\x00" in data:
        return "binary"
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return "binary"
    if b"\r\n" in data:
        without_crlf = data.replace(b"\r\n", b"")
        return "mixed" if b"\n" in without_crlf else "crlf"
    if b"\n" in data:
        return "lf"
    return "none"


def iter_files(root: Path):
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        parts = path.relative_to(root).parts
        if any(part in SKIP_DIRS for part in parts[:-1]):
            continue
        yield path


def check_repository(root: Path) -> list[Issue]:
    issues: list[Issue] = []
    for path in iter_files(root):
        kind = classify(path.read_bytes())
        if kind in ("crlf", "mixed"):
            issues.append(Issue(path.relative_to(root).as_posix(), kind))
    return issues


def normalize_file(path: Path) -> bool:
    data = path.read_bytes()
    if classify(data) not in ("crlf", "mixed"):
        return False
    path.write_bytes(data.replace(b"\r\n", b"\n"))
    return True


def fix_repository(root: Path) -> list[str]:
    fixed: list[str] = []
    for path in iter_files(root):
        if normalize_file(path):
            fixed.append(path.relative_to(root).as_posix())
    return fixed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check or normalize text line endings to LF.")
    parser.add_argument("--root", type=Path, default=Path("."))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="report CRLF or mixed line endings")
    mode.add_argument("--fix", action="store_true", help="rewrite CRLF or mixed files to LF")
    args = parser.parse_args(argv)
    if args.fix:
        fixed = fix_repository(args.root)
        print(f"normalized {len(fixed)} file(s)")
        for name in fixed:
            print(f" - {name}")
        return 0
    issues = check_repository(args.root)
    if issues:
        print("FAIL")
        for issue in issues:
            print(f" - {issue.path}: {issue.kind}")
        return 1
    print("OK: all text files use LF")
    return 0


class LineEndingTests(unittest.TestCase):
    def test_classify(self) -> None:
        self.assertEqual(classify(b"a\nb\n"), "lf")
        self.assertEqual(classify(b"a\r\nb\r\n"), "crlf")
        self.assertEqual(classify(b"a\r\nb\n"), "mixed")
        self.assertEqual(classify(b"single line"), "none")
        self.assertEqual(classify(b"a\x00b"), "binary")
        self.assertEqual(classify(b"\xff\xfe"), "binary")

    def test_check_and_fix_repository(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "lf.txt").write_bytes(b"a\nb\n")
            (root / "crlf.txt").write_bytes(b"a\r\nb\r\n")
            (root / "mixed.txt").write_bytes(b"a\r\nb\n")
            (root / "binary.bin").write_bytes(b"\x00\r\n\x00")
            (root / ".git").mkdir()
            (root / ".git" / "ignored.txt").write_bytes(b"a\r\n")
            issues = check_repository(root)
            self.assertEqual(
                sorted(issue.path for issue in issues),
                ["crlf.txt", "mixed.txt"],
            )
            self.assertEqual(main(["--root", tmp, "--check"]), 1)
            self.assertEqual(main(["--root", tmp, "--fix"]), 0)
            self.assertEqual(main(["--root", tmp, "--check"]), 0)
            self.assertEqual((root / "crlf.txt").read_bytes(), b"a\nb\n")
            self.assertEqual((root / "mixed.txt").read_bytes(), b"a\nb\n")
            self.assertEqual((root / "binary.bin").read_bytes(), b"\x00\r\n\x00")

    def test_normalize_file_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "file.txt"
            path.write_bytes(b"one\r\ntwo\r\n")
            self.assertTrue(normalize_file(path))
            self.assertFalse(normalize_file(path))
            self.assertEqual(path.read_bytes(), b"one\ntwo\n")


if __name__ == "__main__":
    raise SystemExit(main())
~~~

## 工程思考

迁移已有仓库时，把两件事分开提交：先提交 `.gitattributes`，再单独提交一次“统一换行”的改动（`git add --renormalize .` 后提交），不要和功能修改混在同一个提交里，否则评审仍然很难看清真正的改动。统一换行后，`git blame` 可能显示整文件都被改过，可以用 `.git-blame-ignore-revs` 记录这次格式化提交的哈希，让 `git blame` 跳过它。

`.gitattributes` 与检查脚本不是二选一：前者影响 Git 如何存储与检出，后者保证工作区与 CI 里的文件真的符合约定，也能覆盖“有人从外部复制了 CRLF 文件进来”的情况。检查脚本在 CI 中只检查不修改（`--check`），`--fix` 留给本地执行，避免流水线自动改写仓库。

## 升级方向

可以给脚本加配置文件支持（按扩展名跳过或强制检查某些文件），或在输出里直接给出 `git add --renormalize` 的提示；对 Markdown 等格式也可以检查行尾空格。编辑器层面配合 `.editorconfig` 的 `end_of_line = lf` 与 `insert_final_newline = true`，能在保存时就避免问题。

## 参考资料

- [Git: gitattributes](https://git-scm.com/docs/gitattributes)
- [Git: Configuring Git to handle line endings](https://docs.github.com/en/get-started/getting-started-with-git/configuring-git-to-handle-line-endings)
- [Git: git add --renormalize](https://git-scm.com/docs/git-add#Documentation/git-add.txt---renormalize)
