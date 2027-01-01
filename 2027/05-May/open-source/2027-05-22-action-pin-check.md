---
title: "Action 别用浮动 tag：检查 workflow 的 uses 是否固定到 SHA"
date: 2027-05-22
category: open-source
tags: [open-source, github-actions, supply-chain, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# Action 别用浮动 tag：检查 workflow 的 uses 是否固定到 SHA

## 真实痛点

`uses: actions/checkout@v4` 写起来方便，但 `v4` 是个可以随时移动的 tag——上游仓库被入侵、维护者手滑重打 tag，你的 workflow 下一次运行就会跑到没审过的代码，而且日志里看不出任何异常。GitHub 官方安全加固指南的建议是把第三方 Action 固定到完整的 40 位 commit SHA。一个仓库的 `.github/workflows/` 下往往有十几个文件、几十条 `uses:`，靠人工审查很容易漏。本文写一个纯标准库扫描器，把每个 workflow 里的 `uses:` 分成 `pinned`、`floating`、`local`、`docker`、`invalid` 五类，并列出所有没固定到 SHA 的引用。

## 核心原理

- **逐行匹配 `uses:`**：正则 `^\s*(?:-\s+)?uses:\s*(.+)$`，同时支持 `- uses: ...` 列表项和缩进的 `uses: ...` 键；`run:` 里出现的 `uses:` 字样不会误匹配。
- **`_extract_value(raw)`**：去掉首尾空白；以单/双引号开头时取引号内内容（引号里的 `#` 保留）；否则按空白 + `#` 截掉行内注释。
- **`parse_action_ref(value)`**：
  - `./` 开头 → `local`（仓库内 Action，随代码一起审查，无需 SHA）；
  - `docker://` 开头 → `docker`；
  - 不含 `@`、`@` 前或后为空 → `invalid`；
  - `@` 后是 40 位十六进制（大小写均可）→ `pinned`；
  - 其余（`v4`、`main`、7 位短 SHA）→ `floating`。
  - `@` 用 `partition("@")` 从第一个 `@` 切开，`owner/repo@ref@x` 的 ref 记为 `ref@x`。
- **`scan_uses(text)`**：返回每条引用的 `line`、`raw`、`action`、`ref`、`kind`；空 `uses:` 记为 `invalid`。
- **`floating_actions(text)` / `check_workflows(workflows)`**：过滤出 `floating`，后者把 `{路径: 文本}` 合并成带 `path` 的发现列表并按路径排序。
- **`format_report(findings)`**：无发现时返回 `No floating action refs found.`，否则输出 Markdown 表格。

## 完整可运行代码

保存为 `action_pin_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖浮动 tag、40 位 SHA（小写与大写）、7 位短 SHA、本地 Action、Docker Action、缺 `@`/空 ref/空 action/双 `@`、列表项与缩进键、单双引号值、行内注释、引号内 `#`、空 `uses:`、行号记录、非 `uses:` 行忽略、`floating_actions` 过滤、多文件聚合排序、空输入与报表格式，共 24 个用例。

~~~bash
python -m unittest -v action_pin_check
~~~

完整代码如下：

~~~python
"""Check GitHub Actions workflow `uses:` references for floating tags."""

from __future__ import annotations

import re

USES_RE = re.compile(r"^(?P<indent>\s*)(?:-\s+)?uses:\s*(?P<value>.*)$")
SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")


class WorkflowPinError(ValueError):
    pass


def parse_action_ref(value: str) -> dict:
    if value.startswith("./"):
        return {"action": value, "ref": None, "kind": "local"}
    if value.startswith("docker://"):
        return {"action": value, "ref": None, "kind": "docker"}
    if "@" not in value:
        return {"action": value, "ref": None, "kind": "invalid"}
    action, _, ref = value.partition("@")
    if not action or not ref:
        return {"action": action or None, "ref": ref or None, "kind": "invalid"}
    if SHA_RE.match(ref):
        return {"action": action, "ref": ref, "kind": "pinned"}
    return {"action": action, "ref": ref, "kind": "floating"}


def _extract_value(raw: str) -> str:
    raw = raw.strip()
    if not raw:
        return ""
    if raw[0] in ("'", '"'):
        quote = raw[0]
        end = raw.find(quote, 1)
        if end != -1:
            return raw[1:end]
        return raw[1:]
    for marker in (" #", "\t#"):
        idx = raw.find(marker)
        if idx != -1:
            raw = raw[:idx]
    return raw.strip()


def scan_uses(text: str) -> list[dict]:
    results: list[dict] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        match = USES_RE.match(line)
        if not match:
            continue
        value = _extract_value(match.group("value"))
        if not value:
            results.append({"line": lineno, "raw": line.strip(), "action": None, "ref": None, "kind": "invalid"})
            continue
        parsed = parse_action_ref(value)
        results.append({"line": lineno, "raw": line.strip(), **parsed})
    return results


def floating_actions(text: str) -> list[dict]:
    return [entry for entry in scan_uses(text) if entry["kind"] == "floating"]


def check_workflows(workflows: dict[str, str]) -> list[dict]:
    findings: list[dict] = []
    for path in sorted(workflows):
        for entry in floating_actions(workflows[path]):
            findings.append({"path": path, **entry})
    return findings


def format_report(findings: list[dict]) -> str:
    if not findings:
        return "No floating action refs found."
    lines = ["| file | line | action | ref |", "| --- | ---: | --- | --- |"]
    for item in findings:
        lines.append(f"| {item['path']} | {item['line']} | {item['action']} | {item['ref']} |")
    return "\n".join(lines)


if __name__ == "__main__":
    import unittest

    class ActionPinCheckTests(unittest.TestCase):
        def test_floating_tag(self):
            parsed = parse_action_ref("actions/checkout@v4")
            self.assertEqual(parsed["action"], "actions/checkout")
            self.assertEqual(parsed["ref"], "v4")
            self.assertEqual(parsed["kind"], "floating")

        def test_pinned_sha(self):
            sha = "a" * 40
            parsed = parse_action_ref(f"actions/checkout@{sha}")
            self.assertEqual(parsed["kind"], "pinned")

        def test_pinned_uppercase_sha(self):
            parsed = parse_action_ref("actions/checkout@" + "A1" * 20)
            self.assertEqual(parsed["kind"], "pinned")

        def test_short_sha_is_floating(self):
            self.assertEqual(parse_action_ref("actions/checkout@11bd719")["kind"], "floating")

        def test_local_action(self):
            parsed = parse_action_ref("./.github/actions/setup")
            self.assertEqual(parsed["kind"], "local")
            self.assertIsNone(parsed["ref"])

        def test_docker_action(self):
            self.assertEqual(parse_action_ref("docker://alpine:3.19")["kind"], "docker")

        def test_missing_at_is_invalid(self):
            self.assertEqual(parse_action_ref("actions/checkout")["kind"], "invalid")

        def test_empty_ref_is_invalid(self):
            self.assertEqual(parse_action_ref("actions/checkout@")["kind"], "invalid")

        def test_empty_action_is_invalid(self):
            self.assertEqual(parse_action_ref("@v4")["kind"], "invalid")

        def test_double_at_keeps_rest_as_ref(self):
            parsed = parse_action_ref("owner/repo@ref@x")
            self.assertEqual(parsed["action"], "owner/repo")
            self.assertEqual(parsed["ref"], "ref@x")

        def test_scan_list_item(self):
            entries = scan_uses("    - uses: actions/checkout@v4\n")
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["kind"], "floating")
            self.assertEqual(entries[0]["line"], 1)

        def test_scan_indented_key(self):
            entries = scan_uses("      uses: actions/setup-python@v5\n")
            self.assertEqual(entries[0]["action"], "actions/setup-python")

        def test_quoted_value(self):
            entries = scan_uses('      uses: "actions/checkout@v4"\n')
            self.assertEqual(entries[0]["ref"], "v4")

        def test_single_quoted_value(self):
            entries = scan_uses("      uses: 'actions/checkout@v4'\n")
            self.assertEqual(entries[0]["kind"], "floating")

        def test_inline_comment_stripped(self):
            entries = scan_uses("      uses: actions/checkout@v4 # keep an eye on this\n")
            self.assertEqual(entries[0]["ref"], "v4")

        def test_hash_inside_quotes_kept(self):
            entries = scan_uses('      uses: "owner/repo@#weird"\n')
            self.assertEqual(entries[0]["ref"], "#weird")
            self.assertEqual(entries[0]["kind"], "floating")

        def test_empty_uses_is_invalid(self):
            entries = scan_uses("      uses:\n")
            self.assertEqual(entries[0]["kind"], "invalid")
            self.assertIsNone(entries[0]["action"])

        def test_line_numbers(self):
            text = "name: ci\njobs:\n  test:\n    steps:\n      - uses: actions/checkout@v4\n      - uses: actions/cache@v4\n"
            entries = scan_uses(text)
            self.assertEqual([entry["line"] for entry in entries], [5, 6])

        def test_non_uses_lines_ignored(self):
            text = "run: echo uses: actions/checkout@v4\nname: uses\n"
            self.assertEqual(scan_uses(text), [])

        def test_floating_actions_filter(self):
            text = (
                "      - uses: actions/checkout@" + "b" * 40 + "\n"
                "      - uses: actions/cache@v4\n"
                "      - uses: ./local\n"
            )
            floating = floating_actions(text)
            self.assertEqual([entry["action"] for entry in floating], ["actions/cache"])

        def test_check_workflows_aggregates_and_sorts(self):
            workflows = {
                "b.yml": "      uses: actions/upload-artifact@v4\n",
                "a.yml": "      uses: actions/checkout@v4\n      uses: actions/cache@" + "c" * 40 + "\n",
            }
            findings = check_workflows(workflows)
            self.assertEqual([(item["path"], item["action"]) for item in findings], [("a.yml", "actions/checkout"), ("b.yml", "actions/upload-artifact")])

        def test_check_workflows_empty(self):
            self.assertEqual(check_workflows({}), [])

        def test_format_report_rows(self):
            report = format_report([{"path": "a.yml", "line": 5, "action": "actions/checkout", "ref": "v4"}])
            lines = report.splitlines()
            self.assertEqual(len(lines), 3)
            self.assertEqual(lines[2], "| a.yml | 5 | actions/checkout | v4 |")

        def test_format_report_empty(self):
            self.assertEqual(format_report([]), "No floating action refs found.")

    unittest.main()
