---
title: "同一个作者三个邮箱：用 .mailmap 归并贡献者身份"
date: 2027-01-30
category: git-github
tags: [git-github, git, mailmap, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 同一个作者三个邮箱：用 .mailmap 归并贡献者身份

## 真实痛点

`git shortlog -sn` 统计贡献者时，同一个人可能因为换了邮箱、换了电脑、名字大小写不同，被拆成三四个身份：张三 <zhang@example.com>、Zhang San <zhang@example.com>、San Zhang <zhang.san@example.com>。结果贡献榜不准，`git blame` 找不到人，发布说明里的致谢名单也重复。Git 提供 `.mailmap` 文件把「提交时的身份」映射到「规范身份」，但手工写映射容易漏、格式容易错，项目里也没有工具检查哪些身份还没归并。

## 核心原理

- **mailmap 的常用行格式**：`parse_mailmap_line(line)` 用正则 `<([^<>]+)>` 找出邮箱并拆出名字片段，支持 `Proper Name <proper@email> Commit Name <commit@email>`、`Proper Name <proper@email> <commit@email>`、`<proper@email> <commit@email>`、`Proper Name <proper@email>` 四种形式，返回 `proper_name`、`proper_email`、`commit_name`、`commit_email`；空行与 `#` 注释返回 `None`，没有邮箱、超过两个邮箱或邮箱后有多余文本抛 `MailmapError`。
- **`apply_mailmap(entries, name, email)`**：按 Git 的匹配规则，先查「提交邮箱 + 提交名字」精确匹配的条目，再查只按提交邮箱匹配的条目；命中就返回规范名字与规范邮箱，未命中保持原样。只有 `proper_email` 没有 `commit_email` 的行不参与映射。
- **`collect_authors(repo)`**：调用 `git log --format=%an\t%ae` 收集原始提交身份并计数（注意用 `%an`/`%ae` 而不是会应用 mailmap 的 `%aN`/`%aE`，才能看到「未归并前」的真实分布）。
- **`find_identity_splits(authors)`**：找出两类分裂——同一邮箱对应多个名字（`email_conflicts`），同一名字对应多个邮箱（`name_conflicts`）。
- **`suggest_mailmap(authors)`**：对每类分裂，用出现次数最多的写法作为规范身份，生成可直接粘贴进 `.mailmap` 的建议行。

## 完整可运行代码

保存为 `mailmap_audit.py`，要求 Python 3.11+，只使用标准库（测试里调用系统 `git`）。测试覆盖完整行解析、各种简写形式、注释与空行、非法行报错、精确匹配优先于邮箱匹配、仅邮箱映射、未命中保持原样、两类身份分裂识别、建议行生成，以及在临时 Git 仓库里用两个名字同一邮箱提交后统计身份。

~~~bash
python -m unittest -v mailmap_audit
~~~

完整代码如下：

~~~python
"""审计 .mailmap：解析映射、归并贡献者身份并生成缺失的映射建议。"""

import re
import subprocess
from pathlib import Path

_EMAIL_RE = re.compile(r"<([^<>]+)>")


class MailmapError(ValueError):
    """mailmap 行格式不合法。"""


def canonical_name(name):
    return " ".join(name.split())


def parse_mailmap_line(line):
    raw = line.split("#", 1)[0].strip()
    if not raw:
        return None
    matches = list(_EMAIL_RE.finditer(raw))
    if not matches:
        raise MailmapError(f"no email in line: {raw!r}")
    if len(matches) > 2:
        raise MailmapError(f"too many emails in line: {raw!r}")
    before = raw[: matches[0].start()].strip()
    after = raw[matches[-1].end() :].strip()
    if after:
        raise MailmapError(f"unexpected text after email: {raw!r}")
    if len(matches) == 1:
        return {
            "proper_name": before or None,
            "proper_email": matches[0].group(1).strip(),
            "commit_name": None,
            "commit_email": None,
        }
    between = raw[matches[0].end() : matches[1].start()].strip()
    return {
        "proper_name": before or None,
        "proper_email": matches[0].group(1).strip(),
        "commit_name": between or None,
        "commit_email": matches[1].group(1).strip(),
    }


def load_mailmap(text):
    entries = []
    for line in text.splitlines():
        entry = parse_mailmap_line(line)
        if entry is not None:
            entries.append(entry)
    return entries


def load_mailmap_file(path):
    return load_mailmap(Path(path).read_text(encoding="utf-8"))


def apply_mailmap(entries, name, email):
    by_pair = {}
    by_email = {}
    for entry in entries:
        commit_email = entry.get("commit_email")
        if not commit_email:
            continue
        key = commit_email.lower()
        value = (entry.get("proper_name"), entry.get("proper_email"))
        if entry.get("commit_name"):
            by_pair[(key, canonical_name(entry["commit_name"]).lower())] = value
        else:
            by_email[key] = value
    pair = by_pair.get((email.lower(), canonical_name(name).lower()))
    if pair is not None:
        return (pair[0] or name, pair[1] or email)
    single = by_email.get(email.lower())
    if single is not None:
        return (single[0] or name, single[1] or email)
    return (name, email)


def find_identity_splits(authors):
    same_email = {}
    same_name = {}
    for name, email, count in authors:
        clean_name = canonical_name(name)
        clean_email = email.strip().lower()
        same_email.setdefault(clean_email, {})
        same_email[clean_email][clean_name] = same_email[clean_email].get(clean_name, 0) + count
        key = clean_name.lower()
        same_name.setdefault(key, {})
        same_name[key][clean_email] = same_name[key].get(clean_email, 0) + count
    email_conflicts = {email: names for email, names in same_email.items() if len(names) > 1}
    name_conflicts = {name: emails for name, emails in same_name.items() if len(emails) > 1}
    return email_conflicts, name_conflicts


def suggest_mailmap(authors):
    email_conflicts, name_conflicts = find_identity_splits(authors)
    display = {}
    for name, email, count in authors:
        clean_name = canonical_name(name)
        key = clean_name.lower()
        display.setdefault(key, {})
        display[key][clean_name] = display[key].get(clean_name, 0) + count
    lines = []
    for email in sorted(email_conflicts):
        names = email_conflicts[email]
        proper = max(names.items(), key=lambda item: (item[1], item[0]))[0]
        for name in sorted(names):
            if name != proper:
                lines.append(f"{proper} <{email}> {name} <{email}>")
    for key in sorted(name_conflicts):
        emails = name_conflicts[key]
        proper_email = max(emails.items(), key=lambda item: (item[1], item[0]))[0]
        proper_name = max(display[key].items(), key=lambda item: (item[1], item[0]))[0]
        for email in sorted(emails):
            if email != proper_email:
                lines.append(f"{proper_name} <{proper_email}> <{email}>")
    return lines


def collect_authors(repo):
    result = subprocess.run(
        ["git", "-C", str(repo), "log", "--format=%an\t%ae"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    counts = {}
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        name, _, email = line.partition("\t")
        key = (name.strip(), email.strip())
        counts[key] = counts.get(key, 0) + 1
    return [(name, email, count) for (name, email), count in counts.items()]


if __name__ == "__main__":
    import tempfile
    import unittest

    class MailmapAuditTest(unittest.TestCase):
        def test_parse_full_entry(self):
            entry = parse_mailmap_line(
                "Proper Name <proper@email.com> Commit Name <commit@email.com>"
            )
            self.assertEqual(
                entry,
                {
                    "proper_name": "Proper Name",
                    "proper_email": "proper@email.com",
                    "commit_name": "Commit Name",
                    "commit_email": "commit@email.com",
                },
            )

        def test_parse_name_and_email_forms(self):
            named = parse_mailmap_line("Proper Name <proper@email.com> <commit@email.com>")
            self.assertIsNone(named["commit_name"])
            self.assertEqual(named["commit_email"], "commit@email.com")
            anonymous = parse_mailmap_line("<proper@email.com> <commit@email.com>")
            self.assertIsNone(anonymous["proper_name"])
            self.assertEqual(anonymous["proper_email"], "proper@email.com")
            name_only = parse_mailmap_line("Proper Name <proper@email.com>")
            self.assertIsNone(name_only["commit_email"])

        def test_parse_comment_and_blank(self):
            self.assertIsNone(parse_mailmap_line("   "))
            self.assertIsNone(parse_mailmap_line("# just a comment"))
            entry = parse_mailmap_line("Proper Name <proper@email.com> # trailing comment")
            self.assertEqual(entry["proper_name"], "Proper Name")

        def test_parse_rejects_bad_lines(self):
            with self.assertRaises(MailmapError):
                parse_mailmap_line("Proper Name without email")
            with self.assertRaises(MailmapError):
                parse_mailmap_line("A <a@x.com> B <b@x.com> C <c@x.com>")
            with self.assertRaises(MailmapError):
                parse_mailmap_line("Proper <p@x.com> <c@x.com> extra")

        def test_apply_exact_pair_wins(self):
            entries = load_mailmap(
                "\n".join(
                    [
                        "Default Name <default@x.com> <old@x.com>",
                        "Exact Name <exact@x.com> Commit Name <old@x.com>",
                    ]
                )
            )
            self.assertEqual(
                apply_mailmap(entries, "Commit Name", "old@x.com"),
                ("Exact Name", "exact@x.com"),
            )
            self.assertEqual(
                apply_mailmap(entries, "Other Name", "old@x.com"),
                ("Default Name", "default@x.com"),
            )

        def test_apply_email_only_entry(self):
            entries = load_mailmap("<new@x.com> <old@x.com>")
            self.assertEqual(apply_mailmap(entries, "Zhang San", "OLD@x.com"), ("Zhang San", "new@x.com"))

        def test_apply_unchanged_when_no_match(self):
            entries = load_mailmap("Proper <p@x.com> <c@x.com>")
            self.assertEqual(apply_mailmap(entries, "Zhang San", "other@x.com"), ("Zhang San", "other@x.com"))

        def test_find_identity_splits(self):
            authors = [
                ("Zhang San", "zhang@example.com", 5),
                ("San Zhang", "zhang@example.com", 2),
                ("Zhang San", "zhang.san@example.com", 1),
                ("Li Si", "li@example.com", 3),
            ]
            email_conflicts, name_conflicts = find_identity_splits(authors)
            self.assertEqual(email_conflicts["zhang@example.com"], {"Zhang San": 5, "San Zhang": 2})
            self.assertEqual(name_conflicts["zhang san"], {"zhang@example.com": 5, "zhang.san@example.com": 1})
            self.assertNotIn("li@example.com", email_conflicts)

        def test_suggest_mailmap_lines(self):
            authors = [
                ("Zhang San", "zhang@example.com", 5),
                ("San Zhang", "zhang@example.com", 2),
                ("Zhang San", "zhang.san@example.com", 1),
            ]
            lines = suggest_mailmap(authors)
            self.assertEqual(
                lines,
                [
                    "Zhang San <zhang@example.com> San Zhang <zhang@example.com>",
                    "Zhang San <zhang@example.com> <zhang.san@example.com>",
                ],
            )

        def test_collect_authors_from_git_repo(self):
            with tempfile.TemporaryDirectory() as folder:
                repo = Path(folder)
                subprocess.run(["git", "init", "-q", str(repo)], check=True)
                subprocess.run(["git", "-C", str(repo), "config", "user.name", "Zhang San"], check=True)
                subprocess.run(["git", "-C", str(repo), "config", "user.email", "zhang@example.com"], check=True)
                (repo / "a.txt").write_text("one\n", encoding="utf-8")
                subprocess.run(["git", "-C", str(repo), "add", "a.txt"], check=True)
                subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "first"], check=True)
                subprocess.run(["git", "-C", str(repo), "config", "user.name", "San Zhang"], check=True)
                (repo / "a.txt").write_text("two\n", encoding="utf-8")
                subprocess.run(["git", "-C", str(repo), "add", "a.txt"], check=True)
                subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "second"], check=True)
                authors = collect_authors(repo)
                pairs = {(name, email) for name, email, _ in authors}
                self.assertEqual(
                    pairs,
                    {("Zhang San", "zhang@example.com"), ("San Zhang", "zhang@example.com")},
                )
                email_conflicts, _ = find_identity_splits(authors)
                self.assertIn("zhang@example.com", email_conflicts)

    unittest.main()
