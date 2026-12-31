---
title: "git config 里别留这几个危险设置：配置审计"
date: 2027-02-03
category: git-github
tags: [git-github, git, security, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# git config 里别留这几个危险设置：配置审计

## 真实痛点

为了临时解决证书报错，有人执行过 `git config --global http.sslVerify false`，之后再也没改回来；为了省事，把 `credential.helper` 设成 `store`，令牌明文躺在 `~/.git-credentials`；`safe.directory` 设成 `*` 关掉了仓库所有权检查；`url.http://.../.insteadOf https://...` 把 HTTPS 地址悄悄降级成明文 HTTP。这些设置单看都不起眼，叠在一起就是凭据泄露和中间人攻击的入口。而且 `git config --list` 会输出上百行，没人会逐行看。

## 核心原理

- **`parse_config_lines(text)`**：解析 `git config --list --show-origin` 的输出。每行格式是 `来源<TAB>键=值`（布尔开关可能没有 `=`，值为空字符串），返回 `{"origin", "key", "value"}` 列表，`key` 统一转小写；缺少制表符的行抛 `ConfigAuditError`。
- **`audit_entries(entries)`** 按级别返回问题列表：
  - **high**：`http.sslVerify` 或 `http.<url>.sslVerify` 为 `false`（关闭 TLS 证书校验）；`credential.helper=store`（明文保存凭据）；`safe.directory=*`（关闭仓库所有权检查）；`url.http://.../.insteadOf` 的值以 `https://` 开头（把 HTTPS 重写成明文 HTTP）。
  - **warning**：缺少 `user.name` 或 `user.email`；`core.autocrlf` 不是 `true`/`false`/`input`；`commit.gpgsign=true` 且 `gpg.format=ssh` 但没有 `user.signingkey`。
  - **info**：其他 `url.*.insteadOf` 重写规则（例如把 `git@github.com:` 映射成 `https://github.com/`）。
- **`summarize(findings)`** 统计 `high`/`warning`/`info` 数量；**`format_report(findings)`** 输出 `[HIGH] key (origin): message` 形式的可读报告。

## 完整可运行代码

保存为 `git_config_audit.py`，要求 Python 3.11+，只使用标准库。测试覆盖带值与无值行的解析、缺少制表符报错、SSL 校验关闭（含按 URL 的子节形式）、明文凭据、`safe.directory=*`、HTTPS 降级重写与其他重写、身份缺失、`core.autocrlf` 异常值、SSH 签名缺密钥（含补上密钥后的反例）、干净配置零问题，以及报告格式化与汇总。

~~~bash
python -m unittest -v git_config_audit
~~~

完整代码如下：

~~~python
"""审计 git config --list --show-origin 输出：危险设置、明文凭据与缺失身份。"""


class ConfigAuditError(ValueError):
    """输入行不是 --show-origin --list 的格式。"""


def parse_config_lines(text):
    entries = []
    for line in text.splitlines():
        if not line.strip():
            continue
        origin, sep, rest = line.partition("\t")
        if not sep:
            raise ConfigAuditError(f"unexpected line: {line!r}")
        key, has_value, value = rest.partition("=")
        entries.append(
            {
                "origin": origin.strip(),
                "key": key.strip().lower(),
                "value": value if has_value else "",
            }
        )
    return entries


def audit_entries(entries):
    findings = []
    keys = {entry["key"] for entry in entries}
    values = {}
    for entry in entries:
        values[entry["key"]] = entry["value"]

    def add(level, entry, message):
        findings.append(
            {
                "level": level,
                "key": entry["key"],
                "origin": entry["origin"],
                "message": message,
            }
        )

    for entry in entries:
        key = entry["key"]
        raw_value = entry["value"].strip()
        value = raw_value.lower()
        if key == "http.sslverify" or (key.startswith("http.") and key.endswith(".sslverify")):
            if value == "false":
                add("high", entry, "TLS certificate verification is disabled")
        elif key == "credential.helper":
            if value == "store":
                add("high", entry, "credentials are stored in plaintext by 'credential.helper store'")
        elif key == "safe.directory":
            if raw_value == "*":
                add("high", entry, "ownership check is disabled for every repository")
        elif key.startswith("url.") and key.endswith(".insteadof"):
            if key.startswith("url.http://") and value.startswith("https://"):
                add("high", entry, "rewrites https:// URLs to plain http://")
            else:
                add("info", entry, "URL rewrite rule")
        elif key == "core.autocrlf":
            if value not in ("true", "false", "input"):
                add("warning", entry, f"unexpected core.autocrlf value: {raw_value!r}")
    if "user.name" not in keys:
        findings.append(
            {
                "level": "warning",
                "key": "user.name",
                "origin": "",
                "message": "user.name is not set; commits may fail or use a wrong identity",
            }
        )
    if "user.email" not in keys:
        findings.append(
            {
                "level": "warning",
                "key": "user.email",
                "origin": "",
                "message": "user.email is not set; commits may fail or use a wrong identity",
            }
        )
    if values.get("commit.gpgsign", "").strip().lower() == "true":
        if values.get("gpg.format", "").strip().lower() == "ssh" and "user.signingkey" not in keys:
            findings.append(
                {
                    "level": "warning",
                    "key": "user.signingkey",
                    "origin": "",
                    "message": "ssh signing is enabled without user.signingkey",
                }
            )
    return findings


def summarize(findings):
    counts = {"high": 0, "warning": 0, "info": 0}
    for item in findings:
        level = item.get("level")
        if level in counts:
            counts[level] += 1
    return counts


def format_report(findings):
    lines = []
    for item in findings:
        origin = f" ({item['origin']})" if item["origin"] else ""
        lines.append(f"[{item['level'].upper()}] {item['key']}{origin}: {item['message']}")
    return "\n".join(lines)


if __name__ == "__main__":
    import unittest

    GLOBAL = "file:C:/Users/demo/.gitconfig"

    class GitConfigAuditTest(unittest.TestCase):
        def test_parse_lines_with_origin_and_value(self):
            entries = parse_config_lines(
                f"{GLOBAL}\tuser.name=Zhang San\n{GLOBAL}\tcore.autocrlf=input\n"
            )
            self.assertEqual(
                entries,
                [
                    {"origin": GLOBAL, "key": "user.name", "value": "Zhang San"},
                    {"origin": GLOBAL, "key": "core.autocrlf", "value": "input"},
                ],
            )

        def test_parse_boolean_without_value(self):
            entries = parse_config_lines(f"{GLOBAL}\tcore.bare\n")
            self.assertEqual(entries[0]["value"], "")
            self.assertEqual(entries[0]["key"], "core.bare")

        def test_parse_rejects_line_without_tab(self):
            with self.assertRaises(ConfigAuditError):
                parse_config_lines("user.name=Zhang San")

        def test_sslverify_false_flagged_high(self):
            entries = parse_config_lines(
                f"{GLOBAL}\tuser.name=A\n{GLOBAL}\tuser.email=a@example.com\n"
                f"{GLOBAL}\thttp.sslVerify=false\n{GLOBAL}\thttp.https://example.com/.sslVerify=false\n"
            )
            findings = audit_entries(entries)
            high = [item for item in findings if item["level"] == "high"]
            self.assertEqual(len(high), 2)
            self.assertTrue(all("TLS certificate verification" in item["message"] for item in high))

        def test_credential_store_flagged_high(self):
            entries = parse_config_lines(
                f"{GLOBAL}\tuser.name=A\n{GLOBAL}\tuser.email=a@example.com\n"
                f"{GLOBAL}\tcredential.helper=store\n"
            )
            findings = audit_entries(entries)
            self.assertEqual([item["key"] for item in findings], ["credential.helper"])
            self.assertEqual(findings[0]["level"], "high")

        def test_safe_directory_star_flagged_high(self):
            entries = parse_config_lines(
                f"{GLOBAL}\tuser.name=A\n{GLOBAL}\tuser.email=a@example.com\n"
                f"{GLOBAL}\tsafe.directory=*\n"
            )
            findings = audit_entries(entries)
            self.assertEqual([item["level"] for item in findings], ["high"])

        def test_https_to_http_rewrite_flagged_high(self):
            entries = parse_config_lines(
                f"{GLOBAL}\tuser.name=A\n{GLOBAL}\tuser.email=a@example.com\n"
                f"{GLOBAL}\turl.http://mirror.local/.insteadOf=https://github.com/\n"
                f"{GLOBAL}\turl.https://github.com/.insteadOf=git@github.com:\n"
            )
            findings = audit_entries(entries)
            levels = {item["key"]: item["level"] for item in findings}
            self.assertEqual(levels["url.http://mirror.local/.insteadof"], "high")
            self.assertEqual(levels["url.https://github.com/.insteadof"], "info")

        def test_missing_identity_warns(self):
            entries = parse_config_lines(f"{GLOBAL}\tcore.editor=vim\n")
            findings = audit_entries(entries)
            self.assertEqual(sorted(item["key"] for item in findings), ["user.email", "user.name"])
            self.assertTrue(all(item["level"] == "warning" for item in findings))

        def test_autocrlf_unexpected_value(self):
            entries = parse_config_lines(
                f"{GLOBAL}\tuser.name=A\n{GLOBAL}\tuser.email=a@example.com\n"
                f"{GLOBAL}\tcore.autocrlf=yes\n"
            )
            findings = audit_entries(entries)
            self.assertEqual(len(findings), 1)
            self.assertIn("unexpected core.autocrlf value", findings[0]["message"])

        def test_ssh_signing_without_key_warns(self):
            base = f"{GLOBAL}\tuser.name=A\n{GLOBAL}\tuser.email=a@example.com\n"
            entries = parse_config_lines(
                base + f"{GLOBAL}\tcommit.gpgsign=true\n{GLOBAL}\tgpg.format=ssh\n"
            )
            findings = audit_entries(entries)
            self.assertEqual([item["key"] for item in findings], ["user.signingkey"])
            with_key = parse_config_lines(
                base
                + f"{GLOBAL}\tcommit.gpgsign=true\n{GLOBAL}\tgpg.format=ssh\n"
                + f"{GLOBAL}\tuser.signingkey=~/.ssh/id_ed25519.pub\n"
            )
            self.assertEqual(audit_entries(with_key), [])

        def test_clean_config_has_no_findings(self):
            entries = parse_config_lines(
                f"{GLOBAL}\tuser.name=A\n{GLOBAL}\tuser.email=a@example.com\n"
                f"{GLOBAL}\thttp.sslVerify=true\n{GLOBAL}\tcredential.helper=manager\n"
                f"{GLOBAL}\tcore.autocrlf=input\n{GLOBAL}\tinit.defaultBranch=main\n"
            )
            self.assertEqual(audit_entries(entries), [])

        def test_format_report_and_summarize(self):
            findings = [
                {"level": "high", "key": "http.sslverify", "origin": GLOBAL, "message": "disabled"},
                {"level": "warning", "key": "user.name", "origin": "", "message": "not set"},
                {"level": "info", "key": "url.https://x/.insteadof", "origin": GLOBAL, "message": "rewrite"},
            ]
            self.assertEqual(summarize(findings), {"high": 1, "warning": 1, "info": 1})
            report = format_report(findings)
            self.assertIn(f"[HIGH] http.sslverify ({GLOBAL}): disabled", report)
            self.assertIn("[WARNING] user.name: not set", report)
            self.assertIn("[INFO] url.https://x/.insteadof", report)

    unittest.main()
~~~

## 工程思考

日常排查时直接运行 `git config --list --show-origin | python git_config_audit.py` 并不方便，可以把 `parse_config_lines` 与 `audit_entries` 接进一个脚本，用 `subprocess.run(["git", "config", "--list", "--show-origin"], capture_output=True, text=True)` 拿输出。`--show-origin` 会标出每条设置来自哪个文件（系统级、全局 `~/.gitconfig`、仓库本地 `.git/config`），这样改的时候能直接找到出处。

需要区分「本机个人设置」和「仓库共享设置」：`http.sslVerify=false` 出现在仓库本地配置里更危险，因为任何克隆这个仓库的人都会被关掉证书校验。审计报告里保留 `origin` 就是为了让人判断这一点。另外，`credential.helper=store` 和明文令牌属于「发现即轮换」的问题，光删配置不够，还要去对应平台撤销旧令牌。

## 升级方向

可以加命令行入口直接调用 `git config --list --show-origin`、按来源（system/global/local）分级、检测 `credential.helper` 的缓存与自定义脚本、检查 `core.sshCommand` 里的不安全选项，以及把 high 级别问题作为 CI 失败条件。

## 参考资料

- [git-config(1) Manual Page](https://git-scm.com/docs/git-config)
- [Git: http.sslVerify](https://git-scm.com/docs/git-config#Documentation/git-config.txt-httpsslVerify)
- [git-credential-store(1) Manual Page](https://git-scm.com/docs/git-credential-store)
- [Git: safe.directory](https://git-scm.com/docs/git-config#Documentation/git-config.txt-safedirectory)
