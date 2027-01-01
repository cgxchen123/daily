---
title: "提交太大难评审：解析 numstat 审计提交规模"
date: 2027-03-28
category: git-github
tags: [git, code-review, numstat, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 提交太大难评审：解析 numstat 审计提交规模

## 真实痛点

一次提交改了 40 个文件、800 行代码，评审人只能草草点个 approve——问题就藏在大提交里。团队约定「单个提交不超过 20 个文件、500 行改动」，但靠人肉数不现实。`git log --numstat` 已经给出每个提交每个文件的增删行数（二进制文件显示 `-`），写个解析器把它汇总成「每个提交改了多少文件、增删多少行、几个二进制文件」，再按阈值标出过大提交，就能在 CI 或本地做审计。

## 核心原理

- **`parse_numstat(text)`**：按行扫描 `git log --numstat --format="commit %H"` 风格的文本：
  - `commit <sha>` 开始一个新提交记录 `{sha, added, deleted, files, binary}`；
  - 制表符分隔的三列 `added\tdeleted\tpath`：文件数加 1；如果增或删是 `-`（二进制文件），`binary` 加 1 且不计入行数；否则累加整数增删行；
  - 空行、非三列的行（如 `--format` 输出的其他文字）忽略；没有 `commit` 头的行在首个提交之前直接跳过。
- **`audit_commits(commits, max_files=20, max_changes=500)`**：文件数超过 `max_files` 报 `N files changed (limit M)`；增删行之和超过 `max_changes` 报 `N lines changed (limit M)`；两条可以同时命中；sha 只显示前 7 位；等于阈值不报（严格大于才算超）。

## 完整可运行代码

保存为 `commit_size_audit.py`，要求 Python 3.11+，只使用标准库。测试覆盖单提交与多提交解析、二进制文件单独计数、空行与噪声忽略、空文本、文件数超限、行数超限、两项同时超限、阈值边界不报、二进制不计入行数、干净提交与空列表。

~~~bash
python -m unittest -v commit_size_audit
~~~

完整代码如下：

~~~python
"""审计提交规模：解析 numstat 统计每个提交的增删行与文件数，标记过大提交。"""


def parse_numstat(text):
    commits = []
    current = None
    for line in text.splitlines():
        if line.startswith("commit "):
            current = {"sha": line.split()[1], "added": 0, "deleted": 0, "files": 0, "binary": 0}
            commits.append(current)
            continue
        if current is None or not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        added, deleted, _path = parts
        current["files"] += 1
        if added == "-" or deleted == "-":
            current["binary"] += 1
            continue
        current["added"] += int(added)
        current["deleted"] += int(deleted)
    return commits


def audit_commits(commits, max_files=20, max_changes=500):
    issues = []
    for commit in commits:
        changes = commit["added"] + commit["deleted"]
        if commit["files"] > max_files:
            issues.append(f"{commit['sha'][:7]}: {commit['files']} files changed (limit {max_files})")
        if changes > max_changes:
            issues.append(f"{commit['sha'][:7]}: {changes} lines changed (limit {max_changes})")
    return issues


if __name__ == "__main__":
    import unittest

    SAMPLE = """commit aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
10\t2\tapp.py
5\t0\ttests/test_app.py

commit bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
-\t-\tassets/logo.png
100\t50\tbig.py
"""

    class CommitSizeAuditTest(unittest.TestCase):
        def test_parse_single_commit(self):
            commits = parse_numstat("commit 1234567890\n10\t2\ta.py\n5\t0\tb.py\n")
            self.assertEqual(
                commits,
                [{"sha": "1234567890", "added": 15, "deleted": 2, "files": 2, "binary": 0}],
            )

        def test_parse_multiple_commits(self):
            commits = parse_numstat(SAMPLE)
            self.assertEqual(len(commits), 2)
            self.assertEqual(commits[0]["added"], 15)
            self.assertEqual(commits[0]["deleted"], 2)
            self.assertEqual(commits[1]["sha"], "b" * 40)

        def test_binary_files_counted_separately(self):
            commits = parse_numstat(SAMPLE)
            self.assertEqual(commits[1]["binary"], 1)
            self.assertEqual(commits[1]["files"], 2)
            self.assertEqual(commits[1]["added"], 100)

        def test_blank_lines_and_noise_ignored(self):
            text = "commit abc\n\nsome noise\n10\t1\ta.py\n"
            commits = parse_numstat(text)
            self.assertEqual(commits[0]["files"], 1)

        def test_empty_text_returns_empty_list(self):
            self.assertEqual(parse_numstat(""), [])

        def test_audit_flags_too_many_files(self):
            commits = [{"sha": "abcdef1234", "added": 1, "deleted": 0, "files": 25, "binary": 0}]
            self.assertEqual(audit_commits(commits), ["abcdef1: 25 files changed (limit 20)"])

        def test_audit_flags_too_many_changes(self):
            commits = [{"sha": "abcdef1234", "added": 400, "deleted": 200, "files": 2, "binary": 0}]
            self.assertEqual(audit_commits(commits), ["abcdef1: 600 lines changed (limit 500)"])

        def test_audit_flags_both(self):
            commits = [{"sha": "abcdef1234", "added": 400, "deleted": 200, "files": 30, "binary": 0}]
            self.assertEqual(len(audit_commits(commits)), 2)

        def test_audit_boundary_values_pass(self):
            commits = [{"sha": "abcdef1234", "added": 400, "deleted": 100, "files": 20, "binary": 0}]
            self.assertEqual(audit_commits(commits), [])

        def test_binary_files_do_not_add_changes(self):
            commits = parse_numstat(SAMPLE)
            self.assertEqual(audit_commits(commits), [])

        def test_clean_commits_pass(self):
            commits = [{"sha": "a" * 40, "added": 10, "deleted": 5, "files": 3, "binary": 0}]
            self.assertEqual(audit_commits(commits), [])

        def test_empty_commit_list(self):
            self.assertEqual(audit_commits([]), [])

    unittest.main()
~~~

## 工程思考

`git log --numstat` 的行数包含新增和删除，重命名检测（默认开启）会让纯重命名提交显示 0 增 0 删；`--no-renames` 会把它拆成删除 + 新增，行数虚高。二进制文件没有行数概念，只算文件数——一个提交塞了 30 张图片同样会被文件数阈值抓出来。阈值应该按团队习惯调：Google 的代码评审指南建议小提交（几百行以内），但生成代码、依赖升级、格式化提交要单独豁免（可以用路径过滤或 `[skip-size-check]` 标记）。

这个解析器只处理 `commit <sha>` 作为提交分隔；`git log --numstat --oneline` 或带作者/日期的格式需要相应调整分隔判断。真实集成时可以给 `git log` 加 `--since` 只看最近一周，或配合 `git rev-list` 限定 PR 范围。

## 升级方向

可以支持 `--pretty` 自定义分隔、按路径豁免（生成文件、锁文件）、统计每个提交的「逻辑行数」、输出 JSON 报告、与 PR 的 `--first-parent` 合并提交统计结合，以及把结果发成 PR 评论。

## 参考资料

- [git-log(1) Manual Page](https://git-scm.com/docs/git-log)
- [git-diff(1) Manual Page](https://git-scm.com/docs/git-diff)
- [Google Engineering Practices: Small CLs](https://google.github.io/eng-practices/review/developer/small-cls.html)
- [Python str.splitlines()](https://docs.python.org/3/library/stdtypes.html#str.splitlines)
