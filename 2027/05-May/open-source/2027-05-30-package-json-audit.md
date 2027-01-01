---
title: "npm 包名和版本别写错：审计 package.json 的必填字段"
date: 2027-05-30
category: open-source
tags: [open-source, npm, package-json, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# npm 包名和版本别写错：审计 package.json 的必填字段

## 真实痛点

准备把 npm 包发布出去，`npm publish` 报错「name can only contain URL-friendly characters」才发现名字里带了大写；或者发出去之后 npm 页面上一片空白——没写 `description`、没写 `license`、`repository` 字段缺失导致源码链接点不开。更隐蔽的是 `version` 写成 `1.0` 或 `v1.0.0`，本地脚本能跑，发布后依赖方的 semver 解析直接出错。这些问题都能在发布前用一个静态检查拦住。本文用 Python 实现一份 `package.json` 元数据审计：校验包名规则、semver 版本号，以及 license/description/files/repository 这些发布必填项。

## 核心原理

- **包名校验 `is_valid_package_name(name)`**：非空、长度不超过 214；必须匹配 `^(?:@[a-z0-9-~][a-z0-9-._~]*/)?[a-z0-9-~][a-z0-9-._~]*$`——只允许小写字母、数字和 `- . _ ~`，首字符不能是 `.` 或 `_`，支持 `@scope/name` 作用域写法；大写、空格、前导点都会被拒绝。
- **版本校验 `is_valid_semver(version)`**：匹配 `^\d+\.\d+\.\d+` 开头，可选 `-预发布` 和 `+构建元数据` 后缀；`1.0`、`v1.0.0` 这类非标准写法判非法。
- **`audit_package_json(data)`**：输入必须是一个对象（否则抛 `PackageJsonError`），返回问题字符串列表：
  - `name` 缺失或非法；
  - `version` 缺失或非法；
  - 非 `private: true` 的包缺 `license`（私有包豁免）；
  - 缺 `description`；
  - 缺 `files` 字段（没有白名单，npm 会把整个目录打包发布）；
  - `repository` 缺失、空字符串、既不是字符串也不是对象、对象里缺 `url`。
- 校验通过返回空列表。

## 完整可运行代码

保存为 `package_json_audit.py`，要求 Python 3.11+，只使用标准库。测试覆盖完整合法包、缺 name、大写 name、前导 `.`/`_`、含空格、超长（214 通过、215 拒绝）、作用域包名、缺 version、短版本号、预发布与构建元数据合法、公开包缺 license、私有包豁免 license、缺 description、缺 files、repository 对象合法与缺 url、repository 类型错误与空字符串、缺 repository、非对象输入报错，共 21 个用例。

~~~bash
python -m unittest -v package_json_audit
~~~

完整代码如下：

~~~python
"""Audit npm package.json metadata fields before publishing."""

from __future__ import annotations

import re

NAME_RE = re.compile(r"^(?:@[a-z0-9-~][a-z0-9-._~]*/)?[a-z0-9-~][a-z0-9-._~]*$")
SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")


class PackageJsonError(ValueError):
    pass


def is_valid_package_name(name: str) -> bool:
    return isinstance(name, str) and 0 < len(name) <= 214 and bool(NAME_RE.match(name))


def is_valid_semver(version: str) -> bool:
    return isinstance(version, str) and bool(SEMVER_RE.match(version))


def audit_package_json(data: dict) -> list[str]:
    if not isinstance(data, dict):
        raise PackageJsonError("package.json must be a JSON object")
    issues: list[str] = []
    name = data.get("name")
    if not name:
        issues.append("missing 'name'")
    elif not is_valid_package_name(name):
        issues.append(f"invalid 'name': {name!r}")
    version = data.get("version")
    if not version:
        issues.append("missing 'version'")
    elif not is_valid_semver(version):
        issues.append(f"invalid 'version': {version!r}")
    is_private = data.get("private") is True
    if not is_private and not data.get("license"):
        issues.append("missing 'license'")
    if not data.get("description"):
        issues.append("missing 'description'")
    if "files" not in data:
        issues.append("missing 'files' allowlist")
    repository = data.get("repository")
    if repository is None:
        issues.append("missing 'repository'")
    elif isinstance(repository, str):
        if not repository.strip():
            issues.append("empty 'repository'")
    elif isinstance(repository, dict):
        if not isinstance(repository.get("url"), str) or not repository["url"].strip():
            issues.append("'repository.url' is missing")
    else:
        issues.append("'repository' must be a string or object")
    return issues


if __name__ == "__main__":
    import unittest

    GOOD = {
        "name": "my-package",
        "version": "1.2.3",
        "license": "MIT",
        "description": "A tiny helper",
        "files": ["dist"],
        "repository": "https://github.com/example/my-package",
    }

    class PackageJsonAuditTests(unittest.TestCase):
        def test_good_package_has_no_issues(self):
            self.assertEqual(audit_package_json(dict(GOOD)), [])

        def test_missing_name(self):
            data = dict(GOOD)
            del data["name"]
            self.assertIn("missing 'name'", audit_package_json(data))

        def test_name_with_uppercase(self):
            self.assertIn("invalid 'name': 'My-Package'", audit_package_json({**GOOD, "name": "My-Package"}))

        def test_name_starting_with_dot(self):
            self.assertFalse(is_valid_package_name(".hidden"))

        def test_name_starting_with_underscore(self):
            self.assertFalse(is_valid_package_name("_private"))

        def test_name_with_space(self):
            self.assertFalse(is_valid_package_name("my package"))

        def test_name_too_long(self):
            self.assertFalse(is_valid_package_name("a" * 215))
            self.assertTrue(is_valid_package_name("a" * 214))

        def test_scoped_name_valid(self):
            self.assertTrue(is_valid_package_name("@scope/pkg-name"))

        def test_missing_version(self):
            data = dict(GOOD)
            del data["version"]
            self.assertIn("missing 'version'", audit_package_json(data))

        def test_short_version_invalid(self):
            self.assertIn("invalid 'version': '1.0'", audit_package_json({**GOOD, "version": "1.0"}))

        def test_prerelease_and_build_metadata_valid(self):
            self.assertTrue(is_valid_semver("1.0.0-beta.1+build.5"))

        def test_missing_license_public(self):
            data = dict(GOOD)
            del data["license"]
            self.assertIn("missing 'license'", audit_package_json(data))

        def test_private_package_skips_license(self):
            data = dict(GOOD)
            del data["license"]
            data["private"] = True
            self.assertEqual(audit_package_json(data), [])

        def test_missing_description(self):
            data = dict(GOOD)
            del data["description"]
            self.assertIn("missing 'description'", audit_package_json(data))

        def test_missing_files_allowlist(self):
            data = dict(GOOD)
            del data["files"]
            self.assertIn("missing 'files' allowlist", audit_package_json(data))

        def test_repository_object_valid(self):
            data = {**GOOD, "repository": {"type": "git", "url": "git+https://github.com/example/my-package.git"}}
            self.assertEqual(audit_package_json(data), [])

        def test_repository_object_without_url(self):
            data = {**GOOD, "repository": {"type": "git"}}
            self.assertIn("'repository.url' is missing", audit_package_json(data))

        def test_repository_wrong_type(self):
            self.assertIn("'repository' must be a string or object", audit_package_json({**GOOD, "repository": 123}))

        def test_repository_empty_string(self):
            self.assertIn("empty 'repository'", audit_package_json({**GOOD, "repository": "   "}))

        def test_missing_repository(self):
            data = dict(GOOD)
            del data["repository"]
            self.assertIn("missing 'repository'", audit_package_json(data))

        def test_non_object_input_raises(self):
            with self.assertRaises(PackageJsonError):
                audit_package_json(["not", "an", "object"])

    unittest.main()
~~~

## 工程思考

为什么包名规则这么细？npm 对包名的限制比很多人以为的严格：大写字母会被拒绝、名字不能以 `.` 或 `_` 开头、总长不能超过 214 字符。这些规则在 `npm publish` 时也会检查，但等到发布时才发现要改名字、改目录、改 import 语句就晚了。把校验放进本地脚本或 CI，提交前就能拦住。

为什么 `private: true` 的包不要求 license？私有包不会发布到 npm registry，也不涉及开源合规；不过如果以后去掉 `private` 准备公开发布，审计会立刻提示补上 license，这正好是需要的提醒。

为什么要求 `files` 字段？不写 `files` 时 npm 默认打包除 `.gitignore` 之外的所有文件——本地测试数据、`.env` 备份、编辑器配置都可能被发出去。显式写 `files: ["dist"]` 是发布前最值得补的一行。注意 `files` 只影响发布包内容，`package.json`、`README.md`、`LICENSE` 始终会被包含。

## 升级方向

可以支持读取真实的 `package.json` 文件并输出带行号的错误、检查 `bin`/`main`/`exports` 指向的文件是否存在、校验 `engines.node` 的 semver 范围，或者把检查接进 `prepublishOnly` 脚本。

## 参考资料

- [npm Docs — package.json](https://docs.npmjs.com/cli/v10/configuring-npm/package-json)
- [Semantic Versioning 2.0.0](https://semver.org/)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
