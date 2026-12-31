---
title: "团队共享 Git 钩子：用 core.hooksPath 统一 pre-commit 检查"
date: 2027-01-12
category: git-github
tags: [git-github, git-hooks, pre-commit, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 团队共享 Git 钩子：用 core.hooksPath 统一 pre-commit 检查

## 真实痛点

在 `.git/hooks/` 里放一个 `pre-commit` 脚本能挡住冲突标记、大文件、尾随空白，但 `.git` 目录不随仓库提交：每个新同事 clone 下来都要手动复制一遍，谁忘了装就谁漏检。有人把钩子文件提交到仓库里，又得每个人自己 `cp` 到 `.git/hooks/` 并记得加执行权限。Git 提供了 `core.hooksPath` 配置，可以把钩子目录指到仓库里的版本化目录，团队共享同一套钩子就只需要一条配置。

## 核心原理

- **`staged_files(repo)`**：用 `git ls-files --cached` 列出当前暂存区里的文件，只检查准备提交的内容。
- **三个检查项**：
  - `check_conflict_markers(path)`：状态机扫描 `<<<<<<<`、`=======`、`>>>>>>>` 冲突标记，只在进入冲突块后计数，避免误报 Markdown 分隔线；
  - `check_file_size(path, max_bytes)`：文件超过阈值（默认 1 MiB）报问题；
  - `check_trailing_whitespace(path)`：行尾有多余空格或制表符报问题。
  - 三个检查都会跳过二进制文件（前 8192 字节含 NUL 字节）。
- **`run_precommit(repo, checks=DEFAULT_CHECKS)`**：遍历暂存文件逐个跑检查，问题带 `[检查项名] 文件:行号 说明` 前缀汇总返回；返回空列表表示通过。
- **`install_hook(repo, command)`**：在仓库里创建 `.githooks/pre-commit` 脚本（`#!/bin/sh` 加 `exec python -m scripts.precommit`），设置可执行权限，并执行 `git config core.hooksPath .githooks`；重复安装幂等。

## 完整可运行代码

保存为 `precommit.py`，要求 Python 3.11+，只使用标准库。测试用临时 `git init` 仓库覆盖暂存文件列表、冲突标记检测与干净文件、文件大小阈值、尾随空白、二进制跳过、汇总报告、干净仓库返回空、自定义检查子集，以及安装钩子写入脚本并设置 `core.hooksPath`。

~~~bash
python -m unittest -v precommit
~~~

完整代码如下：

~~~python
"""提交前检查运行器：把多个检查项组合成一个 pre-commit 钩子。"""

import subprocess
from pathlib import Path


def staged_files(repo):
    result = subprocess.run(
        ["git", "-C", str(repo), "ls-files", "--cached"],
        capture_output=True,
        text=True,
        check=True,
    )
    return [line for line in result.stdout.splitlines() if line.strip()]


def check_conflict_markers(path):
    problems = []
    data = Path(path).read_bytes()
    if b"\x00" in data[:8192]:
        return problems
    text = data.decode("utf-8", errors="replace")
    in_block = False
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("<<<<<<<"):
            in_block = True
            problems.append(f"{path}:{number}: conflict marker <<<<<<<")
        elif in_block and stripped == "=======":
            problems.append(f"{path}:{number}: conflict marker =======")
        elif in_block and stripped.startswith(">>>>>>>"):
            in_block = False
            problems.append(f"{path}:{number}: conflict marker >>>>>>>")
    return problems


def check_file_size(path, max_bytes=1024 * 1024):
    size = Path(path).stat().st_size
    if size > max_bytes:
        return [f"{path}: {size} bytes exceeds {max_bytes} bytes"]
    return []


def check_trailing_whitespace(path):
    problems = []
    data = Path(path).read_bytes()
    if b"\x00" in data[:8192]:
        return problems
    for number, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), start=1):
        if line != line.rstrip(" \t"):
            problems.append(f"{path}:{number}: trailing whitespace")
    return problems


DEFAULT_CHECKS = (
    ("conflict-markers", check_conflict_markers),
    ("file-size", check_file_size),
    ("trailing-whitespace", check_trailing_whitespace),
)


def run_precommit(repo, checks=DEFAULT_CHECKS):
    repo = Path(repo)
    problems = []
    for rel in staged_files(repo):
        path = repo / rel
        if not path.is_file():
            continue
        for name, check in checks:
            for problem in check(path):
                problems.append(f"[{name}] {problem}")
    return problems


def install_hook(repo, command="python -m scripts.precommit"):
    repo = Path(repo)
    hooks_dir = repo / ".githooks"
    hooks_dir.mkdir(exist_ok=True)
    hook = hooks_dir / "pre-commit"
    hook.write_text(f"#!/bin/sh\nexec {command}\n", encoding="utf-8")
    hook.chmod(0o755)
    subprocess.run(
        ["git", "-C", str(repo), "config", "core.hooksPath", ".githooks"],
        check=True,
        capture_output=True,
    )
    return hook


