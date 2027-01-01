---
title: "发布前先看远端引用：解析 git ls-remote 输出"
date: 2027-05-12
category: git-github
tags: [git-github, git, ls-remote, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 发布前先看远端引用：解析 git ls-remote 输出

## 真实痛点

发布脚本想确认「远端 main 现在指向哪个提交」「最新的 v2.0.0 是轻量标签还是 annotated 标签」，最直接的办法是 `git ls-remote origin`——它不需要克隆仓库，只列出远端的引用与对象 id。但输出是制表符分隔的纯文本：`<sha>\trefs/heads/main`、`refs/tags/v1.0.0^{}` 的剥离行、`ref: refs/heads/main\tHEAD` 的符号引用混在一起。写一个解析器把这些行整理成结构化的分支、标签、HEAD 与其他引用，便于脚本判断。

## 核心原理

- **`parse_ls_remote(output)`** 逐行解析（跳过空行、去首尾空白）：
  - 必须以制表符分隔 `<左侧>\t<引用名>`，缺制表符抛 `LsRemoteError`（带行号）；
  - 左侧以 `ref: ` 开头是符号引用（如 `HEAD` 指向 `refs/heads/main`），记入 `symrefs`，不当作对象 id；
  - 否则左侧必须是 40 位十六进制对象 id，不合法抛 `LsRemoteError`；
  - `HEAD` → `head`；`refs/heads/<name>` → `branches[name] = sha`；
  - `refs/tags/<name>` → `tags[name] = {"sha": sha, "peeled_sha": None}`；遇到 `refs/tags/<name>^{}`（annotated tag 的剥离目标）则写入同一标签的 `peeled_sha`；
  - 其它引用（`refs/pull/...`、`refs/notes/...`）记入 `other` 列表 `{"sha", "ref"}`。
- **`tag_names(result)`**：返回排序后的标签名列表。
- **`is_annotated_tag(result, name)`**：标签存在且 `peeled_sha` 不为 `None` 时为 `True`——annotated tag 的 `^{}` 行正是它与轻量标签的区别。

## 完整可运行代码

保存为 `ls_remote_parse.py`，要求 Python 3.11+，只使用标准库。测试覆盖空输出、单分支、多分支、`HEAD` 行与缺失、轻量标签、annotated 标签的剥离行、标签名排序、符号引用行、其它引用、缺制表符报错带行号、非法对象 id、短 sha、空行跳过、带斜杠的标签与分支名、只有剥离行的标签、未知标签名判断，以及混合输出的完整解析，共 19 个用例。

~~~bash
python -m unittest -v ls_remote_parse
~~~

完整代码如下：

~~~python
"""Parse `git ls-remote` output into heads, branches and tags."""

from __future__ import annotations

import re

SHA_RE = re.compile(r"^[0-9a-f]{40}$")


class LsRemoteError(ValueError):
    pass


def parse_ls_remote(output: str) -> dict:
    result: dict = {"head": None, "symrefs": {}, "branches": {}, "tags": {}, "other": []}
    for lineno, raw in enumerate(output.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if "\t" not in line:
            raise LsRemoteError(f"line {lineno}: missing tab separator")
        left, ref = line.split("\t", 1)
        ref = ref.strip()
        if left.startswith("ref: "):
            result["symrefs"][ref] = left[len("ref: "):].strip()
            continue
        sha = left.strip()
        if not SHA_RE.match(sha):
            raise LsRemoteError(f"line {lineno}: invalid object id {sha!r}")
        if ref == "HEAD":
            result["head"] = sha
        elif ref.startswith("refs/heads/"):
            result["branches"][ref[len("refs/heads/"):]] = sha
        elif ref.startswith("refs/tags/"):
            name = ref[len("refs/tags/"):]
            if name.endswith("^{}"):
                base = name[:-3]
                entry = result["tags"].setdefault(base, {"sha": None, "peeled_sha": None})
                entry["peeled_sha"] = sha
            else:
                entry = result["tags"].setdefault(name, {"sha": None, "peeled_sha": None})
                entry["sha"] = sha
        else:
            result["other"].append({"sha": sha, "ref": ref})
    return result


def tag_names(result: dict) -> list[str]:
    return sorted(result["tags"])


def is_annotated_tag(result: dict, name: str) -> bool:
    entry = result["tags"].get(name)
    return bool(entry and entry["peeled_sha"] is not None)


if __name__ == "__main__":
    import unittest

    A = "a" * 40
    B = "b" * 40
    C = "c" * 40

    class LsRemoteParseTests(unittest.TestCase):
        def test_empty_output(self):
            result = parse_ls_remote("")
            self.assertIsNone(result["head"])
            self.assertEqual(result["branches"], {})
            self.assertEqual(result["tags"], {})
            self.assertEqual(result["other"], [])

        def test_single_branch(self):
            result = parse_ls_remote(f"{A}\trefs/heads/main\n")
            self.assertEqual(result["branches"], {"main": A})

        def test_multiple_branches(self):
            output = f"{A}\trefs/heads/main\n{B}\trefs/heads/dev\n"
            result = parse_ls_remote(output)
            self.assertEqual(result["branches"], {"main": A, "dev": B})

        def test_head_line(self):
            result = parse_ls_remote(f"{A}\tHEAD\n")
            self.assertEqual(result["head"], A)

        def test_missing_head_is_none(self):
            result = parse_ls_remote(f"{A}\trefs/heads/main\n")
            self.assertIsNone(result["head"])

        def test_lightweight_tag(self):
            result = parse_ls_remote(f"{A}\trefs/tags/v1.0.0\n")
            self.assertEqual(result["tags"]["v1.0.0"], {"sha": A, "peeled_sha": None})
            self.assertFalse(is_annotated_tag(result, "v1.0.0"))

        def test_annotated_tag_with_peeled_line(self):
            output = f"{A}\trefs/tags/v1.0.0\n{B}\trefs/tags/v1.0.0^{{}}\n"
            result = parse_ls_remote(output)
            self.assertEqual(result["tags"]["v1.0.0"], {"sha": A, "peeled_sha": B})
            self.assertTrue(is_annotated_tag(result, "v1.0.0"))

        def test_tag_names_sorted(self):
            output = (
                f"{A}\trefs/tags/v2.0.0\n"
                f"{B}\trefs/tags/v1.0.0\n"
                f"{C}\trefs/tags/v1.1.0\n"
            )
            result = parse_ls_remote(output)
            self.assertEqual(tag_names(result), ["v1.0.0", "v1.1.0", "v2.0.0"])

        def test_symref_line(self):
            output = f"ref: refs/heads/main\tHEAD\n{A}\trefs/heads/main\n"
            result = parse_ls_remote(output)
            self.assertEqual(result["symrefs"], {"HEAD": "refs/heads/main"})
            self.assertIsNone(result["head"])

        def test_other_refs(self):
            output = f"{A}\trefs/pull/1/head\n{B}\trefs/notes/commits\n"
            result = parse_ls_remote(output)
            self.assertEqual(
                result["other"],
                [{"sha": A, "ref": "refs/pull/1/head"}, {"sha": B, "ref": "refs/notes/commits"}],
            )

        def test_line_without_tab_raises(self):
            with self.assertRaises(LsRemoteError) as ctx:
                parse_ls_remote(f"{A} refs/heads/main\n")
            self.assertIn("line 1", str(ctx.exception))

        def test_invalid_sha_raises(self):
            with self.assertRaises(LsRemoteError) as ctx:
                parse_ls_remote("zzzz\trefs/heads/main\n")
            self.assertIn("line 1", str(ctx.exception))

        def test_short_sha_raises(self):
            with self.assertRaises(LsRemoteError):
                parse_ls_remote("abc123\trefs/heads/main\n")

        def test_blank_lines_skipped(self):
            output = f"\n{A}\trefs/heads/main\n\n"
            result = parse_ls_remote(output)
            self.assertEqual(result["branches"], {"main": A})

        def test_tag_with_slash_in_name(self):
            result = parse_ls_remote(f"{A}\trefs/tags/release/1.0\n")
            self.assertIn("release/1.0", result["tags"])

        def test_branch_with_slash_in_name(self):
            result = parse_ls_remote(f"{A}\trefs/heads/feature/login\n")
            self.assertEqual(result["branches"]["feature/login"], A)

        def test_peeled_line_without_base_tag(self):
            result = parse_ls_remote(f"{B}\trefs/tags/v9^{{}}\n")
            self.assertEqual(result["tags"]["v9"], {"sha": None, "peeled_sha": B})
            self.assertTrue(is_annotated_tag(result, "v9"))

        def test_is_annotated_tag_unknown_name(self):
            result = parse_ls_remote(f"{A}\trefs/heads/main\n")
            self.assertFalse(is_annotated_tag(result, "v1.0.0"))

        def test_mixed_output(self):
            output = (
                "ref: refs/heads/main\tHEAD\n"
                f"{A}\tHEAD\n"
                f"{A}\trefs/heads/main\n"
                f"{B}\trefs/heads/dev\n"
                f"{C}\trefs/tags/v1.0.0\n"
                f"{A}\trefs/tags/v1.0.0^{{}}\n"
                f"{B}\trefs/pull/7/head\n"
            )
            result = parse_ls_remote(output)
            self.assertEqual(result["head"], A)
            self.assertEqual(result["branches"], {"main": A, "dev": B})
            self.assertEqual(result["tags"]["v1.0.0"], {"sha": C, "peeled_sha": A})
            self.assertEqual(len(result["other"]), 1)
            self.assertEqual(result["symrefs"]["HEAD"], "refs/heads/main")

    unittest.main()
~~~

## 工程思考

`git ls-remote` 是「不克隆就能问远端」的利器：发布脚本可以比对远端 `refs/heads/main` 是否等于本地提交，或者检查某个 tag 是否已存在、是否指向预期对象。注意 annotated tag 的 `refs/tags/v1.0` 指向的是 tag 对象本身，`^{}` 行才是它最终指向的提交——想确认「这个 tag 是否包含某次修复」，要比较 `peeled_sha` 而不是 `sha`。

一个常见坑是符号引用：不加 `--symref` 时 `HEAD` 行的左侧也是提交 id，加了 `--symref` 才出现 `ref: refs/heads/main\tHEAD`。解析器两种都能处理：符号引用进 `symrefs`，普通 `HEAD` 进 `head`。如果远端同时给出两者（如上面测试的混合输出），`head` 是 sha、`symrefs["HEAD"]` 是目标分支，正好互补。`ls-remote` 只读不写，可以放心在发布前调用。

## 升级方向

可以结合 `git merge-base --is-ancestor` 判断远端标签是否包含某提交、对比本地与远端分支差异、检查远端是否已有同名 tag 防覆盖、支持 `--tags --heads` 过滤，以及把解析结果写成发布检查报告。

## 参考资料

- [git-ls-remote — List references in a remote repository](https://git-scm.com/docs/git-ls-remote)
- [git-rev-parse — Rev syntax (`^{}` peeling)](https://git-scm.com/docs/git-rev-parse)
- [git-tag — Create, list, delete or verify tags](https://git-scm.com/docs/git-tag)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
