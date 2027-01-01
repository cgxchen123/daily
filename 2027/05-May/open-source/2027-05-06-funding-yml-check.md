---
title: "赞助按钮别配错：校验 .github/FUNDING.yml"
date: 2027-05-06
category: open-source
tags: [open-source, funding, yaml, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 赞助按钮别配错：校验 .github/FUNDING.yml

## 真实痛点

开源仓库放了 `.github/FUNDING.yml`，GitHub 就会在仓库页显示 Sponsor 按钮。但配置文件写错很常见：平台名拼错（`buy_me_coffee` 应该是 `buy_me_a_coffee`）、用户名还是模板里的 `username` 占位符、`custom` 链接少了 `https://`、或者列表写成空数组——结果按钮不显示，或者点进去 404。这个文件格式非常简单（就是 `key: value` 或列表），用标准库写个迷你解析器加校验规则，在 CI 里挡住这些低级错误。

## 核心原理

- **`parse_funding(text)`**：逐行解析：
  - 跳过空行与 `#` 注释；
  - `- item` 开头：追加到上一个 key 的列表（没有 key 抛 `FundingError`）；
  - 其它行必须含 `:`，拆成 key 与 value（空 key 抛错）；
  - value 是 `[...]`：按逗号拆成行内列表（`[]` 为空列表）；非空单值：包成单元素列表；空值：初始化为空列表（等待后续块列表项）；
  - 值两端的单引号或双引号会去掉。
- **`validate_funding(text)`**：
  - 支持平台集合：`github`、`patreon`、`open_collective`、`ko_fi`、`tidelift`、`community_bridge`、`liberapay`、`issuehunt`、`lfx_crowdfunding`、`polar`、`buy_me_a_coffee`、`thanks_dev`、`custom`；
  - 没有任何平台：`no funding platforms configured`；
  - 未知平台：`unknown platform: X`；
  - 平台值为空列表：`platform X has no values`；
  - 占位符值（`username`、`your-username`、`your_username`、`user`、`changeme`、`example`，忽略大小写）：`placeholder value for X: Y`；
  - `github` 用户名须匹配 `^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$`（字母数字开头结尾、可含连字符、总长 1–39），否则 `invalid github username: Y`；
  - `custom` 链接必须以 `http://` 或 `https://` 开头，否则 `custom url must start with http:// or https://: Y`；
  - 返回 `{"ok", "platforms", "issues"}`。

## 完整可运行代码

保存为 `funding_yml_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖单值、行内列表、块列表、引号去除、注释与空行忽略、空行内列表、缺冒号报错、列表项无 key 报错、空 key 报错、正常配置通过、空文本报缺平台、未知平台、平台无值、非法 github 用户名（含空值）、占位符值、`custom` 缺协议、合法 `https` 链接、多问题同时报告、github 用户名边界（单字符、连字符、大小写），以及十个平台混合配置，共 20 个用例。

~~~bash
python -m unittest -v funding_yml_check
~~~

完整代码如下：

~~~python
"""Parse and validate .github/FUNDING.yml files."""

from __future__ import annotations

import re

KNOWN_PLATFORMS = frozenset(
    {
        "github",
        "patreon",
        "open_collective",
        "ko_fi",
        "tidelift",
        "community_bridge",
        "liberapay",
        "issuehunt",
        "lfx_crowdfunding",
        "polar",
        "buy_me_a_coffee",
        "thanks_dev",
        "custom",
    }
)
PLACEHOLDERS = frozenset({"username", "your-username", "your_username", "user", "changeme", "example"})
GITHUB_USER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")


class FundingError(ValueError):
    pass


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def parse_funding(text: str) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    current_key: str | None = None
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("- "):
            if current_key is None:
                raise FundingError(f"line {lineno}: list item without a key")
            result[current_key].append(_unquote(line[2:].strip()))
            continue
        if ":" not in line:
            raise FundingError(f"line {lineno}: expected 'key: value'")
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            raise FundingError(f"line {lineno}: empty key")
        current_key = key
        if value.startswith("[") and value.endswith("]"):
            inner = value[1:-1].strip()
            items = [] if not inner else [_unquote(part.strip()) for part in inner.split(",")]
            result[key] = [item for item in items if item]
        elif value:
            result[key] = [_unquote(value)]
        else:
            result[key] = []
    return result


def validate_funding(text: str) -> dict:
    platforms = parse_funding(text)
    issues: list[str] = []
    if not platforms:
        issues.append("no funding platforms configured")
    for platform, values in platforms.items():
        if platform not in KNOWN_PLATFORMS:
            issues.append(f"unknown platform: {platform}")
            continue
        if not values:
            issues.append(f"platform {platform} has no values")
            continue
        for value in values:
            if value.lower() in PLACEHOLDERS:
                issues.append(f"placeholder value for {platform}: {value}")
            elif platform == "github" and not GITHUB_USER_RE.match(value):
                issues.append(f"invalid github username: {value}")
            elif platform == "custom" and not value.startswith(("http://", "https://")):
                issues.append(f"custom url must start with http:// or https://: {value}")
    return {"ok": not issues, "platforms": platforms, "issues": issues}


if __name__ == "__main__":
    import unittest

    class FundingYmlCheckTests(unittest.TestCase):
        def test_parse_single_value(self):
            self.assertEqual(parse_funding("github: octocat\n"), {"github": ["octocat"]})

        def test_parse_inline_list(self):
            self.assertEqual(
                parse_funding("github: [octocat, surftocat]\n"),
                {"github": ["octocat", "surftocat"]},
            )

        def test_parse_block_list(self):
            text = "github:\n  - octocat\n  - surftocat\n"
            self.assertEqual(parse_funding(text), {"github": ["octocat", "surftocat"]})

        def test_parse_strips_quotes(self):
            text = "custom: ['https://example.com/donate', \"https://example.org\"]\n"
            self.assertEqual(
                parse_funding(text),
                {"custom": ["https://example.com/donate", "https://example.org"]},
            )

        def test_parse_ignores_comments_and_blank_lines(self):
            text = "# comment\n\ngithub: octocat\n\n# another\npatreon: someone\n"
            self.assertEqual(parse_funding(text), {"github": ["octocat"], "patreon": ["someone"]})

        def test_parse_empty_inline_list(self):
            self.assertEqual(parse_funding("github: []\n"), {"github": []})

        def test_parse_line_without_colon_raises(self):
            with self.assertRaises(FundingError):
                parse_funding("github octocat\n")

        def test_parse_list_item_without_key_raises(self):
            with self.assertRaises(FundingError):
                parse_funding("- octocat\n")

        def test_parse_empty_key_raises(self):
            with self.assertRaises(FundingError):
                parse_funding(": octocat\n")

        def test_valid_config_passes(self):
            text = (
                "github: [octocat, surftocat]\n"
                "open_collective: my-collective\n"
                "custom: ['https://example.com/donate']\n"
            )
            result = validate_funding(text)
            self.assertTrue(result["ok"], result["issues"])
            self.assertEqual(result["issues"], [])
            self.assertEqual(result["platforms"]["github"], ["octocat", "surftocat"])

        def test_empty_text_reports_missing_platforms(self):
            result = validate_funding("\n# nothing here\n")
            self.assertFalse(result["ok"])
            self.assertEqual(result["issues"], ["no funding platforms configured"])

        def test_unknown_platform_reported(self):
            result = validate_funding("buy_me_coffee: someone\n")
            self.assertFalse(result["ok"])
            self.assertIn("unknown platform: buy_me_coffee", result["issues"])

        def test_platform_without_values_reported(self):
            result = validate_funding("github:\n")
            self.assertFalse(result["ok"])
            self.assertIn("platform github has no values", result["issues"])

        def test_invalid_github_username(self):
            for bad in ("-bad", "bad-", "bad name", "bad_user", ""):
                result = validate_funding(f"github: {bad}\n" if bad else "github: []\n")
                self.assertFalse(result["ok"], bad)

        def test_placeholder_value_reported(self):
            result = validate_funding("github: username\n")
            self.assertFalse(result["ok"])
            self.assertIn("placeholder value for github: username", result["issues"])

        def test_custom_url_requires_http_scheme(self):
            result = validate_funding("custom: [example.com/donate]\n")
            self.assertFalse(result["ok"])
            self.assertTrue(any("custom url must start" in issue for issue in result["issues"]))

        def test_custom_https_url_is_valid(self):
            result = validate_funding("custom: ['https://example.com/donate']\n")
            self.assertTrue(result["ok"], result["issues"])

        def test_mixed_issues_reported_together(self):
            text = (
                "github: [octocat, -bad]\n"
                "patreon: username\n"
                "unknown_platform: foo\n"
                "custom: [not-a-url]\n"
            )
            result = validate_funding(text)
            self.assertFalse(result["ok"])
            self.assertGreaterEqual(len(result["issues"]), 4)

        def test_github_username_edge_cases(self):
            for good in ("a", "a-b", "A1", "octo-cat"):
                result = validate_funding(f"github: {good}\n")
                self.assertTrue(result["ok"], good)

        def test_multiple_platforms_parse(self):
            text = (
                "github: octocat\n"
                "patreon: patreon-user\n"
                "ko_fi: kofi-user\n"
                "tidelift: npm/package\n"
                "community_bridge: my-project\n"
                "liberapay: liberapay-user\n"
                "issuehunt: issuehunt-user\n"
                "lfx_crowdfunding: my-fund\n"
                "polar: polar-user\n"
                "thanks_dev: u/gh/user\n"
            )
            result = validate_funding(text)
            self.assertTrue(result["ok"], result["issues"])
            self.assertEqual(len(result["platforms"]), 10)

    unittest.main()
~~~

## 工程思考

为什么不直接用 YAML 库？FUNDING.yml 的结构极简，迷你解析器零依赖，适合放在 pre-commit 钩子或轻量 CI 里；当然如果你的项目已经依赖 PyYAML，用 `yaml.safe_load` 再校验也行。校验的重点是「格式对了但值不对」的情况：平台名拼错、占位符没换、URL 少了协议——这些 YAML 解析器不会报错，但 GitHub 渲染按钮时会静默失败。

GitHub 官方支持的平台列表会更新（比如 `thanks_dev`、`polar` 是后来加入的），`KNOWN_PLATFORMS` 需要跟随文档维护。`github` 字段支持多个用户名（列表），`custom` 最多四个链接（GitHub 限制），本检查只验证格式不验证数量上限，需要的话可以按官方限制补一条规则。

## 升级方向

可以检查 `custom` 链接数量上限、验证仓库里是否存在 `.github/FUNDING.yml`（治理文件巡检的一部分）、把校验接入 `check_repository` 风格的批量脚本，以及支持 `github` 字段指向组织账号。

## 参考资料

- [GitHub Docs: Displaying a sponsor button in your repository](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/displaying-a-sponsor-button-in-your-repository)
- [GitHub Docs: About GitHub Sponsors](https://docs.github.com/en/sponsors/getting-started-with-github-sponsors/about-github-sponsors)
- [YAML Specification](https://yaml.org/spec/)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
