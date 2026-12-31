---
title: "CHANGELOG 别写成一锅粥：Keep a Changelog 格式检查"
date: 2027-02-13
category: open-source
tags: [open-source, changelog, semver, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# CHANGELOG 别写成一锅粥：Keep a Changelog 格式检查

## 真实痛点

项目的 CHANGELOG 写着写着就乱了：版本号有的写 `v1.2` 有的写 `1.2.0`，日期写成 `2027/02/13`，新版本被追加到文件末尾（应该最新在前），分类标题时而 `Added` 时而 `New Features`，甚至有条目直接写在版本标题下面没有分类。人看着还能读，工具（发布脚本、文档站）就没法解析了。Keep a Changelog 约定了一套简单结构：`## [版本号] - 日期`、六个固定分类（Added/Changed/Deprecated/Removed/Fixed/Security）、最新版本在最上面。写个检查器就能在 CI 里拦住格式错误。

## 核心原理

- **`parse_changelog(text)`**：逐行扫描并返回 `[{"version", "date", "categories": {分类: [条目]}}]`：
  - `## [1.2.0] - 2027-02-13` 或 `## [Unreleased]` 开始一个新版本节（`Unreleased` 可以没有日期）；
  - `### Added` 开始一个分类；`- 条目` 或 `* 条目` 收集到当前分类；
  - 顶部的 `# Changelog` 一级标题允许并跳过；其他不认识的 `##`/`###` 标题、分类前的条目、版本前的分类都抛 `ChangelogError` 并带行号。
- **`validate_changelog(text)`** 返回问题列表：
  - 版本号（`Unreleased` 除外）必须符合 SemVer（`1.2.0`、`1.2.0-beta.1`），否则 `invalid version`；
  - 日期必须匹配 `YYYY-MM-DD` 且是真实日历日期（`date.fromisoformat` 校验，`2027-13-45` 会被抓出来）；
  - 分类必须在 `Added`、`Changed`、`Deprecated`、`Removed`、`Fixed`、`Security` 里，且不能是空分类；
  - 版本号不能重复；
  - 除 `Unreleased` 外，版本必须按数字降序排列（`1.2.0` 在 `1.1.0` 之前），用 `(major, minor, patch)` 元组比较而不是字符串比较；
  - 解析失败直接返回带行号的错误。

## 完整可运行代码

保存为 `changelog_lint.py`，要求 Python 3.11+，只使用标准库。测试覆盖合法文件解析与零问题、非法版本号、非法日期（斜杠格式与不存在的日期）、未知分类、分类外的条目、空分类、重复版本、版本顺序错误、`Unreleased` 不参与排序、标题格式错误，以及 `*` 与 `-` 两种条目写法。

~~~bash
python -m unittest -v changelog_lint
~~~

完整代码如下：

~~~python
"""校验 Keep a Changelog 风格的 CHANGELOG：版本号、日期、分类与顺序。"""

import re
from datetime import date

_VERSION_RE = re.compile(r"^## \[(?P<version>[^\]]+)\](?: - (?P<date>\S+))?\s*$")
_SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ALLOWED_CATEGORIES = {"Added", "Changed", "Deprecated", "Removed", "Fixed", "Security"}


class ChangelogError(ValueError):
    """CHANGELOG 结构不符合预期。"""


def parse_changelog(text):
    releases = []
    current = None
    category = None
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("## "):
            match = _VERSION_RE.match(stripped)
            if not match:
                raise ChangelogError(f"line {number}: unexpected heading {stripped!r}")
            current = {
                "version": match.group("version").strip(),
                "date": match.group("date"),
                "categories": {},
            }
            releases.append(current)
            category = None
            continue
        if stripped.startswith("### "):
            if current is None:
                raise ChangelogError(f"line {number}: category before any release")
            name = stripped[4:].strip()
            current["categories"].setdefault(name, [])
            category = name
            continue
        if stripped.startswith("- ") or stripped.startswith("* "):
            if current is None or category is None:
                raise ChangelogError(f"line {number}: entry outside a category")
            current["categories"][category].append(stripped[2:].strip())
            continue
        if stripped.startswith("# "):
            continue
        if stripped.startswith("#"):
            raise ChangelogError(f"line {number}: unexpected heading {stripped!r}")
    return releases


def _version_key(version):
    core = version.split("-", 1)[0]
    return tuple(int(part) for part in core.split("."))


def validate_changelog(text):
    try:
        releases = parse_changelog(text)
    except ChangelogError as error:
        return [str(error)]
    issues = []
    if not releases:
        issues.append("no release heading found")
    seen = set()
    previous = None
    for release in releases:
        version = release["version"]
        label = version
        if version.lower() != "unreleased":
            if not _SEMVER_RE.match(version):
                issues.append(f"invalid version: {version!r}")
            key = _version_key(version) if _SEMVER_RE.match(version) else None
            if key is not None:
                if previous is not None and key > previous[1]:
                    issues.append(f"versions must be in descending order: {label} after {previous[0]}")
                previous = (label, key)
        if version.lower() in seen:
            issues.append(f"duplicate version: {version}")
        seen.add(version.lower())
        release_date = release["date"]
        if release_date is not None:
            if not _DATE_RE.match(release_date):
                issues.append(f"invalid date for {label}: {release_date!r}")
            else:
                try:
                    date.fromisoformat(release_date)
                except ValueError:
                    issues.append(f"invalid date for {label}: {release_date!r}")
        for name, items in release["categories"].items():
            if name not in ALLOWED_CATEGORIES:
                issues.append(f"unknown category in {label}: {name!r}")
            if not items:
                issues.append(f"empty category in {label}: {name}")
    return issues


if __name__ == "__main__":
    import unittest

    VALID = """# Changelog

## [Unreleased]
### Added
- New export endpoint

## [1.2.0] - 2027-02-13
### Added
- Batch rename command
### Fixed
- Handle UTF-8 BOM in CSV import

## [1.1.0] - 2027-01-20
### Security
- Upgrade TLS verification defaults
"""

    class ChangelogLintTest(unittest.TestCase):
        def test_parse_valid_changelog(self):
            releases = parse_changelog(VALID)
            self.assertEqual([item["version"] for item in releases], ["Unreleased", "1.2.0", "1.1.0"])
            self.assertIsNone(releases[0]["date"])
            self.assertEqual(releases[1]["date"], "2027-02-13")
            self.assertEqual(releases[1]["categories"]["Added"], ["Batch rename command"])
            self.assertEqual(len(releases[1]["categories"]["Fixed"]), 1)

        def test_valid_changelog_has_no_issues(self):
            self.assertEqual(validate_changelog(VALID), [])

        def test_invalid_version_reported(self):
            issues = validate_changelog("## [1.2] - 2027-02-13\n### Added\n- item\n")
            self.assertTrue(any("invalid version" in issue for issue in issues))

        def test_invalid_date_reported(self):
            bad_format = validate_changelog("## [1.2.0] - 2027/02/13\n### Added\n- item\n")
            self.assertTrue(any("invalid date" in issue for issue in bad_format))
            bad_calendar = validate_changelog("## [1.2.0] - 2027-13-45\n### Added\n- item\n")
            self.assertTrue(any("invalid date" in issue for issue in bad_calendar))

        def test_unknown_category_reported(self):
            issues = validate_changelog("## [1.0.0] - 2027-02-13\n### Improvements\n- item\n")
            self.assertTrue(any("unknown category" in issue for issue in issues))

        def test_entry_outside_category_reported(self):
            issues = validate_changelog("## [1.0.0] - 2027-02-13\n- item without category\n")
            self.assertTrue(any("entry outside a category" in issue for issue in issues))

        def test_empty_category_reported(self):
            issues = validate_changelog("## [1.0.0] - 2027-02-13\n### Added\n### Fixed\n- item\n")
            self.assertIn("empty category in 1.0.0: Added", issues)

        def test_duplicate_version_reported(self):
            text = "## [1.0.0] - 2027-02-13\n### Added\n- a\n\n## [1.0.0] - 2027-02-12\n### Fixed\n- b\n"
            issues = validate_changelog(text)
            self.assertTrue(any("duplicate version" in issue for issue in issues))

        def test_versions_must_descend(self):
            text = "## [1.0.0] - 2027-02-13\n### Added\n- a\n\n## [1.1.0] - 2027-02-12\n### Fixed\n- b\n"
            issues = validate_changelog(text)
            self.assertTrue(any("descending order" in issue for issue in issues))

        def test_unreleased_ignored_for_order(self):
            text = (
                "## [Unreleased]\n### Added\n- a\n\n"
                "## [1.1.0] - 2027-02-13\n### Added\n- b\n\n"
                "## [1.0.0] - 2027-02-12\n### Fixed\n- c\n"
            )
            self.assertEqual(validate_changelog(text), [])

        def test_heading_format_error(self):
            issues = validate_changelog("## 1.0.0 - 2027-02-13\n### Added\n- item\n")
            self.assertTrue(any("unexpected heading" in issue for issue in issues))

        def test_asterisk_and_dash_entries(self):
            text = "## [1.0.0] - 2027-02-13\n### Added\n- dash item\n* asterisk item\n"
            releases = parse_changelog(text)
            self.assertEqual(releases[0]["categories"]["Added"], ["dash item", "asterisk item"])

    unittest.main()
~~~

## 工程思考

Keep a Changelog 的核心是「给人看的、按版本组织的变更记录」，所以 `Unreleased` 节放在最上面收集尚未发布的改动，发布时把它改成 `## [1.2.0] - 日期` 再新开一个空的 `Unreleased`。版本号遵循语义化版本：新增功能升 minor、修 bug 升 patch、破坏性变更升 major——检查器只验证格式和顺序，不判断该升哪一位，那需要人来决定。

在 CI 里可以对 `CHANGELOG.md` 跑 `validate_changelog`，也可以把解析结果接到发布脚本：读取最新版本号与日期做一致性核对（与 `pyproject.toml` 的版本号对比）。注意链接引用式格式（底部 `[1.2.0]: https://github.com/...`）本解析器会忽略（不是 `#` 开头也不是 `- ` 开头），不会误报。

## 升级方向

可以加支持链接引用定义、与 `pyproject.toml` 版本号一致性检查、检查每个版本至少有一个条目、支持 `### Security` 必须出现在发布说明里，以及输出每个版本条目数量统计。

## 参考资料

- [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
- [Semantic Versioning 2.0.0](https://semver.org/)
- [Python datetime](https://docs.python.org/3/library/datetime.html)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
