---
title: "README 徽章别指向不存在的 workflow：徽章链接检查"
date: 2027-05-14
category: open-source
tags: [open-source, readme, badges, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# README 徽章别指向不存在的 workflow：徽章链接检查

## 真实痛点

README 顶部的状态徽章很常见：`![CI](https://github.com/owner/repo/actions/workflows/ci.yml/badge.svg)`。但 workflow 改名或删掉之后，徽章链接往往没人更新——点进去 404，或者永远显示「no status」。还有 `![](...)` 没有 alt 文本、同一个徽章贴了两遍、徽章用了 `http://` 等问题。写一个检查器：解析 README 里的图片语法，识别 GitHub Actions 与 shields.io 的 workflow 徽章，核对本地 `.github/workflows/` 下对应文件是否存在，并检查 alt 文本、重复与协议。

## 核心原理

- **`extract_badges(text)`**：用正则 `!\[(?P<alt>[^\]]*)\]\((?P<url>[^)\s]+)(?:\s+"[^"]*")?\)` 找出所有图片（包括 `[![alt](badge)](link)` 包在链接里的写法），返回 `{"alt", "url", "kind", "owner", "repo", "workflow"}`：
  - URL 匹配 `github.com/<owner>/<repo>/actions/workflows/<file>.yml/badge.svg` → `kind="workflow"`，提取 owner、repo、workflow 文件名；
  - 否则匹配 `img.shields.io/github/actions/workflow/status/<owner>/<repo>/<file>.yml`（允许 `?branch=...` 查询串）→ 同样归为 `workflow`；
  - 其它图片（静态 shields 徽章、截图）`kind="other"`，不参与 workflow 检查。
- **`check_readme_badges(text, workflow_dir=None, repo=None)`**：
  - `missing_alt`：alt 为空；
  - `duplicate_badge`：同一 URL 第二次及以后出现各报一条；
  - `insecure_badge`：URL 以 `http://` 开头；
  - `missing_workflow`：传入了 `workflow_dir` 且（`repo` 为 `None` 或徽章的 `owner/repo` 等于 `repo`）时，检查 `workflow_dir / <workflow>` 是否存在，不存在就报错；
  - 返回 `{"ok", "badges", "findings": [{"rule", "detail", "url"}]}`。

## 完整可运行代码

保存为 `readme_badge_check.py`，要求 Python 3.11+，只使用标准库。测试用 `tempfile` 创建临时 workflow 目录，覆盖静态徽章提取、GitHub 与 shields 两种 workflow 徽章解析、链接包裹的徽章、多个徽章、缺 alt 文本、重复徽章（多次出现报多条）、workflow 存在通过、缺失报错、不同仓库的徽章不检查、`repo=None` 时全部检查、`http://` 徽章告警、`https://` 通过、普通截图不算徽章、无图片的 README、带 title 的图片语法、带查询串的 shields 徽章、`.yaml` 扩展名，共 19 个用例。

~~~bash
python -m unittest -v readme_badge_check
~~~

完整代码如下：

~~~python
"""Check README badges for missing alt text, duplicates and dead workflow links."""

from __future__ import annotations

import re
from pathlib import Path

IMAGE_RE = re.compile(r"!\[(?P<alt>[^\]]*)\]\((?P<url>[^)\s]+)(?:\s+\"[^\"]*\")?\)")
WORKFLOW_BADGE_RE = re.compile(
    r"github\.com/([^/\s]+)/([^/\s]+)/actions/workflows/([^/\s?]+\.ya?ml)/badge\.svg"
)
SHIELDS_WORKFLOW_RE = re.compile(
    r"img\.shields\.io/github/actions/workflow/status/([^/\s]+)/([^/\s]+)/([^/\s?]+\.ya?ml)"
)


def extract_badges(text: str) -> list[dict]:
    badges: list[dict] = []
    for match in IMAGE_RE.finditer(text):
        alt = match.group("alt").strip()
        url = match.group("url").strip()
        entry: dict = {
            "alt": alt,
            "url": url,
            "kind": "other",
            "owner": None,
            "repo": None,
            "workflow": None,
        }
        workflow_match = WORKFLOW_BADGE_RE.search(url)
        if workflow_match is None:
            workflow_match = SHIELDS_WORKFLOW_RE.search(url)
        if workflow_match is not None:
            entry.update(
                kind="workflow",
                owner=workflow_match.group(1),
                repo=workflow_match.group(2),
                workflow=workflow_match.group(3),
            )
        badges.append(entry)
    return badges


def check_readme_badges(text: str, workflow_dir=None, repo: str | None = None) -> dict:
    badges = extract_badges(text)
    findings: list[dict] = []
    seen: set[str] = set()
    workflow_root = Path(workflow_dir) if workflow_dir is not None else None
    for badge in badges:
        url = badge["url"]
        if not badge["alt"]:
            findings.append({"rule": "missing_alt", "detail": "badge image has no alt text", "url": url})
        if url in seen:
            findings.append({"rule": "duplicate_badge", "detail": "badge url appears more than once", "url": url})
        seen.add(url)
        if url.startswith("http://"):
            findings.append(
                {"rule": "insecure_badge", "detail": "badge uses http:// instead of https://", "url": url}
            )
        if badge["kind"] == "workflow" and workflow_root is not None:
            full_name = f"{badge['owner']}/{badge['repo']}"
            if repo is None or full_name == repo:
                if not (workflow_root / badge["workflow"]).is_file():
                    findings.append(
                        {
                            "rule": "missing_workflow",
                            "detail": f"workflow file not found: {badge['workflow']}",
                            "url": url,
                        }
                    )
    return {"ok": not findings, "badges": badges, "findings": findings}


if __name__ == "__main__":
    import tempfile
    import unittest

    CI_BADGE = "https://github.com/octo/demo/actions/workflows/ci.yml/badge.svg"
    SHIELDS_BADGE = "https://img.shields.io/github/actions/workflow/status/octo/demo/test.yml?branch=main"
    STATIC_BADGE = "https://img.shields.io/badge/python-3.11-blue.svg"

    class ReadmeBadgeCheckTests(unittest.TestCase):
        def make_workflows(self, *names):
            temp = tempfile.TemporaryDirectory()
            self.addCleanup(temp.cleanup)
            root = Path(temp.name) / "workflows"
            root.mkdir()
            for name in names:
                (root / name).write_text("name: ci\n", encoding="utf-8")
            return root

        def test_extract_single_static_badge(self):
            badges = extract_badges(f"![python]({STATIC_BADGE})")
            self.assertEqual(len(badges), 1)
            self.assertEqual(badges[0]["kind"], "other")
            self.assertEqual(badges[0]["alt"], "python")

        def test_extract_github_workflow_badge(self):
            badges = extract_badges(f"![CI]({CI_BADGE})")
            self.assertEqual(badges[0]["kind"], "workflow")
            self.assertEqual(badges[0]["owner"], "octo")
            self.assertEqual(badges[0]["repo"], "demo")
            self.assertEqual(badges[0]["workflow"], "ci.yml")

        def test_extract_shields_workflow_badge(self):
            badges = extract_badges(f"![tests]({SHIELDS_BADGE})")
            self.assertEqual(badges[0]["kind"], "workflow")
            self.assertEqual(badges[0]["workflow"], "test.yml")

        def test_extract_badge_with_link_wrapper(self):
            text = f"[![CI]({CI_BADGE})](https://github.com/octo/demo/actions)"
            badges = extract_badges(text)
            self.assertEqual(len(badges), 1)
            self.assertEqual(badges[0]["url"], CI_BADGE)

        def test_extract_multiple_badges(self):
            text = f"![a]({STATIC_BADGE}) ![b]({CI_BADGE})"
            self.assertEqual(len(extract_badges(text)), 2)

        def test_missing_alt_text(self):
            result = check_readme_badges(f"![]({STATIC_BADGE})")
            self.assertFalse(result["ok"])
            self.assertEqual(result["findings"][0]["rule"], "missing_alt")

        def test_duplicate_badge(self):
            text = f"![a]({STATIC_BADGE}) ![b]({STATIC_BADGE})"
            result = check_readme_badges(text)
            rules = [finding["rule"] for finding in result["findings"]]
            self.assertIn("duplicate_badge", rules)

        def test_existing_workflow_passes(self):
            root = self.make_workflows("ci.yml")
            result = check_readme_badges(f"![CI]({CI_BADGE})", workflow_dir=root, repo="octo/demo")
            self.assertTrue(result["ok"], result["findings"])

        def test_missing_workflow_reported(self):
            root = self.make_workflows("other.yml")
            result = check_readme_badges(f"![CI]({CI_BADGE})", workflow_dir=root, repo="octo/demo")
            self.assertFalse(result["ok"])
            self.assertEqual(result["findings"][0]["rule"], "missing_workflow")
            self.assertIn("ci.yml", result["findings"][0]["detail"])

        def test_foreign_repo_badge_not_checked(self):
            root = self.make_workflows()
            result = check_readme_badges(f"![CI]({CI_BADGE})", workflow_dir=root, repo="other/project")
            self.assertTrue(result["ok"], result["findings"])

        def test_all_badges_checked_without_repo_filter(self):
            root = self.make_workflows()
            result = check_readme_badges(f"![CI]({CI_BADGE})", workflow_dir=root)
            self.assertEqual(result["findings"][0]["rule"], "missing_workflow")

        def test_insecure_http_badge(self):
            result = check_readme_badges("![a](http://img.shields.io/badge/x-y-red.svg)")
            self.assertEqual(result["findings"][0]["rule"], "insecure_badge")

        def test_https_badge_passes(self):
            result = check_readme_badges(f"![a]({STATIC_BADGE})")
            self.assertTrue(result["ok"])

        def test_non_badge_image_is_ignored_for_workflow_check(self):
            root = self.make_workflows()
            result = check_readme_badges("![screenshot](docs/screenshot.png)", workflow_dir=root, repo="octo/demo")
            self.assertTrue(result["ok"])
            self.assertEqual(result["badges"][0]["kind"], "other")

        def test_no_images_in_readme(self):
            result = check_readme_badges("# Title\n\nJust text.\n")
            self.assertTrue(result["ok"])
            self.assertEqual(result["badges"], [])

        def test_image_with_title_is_extracted(self):
            badges = extract_badges(f'![python]({STATIC_BADGE} "Python 3.11")')
            self.assertEqual(len(badges), 1)
            self.assertEqual(badges[0]["url"], STATIC_BADGE)

        def test_workflow_with_query_string(self):
            root = self.make_workflows("test.yml")
            result = check_readme_badges(f"![tests]({SHIELDS_BADGE})", workflow_dir=root, repo="octo/demo")
            self.assertTrue(result["ok"], result["findings"])
            self.assertEqual(result["badges"][0]["workflow"], "test.yml")

        def test_multiple_duplicate_occurrences_reported(self):
            text = f"![a]({STATIC_BADGE}) ![b]({STATIC_BADGE}) ![c]({STATIC_BADGE})"
            result = check_readme_badges(text)
            duplicates = [f for f in result["findings"] if f["rule"] == "duplicate_badge"]
            self.assertEqual(len(duplicates), 2)

        def test_workflow_extension_yml_and_yaml(self):
            root = self.make_workflows("build.yaml")
            badge = "https://github.com/octo/demo/actions/workflows/build.yaml/badge.svg"
            result = check_readme_badges(f"![build]({badge})", workflow_dir=root, repo="octo/demo")
            self.assertTrue(result["ok"], result["findings"])

    unittest.main()
~~~

## 工程思考

把 `check_readme_badges` 接进仓库巡检脚本：传入 `workflow_dir=repo/.github/workflows` 与 `repo="owner/name"`，就能在 CI 里挡住「workflow 改名忘了改徽章」。为什么只检查 `owner/repo` 匹配的徽章？README 里经常有别人项目的徽章或第三方服务徽章，本地没有对应文件很正常，不能误报。

`missing_alt` 关系到可访问性：屏幕阅读器依赖 alt 文本描述徽章含义，建议写成 `![CI status](...)` 而不是 `![](...)`。`duplicate_badge` 常见于复制粘贴徽章行时重复，去掉一个即可。这个检查只做静态文本分析，不发起网络请求——要确认徽章 URL 是否真的可访问，可以在发布流程里另加链接检查（参考 markdown 本地链接检查那篇）。

## 升级方向

可以支持更多徽章服务（codecov、coveralls）的 workflow 关联检查、检查 README 引用的截图文件是否存在、输出带行号的报告，以及把检查接入 pre-commit 钩子。

## 参考资料

- [GitHub Docs: Adding a workflow status badge](https://docs.github.com/en/actions/monitoring-and-troubleshooting-workflows/adding-a-workflow-status-badge)
- [GitHub Docs: About READMEs](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-readmes)
- [shields.io](https://shields.io/)
- [Python re — Regular expression operations](https://docs.python.org/3/library/re.html)
