---
title: "开源贡献要能追溯：用 DCO 签名检查每个提交的 Signed-off-by"
date: 2026-11-21
category: open-source
tags: [open-source, dco, git, compliance, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "开源项目维护工具箱"
---

# 开源贡献要能追溯：用 DCO 签名检查每个提交的 Signed-off-by

> 补档说明：本文归档日期为 2026-11-21；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

很多开源项目要求贡献者遵守 DCO（Developer Certificate of Origin）：每个提交都要带 `Signed-off-by:` 行，表示贡献者有权按项目许可证提交这段代码。但 PR 里经常有人忘记 `git commit -s`，维护者只能一个个提醒；有时签名邮箱和提交作者邮箱不一致，或者只有部分提交签了名，人工检查既费时又容易漏。

CI 里自动检查能解决大部分问题：对 PR 的提交范围逐个检查，缺签名或签名邮箱与作者不一致就失败，并指出具体提交与原因。贡献者看到提示后执行 `git commit --amend -s` 就能修正。

## 核心原理

DCO 检查分两步：

1. **提取签名**：在提交信息里逐行查找以 `Signed-off-by:` 开头的行（不区分大小写），格式为 `Signed-off-by: Name <email>`，提取尖括号里的邮箱并转小写；同一个提交可以有多个 `Signed-off-by`（例如共同作者）。
2. **比对作者邮箱**：只要存在一个 `Signed-off-by` 邮箱等于提交作者邮箱（`git log` 的 `%ae`，转小写比较）就通过；没有签名行报“缺少签名”，有签名但都不匹配报“签名邮箱与作者不一致”。

脚本通过 `git log --format=%H%x1f%ae%x1f%B%x1e <range>` 一次取出范围内所有提交的哈希、作者邮箱与完整提交信息，用不可见分隔符拆分，避免提交信息里的换行与特殊字符干扰解析。范围不存在或 git 命令失败返回退出码 2，检查不通过返回 1，全部通过返回 0。

## 完整可运行代码

保存为 `check_dco.py`，要求 Python 3.11+，只使用标准库。用法：`python check_dco.py --repo . --range origin/main..HEAD`；在 GitHub Actions 中可传入 `github.event.pull_request.base.sha..github.event.pull_request.head.sha`，或对推送事件使用 `github.event.before..github.sha`。

~~~bash
python check_dco.py --repo . --range origin/main..HEAD
python -m unittest -v check_dco
~~~

完整代码如下：

~~~python
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SIGNOFF_RE = re.compile(r"^signed-off-by:[ \t]*(.+?)[ \t]*<([^>]+)>[ \t]*$", re.I | re.M)


def signoff_emails(message: str) -> list[str]:
    normalized = message.replace("\r\n", "\n")
    return [match.group(2).strip().lower() for match in SIGNOFF_RE.finditer(normalized)]


def check_commit(message: str, author_email: str) -> list[str]:
    emails = signoff_emails(message)
    if not emails:
        return ["missing Signed-off-by trailer"]
    if author_email.strip().lower() not in emails:
        return [f"Signed-off-by does not match author email {author_email}"]
    return []


def git_log(repo: Path, range_spec: str) -> list[tuple[str, str, str]]:
    result = subprocess.run(
        ["git", "-C", str(repo), "log", "--format=%H%x1f%ae%x1f%B%x1e", range_spec],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git log failed")
    commits: list[tuple[str, str, str]] = []
    for record in result.stdout.split("\x1e"):
        record = record.strip("\n")
        if not record:
            continue
        sha, email, message = record.split("\x1f", 2)
        commits.append((sha, email, message))
    return commits


def check_range(repo: Path, range_spec: str) -> list[tuple[str, list[str]]]:
    problems: list[tuple[str, list[str]]] = []
    for sha, email, message in git_log(repo, range_spec):
        issues = check_commit(message, email)
        if issues:
            problems.append((sha, issues))
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check DCO Signed-off-by trailers in a commit range.")
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--range", required=True, dest="range_spec", help="git revision range, e.g. origin/main..HEAD")
    args = parser.parse_args(argv)
    try:
        commits = git_log(args.repo, args.range_spec)
    except (OSError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    problems: list[tuple[str, list[str]]] = []
    for sha, email, message in commits:
        issues = check_commit(message, email)
        if issues:
            problems.append((sha, issues))
    if problems:
        print("FAIL")
        for sha, issues in problems:
            for issue in issues:
                print(f" - {sha[:7]}: {issue}")
        return 1
    print(f"OK: {len(commits)} commit(s) signed off")
    return 0


class DcoTests(unittest.TestCase):
    def test_signoff_emails_parsing(self) -> None:
        message = (
            "fix: correct typo\r\n\r\n"
            "Co-authored-by: Alice <alice@example.com>\r\n"
            "Signed-off-by: Dev User <Dev@Example.com>\r\n"
        )
        self.assertEqual(signoff_emails(message), ["dev@example.com"])

    def test_check_commit_passes_with_matching_signoff(self) -> None:
        message = "feat: add feature\n\nSigned-off-by: Dev <dev@example.com>\n"
        self.assertEqual(check_commit(message, "dev@example.com"), [])

    def test_check_commit_reports_missing_signoff(self) -> None:
        self.assertEqual(check_commit("fix: no trailer", "dev@example.com"), ["missing Signed-off-by trailer"])

    def test_check_commit_reports_email_mismatch(self) -> None:
        message = "fix\n\nSigned-off-by: Other <other@example.com>\n"
        issues = check_commit(message, "dev@example.com")
        self.assertEqual(len(issues), 1)
        self.assertIn("does not match", issues[0])

    def test_cli_on_temporary_repository(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)

            def git(*args: str) -> None:
                subprocess.run(
                    ["git", "-C", str(repo), *args],
                    check=True,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                )

            git("init", "-q", "-b", "main")
            git("config", "user.name", "Dev User")
            git("config", "user.email", "dev@example.com")
            git("config", "commit.gpgsign", "false")
            (repo / "a.txt").write_text("a\n", encoding="utf-8", newline="\n")
            git("add", "a.txt")
            git("commit", "-q", "-m", "init without signoff")
            self.assertEqual(main(["--repo", tmp, "--range", "HEAD"]), 1)

            (repo / "b.txt").write_text("b\n", encoding="utf-8", newline="\n")
            git("add", "b.txt")
            git("commit", "-q", "-s", "-m", "signed commit")
            self.assertEqual(main(["--repo", tmp, "--range", "HEAD~1..HEAD"]), 0)

            (repo / "c.txt").write_text("c\n", encoding="utf-8", newline="\n")
            git("add", "c.txt")
            git("commit", "-q", "-m", "manual\n\nSigned-off-by: Other <other@example.com>")
            self.assertEqual(main(["--repo", tmp, "--range", "HEAD~1..HEAD"]), 1)

    def test_cli_returns_two_for_bad_range(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "-C", tmp, "init", "-q", "-b", "main"], check=True)
            self.assertEqual(main(["--repo", tmp, "--range", "no-such-ref..HEAD"]), 2)


if __name__ == "__main__":
    raise SystemExit(main())
~~~

## 工程思考

DCO 与 CLA（贡献者许可协议）是两种不同机制：DCO 轻量，只要求提交带签名，不需要签署额外文档；CLA 通常需要贡献者签署协议并记录在案。无论采用哪种，检查都应放在 CI 里自动执行，而不是靠维护者人工提醒。

`git commit -s` 会自动用配置的 `user.name` 与 `user.email` 添加 `Signed-off-by`，所以贡献者最常见的错误是“配置了错误的邮箱”或“忘记加 `-s`”。CI 报错时给出修正命令（`git commit --amend -s`，多个提交用交互式 rebase）能显著减少来回沟通。对于合并提交（merge commit），检查范围里通常只包含 PR 的普通提交；如果团队使用 rebase 合并，签名会保留在重写后的提交里。

脚本只检查“签名存在且邮箱匹配作者”，并不验证签名者身份的真实性——那是账号安全与邮件验证的职责。DCO 的价值在于留下明确的意图声明，配合分支保护与必需检查形成可追溯的贡献记录。

## 升级方向

可以同时支持检查 `Co-authored-by` 格式、要求至少一个签名匹配提交者（committer）而不是作者、或把检查结果作为 PR 评论输出具体修复步骤。也可以在本地用 pre-commit 钩子或 `commit-msg` 钩子自动追加签名，把问题挡在提交之前。

## 参考资料

- [Developer Certificate of Origin](https://developercertificate.org/)
- [Git: git-commit -s](https://git-scm.com/docs/git-commit#Documentation/git-commit.txt--s)
- [GitHub: About commit signature verification](https://docs.github.com/en/authentication/managing-commit-signature-verification/about-commit-signature-verification)
- [Python subprocess](https://docs.python.org/3/library/subprocess.html)
