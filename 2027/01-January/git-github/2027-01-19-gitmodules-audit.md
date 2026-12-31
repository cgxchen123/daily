---
title: "子模块配置别随手写：解析 .gitmodules 并审计路径与协议"
date: 2027-01-19
category: git-github
tags: [git-github, submodule, gitmodules, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 子模块配置别随手写：解析 .gitmodules 并审计路径与协议

## 真实痛点

仓库里用 `git submodule add` 加了几个子模块，`.gitmodules` 慢慢变成这样：两个子模块路径重复，`git submodule update` 行为诡异；URL 是 `http://` 或 `git://` 明文协议，首次克隆时内容可能被中间人替换；路径写成绝对路径或带 `..`，子模块内容被检出到仓库目录外面。`.gitmodules` 就是一个随仓库提交的 INI 文件，用 Python 标准库的 `configparser` 解析后逐条检查，就能在提交前把这些配置问题找出来。

## 核心原理

- **`parse_gitmodules(text)`**：用 `configparser.ConfigParser(interpolation=None)` 解析文本，只取 `[submodule "..."]` 段，提取 `name`、`path`、`url`、`branch`（`branch` 可省略，默认为空字符串）。
- **`audit_gitmodules(text)`** 返回 `(severity, code, module_name, message)` 列表：
  - 缺 `path` 或 `url` → `high` / `missing_field`；
  - 路径以 `/` 或 `\` 开头、包含 `..` 段、或像 Windows 盘符（`C:`）→ `high` / `unsafe_path`；
  - 两个子模块用了同一个 `path` → `high` / `duplicate_path`；
  - URL 以 `http://` 或 `git://` 开头 → `medium` / `insecure_protocol`。
- **相对 URL 放行**：`../shared/lib.git` 这类相对 URL 在同一 Git 主机上 fork 或镜像时会自动跟着变，是推荐写法，不报不安全。
- **忽略无关段**：`[core]` 等其他段直接跳过，只审计子模块配置。

## 完整可运行代码

保存为 `gitmodules_audit.py`，要求 Python 3.11+，只使用标准库。测试覆盖单个模块解析、多模块与缺省 branch、忽略其他段、空文本、缺字段、重复路径、`http://` 与 `git://` 协议、相对 URL 放行、绝对与越界路径，以及干净配置零问题。

~~~bash
python -m unittest -v gitmodules_audit
~~~

完整代码如下：

~~~python
"""审计 .gitmodules：解析子模块配置并检查常见问题。"""

import configparser


def parse_gitmodules(text):
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(text)
    modules = []
    for section in parser.sections():
        if not section.startswith('submodule "'):
            continue
        name = section[len('submodule "'):-1]
        modules.append(
            {
                "name": name,
                "path": parser.get(section, "path", fallback="").strip(),
                "url": parser.get(section, "url", fallback="").strip(),
                "branch": parser.get(section, "branch", fallback="").strip(),
            }
        )
    return modules


def audit_gitmodules(text):
    findings = []
    seen_paths = {}
    for module in parse_gitmodules(text):
        name = module["name"]
        path = module["path"]
        url = module["url"]
        if not path or not url:
            findings.append(
                ("high", "missing_field", name, "submodule needs both path and url")
            )
        if path:
            parts = path.replace("\\", "/").split("/")
            if path.startswith(("/", "\\")) or ".." in parts or (len(path) >= 2 and path[1] == ":"):
                findings.append(("high", "unsafe_path", name, f"unsafe submodule path: {path}"))
            if path in seen_paths:
                findings.append(
                    ("high", "duplicate_path", name, f"path {path} already used by {seen_paths[path]}")
                )
            else:
                seen_paths[path] = name
        if url:
            lower = url.lower()
            if lower.startswith("http://") or lower.startswith("git://"):
                findings.append(("medium", "insecure_protocol", name, f"unencrypted URL: {url}"))
    return findings


if __name__ == "__main__":
    import unittest

    class GitmodulesAuditTest(unittest.TestCase):
        def test_parse_single_module(self):
            text = (
                '[submodule "libs/foo"]\n'
                "\tpath = libs/foo\n"
                "\turl = https://example.com/foo.git\n"
                "\tbranch = main\n"
            )
            self.assertEqual(
                parse_gitmodules(text),
                [
                    {
                        "name": "libs/foo",
                        "path": "libs/foo",
                        "url": "https://example.com/foo.git",
                        "branch": "main",
                    }
                ],
            )

        def test_parse_multiple_modules_and_missing_branch(self):
            text = (
                '[submodule "a"]\n\tpath = a\n\turl = https://example.com/a.git\n'
                '[submodule "b"]\n\tpath = b\n\turl = ../b.git\n'
            )
            modules = parse_gitmodules(text)
            self.assertEqual([module["name"] for module in modules], ["a", "b"])
            self.assertEqual(modules[1]["branch"], "")

        def test_parse_ignores_other_sections(self):
            text = (
                "[core]\n\tsomething = 1\n"
                '[submodule "a"]\n\tpath = a\n\turl = https://example.com/a.git\n'
            )
            self.assertEqual([module["name"] for module in parse_gitmodules(text)], ["a"])

        def test_parse_empty_text(self):
            self.assertEqual(parse_gitmodules(""), [])

        def test_missing_path_or_url_flagged(self):
            findings = audit_gitmodules('[submodule "a"]\n\tpath = a\n')
            self.assertEqual(
                [(severity, code) for severity, code, _, _ in findings],
                [("high", "missing_field")],
            )

        def test_duplicate_path_flagged(self):
            text = (
                '[submodule "a"]\n\tpath = libs/x\n\turl = https://example.com/a.git\n'
                '[submodule "b"]\n\tpath = libs/x\n\turl = https://example.com/b.git\n'
            )
            codes = [code for _, code, _, _ in audit_gitmodules(text)]
            self.assertIn("duplicate_path", codes)

        def test_insecure_http_url_flagged(self):
            text = (
                '[submodule "a"]\n\tpath = a\n\turl = http://example.com/a.git\n'
                '[submodule "b"]\n\tpath = b\n\turl = git://example.com/b.git\n'
            )
            findings = audit_gitmodules(text)
            self.assertEqual([code for _, code, _, _ in findings], ["insecure_protocol", "insecure_protocol"])
            self.assertEqual({severity for severity, _, _, _ in findings}, {"medium"})

        def test_relative_url_not_flagged_as_insecure(self):
            text = '[submodule "a"]\n\tpath = a\n\turl = ../shared/a.git\n'
            self.assertEqual(audit_gitmodules(text), [])

        def test_unsafe_path_flagged(self):
            text = (
                '[submodule "abs"]\n\tpath = /etc/passwd\n\turl = https://example.com/a.git\n'
                '[submodule "up"]\n\tpath = ../outside\n\turl = https://example.com/b.git\n'
            )
            codes = [code for _, code, _, _ in audit_gitmodules(text)]
            self.assertEqual(codes, ["unsafe_path", "unsafe_path"])

        def test_clean_config_returns_no_findings(self):
            text = (
                '[submodule "libs/foo"]\n'
                "\tpath = libs/foo\n"
                "\turl = https://example.com/foo.git\n"
                "\tbranch = main\n"
            )
            self.assertEqual(audit_gitmodules(text), [])

    unittest.main()
~~~

## 工程思考

`.gitmodules` 只是配置的一半：克隆后实际生效的是 `.git/config` 里的子模块配置和 `.git/modules` 里的仓库；改了 `.gitmodules` 的 URL 后要跑 `git submodule sync` 才会同步到本地配置。把 `audit_gitmodules()` 接进 pre-commit 或 CI，`high` 级别的问题直接失败，能挡住重复路径和越界路径。

子模块本身也有维护成本：它固定在某个 commit 上，父仓库指针没更新时子模块的改动不会被带上；团队新人 clone 要加 `--recurse-submodules`，否则目录是空的。如果项目不需要子模块的独立性，单仓库或把依赖发布成包往往更简单。用子模块时至少保证：URL 用 https 或相对路径、路径在仓库内、一个路径只对应一个子模块。

## 升级方向

可以调用 `git submodule status` 检查是否已初始化与指针是否落后、支持 URL 协议白名单、解析相对 URL 指向的实际仓库、在 CI 里检查子模块指针是否指向已合并的提交，以及检查 `.git/config` 与 `.gitmodules` 是否同步。

## 参考资料

- [Git: gitmodules](https://git-scm.com/docs/gitmodules)
- [Git: git-submodule](https://git-scm.com/docs/git-submodule)
- [Pro Git: Submodules](https://git-scm.com/book/en/v2/Git-Tools-Submodules)
- [Python configparser](https://docs.python.org/3/library/configparser.html)
