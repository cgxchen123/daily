---
title: "git tag 版本序列校验：排序、重复与预发布"
date: 2027-03-08
category: git-github
tags: [git, release, semver, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# git tag 版本序列校验：排序、重复与预发布

## 真实痛点

`git tag` 列表按字母排序：`v1.10.0` 排在 `v1.2.3` 前面，`v1.0.0-rc.1` 又排在 `v1.0.0` 前面——「最新版本是哪个」一眼看不出来。发布时还容易出两种错：同一个版本打了 `v1.2.3` 和 `1.2.3` 两个标签，或者预发布标签 `v1.3.0-rc.1` 被当成了正式版发出去。写个校验器：解析语义化版本标签，按数值排序，检测重复与非法格式，并单独找出最新的稳定版。

## 核心原理

- **`parse_tag(tag)`**：用正则 `^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$` 解析 `v1.2.3`、`1.2.3`、`v1.2.3-rc.1`；不合法（`release-1`、`v1.2`、`v1.2.3.4`、`v1.2.3-`）抛 `TagError`。
- **`version_key(tag)`**：返回可比较的元组 `(major, minor, patch, pre)`。稳定版的 `pre` 是 `(1,)`，预发布是 `(0, identifiers)`，所以 `v1.0.0-rc.2 < v1.0.0`；预发布标识符逐段比较，数字段用 `(0, 整数)`、字符串段用 `(1, 字符串)`，于是 `alpha < beta < rc`、`rc.1 < rc.2 < rc.10`。
- **`sort_tags(tags)`**：按 `version_key` 排序并返回新列表（不修改输入），`v1.2.3 < v1.10.0`、`v1.99.99 < v2.0.0`。
- **`audit_tags(tags)`**：非法格式报 `invalid tag format`；把 `v` 前缀去掉后比较 `(major, minor, patch, prerelease)`，重复报 `duplicate version` 并给出首次出现的标签。
- **`latest_stable(tags)`**：过滤掉预发布标签后取最大者；全是预发布返回 `None`。

## 完整可运行代码

保存为 `tag_sequence.py`，要求 Python 3.11+，只使用标准库。测试覆盖带前缀解析、预发布解析、四种非法格式、数值排序、预发布排在正式版前、`alpha < beta < rc`、`v` 前缀重复、预发布重复、非法标签报告、最新稳定版忽略预发布、全是预发布返回 `None`、排序不改输入，以及主版本号比较。

~~~bash
python -m unittest -v tag_sequence
~~~

完整代码如下：

~~~python
"""校验 git tag 版本序列：解析、排序、重复与预发布检查。"""

import re

_TAG_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$")


class TagError(ValueError):
    """标签格式不合法。"""


def parse_tag(tag):
    match = _TAG_RE.match(tag)
    if not match:
        raise TagError(f"invalid version tag: {tag!r}")
    major, minor, patch, prerelease = match.groups()
    return {
        "major": int(major),
        "minor": int(minor),
        "patch": int(patch),
        "prerelease": prerelease,
    }


def version_key(tag):
    parsed = parse_tag(tag)
    if parsed["prerelease"] is None:
        pre = (1,)
    else:
        parts = []
        for part in parsed["prerelease"].split("."):
            if part.isdigit():
                parts.append((0, int(part)))
            else:
                parts.append((1, part))
        pre = (0, tuple(parts))
    return (parsed["major"], parsed["minor"], parsed["patch"], pre)


def sort_tags(tags):
    return sorted(tags, key=version_key)


def audit_tags(tags):
    issues = []
    seen = {}
    for tag in tags:
        try:
            parsed = parse_tag(tag)
        except TagError:
            issues.append(f"invalid tag format: {tag!r}")
            continue
        key = (parsed["major"], parsed["minor"], parsed["patch"], parsed["prerelease"])
        if key in seen:
            issues.append(f"duplicate version: {tag!r} and {seen[key]!r}")
        seen[key] = tag
    return issues


def latest_stable(tags):
    stable = []
    for tag in tags:
        parsed = parse_tag(tag)
        if parsed["prerelease"] is None:
            stable.append(tag)
    if not stable:
        return None
    return sort_tags(stable)[-1]


if __name__ == "__main__":
    import unittest

    class TagSequenceTest(unittest.TestCase):
        def test_parse_tag_with_prefix(self):
            self.assertEqual(
                parse_tag("v1.2.3"),
                {"major": 1, "minor": 2, "patch": 3, "prerelease": None},
            )

        def test_parse_prerelease(self):
            self.assertEqual(parse_tag("1.2.3-rc.1")["prerelease"], "rc.1")

        def test_parse_rejects_bad_tags(self):
            for bad in ("release-1", "v1.2", "v1.2.3.4", "v1.2.3-"):
                with self.assertRaises(TagError):
                    parse_tag(bad)

        def test_numeric_ordering(self):
            self.assertLess(version_key("v1.2.3"), version_key("v1.10.0"))

        def test_sort_prerelease_before_release(self):
            tags = ["v1.0.1", "v1.0.0", "v1.0.0-rc.2", "v1.0.0-rc.1", "v1.10.0"]
            self.assertEqual(
                sort_tags(tags),
                ["v1.0.0-rc.1", "v1.0.0-rc.2", "v1.0.0", "v1.0.1", "v1.10.0"],
            )

        def test_prerelease_identifier_ordering(self):
            tags = ["v1.0.0-rc.1", "v1.0.0-beta.1", "v1.0.0-alpha.1"]
            self.assertEqual(
                sort_tags(tags),
                ["v1.0.0-alpha.1", "v1.0.0-beta.1", "v1.0.0-rc.1"],
            )

        def test_duplicate_with_and_without_prefix(self):
            issues = audit_tags(["v1.2.3", "1.2.3"])
            self.assertEqual(issues, ["duplicate version: '1.2.3' and 'v1.2.3'"])

        def test_duplicate_prerelease(self):
            issues = audit_tags(["v1.2.3-rc.1", "v1.2.3-rc.1"])
            self.assertEqual(len(issues), 1)

        def test_invalid_tag_reported(self):
            self.assertEqual(audit_tags(["release-1"]), ["invalid tag format: 'release-1'"])

        def test_latest_stable_ignores_prerelease(self):
            self.assertEqual(latest_stable(["v1.2.0", "v1.3.0-rc.1", "v1.1.9"]), "v1.2.0")

        def test_latest_stable_none_when_only_prerelease(self):
            self.assertIsNone(latest_stable(["v1.0.0-rc.1", "v1.0.0-beta.2"]))

        def test_sort_returns_new_list(self):
            tags = ["v1.0.1", "v1.0.0"]
            result = sort_tags(tags)
            self.assertIsNot(result, tags)
            self.assertEqual(tags, ["v1.0.1", "v1.0.0"])

        def test_major_version_ordering(self):
            self.assertLess(version_key("v1.99.99"), version_key("v2.0.0"))

    unittest.main()
~~~

## 工程思考

Git 自己也能按版本号排序：`git tag --sort=-v:refname` 用版本感知的排序规则，比默认的字典序靠谱。但 `--sort` 不会告诉你重复或非法标签，也不会区分正式版与预发布，所以 CI 里在打标签前跑一遍 `audit_tags` 仍然有价值。注意 `v1.2.3` 和 `1.2.3` 在语义化版本里是同一个版本，但 Git 里是两个独立标签——`audit_tags` 把它们判为重复，发布流程里应该统一前缀风格。

预发布的排序规则与 SemVer 2.0.0 对齐：数字标识符按数值比较，字母标识符按字典序比较，标识符数量多的一方更大（`rc.1 < rc.1.1`）。这个简化实现没有处理前导零（SemVer 禁止 `01`），也没有校验标识符字符集之外的情况。

## 升级方向

可以校验 SemVer 标识符前导零、与上一个标签比较判断升级类型（major/minor/patch）、检查标签是否指向 `main` 分支、结合 `git for-each-ref` 读取标签指向的提交。

## 参考资料

- [Semantic Versioning 2.0.0](https://semver.org/)
- [git-tag(1) Manual Page](https://git-scm.com/docs/git-tag)
- [git-for-each-ref(1) Manual Page](https://git-scm.com/docs/git-for-each-ref)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
