---
title: "仓库有没有损坏对象：解析 git fsck 输出做体检"
date: 2027-05-04
category: git-github
tags: [git-github, git, fsck, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 仓库有没有损坏对象：解析 git fsck 输出做体检

## 真实痛点

磁盘异常、强制关机、克隆中断之后，仓库可能留下损坏或缺失的 Git 对象——平时不报错，直到某次 `git checkout` 或 `git push` 才突然失败。`git fsck` 是官方的完整性检查命令，但输出是给人看的纯文本：`dangling commit ...`、`unreachable blob ...`、`missing tree ...`、`broken link from tree X to blob Y`、`notice:`、`error:` 混在一起。写一个解析器把这些行分类汇总，区分「正常可清理的悬空对象」与「真正需要警惕的缺失/损坏对象」，并给出下一步建议。

## 核心原理

- **`audit_fsck(output)`** 逐行解析（去掉首尾空白、跳过空行与 `checking ...` 进度行）：
  - `dangling <type> <sha>` → `dangling` 列表，元素 `{"type", "sha"}`；
  - `unreachable <type> <sha>` → `unreachable`；
  - `missing <type> <sha>` → `missing`；
  - `broken link from <type> <sha>` 开启一条 `broken` 记录（`from_type`、`from_sha`、`to=None`），紧随的 `to <type> <sha>` 行补上 `to` 字段；
  - `error:` / `fatal:` 开头 → `errors` 保存整行；
  - `notice:` 开头 → `notices` 保存冒号后的文本；
  - 其它无法识别的行 → `unknown`。
  - `<type>` 只接受 `blob`、`tree`、`commit`、`tag`，`<sha>` 为 4–64 位十六进制（允许短哈希）；类型与 sha 之间允许多个空白。
- **`ok`**：`missing`、`broken`、`errors` 都为空时为 `True`——`dangling` 与 `unreachable` 是正常的（未引用对象），`notices` 与 `unknown` 不影响。
- **`suggestions`**：有悬空/不可达对象时建议 `git gc --prune=now`；有缺失或断链时提示仓库可能损坏、检查备份或重新克隆；有 error/fatal 时提示先排查再推送或维护。

## 完整可运行代码

保存为 `git_fsck_audit.py`，要求 Python 3.11+，只使用标准库。测试覆盖干净输出、空输出、悬空 commit、多个悬空 blob、不可达 tree、missing 让 `ok` 变假、broken link 与 `to` 行配对、error 与 fatal 行、notice 不影响 `ok`、未知行收集、多空格与大小写容忍、短哈希、缺 sha 的悬空行归入 unknown、混合输出各类计数与建议数量，以及只有悬空、只有缺失、只有错误时的建议内容，共 18 个用例。

~~~bash
python -m unittest -v git_fsck_audit
~~~

完整代码如下：

~~~python
"""Parse `git fsck` output and summarize repository health."""

from __future__ import annotations

import re

OBJECT_TYPES = "blob|tree|commit|tag"
DANGLING_RE = re.compile(rf"^dangling\s+({OBJECT_TYPES})\s+([0-9a-f]{{4,64}})$")
UNREACHABLE_RE = re.compile(rf"^unreachable\s+({OBJECT_TYPES})\s+([0-9a-f]{{4,64}})$")
MISSING_RE = re.compile(rf"^missing\s+({OBJECT_TYPES})\s+([0-9a-f]{{4,64}})$")
BROKEN_FROM_RE = re.compile(rf"^broken link from\s+({OBJECT_TYPES}) ([0-9a-f]{{4,64}})$")
BROKEN_TO_RE = re.compile(rf"^to\s+({OBJECT_TYPES}) ([0-9a-f]{{4,64}})$")
ERROR_RE = re.compile(r"^(error|fatal):\s*(.+)$", re.IGNORECASE)
NOTICE_RE = re.compile(r"^notice:\s*(.+)$", re.IGNORECASE)


def audit_fsck(output: str) -> dict:
    result: dict = {
        "dangling": [],
        "unreachable": [],
        "missing": [],
        "broken": [],
        "errors": [],
        "notices": [],
        "unknown": [],
    }
    last_broken = None
    for raw in output.splitlines():
        line = raw.strip()
        if not line or line.lower().startswith("checking "):
            continue
        match = DANGLING_RE.match(line)
        if match:
            result["dangling"].append({"type": match.group(1), "sha": match.group(2)})
            continue
        match = UNREACHABLE_RE.match(line)
        if match:
            result["unreachable"].append({"type": match.group(1), "sha": match.group(2)})
            continue
        match = MISSING_RE.match(line)
        if match:
            result["missing"].append({"type": match.group(1), "sha": match.group(2)})
            continue
        match = BROKEN_FROM_RE.match(line)
        if match:
            last_broken = {"from_type": match.group(1), "from_sha": match.group(2), "to": None}
            result["broken"].append(last_broken)
            continue
        match = BROKEN_TO_RE.match(line)
        if match and last_broken is not None:
            last_broken["to"] = f"{match.group(1)} {match.group(2)}"
            last_broken = None
            continue
        match = ERROR_RE.match(line)
        if match:
            result["errors"].append(line)
            continue
        match = NOTICE_RE.match(line)
        if match:
            result["notices"].append(match.group(1).strip())
            continue
        result["unknown"].append(line)
    result["ok"] = not (result["missing"] or result["broken"] or result["errors"])
    suggestions: list[str] = []
    if result["dangling"] or result["unreachable"]:
        suggestions.append("run 'git gc --prune=now' to clean up dangling or unreachable objects")
    if result["missing"] or result["broken"]:
        suggestions.append("repository may be corrupt; verify backups or re-clone from the remote")
    if result["errors"]:
        suggestions.append("inspect git fsck errors before pushing or running maintenance")
    result["suggestions"] = suggestions
    return result


if __name__ == "__main__":
    import unittest

    SHA_A = "a" * 40
    SHA_B = "b" * 40
    SHA_C = "c" * 40

    class GitFsckAuditTests(unittest.TestCase):
        def test_clean_output_is_ok(self):
            output = "Checking object directories: 100% (256/256), done.\nChecking objects: 100% (100/100), done.\n"
            result = audit_fsck(output)
            self.assertTrue(result["ok"])
            self.assertEqual(result["suggestions"], [])
            self.assertEqual(result["dangling"], [])

        def test_empty_output_is_ok(self):
            result = audit_fsck("")
            self.assertTrue(result["ok"])

        def test_dangling_commit(self):
            result = audit_fsck(f"dangling commit {SHA_A}\n")
            self.assertEqual(result["dangling"], [{"type": "commit", "sha": SHA_A}])
            self.assertTrue(result["ok"])

        def test_multiple_dangling_objects(self):
            output = f"dangling blob {SHA_A}\ndangling blob {SHA_B}\n"
            result = audit_fsck(output)
            self.assertEqual(len(result["dangling"]), 2)
            self.assertTrue(all(item["type"] == "blob" for item in result["dangling"]))

        def test_unreachable_tree(self):
            result = audit_fsck(f"unreachable tree {SHA_C}\n")
            self.assertEqual(result["unreachable"], [{"type": "tree", "sha": SHA_C}])

        def test_missing_object_breaks_ok(self):
            result = audit_fsck(f"missing blob {SHA_A}\n")
            self.assertFalse(result["ok"])
            self.assertEqual(result["missing"][0]["type"], "blob")
            self.assertTrue(any("corrupt" in suggestion for suggestion in result["suggestions"]))

        def test_broken_link_pairs_with_to_line(self):
            output = (
                f"broken link from    tree {SHA_A}\n"
                f"              to    blob {SHA_B}\n"
            )
            result = audit_fsck(output)
            self.assertEqual(len(result["broken"]), 1)
            self.assertEqual(result["broken"][0]["from_type"], "tree")
            self.assertEqual(result["broken"][0]["from_sha"], SHA_A)
            self.assertEqual(result["broken"][0]["to"], f"blob {SHA_B}")
            self.assertFalse(result["ok"])

        def test_error_line_recorded(self):
            result = audit_fsck("error: object file is empty\n")
            self.assertFalse(result["ok"])
            self.assertEqual(result["errors"], ["error: object file is empty"])

        def test_fatal_line_recorded(self):
            result = audit_fsck("fatal: not a git repository\n")
            self.assertFalse(result["ok"])
            self.assertEqual(result["errors"], ["fatal: not a git repository"])

        def test_notice_does_not_break_ok(self):
            result = audit_fsck("notice: HEAD points to an unborn branch (main)\n")
            self.assertTrue(result["ok"])
            self.assertEqual(result["notices"], ["HEAD points to an unborn branch (main)"])

        def test_unknown_lines_collected(self):
            result = audit_fsck("something unexpected happened\n")
            self.assertEqual(result["unknown"], ["something unexpected happened"])
            self.assertTrue(result["ok"])

        def test_whitespace_and_case_tolerated(self):
            result = audit_fsck(f"  dangling   commit   {SHA_A}  \nNOTICE: hello\n")
            self.assertEqual(len(result["dangling"]), 1)
            self.assertEqual(result["notices"], ["hello"])

        def test_short_sha_accepted(self):
            result = audit_fsck("dangling blob abcd\n")
            self.assertEqual(result["dangling"][0]["sha"], "abcd")

        def test_dangling_line_without_sha_is_unknown(self):
            result = audit_fsck("dangling commit\n")
            self.assertEqual(result["unknown"], ["dangling commit"])
            self.assertEqual(result["dangling"], [])

        def test_mixed_output_summary(self):
            output = (
                "Checking object directories: 100% (256/256), done.\n"
                f"dangling commit {SHA_A}\n"
                f"unreachable blob {SHA_B}\n"
                f"missing tree {SHA_C}\n"
                f"broken link from    tree {SHA_A}\n"
                f"              to    blob {SHA_B}\n"
                "notice: HEAD points to an unborn branch (main)\n"
                "error: bad object header\n"
                "weird line\n"
            )
            result = audit_fsck(output)
            self.assertFalse(result["ok"])
            self.assertEqual(len(result["dangling"]), 1)
            self.assertEqual(len(result["unreachable"]), 1)
            self.assertEqual(len(result["missing"]), 1)
            self.assertEqual(len(result["broken"]), 1)
            self.assertEqual(len(result["errors"]), 1)
            self.assertEqual(len(result["notices"]), 1)
            self.assertEqual(result["unknown"], ["weird line"])
            self.assertEqual(len(result["suggestions"]), 3)

        def test_suggestion_for_dangling_only(self):
            result = audit_fsck(f"dangling blob {SHA_A}\n")
            self.assertEqual(
                result["suggestions"],
                ["run 'git gc --prune=now' to clean up dangling or unreachable objects"],
            )

        def test_suggestion_for_missing_only(self):
            result = audit_fsck(f"missing blob {SHA_A}\n")
            self.assertEqual(len(result["suggestions"]), 1)
            self.assertIn("corrupt", result["suggestions"][0])

        def test_error_suggestion(self):
            result = audit_fsck("error: broken index\n")
            self.assertTrue(any("git fsck errors" in suggestion for suggestion in result["suggestions"]))

    unittest.main()
~~~

## 工程思考

`git fsck` 的退出码在发现悬空对象时可能仍是 0（取决于版本与选项），所以自动化里解析输出比只看退出码更可靠。`dangling` 与 `unreachable` 通常来自 `git reset`、变基或删除分支后遗留的对象，不影响正确性，用 `git gc --prune=now` 回收即可；`missing`、`broken link` 与 `error:` 则说明对象真的丢了或损坏了，最常见的原因是克隆不完整或磁盘故障。

什么时候跑？克隆/镜像同步之后、批量迁移仓库之前、或 CI 里的定时体检任务。大仓库的 `git fsck --full` 可能跑很久，日常用默认的 `git fsck --no-progress` 即可；输出里 `notice: HEAD points to an unborn branch` 在空仓库上很常见，不需要处理。注意别在 `git gc` 正在运行时同时跑 fsck。

## 升级方向

可以支持 `--lost-found` 输出里的 `recover` 提示、把结果导出 JSON 报告、按仓库批量巡检、对损坏对象自动给出从远端重新克隆的步骤，以及结合 `git count-objects -v` 报告对象库大小。

## 参考资料

- [git-fsck — Verifies the connectivity and validity of objects](https://git-scm.com/docs/git-fsck)
- [git-gc — Cleanup unnecessary files and optimize the local repository](https://git-scm.com/docs/git-gc)
- [git-maintenance — Run tasks to optimize Git repository data](https://git-scm.com/docs/git-maintenance)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
