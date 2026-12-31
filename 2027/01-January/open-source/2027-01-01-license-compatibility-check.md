---
title: "引入依赖前先查许可证兼容性：用规则矩阵挡住 GPL/AGPL 混入宽松项目"
date: 2027-01-01
category: open-source
tags: [open-source, license, compliance, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 引入依赖前先查许可证兼容性：用规则矩阵挡住 GPL/AGPL 混入宽松项目

## 真实痛点

项目用 MIT 许可证发布，某天引入了一个看着很普通的库，后来才发现它是 GPL-3.0；或者用 AGPL 的组件搭了对外服务，以为“我没分发就没事”。许可证冲突不会让代码报错，等到社区提醒或法务审查才爆出来，往往已经很难替换。依赖一多，靠人记住每个包是什么许可证不现实。

在引入前把依赖清单按许可证家族过一遍，给出 `ok`、`review`、`incompatible` 三档提示，就能把明显冲突挡在 PR 阶段。

## 核心原理

- **三档许可证家族**：宽松（MIT、BSD-2-Clause、BSD-3-Clause、ISC、0BSD、Apache-2.0）几乎没有使用限制；弱著佐权（LGPL-2.1、LGPL-3.0、MPL-2.0、EPL-2.0）要求被修改的库本身继续开源，但可以按链接方式或文件级隔离；强著佐权（GPL-2.0、GPL-3.0、AGPL-3.0）会要求整个衍生作品按同一许可证发布，AGPL 连网络服务也要开源。
- **`normalize_spdx()`**：把大小写和常见别名（`mit`、`gpl-3.0`、`apache2`）统一到标准 SPDX 标识符；不在别名表里的原样返回，交给后面的 `unknown` 分支处理。
- **`classify()`**：按集合判断属于哪一档，未知返回 `unknown`。
- **`check_dependency(project_license, dep_license)`** 返回 `(status, reason)`：
  - 依赖或项目许可证未知 → `review`，需要人工核对；
  - 宽松依赖 → 任何项目都 `ok`，唯一例外是 Apache-2.0 依赖进 GPL-2.0-only 项目（专利条款与 GPL-2.0 不兼容）；
  - 弱著佐权依赖 → 进强著佐权项目 `ok`；进宽松或弱著佐权项目 `review`，提示动态链接或文件级隔离条件；
  - 强著佐权依赖 → GPL-2.0-only 只能进 GPL-2.0-only；AGPL-3.0-only 只能进 AGPL-3.0-only；GPL-3.0-only 可以进 GPL-3.0-only 与 AGPL-3.0-only；其余都是 `incompatible`。
- **`audit(project_license, dependencies)`**：接收 `Dependency(name, license)` 列表，返回 `ok`、`review`、`incompatible` 三组，每组带依赖名、规范化后的许可证和原因。

## 完整可运行代码

保存为 `license_compat.py`，要求 Python 3.11+，只使用标准库。测试覆盖 SPDX 别名规范化、家族分类、宽松依赖通行、弱著佐权需复核、强著佐权不兼容、GPL-2.0 与 GPL-3.0 互不兼容、AGPL 的边界、Apache-2.0 与 GPL-2.0 的冲突、未知许可证复核和三组审计汇总。

~~~bash
python -m unittest -v license_compat
~~~

完整代码如下：

~~~python
"""依赖许可证兼容性检查：工程提示，不构成法律意见。"""

from dataclasses import dataclass

PERMISSIVE = frozenset({"MIT", "BSD-2-Clause", "BSD-3-Clause", "ISC", "0BSD"})
WEAK_COPYLEFT = frozenset({"LGPL-2.1-only", "LGPL-3.0-only", "MPL-2.0", "EPL-2.0"})
STRONG_COPYLEFT = frozenset({"GPL-2.0-only", "GPL-3.0-only", "AGPL-3.0-only"})

ALIASES = {
    "mit": "MIT",
    "bsd-2-clause": "BSD-2-Clause",
    "bsd-3-clause": "BSD-3-Clause",
    "isc": "ISC",
    "0bsd": "0BSD",
    "apache-2.0": "Apache-2.0",
    "apache2": "Apache-2.0",
    "lgpl-2.1": "LGPL-2.1-only",
    "lgpl-3.0": "LGPL-3.0-only",
    "mpl-2.0": "MPL-2.0",
    "epl-2.0": "EPL-2.0",
    "gpl-2.0": "GPL-2.0-only",
    "gpl-3.0": "GPL-3.0-only",
    "agpl-3.0": "AGPL-3.0-only",
}


def normalize_spdx(value: str) -> str:
    cleaned = value.strip()
    return ALIASES.get(cleaned.lower(), cleaned)


def classify(license_id: str) -> str:
    lid = normalize_spdx(license_id)
    if lid == "Apache-2.0" or lid in PERMISSIVE:
        return "permissive"
    if lid in WEAK_COPYLEFT:
        return "weak-copyleft"
    if lid in STRONG_COPYLEFT:
        return "strong-copyleft"
    return "unknown"


def check_dependency(project_license: str, dep_license: str) -> tuple[str, str]:
    project = normalize_spdx(project_license)
    dep = normalize_spdx(dep_license)
    dep_kind = classify(dep)
    project_kind = classify(project)

    if dep_kind == "unknown":
        return "review", f"依赖许可证 {dep} 不在规则表内，需要人工核对"
    if project_kind == "unknown":
        return "review", f"项目许可证 {project} 不在规则表内，需要人工核对"
    if dep_kind == "permissive":
        if dep == "Apache-2.0" and project == "GPL-2.0-only":
            return "incompatible", "Apache-2.0 与 GPL-2.0-only 不兼容，可评估升级到 GPL-3.0-only"
        return "ok", f"宽松许可证 {dep} 可用于 {project} 项目"
    if dep_kind == "weak-copyleft":
        if project_kind == "strong-copyleft":
            return "ok", f"{dep} 可并入 {project} 项目"
        return "review", f"{dep} 用于 {project} 项目需满足弱著佐权条件（动态链接或文件级隔离）"
    if dep == "AGPL-3.0-only":
        if project == "AGPL-3.0-only":
            return "ok", "同为 AGPL-3.0-only"
        return "incompatible", f"AGPL-3.0-only 不能用于 {project} 项目，网络服务也需开源"
    if dep == "GPL-2.0-only":
        if project == "GPL-2.0-only":
            return "ok", "同为 GPL-2.0-only"
        return "incompatible", f"GPL-2.0-only 与 {project} 不兼容"
    if project in ("GPL-3.0-only", "AGPL-3.0-only"):
        return "ok", f"{dep} 可用于 {project} 项目"
    return "incompatible", f"{dep} 会要求 {project} 项目整体以 GPL 系列发布"


@dataclass(frozen=True)
class Dependency:
    name: str
    license: str


def audit(project_license: str, dependencies) -> dict:
    report = {"ok": [], "review": [], "incompatible": []}
    for dep in dependencies:
        status, reason = check_dependency(project_license, dep.license)
        report[status].append(
            {"name": dep.name, "license": normalize_spdx(dep.license), "reason": reason}
        )
    return report


if __name__ == "__main__":
    import unittest

    class LicenseCompatTest(unittest.TestCase):
        def test_normalize_spdx_aliases(self):
            self.assertEqual(normalize_spdx("mit"), "MIT")
            self.assertEqual(normalize_spdx(" gpl-3.0 "), "GPL-3.0-only")
            self.assertEqual(normalize_spdx("BSD-3-Clause"), "BSD-3-Clause")

        def test_classify_families(self):
            self.assertEqual(classify("MIT"), "permissive")
            self.assertEqual(classify("Apache-2.0"), "permissive")
            self.assertEqual(classify("MPL-2.0"), "weak-copyleft")
            self.assertEqual(classify("GPL-3.0-only"), "strong-copyleft")
            self.assertEqual(classify("WTFPL"), "unknown")

        def test_permissive_dependency_ok_for_any_project(self):
            self.assertEqual(check_dependency("MIT", "MIT")[0], "ok")
            self.assertEqual(check_dependency("GPL-3.0-only", "MIT")[0], "ok")
            self.assertEqual(check_dependency("AGPL-3.0-only", "ISC")[0], "ok")

        def test_weak_copyleft_in_permissive_project_needs_review(self):
            self.assertEqual(check_dependency("MIT", "LGPL-3.0-only")[0], "review")
            self.assertEqual(check_dependency("MIT", "MPL-2.0")[0], "review")
            self.assertEqual(check_dependency("GPL-3.0-only", "MPL-2.0")[0], "ok")

        def test_strong_copyleft_in_permissive_project_incompatible(self):
            self.assertEqual(check_dependency("MIT", "GPL-3.0-only")[0], "incompatible")
            self.assertEqual(check_dependency("Apache-2.0", "GPL-2.0-only")[0], "incompatible")

        def test_gpl2_and_gpl3_are_not_compatible(self):
            self.assertEqual(check_dependency("GPL-3.0-only", "GPL-2.0-only")[0], "incompatible")
            self.assertEqual(check_dependency("GPL-2.0-only", "GPL-3.0-only")[0], "incompatible")

        def test_agpl_requires_agpl_project(self):
            self.assertEqual(check_dependency("GPL-3.0-only", "AGPL-3.0-only")[0], "incompatible")
            self.assertEqual(check_dependency("AGPL-3.0-only", "AGPL-3.0-only")[0], "ok")

        def test_apache2_only_blocked_by_gpl2(self):
            self.assertEqual(check_dependency("GPL-2.0-only", "Apache-2.0")[0], "incompatible")
            self.assertEqual(check_dependency("GPL-3.0-only", "Apache-2.0")[0], "ok")
            self.assertEqual(check_dependency("MIT", "Apache-2.0")[0], "ok")

        def test_unknown_license_needs_review(self):
            self.assertEqual(check_dependency("MIT", "Custom-EULA")[0], "review")
            self.assertEqual(check_dependency("Custom", "MIT")[0], "review")

        def test_audit_groups_dependencies(self):
            report = audit(
                "MIT",
                [
                    Dependency("requests", "Apache-2.0"),
                    Dependency("rich", "mit"),
                    Dependency("some-mpl", "MPL-2.0"),
                    Dependency("some-gpl", "gpl-3.0"),
                ],
            )
            self.assertEqual(
                [item["name"] for item in report["ok"]], ["requests", "rich"]
            )
            self.assertEqual(
                [item["name"] for item in report["review"]], ["some-mpl"]
            )
            self.assertEqual(
                [item["name"] for item in report["incompatible"]], ["some-gpl"]
            )
            self.assertEqual(report["incompatible"][0]["license"], "GPL-3.0-only")

    unittest.main()
~~~

## 工程思考

这不是法律意见。规则矩阵是工程初筛，帮你在引入依赖前发现明显冲突；`review` 不等于可以放心用，只是需要人（必要时法务）看许可证原文。最终判断以官方许可证文本和 SPDX 标识为准。

实际使用时，先拿到依赖清单里每个包的许可证字段：Python 可以用 `pip-licenses --format=json`，Node 可以读 `package-lock.json` 或 `license-checker` 的输出，再转成 `Dependency` 列表喂给 `audit()`。把这一步接到依赖升级的 PR 检查里，`incompatible` 直接挡掉，`review` 要求 PR 里写明结论，比事后补救便宜得多。

几个容易踩的点：SPDX 表达式 `MIT OR Apache-2.0`、`GPL-3.0-or-later` 这类复合写法需要解析，简化版只处理单一标识符，遇到就落进 `review`；LGPL 的义务取决于链接方式，动态链接和静态链接差别很大，Python 纯 Python 依赖通常被当作链接进同一进程，要更谨慎；AGPL 的触发条件是“通过网络提供服务”，SaaS 场景不能按“没分发”来豁免。

## 升级方向

可以解析 SPDX 表达式（`AND`、`OR`、`WITH` 例外条款）、直接读取 `pip-licenses` 或 SBOM 输出、区分动态链接与静态链接、核对 `LICENSE` 文件文本哈希与 SPDX 标识是否一致，以及把审计结果生成 Markdown 表格贴到 PR 评论里。

## 参考资料

- [SPDX License List](https://spdx.org/licenses/)
- [SPDX Specification](https://spdx.github.io/spdx-spec/)
- [GNU License List and Compatibility](https://www.gnu.org/licenses/license-list.html)
- [Choose a License](https://choosealicense.com/)