if __name__ == "__main__":
    import tempfile
    import unittest

    def make_repo(tmp):
        repo = Path(tmp)
        subprocess.run(
            ["git", "-C", str(repo), "init", "-q"], check=True, capture_output=True
        )
        return repo

    class PrecommitTest(unittest.TestCase):
        def test_staged_files_lists_added_files(self):
            with tempfile.TemporaryDirectory() as tmp:
                repo = make_repo(tmp)
                (repo / "a.txt").write_text("hello\n", encoding="utf-8")
                (repo / "b.txt").write_text("not staged\n", encoding="utf-8")
                subprocess.run(
                    ["git", "-C", str(repo), "add", "a.txt"], check=True, capture_output=True
                )
                self.assertEqual(staged_files(repo), ["a.txt"])

        def test_conflict_markers_detected(self):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "app.py"
                path.write_text("a\n<<<<<<< HEAD\nx\n=======\n>>>>>>> main\n", encoding="utf-8")
                problems = check_conflict_markers(path)
                self.assertEqual(len(problems), 3)
                self.assertIn(":2:", problems[0])

        def test_clean_file_has_no_conflict_problems(self):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "clean.md"
                path.write_text("Title\n=======\nbody\n", encoding="utf-8")
                self.assertEqual(check_conflict_markers(path), [])

        def test_file_size_limit(self):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "big.txt"
                path.write_text("x" * 20, encoding="utf-8")
                self.assertEqual(len(check_file_size(path, max_bytes=10)), 1)
                self.assertEqual(check_file_size(path, max_bytes=100), [])

        def test_trailing_whitespace_detected(self):
            with tempfile.TemporaryDirectory() as tmp:
                dirty = Path(tmp) / "dirty.txt"
                dirty.write_text("ok\nbad  \n", encoding="utf-8")
                clean = Path(tmp) / "clean.txt"
                clean.write_text("ok\n", encoding="utf-8")
                self.assertEqual(len(check_trailing_whitespace(dirty)), 1)
                self.assertEqual(check_trailing_whitespace(clean), [])

        def test_binary_file_skipped(self):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "data.bin"
                path.write_bytes(b"\x00<<<<<<< HEAD   \n")
                self.assertEqual(check_conflict_markers(path), [])
                self.assertEqual(check_trailing_whitespace(path), [])

        def test_run_precommit_reports_problems(self):
            with tempfile.TemporaryDirectory() as tmp:
                repo = make_repo(tmp)
                (repo / "bad.py").write_text("<<<<<<< HEAD\n", encoding="utf-8")
                subprocess.run(
                    ["git", "-C", str(repo), "add", "bad.py"], check=True, capture_output=True
                )
                problems = run_precommit(repo)
                self.assertEqual(len(problems), 1)
                self.assertTrue(problems[0].startswith("[conflict-markers]"))

        def test_run_precommit_clean_repo_returns_empty(self):
            with tempfile.TemporaryDirectory() as tmp:
                repo = make_repo(tmp)
                (repo / "good.txt").write_text("clean\n", encoding="utf-8")
                subprocess.run(
                    ["git", "-C", str(repo), "add", "good.txt"], check=True, capture_output=True
                )
                self.assertEqual(run_precommit(repo), [])

        def test_custom_checks_subset(self):
            with tempfile.TemporaryDirectory() as tmp:
                repo = make_repo(tmp)
                (repo / "data.txt").write_text("x" * 20, encoding="utf-8")
                subprocess.run(
                    ["git", "-C", str(repo), "add", "data.txt"], check=True, capture_output=True
                )
                checks = (("size", lambda path: check_file_size(path, max_bytes=5)),)
                problems = run_precommit(repo, checks=checks)
                self.assertEqual(len(problems), 1)
                self.assertTrue(problems[0].startswith("[size]"))

        def test_install_hook_writes_script_and_config(self):
            with tempfile.TemporaryDirectory() as tmp:
                repo = make_repo(tmp)
                hook = install_hook(repo)
                self.assertEqual(hook, repo / ".githooks" / "pre-commit")
                self.assertIn("python -m scripts.precommit", hook.read_text(encoding="utf-8"))
                result = subprocess.run(
                    ["git", "-C", str(repo), "config", "--get", "core.hooksPath"],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                self.assertEqual(result.stdout.strip(), ".githooks")
                install_hook(repo)

    unittest.main()
~~~

## 工程思考

钩子脚本只有两行：`#!/bin/sh` 和 `exec python -m scripts.precommit`，真正逻辑在版本化的 Python 模块里，测试和 CI 都能直接调用 `run_precommit()`。项目的入口脚本里把 `problems` 打印出来并返回非零退出码，Git 就会中止提交；返回 0 才放行。安装方式写进 `CONTRIBUTING.md` 或仓库初始化脚本，新成员跑一次 `install_hook()` 即可。

要记住 `git commit --no-verify` 能绕过所有钩子，所以钩子是“提前反馈”，不是强制门禁——同样的检查要在 CI 里再跑一遍。`git ls-files --cached` 列出的是暂存区全部文件，仓库很大时会慢；已有提交的仓库可以换成 `git diff --cached --name-only --diff-filter=ACM`，只检查本次改动。Windows 上 `chmod` 不生效，但 Git for Windows 的 sh 仍会执行钩子脚本，保持脚本是简单的 POSIX sh 最稳妥。

## 升级方向

可以只检查本次暂存改动、接入格式化与 lint 工具（ruff、black）、增加 `commit-msg` 钩子校验提交信息格式、在 CI 里复用同一套检查函数，以及支持按文件类型跳过或配置不同阈值。

## 参考资料

- [Git: git-config core.hooksPath](https://git-scm.com/docs/git-config#Documentation/git-config.txt-corehooksPath)
- [Git: githooks](https://git-scm.com/docs/githooks)
- [Git: git-ls-files](https://git-scm.com/docs/git-ls-files)
- [pre-commit framework](https://pre-commit.com/)