~~~

## 工程思考

`.mailmap` 放在仓库根目录（也可以放在 `~/.mailmap` 只对自己生效），GitHub 的贡献者列表也会读取它。建议先运行 `collect_authors` 与 `suggest_mailmap` 生成草稿，再人工确认「哪个名字才是规范写法」，把结果提交进仓库；不要自动合并不同人的身份，因为同名不同邮箱可能是两个人。

`suggest_mailmap` 只按出现次数挑选规范身份，不判断哪个名字更「正确」；如果某个旧邮箱属于离职同事或已失效域名，保留映射即可，历史提交不需要重写。注意 `%an`/`%ae` 是原始身份，`git log --use-mailmap` 或 `%aN`/`%aE` 才会应用 `.mailmap`，写统计脚本时要明确用哪一套，否则会把「已归并」和「未归并」混在一起。

## 升级方向

可以加 `.mailmap` 文件自身的语法检查（发现无效行直接失败）、与 `git shortlog -sne` 输出对比、忽略机器人账号（`dependabot[bot]` 等），以及在 CI 里检查新增提交是否使用了未登记的身份。

## 参考资料

- [gitmailmap(5) Manual Page](https://git-scm.com/docs/gitmailmap)
- [git-shortlog(1) Manual Page](https://git-scm.com/docs/git-shortlog)
- [git-log(1) Manual Page](https://git-scm.com/docs/git-log)
- [git-blame(1) Manual Page](https://git-scm.com/docs/git-blame)
