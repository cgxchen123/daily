---
title: "私钥文件权限别是 644：敏感文件权限审计"
date: 2027-06-16
category: security
tags: [security, file-permissions, secrets, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 私钥文件权限别是 644：敏感文件权限审计

## 真实痛点

`cp ~/.ssh/id_rsa /tmp/backup/` 之后文件权限可能变成 644——同机的其他用户都能读；`.env` 用编辑器新建、权限是 644，里面躺着数据库密码和 API Key；`server.key` 从压缩包解出来权限 640，同组用户能读。SSH 对私钥权限很敏感（太宽会直接拒绝使用并报 `UNPROTECTED PRIVATE KEY FILE`），但 `.env`、`.pem`、`credentials.json` 这些文件没人帮你检查。本文写一个纯函数审计器：按文件名识别敏感文件，检查权限位是否对 group/others 开放（`mode & 0o077 != 0`），输出问题清单和 `chmod 600` 修复命令。

## 核心原理

- **`is_sensitive_name(path)`**：取 basename（兼容 `/` 和 `\` 分隔），匹配正则：
  - `.env` 或 `.env.*`（如 `.env.local`、`.env.production`）；
  - `id_rsa`、`id_ed25519`、`id_ecdsa`（SSH 私钥，`id_rsa.pub` 公钥除外）；
  - 扩展名 `.pem`、`.key`、`.p12`、`.pfx`；
  - `credentials` 或 `credentials.json`。
  - 大小写不敏感。
- **`is_too_open(mode)`**：`(mode & 0o077) != 0`——group（`0o070`）或 others（`0o007`）有任何权限都算过宽。600、400、700 都安全；640、644、604 都有问题。
- **`audit_entries(entries)`**：输入 `[{"path", "mode"}]`，只对敏感文件检查权限；过宽时返回 `{"path", "mode", "issue", "fix"}`，`mode` 是三位八进制字符串，`fix` 是 `chmod 600 <path>`。
- **`format_mode(mode)`**：转三位八进制字符串（`0o600` → `"600"`）。
- 非敏感文件（`README.md`、公钥等）即使 644 也不报——它们本来就是公开内容。

## 完整可运行代码

保存为 `secret_file_permissions.py`，要求 Python 3.11+，只使用标准库。测试覆盖 `.env` 644 报问题与 600 通过、`id_rsa` 600 通过、`id_ed25519` 640 报问题、`.pem` 与 `.key` 报问题、`credentials.json` 600 通过、普通文件不报、大小写不敏感、`.env.local` 敏感、公钥不敏感、嵌套路径取 basename、`is_too_open` 对 600/640/400/604 的判定、混合条目过滤、修复命令、`format_mode`、空列表，共 20 个用例。

~~~bash
python -m unittest -v secret_file_permissions
~~~

完整代码如下：

~~~python
"""Audit file permissions for sensitive secret files like .env and private keys."""

from __future__ import annotations

import re

SENSITIVE_NAME_RE = re.compile(
    r"(^\.env(\..+)?$|^id_(rsa|ed25519|ecdsa)$|\.pem$|\.key$|^credentials(\.json)?$|\.p12$|\.pfx$)",
    re.IGNORECASE,
)


def is_sensitive_name(path: str) -> bool:
    name = path.replace("\\", "/").rsplit("/", 1)[-1]
    if name.endswith(".pub"):
        return False
    return bool(SENSITIVE_NAME_RE.search(name))


def is_too_open(mode: int) -> bool:
    return (mode & 0o077) != 0


def format_mode(mode: int) -> str:
    return f"{mode & 0o777:03o}"


def audit_entries(entries: list[dict]) -> list[dict]:
    issues: list[dict] = []
    for entry in entries:
        path = entry["path"]
        mode = entry["mode"]
        if not is_sensitive_name(path):
            continue
        if is_too_open(mode):
            issues.append(
                {
                    "path": path,
                    "mode": format_mode(mode),
                    "issue": "group or others can access a sensitive file",
                    "fix": f"chmod 600 {path}",
                }
            )
    return issues


if __name__ == "__main__":
    import unittest

    class SecretFilePermissionsTests(unittest.TestCase):
        def test_env_with_644_flagged(self):
            issues = audit_entries([{"path": ".env", "mode": 0o644}])
            self.assertEqual(len(issues), 1)
            self.assertEqual(issues[0]["mode"], "644")

        def test_env_with_600_ok(self):
            self.assertEqual(audit_entries([{"path": ".env", "mode": 0o600}]), [])

        def test_id_rsa_with_600_ok(self):
            self.assertEqual(audit_entries([{"path": "/home/u/.ssh/id_rsa", "mode": 0o600}]), [])

        def test_id_ed25519_group_readable_flagged(self):
            issues = audit_entries([{"path": "id_ed25519", "mode": 0o640}])
            self.assertEqual(len(issues), 1)

        def test_pem_file_flagged(self):
            self.assertEqual(len(audit_entries([{"path": "certs/server.pem", "mode": 0o644}])), 1)

        def test_key_file_flagged(self):
            self.assertEqual(len(audit_entries([{"path": "server.key", "mode": 0o604}])), 1)

        def test_credentials_json_600_ok(self):
            self.assertEqual(audit_entries([{"path": "config/credentials.json", "mode": 0o600}]), [])

        def test_regular_file_not_flagged(self):
            self.assertEqual(audit_entries([{"path": "README.md", "mode": 0o644}]), [])

        def test_sensitive_name_case_insensitive(self):
            self.assertTrue(is_sensitive_name(".ENV"))

        def test_env_local_sensitive(self):
            self.assertTrue(is_sensitive_name(".env.local"))

        def test_public_key_not_sensitive(self):
            self.assertFalse(is_sensitive_name("id_rsa.pub"))

        def test_basename_matched_for_nested_path(self):
            self.assertTrue(is_sensitive_name("secrets/prod/id_rsa"))

        def test_mode_600_not_open(self):
            self.assertFalse(is_too_open(0o600))

        def test_mode_640_is_open(self):
            self.assertTrue(is_too_open(0o640))

        def test_mode_400_not_open(self):
            self.assertFalse(is_too_open(0o400))

        def test_mode_604_is_open(self):
            self.assertTrue(is_too_open(0o604))

        def test_mixed_entries(self):
            entries = [
                {"path": ".env", "mode": 0o644},
                {"path": ".env.production", "mode": 0o600},
                {"path": "README.md", "mode": 0o644},
                {"path": "deploy.key", "mode": 0o640},
            ]
            issues = audit_entries(entries)
            self.assertEqual([item["path"] for item in issues], [".env", "deploy.key"])

        def test_issue_includes_chmod_fix(self):
            issue = audit_entries([{"path": ".env", "mode": 0o644}])[0]
            self.assertEqual(issue["fix"], "chmod 600 .env")

        def test_format_mode(self):
            self.assertEqual(format_mode(0o600), "600")
            self.assertEqual(format_mode(0o644), "644")

        def test_empty_entries(self):
            self.assertEqual(audit_entries([]), [])

    unittest.main()
~~~

## 工程思考

为什么用 `mode & 0o077` 而不是判断 `mode == 0o600`？安全的标准是「group 和 others 没有任何权限」，600、400、700 都满足；直接判 `== 0o600` 会把 400（只读）也报出来，反而让使用者觉得检查器「不懂权限」。位掩码判断 `0o077` 正好对应 group（070）和 others（007）的权限位。

为什么公钥要排除？`id_rsa.pub` 是公钥，本来就该分发给服务器，644 完全正常。如果正则只写 `id_rsa` 前缀匹配，公钥会被误报——所以先检查 `.pub` 后缀。同理 `README.md` 这类普通文件不需要 600。

为什么给 `chmod 600` 而不是 `chmod 400`？600 让所有者可读写（方便更新），其他人都没权限；400 只读更严格但更新密钥时会麻烦。`chmod 600` 是最常见的修复命令，SSH 也接受 600。

注意 Windows 上这套位掩码检查意义有限：NTFS 的权限模型和 POSIX 不同，`os.chmod` 只影响只读位。审计器定位是 Linux/macOS 服务器和 CI 环境；Windows 开发机上的敏感文件保护要靠 ACL 和用户目录隔离。

## 升级方向

可以遍历目录树收集 `(path, st_mode)` 自动审计、接入 `umask` 检查（新文件默认权限过宽）、或者在 CI 里对 `.env` 被误提交做双重检查（secret scanner 已有专门文章）。

## 参考资料

- [OpenSSH manual — FILES (private key permissions)](https://man.openbsd.org/ssh#FILES)
- [OWASP — Secrets Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html)
- [Python os — os.chmod](https://docs.python.org/3/library/os.html#os.chmod)
