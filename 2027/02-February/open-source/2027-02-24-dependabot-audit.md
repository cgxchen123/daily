---
title: "依赖更新机器人没动静？检查 dependabot.yml"
date: 2027-02-24
category: open-source
tags: [open-source, dependabot, yaml, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 依赖更新机器人没动静？检查 dependabot.yml

## 真实痛点

给仓库配了 Dependabot，等了一周一个 PR 都没开。常见原因都在 `.github/dependabot.yml` 里：`version` 写成 `1`、`package-ecosystem` 拼成 `pypi`（正确是 `pip`）、`schedule.interval` 写成 `week`（正确是 `weekly`）、忘了写 `directory`、或者 `groups` 里的分组没有 `patterns`。这些错误 GitHub 大多只在 Actions/Insights 里给一条不显眼的警告，仓库里没人注意。写个校验器在提交前检查配置文件，能省掉一轮「为什么没动静」的排查。

## 核心原理

- **`parse_yaml_subset(text)`**：行式解析器，支持缩进映射、列表、`- key: value` 列表项、引号标量、行尾注释与 `---`/`...`；不支持的流式集合（`[a, b]`）或错误缩进抛 `YamlSubsetError`。`_normalize` 把 `- key: value` 拆成 `-` 行加缩进两格的键值行，让列表项映射与普通映射共用 `_parse_map`。
- **`validate_dependabot(data)`** 返回问题列表：
  - `version` 必须等于 `2`；
  - `updates` 必须是非空列表；
  - 每项 `package-ecosystem` 必须在允许集合（`pip`、`npm`、`docker`、`github-actions`、`gomod`、`cargo`、`maven`、`gradle`、`nuget`、`composer`、`bundler`、`terraform`、`uv` 等）；
  - 必须有 `directory` 或 `directories`（后者须为列表）；
  - `schedule` 必须有且 `interval` 在 `daily`/`weekly`/`monthly`/`quarterly`/`semiannually`/`yearly`/`cron` 里；
  - `groups` 若存在须为非空映射，每个分组须有非空 `patterns` 列表。
- **`summarize_dependabot(data)`**：按 `package-ecosystem` 统计各生态的更新项数量。

## 完整可运行代码

保存为 `dependabot_audit.py`，要求 Python 3.11+，只使用标准库。测试覆盖完整配置解析（pip + groups、github-actions、npm + directories）、合法配置零问题、`version` 必须为 2、`updates` 非空、未知生态、缺少目录与 `directories` 类型错误、非法 `interval` 与缺 `schedule`、`groups` 校验、生态统计，以及错误缩进抛 `YamlSubsetError`。

~~~bash
python -m unittest -v dependabot_audit
~~~

完整代码如下：

~~~python
"""校验 .github/dependabot.yml：解析常用 YAML 子集并检查 version、生态、目录、schedule 与 groups。"""

import re

_KEY_RE = re.compile(r"^[A-Za-z0-9_.-]+:(?:\s|$)")
ALLOWED_ECOSYSTEMS = {
    "bundler",
    "cargo",
    "composer",
    "docker",
    "docker-compose",
    "dotnet-sdk",
    "elm",
    "github-actions",
    "gitsubmodule",
    "gomod",
    "gradle",
    "helm",
    "maven",
    "mix",
    "npm",
    "nuget",
    "pip",
    "pip-compile",
    "pipenv",
    "pub",
    "swift",
    "terraform",
    "uv",
}
ALLOWED_INTERVALS = {"daily", "weekly", "monthly", "quarterly", "semiannually", "yearly", "cron"}


class YamlSubsetError(ValueError):
    """文件使用了本解析器不支持的 YAML 语法。"""


def _strip_comment(line):
    in_single = False
    in_double = False
    for index, char in enumerate(line):
        if char == "'" and not in_double:
            in_single = not in_single
        elif char == '"' and not in_single:
            in_double = not in_double
        elif char == "#" and not in_single and not in_double:
            return line[:index]
    return line


def _split_key(text):
    if not _KEY_RE.match(text):
        return None
    key, _, rest = text.partition(":")
    return key, rest.strip()


def _parse_scalar(text):
    text = text.strip()
    if not text:
        return ""
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        return text[1:-1]
    lowered = text.lower()
    if lowered in ("true", "false"):
        return lowered == "true"
    if lowered in ("null", "~"):
        return None
    if text.startswith("[") or text.startswith("{"):
        raise YamlSubsetError(f"flow collections are not supported: {text!r}")
    try:
        return int(text)
    except ValueError:
        return text


def _normalize(lines):
    normalized = []
    for indent, content in lines:
        if content.startswith("- ") and _split_key(content[2:]) is not None:
            normalized.append((indent, "-"))
            normalized.append((indent + 2, content[2:]))
            continue
        normalized.append((indent, content))
    return normalized


def _parse_block(lines, index, indent):
    content = lines[index][1]
    if content == "-" or content.startswith("- "):
        return _parse_list(lines, index, indent)
    return _parse_map(lines, index, indent)


def _parse_map(lines, index, indent):
    mapping = {}
    while index < len(lines):
        line_indent, content = lines[index]
        if line_indent < indent:
            break
        if line_indent > indent:
            raise YamlSubsetError(f"unexpected indentation: {content!r}")
        if content == "-" or content.startswith("- "):
            break
        split = _split_key(content)
        if split is None:
            raise YamlSubsetError(f"expected 'key: value': {content!r}")
        key, rest = split
        index += 1
        if rest:
            mapping[key] = _parse_scalar(rest)
        elif index < len(lines) and lines[index][0] > indent:
            mapping[key], index = _parse_block(lines, index, lines[index][0])
        else:
            mapping[key] = None
    return mapping, index


def _parse_list(lines, index, indent):
    items = []
    while index < len(lines):
        line_indent, content = lines[index]
        if line_indent < indent:
            break
        if line_indent > indent:
            raise YamlSubsetError(f"unexpected indentation: {content!r}")
        if not (content == "-" or content.startswith("- ")):
            break
        rest = content[2:].strip() if content.startswith("- ") else ""
        index += 1
        if rest:
            items.append(_parse_scalar(rest))
        elif index < len(lines) and lines[index][0] > indent:
            value, index = _parse_block(lines, index, lines[index][0])
            items.append(value)
        else:
            items.append(None)
    return items, index


def parse_yaml_subset(text):
    lines = []
    for raw in text.splitlines():
        cleaned = _strip_comment(raw).rstrip()
        if not cleaned.strip() or cleaned.strip() in ("---", "..."):
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        if "\t" in cleaned[:indent]:
            raise YamlSubsetError("tabs are not allowed for indentation")
        lines.append((indent, cleaned.strip()))
    if not lines:
        return {}
    lines = _normalize(lines)
    data, index = _parse_block(lines, 0, lines[0][0])
    if index != len(lines):
        raise YamlSubsetError(f"unexpected content: {lines[index][1]!r}")
    if not isinstance(data, dict):
        raise YamlSubsetError("top level must be a mapping")
    return data


def validate_dependabot(data):
    if not isinstance(data, dict):
        return ["top level must be a mapping"]
    issues = []
    if data.get("version") != 2:
        issues.append(f"version must be 2, got {data.get('version')!r}")
    updates = data.get("updates")
    if not isinstance(updates, list) or not updates:
        issues.append("updates must be a non-empty list")
        return issues
    for index, update in enumerate(updates, start=1):
        label = f"updates[{index}]"
        if not isinstance(update, dict):
            issues.append(f"{label} must be a mapping")
            continue
        ecosystem = update.get("package-ecosystem")
        if ecosystem not in ALLOWED_ECOSYSTEMS:
            issues.append(f"{label}: unknown package-ecosystem {ecosystem!r}")
        directory = update.get("directory")
        directories = update.get("directories")
        if not directory and not directories:
            issues.append(f"{label}: needs directory or directories")
        elif directories is not None and not isinstance(directories, list):
            issues.append(f"{label}: directories must be a list")
        schedule = update.get("schedule")
        if not isinstance(schedule, dict):
            issues.append(f"{label}: missing schedule")
        else:
            interval = schedule.get("interval")
            if interval not in ALLOWED_INTERVALS:
                issues.append(f"{label}: invalid schedule interval {interval!r}")
        groups = update.get("groups")
        if groups is not None:
            if not isinstance(groups, dict) or not groups:
                issues.append(f"{label}: groups must be a non-empty mapping")
            else:
                for name, group in groups.items():
                    if not isinstance(group, dict) or not isinstance(group.get("patterns"), list) or not group["patterns"]:
                        issues.append(f"{label}: group {name!r} needs non-empty patterns")
    return issues


def summarize_dependabot(data):
    updates = data.get("updates") if isinstance(data, dict) else None
    if not isinstance(updates, list):
        return {}
    counts = {}
    for update in updates:
        if isinstance(update, dict):
            ecosystem = update.get("package-ecosystem") or "unknown"
            counts[ecosystem] = counts.get(ecosystem, 0) + 1
    return counts


if __name__ == "__main__":
    import unittest

    VALID = """version: 2
updates:
  - package-ecosystem: "pip"
    directory: "/"
    schedule:
      interval: "weekly"
      day: "monday"
    groups:
      python-minor:
        patterns:
          - "*"
  - package-ecosystem: "github-actions"
    directory: "/"
    schedule:
      interval: "monthly"
  - package-ecosystem: "npm"
    directories:
      - "/frontend"
      - "/docs"
    schedule:
      interval: "daily"
"""

    class DependabotAuditTest(unittest.TestCase):
        def test_parse_full_dependabot_yml(self):
            data = parse_yaml_subset(VALID)
            self.assertEqual(data["version"], 2)
            self.assertEqual(len(data["updates"]), 3)
            first = data["updates"][0]
            self.assertEqual(first["package-ecosystem"], "pip")
            self.assertEqual(first["schedule"], {"interval": "weekly", "day": "monday"})
            self.assertEqual(first["groups"]["python-minor"]["patterns"], ["*"])
            self.assertEqual(data["updates"][2]["directories"], ["/frontend", "/docs"])

        def test_valid_config_has_no_issues(self):
            self.assertEqual(validate_dependabot(parse_yaml_subset(VALID)), [])

        def test_version_must_be_two(self):
            issues = validate_dependabot({"version": 1, "updates": [{"package-ecosystem": "pip", "directory": "/", "schedule": {"interval": "weekly"}}]})
            self.assertEqual(issues, ["version must be 2, got 1"])

        def test_updates_must_be_non_empty_list(self):
            self.assertEqual(validate_dependabot({"version": 2})[0], "updates must be a non-empty list")
            self.assertEqual(validate_dependabot({"version": 2, "updates": []})[0], "updates must be a non-empty list")

        def test_unknown_ecosystem_reported(self):
            data = {"version": 2, "updates": [{"package-ecosystem": "pypi", "directory": "/", "schedule": {"interval": "weekly"}}]}
            issues = validate_dependabot(data)
            self.assertEqual(issues, ["updates[1]: unknown package-ecosystem 'pypi'"])

        def test_directory_or_directories_required(self):
            data = {"version": 2, "updates": [{"package-ecosystem": "pip", "schedule": {"interval": "weekly"}}]}
            self.assertEqual(validate_dependabot(data), ["updates[1]: needs directory or directories"])
            data["updates"][0]["directories"] = "/"
            self.assertEqual(validate_dependabot(data), ["updates[1]: directories must be a list"])

        def test_invalid_schedule_interval(self):
            data = {"version": 2, "updates": [{"package-ecosystem": "pip", "directory": "/", "schedule": {"interval": "week"}}]}
            self.assertEqual(validate_dependabot(data), ["updates[1]: invalid schedule interval 'week'"])
            missing = {"version": 2, "updates": [{"package-ecosystem": "pip", "directory": "/"}]}
            self.assertEqual(validate_dependabot(missing), ["updates[1]: missing schedule"])

        def test_groups_validation(self):
            base = {"version": 2, "updates": [{"package-ecosystem": "pip", "directory": "/", "schedule": {"interval": "weekly"}}]}
            base["updates"][0]["groups"] = {"python": {"patterns": []}}
            self.assertEqual(validate_dependabot(base), ["updates[1]: group 'python' needs non-empty patterns"])
            base["updates"][0]["groups"] = {}
            self.assertEqual(validate_dependabot(base), ["updates[1]: groups must be a non-empty mapping"])

        def test_summarize_dependabot(self):
            self.assertEqual(summarize_dependabot(parse_yaml_subset(VALID)), {"pip": 1, "github-actions": 1, "npm": 1})
            self.assertEqual(summarize_dependabot({}), {})

        def test_parse_error_for_bad_indentation(self):
            with self.assertRaises(YamlSubsetError):
                parse_yaml_subset("version: 2\nupdates:\n- package-ecosystem: pip\n")

    unittest.main()
~~~

## 工程思考

`directory` 是相对仓库根的路径，多目录项目用 `directories`（如 monorepo 的 `/frontend`、`/backend`）；`schedule.interval` 控制检查频率，私有仓库的 Dependabot 运行会消耗 Actions 分钟数，别把每个生态都设成 `daily`。`groups` 可以把一批小版本更新合成一个 PR，减少 PR 数量，但 `patterns` 别写太宽——把 major 版本也分进同一组，会让一个破坏性升级卡住整组更新。

本解析器只覆盖 `dependabot.yml` 常用写法，`ignore`、`allow`、`labels`、`assignees`、`open-pull-requests-limit` 等字段会原样解析但不校验；需要完整校验时用 JSON Schema 或官方工具。把 `validate_dependabot` 接进 CI：改 `.github/dependabot.yml` 的 PR 自动跑一遍，拼写错误在合并前就被拦住。

## 升级方向

可以加校验 `ignore`/`allow` 的依赖名规则、检查 `labels` 是否存在、`open-pull-requests-limit` 范围、`schedule.timezone` 合法性，以及与 `renovate.json` 类似的配置校验。

## 参考资料

- [GitHub Docs: Dependabot](https://docs.github.com/en/code-security/dependabot)
- [GitHub Docs: Working with Dependabot](https://docs.github.com/en/code-security/dependabot/working-with-dependabot)
- [YAML 1.2.2 Specification](https://yaml.org/spec/1.2.2/)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