~~~

## 工程思考

为什么用逐行正则而不是 `yaml.safe_load`？workflow 文件里的 `uses:` 只出现在 `steps` 里，语法简单，正则扫描不需要引入 PyYAML 依赖，也不会因为某个文件用了 YAML 1.1 的锚点或自定义 tag 而整个解析失败。代价是理论上 `run: |` 多行块里的 `uses:` 行可能被误报——实际写法里 `run` 块缩进更深且以 `- ` 或 `run: |` 开头，误报概率很低；如果真担心，可以先跳过缩进比当前 `steps` 更深的块，但这会把脚本复杂化，本文选择保持简单。

为什么把 `invalid` 单独一类而不是直接报错？`uses:` 后面为空、缺 `@` 通常意味着 workflow 本身写错了（GitHub 会在运行时直接报错），扫描器把它标出来比抛异常中断整个仓库扫描更有用——一次跑完所有文件，让作者一起修。

为什么本地 Action 不需要 SHA？`./.github/actions/foo` 和仓库代码在同一个 commit 里，PR 审查已经覆盖；真正的外部依赖是 `owner/repo@ref` 这种跨仓库引用。`docker://` 镜像同理有 tag 浮动问题，但它不是 GitHub Action 的 SHA 模型，本文只做分类不展开。

## 升级方向

可以读取 `uses:` 行尾注释里的 `# v4.1.1` 保留人类可读的版本说明（Dependabot 固定 SHA 时就是这么写的），支持从 `git ls-remote` 把浮动 tag 解析成当前 SHA 生成修复建议，或加 `--strict` 模式让 `invalid` 也算失败退出码，直接接进 CI。

## 参考资料

- [GitHub Docs — Security hardening for GitHub Actions](https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions)
- [GitHub Docs — Workflow syntax for GitHub Actions](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)
- [GitHub Docs — About GitHub Actions](https://docs.github.com/en/actions)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
