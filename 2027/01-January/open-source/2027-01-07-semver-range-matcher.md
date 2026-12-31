---
title: "依赖版本范围别凭感觉写：解析 ^ 与 ~ 并判断版本是否满足"
date: 2027-01-07
category: open-source
tags: [open-source, semver, dependencies, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 依赖版本范围别凭感觉写：解析 ^ 与 ~ 并判断版本是否满足

## 真实痛点

`package.json` 里的 `"lodash": "^4.17.21"`、`pyproject.toml` 里的 `requests >=2.28, <3.0`，这些范围表达式到底允许升到哪个版本？很多人凭印象写：以为 `^0.2.3` 能升到 `0.3.0`，其实不行；以为 `~1.2.3` 和 `^1.2.3` 差不多，其实差一个 minor 版本。范围写太宽（`*`）会让主版本升级悄悄进来，写太死（`=1.2.3`）会错过安全补丁。自己实现一个小解析器，能看清每个约束到底匹配哪些版本。

## 核心原理

- **`parse_version(text)`**：用正则 `^v?(\d+)\.(\d+)\.(\d+)$` 解析三段版本号，允许 `v` 前缀与首尾空白；`1.2`、`1.2.x` 这类不完整写法直接抛 `ValueError`。
- **`compare_versions(left, right)`**：按 `(major, minor, patch)` 元组比较，返回 `-1`、`0`、`1`。
- **`_match_single(version, token)`**：解析单个条件，运算符可选（缺省为 `=`）：
  - `^x.y.z`：`major > 0` 时上限 `(x+1, 0, 0)`；`major = 0` 且 `minor > 0` 时上限 `(0, y+1, 0)`；`0.0.z` 时上限 `(0, 0, z+1)`；
  - `~x.y.z`：上限 `(x, y+1, 0)`，只允许 patch 升级；
  - `>=`、`>`、`<=`、`<`、`=`/`==` 直接比较；
  - `*`、`x`、`X` 匹配任意版本。
- **`satisfies(version, constraint)`**：`||` 分隔多个备选，任一满足即可；单个备选里空格或逗号分隔多个条件，必须全部满足（AND）。运算符号和版本号之间不留空格，如 `>=1.2.3 <2.0.0`。

## 完整可运行代码

保存为 `semver_range.py`，要求 Python 3.11+，只使用标准库。测试覆盖 `v` 前缀解析、非法版本报错、版本比较、`^` 主版本范围、`^0.x` 与 `^0.0.x` 的严格范围、`~` 范围、比较运算符组合、`||` 备选、通配符，以及 `=` 与逗号分隔的 AND 约束。

~~~bash
python -m unittest -v semver_range
~~~

完整代码如下：

~~~python
"""语义化版本范围：解析约束并判断版本是否满足。"""

import re

VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
CONDITION_RE = re.compile(r"^(>=|<=|==|=|>|<|\^|~)?\s*(.+)$")


def parse_version(text: str) -> tuple[int, int, int]:
    match = VERSION_RE.match(text.strip())
    if not match:
        raise ValueError(f"invalid version: {text!r}")
    return tuple(int(part) for part in match.groups())


def compare_versions(left: str, right: str) -> int:
    a = parse_version(left)
    b = parse_version(right)
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def _match_single(version: tuple, token: str) -> bool:
    token = token.strip()
    if token in ("*", "x", "X"):
        return True
    match = CONDITION_RE.match(token)
    if not match:
        raise ValueError(f"invalid constraint: {token!r}")
    op, raw = match.groups()
    target = parse_version(raw)
    op = op or "="
    if op == "^":
        if target[0] > 0:
            upper = (target[0] + 1, 0, 0)
        elif target[1] > 0:
            upper = (0, target[1] + 1, 0)
        else:
            upper = (0, 0, target[2] + 1)
        return target <= version < upper
    if op == "~":
        upper = (target[0], target[1] + 1, 0)
        return target <= version < upper
    if op in ("=", "=="):
        return version == target
    if op == ">=":
        return version >= target
    if op == ">":
        return version > target
    if op == "<=":
        return version <= target
    if op == "<":
        return version < target
    raise ValueError(f"unsupported operator: {op!r}")


def satisfies(version: str, constraint: str) -> bool:
    current = parse_version(version)
    alternatives = [part.strip() for part in constraint.split("||") if part.strip()]
    if not alternatives:
        raise ValueError("empty constraint")
    for alternative in alternatives:
        tokens = [token for token in alternative.replace(",", " ").split() if token]
        if all(_match_single(current, token) for token in tokens):
            return True
    return False


if __name__ == "__main__":
    import unittest

    class SemverRangeTest(unittest.TestCase):
        def test_parse_version_accepts_v_prefix(self):
            self.assertEqual(parse_version("v1.2.3"), (1, 2, 3))
            self.assertEqual(parse_version(" 10.20.30 "), (10, 20, 30))

        def test_parse_version_rejects_bad_input(self):
            with self.assertRaises(ValueError):
                parse_version("1.2")
            with self.assertRaises(ValueError):
                parse_version("1.2.x")

        def test_compare_versions(self):
            self.assertEqual(compare_versions("1.2.3", "1.2.4"), -1)
            self.assertEqual(compare_versions("2.0.0", "1.9.9"), 1)
            self.assertEqual(compare_versions("1.2.3", "v1.2.3"), 0)

        def test_caret_major_range(self):
            self.assertTrue(satisfies("1.5.0", "^1.2.3"))
            self.assertFalse(satisfies("2.0.0", "^1.2.3"))
            self.assertFalse(satisfies("1.2.2", "^1.2.3"))

        def test_caret_zero_minor_range(self):
            self.assertTrue(satisfies("0.2.9", "^0.2.3"))
            self.assertFalse(satisfies("0.3.0", "^0.2.3"))
            self.assertTrue(satisfies("0.0.3", "^0.0.3"))
            self.assertFalse(satisfies("0.0.4", "^0.0.3"))

        def test_tilde_range(self):
            self.assertTrue(satisfies("1.2.9", "~1.2.3"))
            self.assertFalse(satisfies("1.3.0", "~1.2.3"))

        def test_comparison_operators(self):
            self.assertTrue(satisfies("1.5.0", ">=1.2.3 <2.0.0"))
            self.assertFalse(satisfies("2.0.0", ">=1.2.3 <2.0.0"))
            self.assertFalse(satisfies("1.0.0", ">1.0.0"))
            self.assertTrue(satisfies("1.0.0", "<=1.0.0"))

        def test_or_constraints(self):
            self.assertTrue(satisfies("2.1.0", "^1.2.3 || ^2.0.0"))
            self.assertFalse(satisfies("3.0.0", "^1.2.3 || ^2.0.0"))

        def test_wildcard_matches_any(self):
            self.assertTrue(satisfies("0.0.1", "*"))

        def test_exact_and_comma_constraints(self):
            self.assertTrue(satisfies("1.2.3", "=1.2.3"))
            self.assertFalse(satisfies("1.2.4", "=1.2.3"))
            self.assertTrue(satisfies("1.2.4", ">=1.0.0, <2.0.0"))

    unittest.main()
~~~

## 工程思考

`^` 的规则容易记错：`^1.2.3` 允许升到 `1.x.x`（不跨主版本），但 `^0.2.3` 只允许 `0.2.x`，`^0.0.3` 只允许 `0.0.3`——因为 `0.x` 被视为不稳定，minor 升级也可能破坏兼容。`~1.2.3` 则只允许 patch 升级到 `1.2.x`。写范围时想清楚你要的是“自动吃补丁”还是“自动吃新功能”。

不同生态的语法不一样：npm 用 semver 的 `^`、`~`、`||`；Python 用 PEP 440，常见 `~=1.2`（等价于 `>=1.2, <2.0`）和逗号分隔的 `>=2.28, <3.0`，没有 `^`。不要把 npm 的写法照搬到 `pyproject.toml` 里。范围表达的是“允许升级的区间”，锁文件固定的是“这次实际装的版本”，两者要配合看；依赖更新机器人提 PR 时，先看新版本是否仍在声明范围内，再决定是普通升级还是需要改范围的主版本升级。

这个简化解析器不处理预发布版本（`1.2.3-beta.1`）、`1.2.x` 部分通配和 `~=` 语法，遇到会抛 `ValueError`；真实工具对预发布默认不匹配，需要显式声明才纳入。

## 升级方向

可以支持预发布版本与构建元数据、`1.2.x` 部分通配、PEP 440 的 `~=` 与 `===` 语法、从 `package-lock.json` 或 `poetry.lock` 读取实际版本批量检查是否越界，以及生成“允许范围 vs 已安装版本”的对照报告。

## 参考资料

- [Semantic Versioning 2.0.0](https://semver.org/)
- [npm node-semver](https://github.com/npm/node-semver)
- [Python Packaging: Version specifiers](https://packaging.python.org/en/latest/specifications/version-specifiers/)
- [PEP 440: Version Identification and Dependency Specification](https://peps.python.org/pep-0440/)
