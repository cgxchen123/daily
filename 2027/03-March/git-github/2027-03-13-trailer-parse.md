---
title: "提交信息末尾的 trailer：解析 Signed-off-by 并校验 DCO"
date: 2027-03-13
category: git-github
tags: [git, dco, commit, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 提交信息末尾的 trailer：解析 Signed-off-by 并校验 DCO

## 真实痛点

开源项目要求每个提交带 `Signed-off-by: Name <email>`（DCO，开发者原创证书），但提交信息是自由文本：`Signed-off-by` 可能写在正文中间、可能漏了邮箱、可能和作者邮箱对不上、也可能重复写两遍。CI 里用正则满篇搜 `Signed-off-by` 不可靠——正文里引用一句「请加 Signed-off-by」就会被误判通过。正确的做法是按 Git 的 trailer 规则解析**最后一段**：只有末尾连续成块、每行都是 `Key: value` 的才是 trailer，再校验 DCO 与重复项。

## 核心原理

- **`parse_trailers(message)`**：提交信息必须包含空行（否则视为只有主题，返回空列表）；取最后一个空行之后的块，若块中有空行或任意一行不匹配 `^([A-Za-z][A-Za-z0-9-]*):\s*(.+?)\s*$` 就整体返回空列表；否则按顺序返回 `(key, value)` 列表。这样 `fix: something broke` 这种带冒号的主题不会被误判成 trailer。
- **`trailer_values(trailers, key)`**：大小写不敏感地取某个 key 的所有值。
- **`email_of(value)`**：从 `Name <email>` 中提取尖括号里的邮箱并转小写，没有邮箱返回 `None`。
- **`check_dco(message, author_email)`**：没有 `Signed-off-by` 报 `missing Signed-off-by trailer`；某个值缺邮箱报 `Signed-off-by missing email address`；所有签名邮箱都不等于作者邮箱（大小写不敏感）报不匹配；多个签名中有一个匹配作者即通过。
- **`check_duplicates(trailers)`**：大小写不敏感地找出重复的 `(key, value)` 并列出。

## 完整可运行代码

保存为 `trailer_parse.py`，要求 Python 3.11+，只使用标准库。测试覆盖单行消息无 trailer、带冒号主题不算 trailer、单个与多个 trailer 保持顺序、混合块不算 trailer、`trailer_values` 大小写不敏感、邮箱提取、DCO 匹配作者、缺签名、邮箱不匹配、签名缺邮箱、多个签名之一匹配、重复 trailer 与无重复。

~~~bash
python -m unittest -v trailer_parse
~~~

完整代码如下：

~~~python
"""解析提交信息末尾的 trailer 行（Signed-off-by、Reviewed-by 等）并校验 DCO。"""

import re

_TRAILER_RE = re.compile(r"^([A-Za-z][A-Za-z0-9-]*):\s*(.+?)\s*$")
_EMAIL_RE = re.compile(r"<([^<>\s]+@[^<>\s]+)>")


def parse_trailers(message):
    text = message.rstrip("\n")
    if "\n\n" not in text:
        return []
    block = text.rsplit("\n\n", 1)[1]
    lines = block.splitlines()
    if not lines or any(not line.strip() for line in lines):
        return []
    trailers = []
    for line in lines:
        match = _TRAILER_RE.match(line)
        if not match:
            return []
        trailers.append((match.group(1), match.group(2)))
    return trailers


def trailer_values(trailers, key):
    key_lower = key.lower()
    return [value for name, value in trailers if name.lower() == key_lower]


def email_of(value):
    match = _EMAIL_RE.search(value)
    if not match:
        return None
    return match.group(1).lower()


def check_dco(message, author_email):
    trailers = parse_trailers(message)
    signoffs = trailer_values(trailers, "Signed-off-by")
    if not signoffs:
        return ["missing Signed-off-by trailer"]
    emails = [email_of(value) for value in signoffs]
    if any(email is None for email in emails):
        return ["Signed-off-by missing email address"]
    if author_email.lower() not in emails:
        return [f"Signed-off-by does not match author email: {author_email}"]
    return []


def check_duplicates(trailers):
    seen = set()
    duplicates = []
    for name, value in trailers:
        key = (name.lower(), value.lower())
        if key in seen:
            duplicates.append(f"{name}: {value}")
        seen.add(key)
    return duplicates


if __name__ == "__main__":
    import unittest

    class TrailerParseTest(unittest.TestCase):
        def test_no_trailers_in_single_line(self):
            self.assertEqual(parse_trailers("fix bug"), [])

        def test_subject_with_colon_is_not_trailer(self):
            self.assertEqual(parse_trailers("fix: something broke"), [])

        def test_single_signoff(self):
            message = "Fix bug\n\nSigned-off-by: Alice <alice@example.com>\n"
            self.assertEqual(
                parse_trailers(message),
                [("Signed-off-by", "Alice <alice@example.com>")],
            )

        def test_multiple_trailers_keep_order(self):
            message = "Fix bug\n\nSigned-off-by: Alice <alice@example.com>\nReviewed-by: Bob <bob@example.com>\n"
            self.assertEqual(
                [name for name, _ in parse_trailers(message)],
                ["Signed-off-by", "Reviewed-by"],
            )

        def test_mixed_block_is_not_trailers(self):
            message = "Fix bug\n\nSigned-off-by: Alice <alice@example.com>\nnot a trailer\n"
            self.assertEqual(parse_trailers(message), [])

        def test_trailer_values_case_insensitive(self):
            trailers = [("signed-off-by", "A <a@b.c>"), ("Signed-off-by", "B <b@b.c>")]
            self.assertEqual(len(trailer_values(trailers, "Signed-Off-By")), 2)

        def test_email_of_extracts_address(self):
            self.assertEqual(email_of("Alice <Alice@Example.com>"), "alice@example.com")
            self.assertIsNone(email_of("Alice"))

        def test_dco_matches_author(self):
            message = "Fix\n\nSigned-off-by: Alice <alice@example.com>\n"
            self.assertEqual(check_dco(message, "ALICE@example.com"), [])

        def test_dco_missing_signoff(self):
            self.assertEqual(check_dco("Fix\n\nBody", "alice@example.com"), ["missing Signed-off-by trailer"])

        def test_dco_email_mismatch(self):
            message = "Fix\n\nSigned-off-by: Bob <bob@example.com>\n"
            issues = check_dco(message, "alice@example.com")
            self.assertEqual(len(issues), 1)
            self.assertIn("does not match", issues[0])

        def test_dco_signoff_without_email(self):
            message = "Fix\n\nSigned-off-by: Alice\n"
            self.assertEqual(check_dco(message, "alice@example.com"), ["Signed-off-by missing email address"])

        def test_dco_multiple_signoffs_one_matches(self):
            message = "Fix\n\nSigned-off-by: Bob <bob@example.com>\nSigned-off-by: Alice <alice@example.com>\n"
            self.assertEqual(check_dco(message, "alice@example.com"), [])

        def test_duplicate_trailers_reported(self):
            trailers = [("Reviewed-by", "Bob <b@x.com>"), ("reviewed-by", "bob <b@x.com>")]
            self.assertEqual(check_duplicates(trailers), ["reviewed-by: bob <b@x.com>"])

        def test_no_duplicates(self):
            trailers = [("Signed-off-by", "Alice <a@x.com>"), ("Reviewed-by", "Bob <b@x.com>")]
            self.assertEqual(check_duplicates(trailers), [])

    unittest.main()
~~~

## 工程思考

Git 自带 `git interpret-trailers --parse` 可以按同样规则解析 trailer，CI 里可以直接用；本实现的意义是把规则写清楚、能在没有 git 的环境（比如 GitHub API 拿到提交信息后）做校验。注意 Git 的 trailer 规则允许 `Key: value` 之间有 `=` 等变体、也支持自定义分隔符，这个简化版只认冒号。DCO 校验只是检查「签名邮箱等于作者邮箱」，并不验证签名者是否有权代表雇主——那是 CLA 或人工审核的事。

`Co-authored-by` 也是 trailer，GitHub 会据此把共同作者计入贡献者；如果要检查「所有 Co-authored-by 都有邮箱」，可以复用 `trailer_values` 与 `email_of`。合并提交的提交信息通常由平台生成，DCO 检查应该只针对非合并提交。

## 升级方向

可以校验 `Reviewed-by`/`Acked-by` 列表完整性、检查 `Co-authored-by` 邮箱格式、接入 `git interpret-trailers` 做对照测试、与 GitHub 的 DCO 检查对照，以及支持 `Fixes: #123` 之类的引用 trailer。

## 参考资料

- [git-interpret-trailers(1) Manual Page](https://git-scm.com/docs/git-interpret-trailers)
- [git-commit(1) Manual Page](https://git-scm.com/docs/git-commit)
- [Developer Certificate of Origin](https://developercertificate.org/)
- [Linux kernel: Submitting patches](https://docs.kernel.org/process/submitting-patches.html)
