---
title: "发布版本号要对得上：用脚本校验 tag、清单文件与 CHANGELOG 一致"
date: 2026-11-14
category: open-source
tags: [open-source, release, semver, python, automation]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "开源项目维护工具箱"
---

# 发布版本号要对得上：用脚本校验 tag、清单文件与 CHANGELOG 一致

> 补档说明：本文归档日期为 2026-11-14；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

发布时最容易出的小事故：代码里 `pyproject.toml` 写着 `1.4.1`，`package.json` 还是 `1.4.0`，打出来的 tag 却是 `v1.4.0`，CHANGELOG 里又找不到 `1.4.0` 的条目。发布包已经传上去，用户安装后看到版本号对不上，回滚成本很高。

人工核对三个地方既枯燥又容易漏。更麻烦的是，这类错误往往在打 tag 之后才发现，而 tag 通常已经推送、Release 已经创建。把一致性检查写成一个脚本，本地发布前跑一次，CI 在 tag 触发时再跑一次，就能在发布前挡住绝大多数版本错位。

## 核心原理

脚本做四件事：

1. **校验 tag 格式**：只接受语义化版本，可选前缀 `v`（`v1.4.0` 或 `1.4.0`），支持预发布与构建元数据（`1.4.0-rc.1`、`1.4.0+build.5`），拒绝 `v1.4`、`release-1.4.0` 这类格式。
2. **读取清单文件**：用标准库 `tomllib` 读 `pyproject.toml`（`[project].version`，兼容 Poetry 的 `[tool.poetry].version`），用 `json` 读 `package.json`；至少存在一个清单，存在多个时每个都必须与 tag 一致。
3. **检查 CHANGELOG**：`CHANGELOG.md` 中必须有对应版本的二级标题，接受 `## [1.4.0]`、`## 1.4.0` 或带 `v` 的写法，标题后可以是空格、日期或行尾。
4. **汇总问题并退出**：所有问题一次列出而不是遇到第一个就退出；全部通过输出 `OK` 并返回 0，有问题返回 1；文件解析失败（坏 JSON/TOML）也作为问题报告，不抛未捕获异常。

## 完整可运行代码

保存为 `check_release.py`，要求 Python 3.11+（用到 `tomllib`），只使用标准库。用法：`python check_release.py --tag v1.4.0`，默认检查当前目录，可用 `--root` 指定仓库根目录。

~~~bash
python check_release.py --tag v1.4.0 --root .
python -m unittest -v check_release
~~~

完整代码如下：

~~~python
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

SEMVER_RE = re.compile(
    r"^v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$"
)


def normalize_tag(tag: str) -> str:
    if not SEMVER_RE.match(tag):
        raise ValueError(f"invalid release tag: {tag}")
    return tag[1:] if tag.startswith("v") else tag


def read_pyproject_version(root: Path) -> str | None:
    path = root / "pyproject.toml"
    if not path.is_file():
        return None
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    project = data.get("project")
    if isinstance(project, dict) and project.get("version"):
        return str(project["version"])
    poetry = data.get("tool", {}).get("poetry")
    if isinstance(poetry, dict) and poetry.get("version"):
        return str(poetry["version"])
    return ""


def read_package_version(root: Path) -> str | None:
    path = root / "package.json"
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    version = data.get("version") if isinstance(data, dict) else None
    return str(version) if version else ""


def changelog_has_version(root: Path, version: str) -> bool | None:
    path = root / "CHANGELOG.md"
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    escaped = re.escape(version)
    pattern = re.compile(rf"^##\s+(?:\[{escaped}\]|v?{escaped})(?:\s|$)", re.M)
    return bool(pattern.search(text))


def check_release(root: Path, tag: str) -> list[str]:
    problems: list[str] = []
    try:
        version = normalize_tag(tag)
    except ValueError as exc:
        return [str(exc)]

    manifests: dict[str, str | None] = {}
    try:
        manifests["pyproject.toml"] = read_pyproject_version(root)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        problems.append(f"pyproject.toml: cannot read version ({exc})")
    try:
        manifests["package.json"] = read_package_version(root)
    except (OSError, json.JSONDecodeError) as exc:
        problems.append(f"package.json: cannot read version ({exc})")

    present = {name: value for name, value in manifests.items() if value is not None}
    if not present:
        problems.append("no pyproject.toml or package.json found")
    for name, value in present.items():
        if not value:
            problems.append(f"{name}: missing version field")
        elif value != version:
            problems.append(f"{name}: version {value!r} does not match tag {tag!r}")

    has_entry = changelog_has_version(root, version)
    if has_entry is None:
        problems.append("CHANGELOG.md not found")
    elif not has_entry:
        problems.append(f"CHANGELOG.md: no entry for {version}")

    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify release tag, manifests, and CHANGELOG agree.")
    parser.add_argument("--tag", required=True)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args(argv)
    problems = check_release(args.root, args.tag)
    if problems:
        print("FAIL")
        for problem in problems:
            print(f" - {problem}")
        return 1
    print(f"OK: {args.tag} matches manifests and CHANGELOG.md")
    return 0


class CheckReleaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.write("pyproject.toml", '[project]\nname = "demo"\nversion = "1.4.0"\n')
        self.write("package.json", '{"name": "demo", "version": "1.4.0"}\n')
        self.write("CHANGELOG.md", "# Changelog\n\n## [1.4.0] - 2026-11-14\n\n- 新功能\n")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write(self, name: str, content: str) -> None:
        (self.root / name).write_text(content, encoding="utf-8", newline="\n")

    def test_matching_release_passes_with_or_without_v(self) -> None:
        self.assertEqual(check_release(self.root, "v1.4.0"), [])
        self.assertEqual(check_release(self.root, "1.4.0"), [])
        self.assertEqual(main(["--tag", "v1.4.0", "--root", str(self.root)]), 0)

    def test_invalid_tag_format_is_reported(self) -> None:
        for bad in ["v1.4", "release-1.4.0", "1.4.0.1", ""]:
            with self.subTest(bad=bad):
                self.assertEqual(len(check_release(self.root, bad)), 1)
        self.assertEqual(main(["--tag", "v1.4", "--root", str(self.root)]), 1)

    def test_manifest_mismatch_is_reported_per_file(self) -> None:
        self.write("package.json", '{"name": "demo", "version": "1.4.1"}\n')
        problems = check_release(self.root, "v1.4.0")
        self.assertEqual(len(problems), 1)
        self.assertIn("package.json", problems[0])
        self.assertIn("1.4.1", problems[0])

    def test_missing_changelog_entry_is_reported(self) -> None:
        self.write("CHANGELOG.md", "# Changelog\n\n## [1.3.0]\n\n- 旧版本\n")
        problems = check_release(self.root, "v1.4.0")
        self.assertEqual(problems, ["CHANGELOG.md: no entry for 1.4.0"])

    def test_missing_manifests_and_changelog(self) -> None:
        (self.root / "pyproject.toml").unlink()
        (self.root / "package.json").unlink()
        (self.root / "CHANGELOG.md").unlink()
        problems = check_release(self.root, "v1.4.0")
        self.assertIn("no pyproject.toml or package.json found", problems)
        self.assertIn("CHANGELOG.md not found", problems)

    def test_broken_json_is_reported_not_raised(self) -> None:
        self.write("package.json", "{not json")
        problems = check_release(self.root, "v1.4.0")
        self.assertTrue(any(problem.startswith("package.json: cannot read") for problem in problems))

    def test_prerelease_and_poetry_version(self) -> None:
        self.write("pyproject.toml", '[tool.poetry]\nname = "demo"\nversion = "1.4.0-rc.1"\n')
        self.write("package.json", '{"name": "demo", "version": "1.4.0-rc.1"}\n')
        self.write("CHANGELOG.md", "## 1.4.0-rc.1\n\n- 预发布\n")
        self.assertEqual(check_release(self.root, "v1.4.0-rc.1"), [])


if __name__ == "__main__":
    raise SystemExit(main())
~~~

## 工程思考

为什么一次列出全部问题，而不是遇到第一个就停？发布前通常要同时改几个文件，一次看清所有不一致能减少来回修改。tag 格式校验单独提前返回，是因为后续比较都依赖解析出的版本号，格式错了继续比较没有意义。

`read_pyproject_version` 返回空字符串表示文件存在但没有版本字段，返回 `None` 表示文件不存在，这两种情况在报告里要区分开：前者是清单缺字段，后者是项目不用这个清单。`CHANGELOG` 标题匹配接受 `## [1.4.0]` 与 `## 1.4.0`，并用 `(?:\s|$)` 防止 `1.4.0-rc.1` 误匹配 `1.4.0`；同时支持预发布版本号。

发布流程里可以把它放在打 tag 之前：先运行测试，再运行 `python check_release.py --tag v1.4.0`，通过后再 `git tag` 和推送。CI 中可在 tag push 事件里运行，或在 `workflow_dispatch` 手动触发时传入 tag；如果版本号来自 `github.ref_name`，脚本能直接识别 `v` 前缀。

## 升级方向

可以增加更多清单类型（如 `Cargo.toml`、`setup.cfg`、`version.txt`）或从 `pyproject.toml` 的 `[tool.semantic_release]` 读取规则；也可以校验 tag 是否指向 `main` 分支的提交、CHANGELOG 日期是否为当天、发布说明是否为空。团队使用自动化发布工具时，这个脚本仍可作为发布前的最后一道独立检查。

## 参考资料

- [Python tomllib](https://docs.python.org/3/library/tomllib.html)
- [Semantic Versioning 2.0.0](https://semver.org/)
- [Keep a Changelog](https://keepachangelog.com/)
