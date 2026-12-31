---
title: "生成文件别手动改：用脚本和 CI 检查生成结果是否漂移"
date: 2026-11-07
category: automation
tags: [automation, ci, generated-files, python, github-actions]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "开源项目维护工具箱"
---

# 生成文件别手动改：用脚本和 CI 检查生成结果是否漂移

> 补档说明：本文归档日期为 2026-11-07；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

很多仓库里既有手写源文件，也有从源文件生成的文件：静态站点把 `index.html` 内嵌进 Cloudflare Worker 的 `worker.js`，项目把配置生成部署清单，文档把数据生成表格。生成文件通常需要提交进仓库，部署或发布流程才能直接使用。

问题出在“提交进仓库”之后：有人改了源文件却忘了重新生成，或者直接手改生成文件。代码评审时两份文件都很长，差异不容易看出来；直到部署后发现线上还是旧页面，或者生成结果和源文件不一致，才发现漂移。手动维护两份内容迟早会分叉，靠“记得同步”不是工程方案。

## 核心原理

把生成文件当作构建产物对待，遵循三个约束：

1. **单一数据源**：只有源文件是权威内容，生成文件顶部注明“由脚本生成，不要手改”。
2. **生成过程确定性**：同一个输入永远得到完全相同的输出，不写入时间戳、随机数或依赖本机路径；换行统一为 LF。
3. **CI 只检查不修改**：本地用 `--write` 更新生成文件，CI 用 `--check` 比较期望输出与仓库里的文件，不一致就失败并提示重新生成。

比较时要注意转义。把 HTML 嵌进 JavaScript 有两种常见写法：模板字面量（反引号）和 JSON 字符串。模板字面量遇到源码里的反引号或 `${...}` 会被当作插值解析，轻则内容被替换，重则整个脚本语法错误。示例里的生成器使用 `json.dumps` 生成双引号字符串，再额外转义 `U+2028` 与 `U+2029`，避免源码中的特殊字符破坏生成结果。

检查失败时打印统一差异（unified diff）的前几行，比只报“文件不一致”更容易定位是源文件变了还是有人手改了生成文件。

## 完整可运行代码

保存为 `sync_generated.py`。要求 Python 3.11 或更高版本，只使用标准库，无需安装第三方包。目录里需要有源文件 `index.html`，脚本会生成并校验 `worker.js`。

~~~bash
python sync_generated.py --check
python sync_generated.py --write
python -m unittest -v sync_generated
~~~

`--check` 在生成文件过期时返回退出码 1，源文件缺失或读取失败返回退出码 2，全部一致返回 0；`--write` 重新生成文件并返回 0。完整代码如下：

~~~python
from __future__ import annotations

import argparse
import difflib
import json
import sys
import tempfile
import unittest
from pathlib import Path

TEMPLATE = """// Generated from index.html by sync_generated.py; do not edit by hand.
const HTML = __HTML__;

export default {
  async fetch() {
    return new Response(HTML, { headers: { 'content-type': 'text/html; charset=utf-8' } });
  },
};
"""


def render_worker(source_html: str) -> str:
    encoded = json.dumps(source_html, ensure_ascii=False)
    encoded = encoded.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return TEMPLATE.replace("__HTML__", encoded)


def expected_outputs(root: Path) -> dict[Path, str]:
    source = root / "index.html"
    if not source.is_file():
        raise FileNotFoundError(f"missing source file: {source}")
    return {root / "worker.js": render_worker(source.read_text(encoding="utf-8"))}


def check_repository(root: Path) -> list[str]:
    problems: list[str] = []
    for target, expected in expected_outputs(root).items():
        actual = target.read_text(encoding="utf-8") if target.exists() else ""
        if actual != expected:
            diff = "".join(difflib.unified_diff(
                actual.splitlines(keepends=True),
                expected.splitlines(keepends=True),
                fromfile=f"{target.name} (current)",
                tofile=f"{target.name} (expected)",
                n=1,
            ))
            preview = "\n".join(diff.splitlines()[:6])
            problems.append(f"{target}: generated file is out of date\n{preview}")
    return problems


