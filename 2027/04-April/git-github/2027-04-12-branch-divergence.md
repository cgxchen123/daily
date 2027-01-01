---
title: "分支领先还是落后：解析 git rev-list --left-right --count"
date: 2027-04-12
category: git-github
tags: [git, branch, rev-list, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 分支领先还是落后：解析 git rev-list --left-right --count

## 真实痛点

同步脚本或 CI 想判断「当前分支相对 main 是领先、落后还是分叉」，然后决定是否 rebase、是否允许合并。`git status` 的提示会随分支配置变化，不可靠；`git rev-list --left-right --count main...HEAD` 给出两个数字：左边是 main 独有的提交数（你落后多少），右边是 HEAD 独有的提交数（你领先多少）。解析这两个数就能分类：`0 0` 同步、`N 0` 领先、`0 N` 落后、`N M` 分叉。再用 `git log --left-right --oneline main...HEAD` 可以列出两边各自的提交。

## 核心原理

- **`parse_divergence(text)`**：把 `--count` 的输出（制表符或空格分隔的两个整数）解析成 `(ahead, behind)`；数量不是 2、不是整数或为负都抛 `ValueError`。
- **`classify(text)`**：`0 0` → `up-to-date`；`>0, 0` → `ahead`；`0, >0` → `behind`；都大于 0 → `diverged`。
- **`parse_left_right_log(text)`**：解析 `git log --left-right --oneline main...HEAD` 的输出——`< ` 开头的行属于左边（main 独有），`> ` 开头的行属于右边（HEAD 独有），返回 `{"left": [...], "right": [...]}`；其他行忽略。
- 注意 `--left-right --count A...B` 的第一个数是 A 侧（`<`）独有，第二个是 B 侧（`>`）独有；当调用为 `main...HEAD` 时第一个数就是「落后」、第二个是「领先」。

## 完整可运行代码

保存为 `branch_divergence.py`，要求 Python 3.11+，只使用标准库。测试覆盖制表符与空格分隔、非法输入（空、单数、三个数、非数字、负数）、四种分类、分类非法输入抛错、左右日志解析、忽略其他行、大数字、空日志。

~~~bash
python -m unittest -v branch_divergence
~~~

完整代码如下：

~~~python
"""解析 git rev-list --left-right --count 输出：分支领先/落后与分叉判断。"""


def parse_divergence(text):
    parts = text.split()
    if len(parts) != 2:
        raise ValueError(f"expected two counts, got {text!r}")
    try:
        ahead, behind = int(parts[0]), int(parts[1])
    except ValueError as error:
        raise ValueError(f"invalid counts in {text!r}") from error
    if ahead < 0 or behind < 0:
        raise ValueError("counts must be non-negative")
    return ahead, behind


def classify(text):
    ahead, behind = parse_divergence(text)
    if ahead == 0 and behind == 0:
        return "up-to-date"
    if ahead > 0 and behind == 0:
        return "ahead"
    if ahead == 0 and behind > 0:
        return "behind"
    return "diverged"


def parse_left_right_log(text):
    left, right = [], []
    for line in text.splitlines():
        if line.startswith("< "):
            left.append(line[2:].strip())
        elif line.startswith("> "):
            right.append(line[2:].strip())
    return {"left": left, "right": right}


if __name__ == "__main__":
    import unittest

    class BranchDivergenceTest(unittest.TestCase):
        def test_parse_counts_with_tab(self):
            self.assertEqual(parse_divergence("3\t5\n"), (3, 5))

        def test_parse_counts_with_space(self):
            self.assertEqual(parse_divergence("0 0"), (0, 0))

        def test_invalid_counts_raise(self):
            for bad in ("", "3", "1 2 3", "a b", "-1 2"):
                with self.assertRaises(ValueError):
                    parse_divergence(bad)

        def test_classify_up_to_date(self):
            self.assertEqual(classify("0 0"), "up-to-date")

        def test_classify_ahead(self):
            self.assertEqual(classify("2 0"), "ahead")

        def test_classify_behind(self):
            self.assertEqual(classify("0 2"), "behind")

        def test_classify_diverged(self):
            self.assertEqual(classify("1 1"), "diverged")

        def test_classify_invalid_raises(self):
            with self.assertRaises(ValueError):
                classify("oops")

        def test_parse_left_right_log(self):
            text = "< abc123 fix bug\n> def456 add feature\n> ghi789 docs\n"
            result = parse_left_right_log(text)
            self.assertEqual(result["left"], ["abc123 fix bug"])
            self.assertEqual(result["right"], ["def456 add feature", "ghi789 docs"])

        def test_left_right_log_ignores_other_lines(self):
            text = "\n< a one\nnot a commit line\n> b two\n"
            result = parse_left_right_log(text)
            self.assertEqual(result, {"left": ["a one"], "right": ["b two"]})

        def test_large_ahead(self):
            self.assertEqual(classify("10 0"), "ahead")

        def test_empty_log(self):
            self.assertEqual(parse_left_right_log(""), {"left": [], "right": []})

    unittest.main()
~~~

## 工程思考

Git 2.5+ 支持 `git rev-list --left-right --count @{upstream}...HEAD` 直接和上游分支比较；`git status -sb` 的输出 `## main...origin/main [ahead 1, behind 2]` 也是同样的信息但格式因版本和语言而异，解析 `rev-list` 更稳。`...`（三点）表示对称差——两边各自独有的提交；`..`（两点）表示「右边有而左边没有」，只给一个数。写自动化脚本时别搞混方向：`main...HEAD` 与 `HEAD...main` 的左右正好相反。

「落后」不一定是坏事：如果分支只需要快进合并，`behind` 时可以直接 merge；`diverged` 时如果要求线性历史就需要 rebase（记得先 fetch）。CI 里常见用法：检查 PR 分支是否落后 main 超过阈值、提醒作者同步；或者合并前确认 `ahead > 0` 且没有冲突。

## 升级方向

可以加与上游分支比较的封装、解析 `git status -sb` 的 `[ahead N, behind M]`、检查分叉是否可快进合并、解析 `git merge-base --is-ancestor` 退出码，以及结合 PR API 的分支状态。

## 参考资料

- [git-rev-list(1) Manual Page](https://git-scm.com/docs/git-rev-list)
- [git-rev-parse(1) Manual Page: Specifying Revisions](https://git-scm.com/docs/git-rev-parse)
- [git-log(1) Manual Page](https://git-scm.com/docs/git-log)
- [Pro Git: Remote Branches](https://git-scm.com/book/en/v2/Git-Branching-Remote-Branches)
