---
title: "下个版本该升哪一位：从提交计算下一个版本号"
date: 2027-02-18
category: open-source
tags: [open-source, semver, release, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 下个版本该升哪一位：从提交计算下一个版本号

## 真实痛点

发布新版本时最常见的问题是「这次该升 1.2.3 里的哪一位」：修了两个 bug、加了一个功能、还顺手改了配置格式让旧配置不兼容——有人觉得升 patch 就行，有人直接跳到 2.0.0。语义化版本（SemVer）给了明确规则：破坏性变更升 major、新增功能升 minor、只修 bug 升 patch。如果团队用 Conventional Commits 写提交信息（`feat:`、`fix:`、`feat!:`、`BREAKING CHANGE:`），就可以从提交记录自动算出下一个版本号，发布脚本不用再靠人拍脑袋。

## 核心原理

- **`parse_version(version)`**：用正则 `^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$` 解析 `major.minor.patch` 与可选的预发布标识，返回四元组；`1.2`、`v1.2.3`、`abc`、`1.2.3.4` 等不合法格式抛 `VersionError`。
- **`classify_commit(message)`**：按行拆分 subject 与 body。body 里有 `BREAKING CHANGE:` 或 `BREAKING-CHANGE:`（行首）→ `breaking`；subject 匹配 `type(scope)!: description` 中带 `!` → `breaking`；`feat` 类型 → `feat`；`fix` 类型 → `fix`；其他（`docs`、`chore`、不符合 Conventional Commits 的提交）→ `other`。优先级：breaking 高于 feat 高于 fix。
- **`bump_version(current, messages)`**：统计每类数量后按规则计算：有 breaking → `major+1.0.0`；否则有 feat → `major.minor+1.0`；否则有 fix → `major.minor.patch+1`；否则版本不变、`reason` 为 `none`。返回 `{"current", "next", "reason", "counts"}`。当前版本带预发布标识时先丢弃再计算（`1.2.3-beta.1` 有 fix → `1.2.4`）。

## 完整可运行代码

保存为 `next_version.py`，要求 Python 3.11+，只使用标准库。测试覆盖版本解析与非法格式报错、`!` 与 body 两种破坏性变更写法、带 scope 的 feat/fix、其他类型与不规范提交、major/minor/patch/none 四种结果、破坏性优先、`0.x` 版本规则、预发布版本处理与分类计数。

~~~bash
python -m unittest -v next_version
~~~

完整代码如下：

~~~python
"""从 Conventional Commits 计算下一个语义化版本号：breaking 升 major、feat 升 minor、fix 升 patch。"""

import re

_VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$")
_COMMIT_RE = re.compile(r"^(?P<type>[a-zA-Z]+)(?:\((?P<scope>[^)]+)\))?(?P<breaking>!)?: (?P<description>.+)$")


class VersionError(ValueError):
    """版本号不是合法的 SemVer。"""


def parse_version(version):
    match = _VERSION_RE.match(version.strip())
    if not match:
        raise VersionError(f"invalid version: {version!r}")
    return int(match.group(1)), int(match.group(2)), int(match.group(3)), match.group(4)


def classify_commit(message):
    subject, _, body = message.partition("\n")
    subject = subject.strip()
    breaking = bool(re.search(r"^BREAKING[ -]CHANGE:", body, re.MULTILINE))
    match = _COMMIT_RE.match(subject)
    kind = match.group("type").lower() if match else None
    if match and match.group("breaking"):
        breaking = True
    if breaking:
        return "breaking"
    if kind == "feat":
        return "feat"
    if kind == "fix":
        return "fix"
    return "other"


def bump_version(current, messages):
    major, minor, patch, _prerelease = parse_version(current)
    counts = {"breaking": 0, "feat": 0, "fix": 0, "other": 0}
    for message in messages:
        counts[classify_commit(message)] += 1
    if counts["breaking"]:
        next_version = f"{major + 1}.0.0"
        reason = "major"
    elif counts["feat"]:
        next_version = f"{major}.{minor + 1}.0"
        reason = "minor"
    elif counts["fix"]:
        next_version = f"{major}.{minor}.{patch + 1}"
        reason = "patch"
    else:
        next_version = current
        reason = "none"
    return {"current": current, "next": next_version, "reason": reason, "counts": counts}


if __name__ == "__main__":
    import unittest

    class NextVersionTest(unittest.TestCase):
        def test_parse_version(self):
            self.assertEqual(parse_version("1.2.3"), (1, 2, 3, None))
            self.assertEqual(parse_version("0.1.0-rc.1"), (0, 1, 0, "rc.1"))

        def test_parse_version_rejects_invalid(self):
            for value in ("1.2", "v1.2.3", "abc", "1.2.3.4"):
                with self.assertRaises(VersionError, msg=value):
                    parse_version(value)

        def test_classify_breaking_with_bang(self):
            self.assertEqual(classify_commit("feat!: drop python 3.9"), "breaking")
            self.assertEqual(classify_commit("refactor(api)!: rename endpoint"), "breaking")

        def test_classify_breaking_in_body(self):
            message = "fix: handle empty input\n\nBREAKING CHANGE: empty input now raises"
            self.assertEqual(classify_commit(message), "breaking")
            hyphen = "fix: handle empty input\n\nBREAKING-CHANGE: empty input now raises"
            self.assertEqual(classify_commit(hyphen), "breaking")

        def test_classify_feat_and_fix_with_scope(self):
            self.assertEqual(classify_commit("feat(ui): add button"), "feat")
            self.assertEqual(classify_commit("feat: add export command"), "feat")
            self.assertEqual(classify_commit("fix: typo in docs"), "fix")
            self.assertEqual(classify_commit("fix(cli): exit code"), "fix")

        def test_classify_other(self):
            for message in ("docs: update readme", "chore: bump deps", "Update README", "perf: faster parser"):
                self.assertEqual(classify_commit(message), "other", message)

        def test_bump_major(self):
            result = bump_version("1.2.3", ["feat!: new config format"])
            self.assertEqual(result["next"], "2.0.0")
            self.assertEqual(result["reason"], "major")

        def test_bump_minor(self):
            result = bump_version("1.2.3", ["feat(ui): add button", "fix: typo"])
            self.assertEqual(result["next"], "1.3.0")
            self.assertEqual(result["reason"], "minor")

        def test_bump_patch(self):
            result = bump_version("1.2.3", ["fix: typo", "docs: readme"])
            self.assertEqual(result["next"], "1.2.4")
            self.assertEqual(result["reason"], "patch")

        def test_bump_none(self):
            result = bump_version("1.2.3", ["docs: readme", "chore: deps"])
            self.assertEqual(result["next"], "1.2.3")
            self.assertEqual(result["reason"], "none")

        def test_bump_priority_breaking_wins(self):
            result = bump_version("1.2.3", ["fix: a", "feat: b", "feat!: c"])
            self.assertEqual(result["next"], "2.0.0")
            self.assertEqual(result["counts"], {"breaking": 1, "feat": 1, "fix": 1, "other": 0})

        def test_bump_from_zero_version(self):
            self.assertEqual(bump_version("0.4.2", ["feat: new command"])["next"], "0.5.0")
            self.assertEqual(bump_version("0.4.2", ["feat!: redesign"])["next"], "1.0.0")

        def test_bump_strips_prerelease(self):
            result = bump_version("1.2.3-beta.1", ["fix: crash"])
            self.assertEqual(result["next"], "1.2.4")

    unittest.main()
~~~

## 工程思考

`0.x` 版本按 SemVer 标准仍属开发阶段，这里沿用标准规则：`0.4.2` 有 feat 升 `0.5.0`、有 breaking 升 `1.0.0`。如果团队想在 `0.x` 阶段对破坏性变更只升 minor，改 `bump_version` 里 breaking 分支即可——关键是规则写进文档、全团队统一。

从提交计算版本号依赖「提交信息写对」：`feat` 写成了 `feature`、`fix` 写成了 `bugfix` 就会被归到 `other`，导致该升 minor 却只升了 patch。配合提交信息检查（commit lint）或在 PR 标题上校验类型，比发布前人工核对可靠。另一个边界是合并提交与 revert：合并提交一般不在发布范围里（用 `--first-parent` 过滤），revert 是否抵消原变更需要人工判断，自动计算只作为建议，最终仍由发布者确认。

## 升级方向

可以加从 `git log` 读取两个 tag 之间的提交、支持 `perf`/`refactor` 等类型映射、处理 revert 抵消、按 `0.x` 规则自定义，以及与 CHANGELOG 生成联动。

## 参考资料

- [Semantic Versioning 2.0.0](https://semver.org/)
- [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/)
- [Semantic Versioning 中文版](https://semver.org/lang/zh-CN/)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