def write_outputs(root: Path) -> list[Path]:
    written: list[Path] = []
    for target, expected in expected_outputs(root).items():
        target.write_text(expected, encoding="utf-8", newline="\n")
        written.append(target)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Keep generated files in sync with their source.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="fail when a generated file is stale")
    mode.add_argument("--write", action="store_true", help="regenerate the generated files")
    parser.add_argument("root", nargs="?", type=Path, default=Path("."))
    args = parser.parse_args(argv)
    try:
        if args.write:
            for target in write_outputs(args.root):
                print(f"wrote {target}")
            return 0
        problems = check_repository(args.root)
    except (OSError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if problems:
        print("\n".join(problems))
        print("run: python sync_generated.py --write")
        return 1
    print("generated files are in sync")
    return 0


class SyncGeneratedTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "index.html").write_text("<!DOCTYPE html>\n<h1>Hi</h1>\n", encoding="utf-8")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_write_then_check_passes(self) -> None:
        self.assertEqual(write_outputs(self.root), [self.root / "worker.js"])
        self.assertEqual(check_repository(self.root), [])
        self.assertEqual(main(["--check", str(self.root)]), 0)

    def test_stale_generated_file_is_reported(self) -> None:
        write_outputs(self.root)
        (self.root / "index.html").write_text("<!DOCTYPE html>\n<h1>Changed</h1>\n", encoding="utf-8")
        problems = check_repository(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("worker.js", problems[0])
        self.assertEqual(main(["--check", str(self.root)]), 1)

    def test_missing_generated_file_is_reported(self) -> None:
        problems = check_repository(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("out of date", problems[0])

    def test_special_characters_are_escaped(self) -> None:
        html = 'a "quote" \\ backtick ` and ${expr} and 中文 🚀\nline2'
        rendered = render_worker(html)
        start = rendered.index("const HTML = ") + len("const HTML = ")
        end = rendered.index(";\n\nexport default")
        self.assertEqual(json.loads(rendered[start:end]), html)

    def test_missing_source_returns_error_code(self) -> None:
        (self.root / "index.html").unlink()
        self.assertEqual(main(["--check", str(self.root)]), 2)


if __name__ == "__main__":
    raise SystemExit(main())
~~~

## 工程思考

示例有意把生成逻辑写成纯函数：`render_worker` 只依赖输入字符串，不读取环境变量或当前时间，因此本地和 CI 能得到相同结果。测试覆盖了“生成后一致”“源文件改动后检测漂移”“生成文件缺失”“特殊字符转义”和“源文件缺失返回 2”五条路径，正是这类守门脚本最容易出错的地方。

生成文件应该提交进仓库，而不是放进 `.gitignore`：部署平台或使用者往往直接读取仓库里的文件，不运行生成脚本。检查失败时的提示要给出明确命令（`python sync_generated.py --write`），而不是只抛一句“不一致”。在 GitHub Actions 中，把 `python sync_generated.py --check` 放在测试之前，可以在几秒内拦截漂移，不必等完整构建。

脚本不会自动修改工作区，也不会在 CI 里提交修复：CI 负责发现和提示，重新生成与提交由开发者完成，避免流水线悄悄改写仓库内容。

## 升级方向

多个生成文件时，可以在脚本里维护一张“源文件 → 生成文件”的映射表，或者读取配置文件；生成结果很多时，可以只比较哈希，但可读的 diff 对排查更有帮助。也可以把 `--check` 接入 pre-commit 钩子，在提交前提醒；或在 Pull Request 中自动评论差异。无论采用哪种方式，都应保留“CI 只检查、不自动提交”的边界。

## 参考资料

- [Python json](https://docs.python.org/3/library/json.html)
- [Python difflib](https://docs.python.org/3/library/difflib.html)
- [Python argparse](https://docs.python.org/3/library/argparse.html)
- [Python pathlib](https://docs.python.org/3/library/pathlib.html)
