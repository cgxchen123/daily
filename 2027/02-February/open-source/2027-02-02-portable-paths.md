---
title: "Windows 上拉不下来？检查文件名的跨平台可移植性"
date: 2027-02-02
category: open-source
tags: [open-source, portability, filenames, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# Windows 上拉不下来？检查文件名的跨平台可移植性

## 真实痛点

Linux 和 macOS 上提交的文件名，到了 Windows 上可能直接检出失败：`docs/a:b.md` 的冒号是 Windows 非法字符；`aux.md`、`CON.txt`、`NUL` 是 Windows 保留设备名，建不出来；`note.` 或 `note ` 结尾的点与空格会被 Windows 静默去掉，导致文件和 Git 记录的名字对不上；`README.md` 和 `readme.md` 在大小写不敏感的 macOS 与 Windows 上会互相覆盖，`git status` 出现莫名其妙的改动。跨平台开源项目应该在合并前就查出这些路径。

## 核心原理

- **`check_path(path)`** 逐段检查相对仓库根的 POSIX 路径，返回问题列表：
  - 反斜杠 `\`（Git 路径应统一用 `/`）、空路径、空段（`a//b`、结尾 `/`）、`.`/`..` 段；
  - 长度超过 240 个字符（给 Windows 的 260 字符 `MAX_PATH` 留出盘符、仓库目录和 `.git/` 前缀的空间）；
  - 控制字符（`ord(char) < 32` 或 `\x7f`）；
  - 段内出现 Windows 非法字符 `< > : " | ? *`；
  - 段以点或空格结尾；
  - 第一个 `.` 之前的主名是 Windows 保留名 `CON`、`PRN`、`AUX`、`NUL`、`COM1`–`COM9`、`LPT1`–`LPT9`（大小写不敏感，所以 `CON.txt`、`aux.md`、`COM1.log` 都不行；`console.py`、`auxiliary.txt` 可以）。
- **`find_case_conflicts(paths)`**：按 `path.lower()` 分组，返回每组大小写不同但小写相同的路径，例如 `[["src/App.py", "src/app.py"]]`。
- **`audit_paths(paths)`**：把两者合并成 `{"invalid": {路径: [问题...]}, "case_conflicts": [[...]]}`，适合在 CI 里对 `git ls-files` 的输出跑一遍。

## 完整可运行代码

保存为 `portable_paths.py`，要求 Python 3.11+，只使用标准库。测试覆盖正常路径、反斜杠与空段、非法字符、结尾点与空格、Windows 保留名（含 `console.py` 与 `auxiliary.txt` 等反例）、`.`/`..` 段、长度边界、大小写冲突、`audit_paths` 汇总与控制字符。

~~~bash
python -m unittest -v portable_paths
~~~

完整代码如下：

~~~python
"""检查仓库文件路径在 Windows、macOS、Linux 上的可移植性。"""

_WINDOWS_RESERVED = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_INVALID_CHARS = set('<>:"|?*')
_MAX_PATH = 240


def check_path(path):
    issues = []
    if not path:
        return ["empty path"]
    if "\\" in path:
        issues.append("backslash in path; use '/'")
    if len(path) > _MAX_PATH:
        issues.append(f"path is longer than {_MAX_PATH} characters ({len(path)})")
    if any(ord(char) < 32 or char == "\x7f" for char in path):
        issues.append("control character in path")
    for segment in path.split("/"):
        if segment == "":
            issues.append("empty path segment")
            continue
        if segment in (".", ".."):
            issues.append(f"relative segment not allowed: {segment}")
            continue
        bad = sorted({char for char in segment if char in _INVALID_CHARS})
        if bad:
            issues.append(f"invalid character(s) {''.join(bad)!r} in segment {segment!r}")
        if segment.endswith(".") or segment.endswith(" "):
            issues.append(f"segment ends with dot or space: {segment!r}")
        stem = segment.split(".", 1)[0].upper()
        if stem in _WINDOWS_RESERVED:
            issues.append(f"Windows reserved name: {segment!r}")
    return issues


def find_case_conflicts(paths):
    groups = {}
    for path in paths:
        groups.setdefault(path.lower(), []).append(path)
    return [sorted(group) for _, group in sorted(groups.items()) if len(group) > 1]


def audit_paths(paths):
    paths = list(paths)
    invalid = {}
    for path in paths:
        issues = check_path(path)
        if issues:
            invalid[path] = issues
    return {"invalid": invalid, "case_conflicts": find_case_conflicts(paths)}


if __name__ == "__main__":
    import unittest

    class PortablePathsTest(unittest.TestCase):
        def test_clean_paths_pass(self):
            for path in ("src/app.py", "docs/Guide.md", ".github/workflows/ci.yml", "tests/test_x.py"):
                self.assertEqual(check_path(path), [], path)

        def test_backslash_and_empty_segments(self):
            self.assertTrue(any("backslash" in issue for issue in check_path("src\\app.py")))
            self.assertIn("empty path segment", check_path("a//b"))
            self.assertIn("empty path segment", check_path("a/"))

        def test_invalid_characters(self):
            self.assertTrue(any("invalid character" in issue for issue in check_path("docs/a:b.md")))
            self.assertTrue(any("invalid character" in issue for issue in check_path("docs/what?.md")))
            self.assertTrue(any("invalid character" in issue for issue in check_path("a<b.txt")))

        def test_trailing_dot_or_space(self):
            self.assertTrue(any("ends with dot or space" in issue for issue in check_path("docs/note.")))
            self.assertTrue(any("ends with dot or space" in issue for issue in check_path("docs/note ")))

        def test_windows_reserved_names(self):
            for path in ("CON", "docs/NUL.txt", "aux.md", "COM1.log"):
                self.assertTrue(
                    any("Windows reserved name" in issue for issue in check_path(path)),
                    path,
                )
            for path in ("console.py", "auxiliary.txt", "docs/NULL.md"):
                self.assertEqual(check_path(path), [], path)

        def test_dot_segments_rejected(self):
            self.assertIn("relative segment not allowed: .", check_path("./README.md"))
            self.assertIn("relative segment not allowed: ..", check_path("../outside.txt"))
            self.assertIn("relative segment not allowed: ..", check_path("docs/../x.md"))

        def test_long_path(self):
            self.assertEqual(check_path("a" * 240), [])
            issues = check_path("a" * 241)
            self.assertTrue(any("longer than 240 characters" in issue for issue in issues))

        def test_case_conflicts(self):
            self.assertEqual(find_case_conflicts(["README.md", "readme.md"]), [["README.md", "readme.md"]])
            self.assertEqual(
                find_case_conflicts(["src/App.py", "src/app.py", "src/util.py"]),
                [["src/App.py", "src/app.py"]],
            )
            self.assertEqual(find_case_conflicts(["src/app.py", "src/util.py"]), [])

        def test_audit_paths(self):
            report = audit_paths(["src/app.py", "src/App.py", "docs/a:b.md", "CON.txt", "docs/ok.md"])
            self.assertEqual(sorted(report["invalid"]), ["CON.txt", "docs/a:b.md"])
            self.assertEqual(report["case_conflicts"], [["src/App.py", "src/app.py"]])

        def test_control_characters(self):
            self.assertTrue(any("control character" in issue for issue in check_path("docs/bad\x00name.md")))
            self.assertTrue(any("control character" in issue for issue in check_path("docs/bad\nname.md")))

    unittest.main()
~~~

## 工程思考

在 CI 里可以这样接上真实仓库：`git ls-files -z` 用 NUL 分隔输出（避免中文或空格文件名被拆开），把每个路径传给 `check_path`，有输出就让构建失败。已经提交的非法路径需要 `git mv` 改名——在 Linux 上改完提交即可，但大小写冲突要特别小心：`git mv README.md readme.md` 在大小写不敏感的 macOS 上可能没有效果，需要两步改名（先改成临时名再改目标名）。

Git 有一个 `core.ignoreCase` 配置（`true` 时假定文件系统大小写不敏感），它只影响 Git 的判断，不能让两个只差大小写的文件在 macOS/Windows 上共存。所以「同目录不能有只差大小写的两个文件」是跨平台仓库必须遵守的规则，也适用于目录名。

## 升级方向

可以加 Unicode 规范化检查（macOS 会把文件名规范成 NFD，导致同一文件名在 Linux 上看是两份）、保留名大小写变体、`.git` 等特殊目录名，以及直接读取 `git ls-files -z` 的命令行入口。

## 参考资料

- [Microsoft: Naming Files, Paths, and Namespaces](https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file)
- [Git: git-config core.ignoreCase](https://git-scm.com/docs/git-config#Documentation/git-config.txt-coreignoreCase)
- [Git: git-ls-files](https://git-scm.com/docs/git-ls-files)
- [Python pathlib](https://docs.python.org/3/library/pathlib.html)
