import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_repository as cr


class FrontmatterTests(unittest.TestCase):
    def test_parse_frontmatter_reads_keys(self):
        text = "---\ntitle: Demo\ndate: 2027-01-01\ncategory: python\n---\nbody\n"
        data = cr.parse_frontmatter(text)
        self.assertEqual(data["title"], "Demo")
        self.assertEqual(data["date"], "2027-01-01")
        self.assertEqual(data["category"], "python")

    def test_parse_frontmatter_missing_block_returns_none(self):
        self.assertIsNone(cr.parse_frontmatter("# no frontmatter\n"))


class TextHelperTests(unittest.TestCase):
    def test_strip_code_removes_fences_and_inline_code(self):
        text = "```python\nprint('x')\n```\nuse `code` here\n"
        cleaned = cr.strip_code(text)
        self.assertNotIn("print", cleaned)
        self.assertNotIn("code", cleaned)

    def test_local_links_skips_external_and_anchors(self):
        text = "[a](https://example.com) [b](mailto:x@example.com) [c](#part) [d](docs/a.md)\n"
        self.assertEqual(cr.local_links(text), ["docs/a.md"])


class RoadmapTests(unittest.TestCase):
    def test_check_roadmap_matches(self):
        roadmap = "- 2 篇文章，覆盖 2026-01-01 至 2026-01-02 共 2 个自然日"
        errors = cr.check_roadmap(roadmap, 2, [date(2026, 1, 1), date(2026, 1, 2)])
        self.assertEqual(errors, [])

    def test_check_roadmap_wrong_count(self):
        roadmap = "- 3 篇文章，覆盖 2026-01-01 至 2026-01-02 共 2 个自然日"
        errors = cr.check_roadmap(roadmap, 2, [date(2026, 1, 1), date(2026, 1, 2)])
        self.assertTrue(any("article count" in error for error in errors))

    def test_check_roadmap_wrong_range(self):
        roadmap = "- 2 篇文章，覆盖 2026-01-01 至 2026-01-03 共 2 个自然日"
        errors = cr.check_roadmap(roadmap, 2, [date(2026, 1, 1), date(2026, 1, 2)])
        self.assertTrue(any("date range" in error for error in errors))

    def test_check_roadmap_wrong_natural_days(self):
        roadmap = "- 2 篇文章，覆盖 2026-01-01 至 2026-01-02 共 3 个自然日"
        errors = cr.check_roadmap(roadmap, 2, [date(2026, 1, 1), date(2026, 1, 2)])
        self.assertTrue(any("natural day count" in error for error in errors))


class FrontmatterFieldTests(unittest.TestCase):
    def make_frontmatter(self, **overrides):
        data = {
            "difficulty": "intermediate",
            "reading_time": "8",
            "python_version": '"3.11+"',
            "tags": '["python"]',
            "dependencies": "[]",
            "series": "null",
        }
        data.update(overrides)
        return data

    def test_valid_fields_pass(self):
        self.assertEqual(cr.check_frontmatter_fields("a.md", self.make_frontmatter()), [])

    def test_unknown_difficulty_reported(self):
        errors = cr.check_frontmatter_fields("a.md", self.make_frontmatter(difficulty="expert"))
        self.assertEqual(len(errors), 1)
        self.assertIn("difficulty must be one of", errors[0])

    def test_reading_time_without_number_reported(self):
        errors = cr.check_frontmatter_fields("a.md", self.make_frontmatter(reading_time="short"))
        self.assertEqual(len(errors), 1)
        self.assertIn("reading_time must start with a number", errors[0])

    def test_invalid_python_version_reported(self):
        errors = cr.check_frontmatter_fields("a.md", self.make_frontmatter(python_version='"3"'))
        self.assertEqual(len(errors), 1)
        self.assertIn("python_version must look like 3.11+", errors[0])

    def test_tags_must_be_non_empty_list(self):
        for value in ("[]", "python"):
            errors = cr.check_frontmatter_fields("a.md", self.make_frontmatter(tags=value))
            self.assertEqual(errors, ["a.md: frontmatter tags must be a non-empty list"])

    def test_dependencies_must_be_list(self):
        errors = cr.check_frontmatter_fields("a.md", self.make_frontmatter(dependencies="none"))
        self.assertEqual(errors, ["a.md: frontmatter dependencies must be a list"])

    def test_series_must_be_null_or_quoted(self):
        self.assertEqual(
            cr.check_frontmatter_fields("a.md", self.make_frontmatter(series='"Daily-Tech-Share"')),
            [],
        )
        errors = cr.check_frontmatter_fields("a.md", self.make_frontmatter(series="Git 变更审查"))
        self.assertEqual(errors, ["a.md: frontmatter series must be null or a quoted string"])


class TitleHeadingTests(unittest.TestCase):
    def test_matching_heading_passes(self):
        text = '---\ntitle: "示例标题"\n---\n\n# 示例标题\n\n正文\n'
        self.assertEqual(cr.check_title_heading("a.md", "示例标题", text), [])

    def test_mismatched_heading_reported(self):
        text = '---\ntitle: "示例标题"\n---\n\n# 另一个标题\n\n正文\n'
        errors = cr.check_title_heading("a.md", "示例标题", text)
        self.assertEqual(errors, ["a.md: H1 heading does not match frontmatter title"])

    def test_missing_heading_reported(self):
        text = "---\ntitle: 示例标题\n---\n\n正文没有一级标题\n"
        errors = cr.check_title_heading("a.md", "示例标题", text)
        self.assertEqual(errors, ["a.md: missing H1 heading"])

    def test_quoted_title_matches_plain_heading(self):
        text = '---\ntitle: "示例标题"\n---\n\n# 示例标题\n\n正文\n'
        self.assertEqual(cr.check_title_heading("a.md", '"示例标题"', text), [])


class HeadingLevelTests(unittest.TestCase):
    def test_sequential_levels_pass(self):
        text = "---\ntitle: A\n---\n# A\n## B\n### C\n## D\n"
        self.assertEqual(cr.check_heading_levels("a.md", text), [])

    def test_skipped_level_reported(self):
        text = "---\ntitle: A\n---\n# A\n### C\n"
        self.assertEqual(
            cr.check_heading_levels("a.md", text),
            ["a.md: heading level jumps from H1 to H3"],
        )

    def test_frontmatter_ignored(self):
        text = "---\ntitle: A\n# not heading\n---\n## B\n### C\n"
        self.assertEqual(cr.check_heading_levels("a.md", text), [])

    def test_headings_inside_code_ignored(self):
        text = "---\ntitle: A\n---\n# A\n```python\n### not heading\n```\n## B\n"
        self.assertEqual(cr.check_heading_levels("a.md", text), [])


class MarkdownStructureTests(unittest.TestCase):
    def test_closed_fences_and_matching_tables_pass(self):
        text = "```python\nprint('ok')\n```\n\n| a | b |\n| --- | --- |\n| 1 | 2 |\n"
        self.assertEqual(cr.check_markdown_structure("a.md", text), [])

    def test_unclosed_fence_reported(self):
        text = "text\n\n```python\nprint('x')\n"
        self.assertEqual(
            cr.check_markdown_structure("a.md", text),
            ["a.md: unclosed code fence opened at line 3"],
        )

    def test_table_column_mismatch_reported(self):
        text = "| a | b |\n| --- | --- | --- |\n| 1 | 2 |\n"
        self.assertEqual(
            cr.check_markdown_structure("a.md", text),
            ["a.md: table header has 2 columns but separator has 3 (line 1)"],
        )

    def test_table_inside_code_fence_ignored(self):
        text = "```text\n| a | b |\n| --- | --- | --- |\n```\n"
        self.assertEqual(cr.check_markdown_structure("a.md", text), [])


class PythonSnippetTests(unittest.TestCase):
    def test_valid_python_block_passes(self):
        text = "```python\nprint('ok')\n```\n"
        self.assertEqual(cr.check_python_snippets("a.md", text), [])

    def test_invalid_python_block_reported(self):
        text = "```python\ngit log --oneline -10\n```\n"
        errors = cr.check_python_snippets("a.md", text)
        self.assertEqual(len(errors), 1)
        self.assertIn("python code block #1 has a syntax error", errors[0])

    def test_non_python_block_ignored(self):
        text = "```bash\ngit log --oneline -10\n```\n"
        self.assertEqual(cr.check_python_snippets("a.md", text), [])

    def test_second_block_index_reported(self):
        text = "```python\nprint('ok')\n```\n\ntext\n\n```python\ndef broken(:\n```\n"
        errors = cr.check_python_snippets("a.md", text)
        self.assertEqual(len(errors), 1)
        self.assertIn("python code block #2 has a syntax error", errors[0])


class IndexGroupingTests(unittest.TestCase):
    def test_matching_groups_pass(self):
        date_index = (
            "# 按日期索引\n\n## 2027-01-01\n\n"
            "- [a](2027/01-January/open-source/2027-01-01-a.md) — open-source\n"
        )
        topic_index = (
            "# 按主题索引\n\n## Open Source\n\n"
            "- 2027-01-01 — [a](2027/01-January/open-source/2027-01-01-a.md)\n"
        )
        self.assertEqual(cr.check_index_grouping(date_index, topic_index), [])

    def test_date_heading_mismatch_reported(self):
        date_index = "## 2027-01-02\n\n- [a](2027/01-January/open-source/2027-01-01-a.md)\n"
        errors = cr.check_index_grouping(date_index, "")
        self.assertEqual(len(errors), 1)
        self.assertIn("listed under 2027-01-02", errors[0])

    def test_topic_mixed_category_reported(self):
        topic_index = (
            "## Python\n\n"
            "- 2027-01-01 — [a](2027/01-January/python/2027-01-01-a.md)\n"
            "- 2027-01-01 — [b](2027/01-January/security/2027-01-01-b.md)\n"
        )
        errors = cr.check_index_grouping("", topic_index)
        self.assertTrue(any("listed under Python" in error for error in errors))

    def test_category_under_two_headings_reported(self):
        topic_index = (
            "## Python\n\n"
            "- 2027-01-01 — [a](2027/01-January/python/2027-01-01-a.md)\n\n"
            "## Engineering\n\n"
            "- 2027-01-01 — [b](2027/01-January/python/2027-01-01-b.md)\n"
        )
        errors = cr.check_index_grouping("", topic_index)
        self.assertTrue(any("category python listed under both" in error for error in errors))


class TopicOrderTests(unittest.TestCase):
    def test_descending_dates_pass(self):
        topic = "## Python\n\n- 2027-01-01 — [a](x.md)\n- 2026-12-31 — [b](y.md)\n"
        self.assertEqual(cr.check_topic_order(topic), [])

    def test_same_day_entries_allowed(self):
        topic = "## Python\n\n- 2026-10-07 — [a](x.md)\n- 2026-10-07 — [b](y.md)\n"
        self.assertEqual(cr.check_topic_order(topic), [])

    def test_ascending_date_reported(self):
        topic = "## Python\n\n- 2026-12-31 — [a](x.md)\n- 2027-01-01 — [b](y.md)\n"
        errors = cr.check_topic_order(topic)
        self.assertEqual(len(errors), 1)
        self.assertIn("Python entries are not in descending date order", errors[0])

    def test_reset_per_heading(self):
        topic = "## Python\n\n- 2026-01-01 — [a](x.md)\n\n## Security\n\n- 2027-01-01 — [b](y.md)\n"
        self.assertEqual(cr.check_topic_order(topic), [])


class TopicDateTests(unittest.TestCase):
    REL = "2027/01-January/python/2027-01-01-a.md"
    TOPIC = f"## Python\n\n- 2027-01-01 — [A]({REL})\n"

    def test_matching_date_passes(self):
        self.assertEqual(cr.check_topic_dates(self.TOPIC, {self.REL: "2027-01-01"}), [])

    def test_date_mismatch_reported(self):
        topic = f"## Python\n\n- 2027-01-02 — [A]({self.REL})\n"
        errors = cr.check_topic_dates(topic, {self.REL: "2027-01-01"})
        self.assertEqual(
            errors,
            [f"INDEX_BY_TOPIC.md: date 2027-01-02 for {self.REL} does not match filename date 2027-01-01"],
        )

    def test_malformed_entry_reported(self):
        topic = f"## Python\n\n- 2027-01-01 [A]({self.REL})\n"
        errors = cr.check_topic_dates(topic, {self.REL: "2027-01-01"})
        self.assertEqual(errors, [f"INDEX_BY_TOPIC.md: malformed entry: - 2027-01-01 [A]({self.REL})"])

    def test_unknown_article_skipped(self):
        self.assertEqual(cr.check_topic_dates(self.TOPIC, {}), [])


class IndexHeadingTests(unittest.TestCase):
    DATE_INDEX = "## 2027-01-01\n\n- [a](2027/01-January/python/2027-01-01-a.md)\n"
    TOPIC_INDEX = "## Python\n\n- 2027-01-01 — [a](2027/01-January/python/2027-01-01-a.md)\n"

    def test_matching_headings_pass(self):
        self.assertEqual(cr.check_index_headings(self.DATE_INDEX, self.TOPIC_INDEX), [])

    def test_duplicate_date_heading_reported(self):
        date_index = self.DATE_INDEX + "\n## 2027-01-01\n\n- [b](2027/01-January/python/2027-01-01-b.md)\n"
        errors = cr.check_index_headings(date_index, self.TOPIC_INDEX)
        self.assertIn("INDEX_BY_DATE.md: duplicate date heading 2027-01-01", errors)

    def test_invalid_date_heading_reported(self):
        date_index = self.DATE_INDEX + "\n## 归档\n\n- [b](2027/01-January/python/2027-01-01-b.md)\n"
        errors = cr.check_index_headings(date_index, self.TOPIC_INDEX)
        self.assertIn("INDEX_BY_DATE.md: invalid date heading 归档", errors)

    def test_empty_date_heading_reported(self):
        date_index = "## 2027-01-02\n\n" + self.DATE_INDEX
        errors = cr.check_index_headings(date_index, self.TOPIC_INDEX)
        self.assertIn("INDEX_BY_DATE.md: empty date heading 2027-01-02", errors)

    def test_empty_topic_heading_reported(self):
        topic_index = "## Security\n\n" + self.TOPIC_INDEX
        errors = cr.check_index_headings(self.DATE_INDEX, topic_index)
        self.assertIn("INDEX_BY_TOPIC.md: empty topic heading Security", errors)

    def test_missing_headings_reported(self):
        self.assertEqual(
            cr.check_index_headings("", ""),
            ["INDEX_BY_DATE.md: no date headings", "INDEX_BY_TOPIC.md: no topic headings"],
        )


class IndexTitleTests(unittest.TestCase):
    REL = "2027/01-January/python/2027-01-01-a.md"
    DATE_INDEX = f"## 2027-01-01\n\n- [A]({REL}) — python\n"
    TOPIC_INDEX = f"## Python\n\n- 2027-01-01 — [A]({REL})\n"

    def test_matching_titles_pass(self):
        self.assertEqual(cr.check_index_titles(self.DATE_INDEX, self.TOPIC_INDEX, {self.REL: "A"}), [])

    def test_date_index_title_mismatch_reported(self):
        date_index = f"## 2027-01-01\n\n- [Old]({self.REL}) — python\n"
        errors = cr.check_index_titles(date_index, self.TOPIC_INDEX, {self.REL: "A"})
        self.assertEqual(errors, [f"INDEX_BY_DATE.md: title for {self.REL} does not match frontmatter title"])

    def test_topic_index_title_mismatch_reported(self):
        topic_index = f"## Python\n\n- 2027-01-01 — [Old]({self.REL})\n"
        errors = cr.check_index_titles(self.DATE_INDEX, topic_index, {self.REL: "A"})
        self.assertEqual(errors, [f"INDEX_BY_TOPIC.md: title for {self.REL} does not match frontmatter title"])

    def test_unknown_article_skipped(self):
        self.assertEqual(cr.check_index_titles(self.DATE_INDEX, self.TOPIC_INDEX, {}), [])


class IndexDateCategoryTests(unittest.TestCase):
    REL = "2027/01-January/python/2027-01-01-a.md"
    DATE_INDEX = f"## 2027-01-01\n\n- [A]({REL}) — python\n"

    def test_matching_category_passes(self):
        self.assertEqual(cr.check_index_date_categories(self.DATE_INDEX, {self.REL: "python"}), [])

    def test_category_mismatch_reported(self):
        date_index = f"## 2027-01-01\n\n- [A]({self.REL}) — automation\n"
        errors = cr.check_index_date_categories(date_index, {self.REL: "python"})
        self.assertEqual(
            errors,
            [f"INDEX_BY_DATE.md: category automation for {self.REL} does not match frontmatter category python"],
        )

    def test_malformed_entry_reported(self):
        date_index = f"## 2027-01-01\n\n- [A]({self.REL})\n"
        errors = cr.check_index_date_categories(date_index, {self.REL: "python"})
        self.assertEqual(errors, [f"INDEX_BY_DATE.md: malformed entry: - [A]({self.REL})"])

    def test_unknown_article_skipped(self):
        self.assertEqual(cr.check_index_date_categories(self.DATE_INDEX, {}), [])


class IndexDateOrderTests(unittest.TestCase):
    REL_A = "2027/01-January/python/2027-01-01-a.md"
    REL_B = "2027/01-January/python/2027-01-01-b.md"

    def test_ascending_filenames_pass(self):
        date_index = f"## 2027-01-01\n\n- [A]({self.REL_A}) — python\n- [B]({self.REL_B}) — python\n"
        self.assertEqual(cr.check_index_date_order(date_index), [])

    def test_descending_filenames_reported(self):
        date_index = f"## 2027-01-01\n\n- [B]({self.REL_B}) — python\n- [A]({self.REL_A}) — python\n"
        self.assertEqual(
            cr.check_index_date_order(date_index),
            [
                "INDEX_BY_DATE.md: 2027-01-01 entries are not in ascending filename order "
                "(2027-01-01-a.md after 2027-01-01-b.md)"
            ],
        )

    def test_order_resets_per_date_heading(self):
        date_index = (
            f"## 2027-01-01\n\n- [B]({self.REL_B}) — python\n\n"
            "## 2026-12-31\n\n- [A](2026/12-December/python/2026-12-31-a.md) — python\n"
        )
        self.assertEqual(cr.check_index_date_order(date_index), [])

    def test_malformed_entries_skipped(self):
        date_index = "## 2027-01-01\n\n- [A](2027/01-January/python/2027-01-01-a.md)\n"
        self.assertEqual(cr.check_index_date_order(date_index), [])


class ImprovementLogDateTests(unittest.TestCase):
    LOG = "### IMP-001\n- 日期：2027-01-02\n- 状态：已采用\n"

    def test_valid_past_and_today_dates_pass(self):
        self.assertEqual(cr.check_improvement_log_dates(self.LOG, date(2027, 1, 2)), [])

    def test_future_date_reported(self):
        log = "### IMP-001\n- 日期：2027-01-03\n- 状态：已采用\n"
        self.assertEqual(
            cr.check_improvement_log_dates(log, date(2027, 1, 2)),
            ["IMPROVEMENT_LOG.md: IMP-001 date 2027-01-03 is in the future (today is 2027-01-02)"],
        )

    def test_invalid_date_reported(self):
        log = "### IMP-001\n- 日期：2027-13-40\n- 状态：已采用\n"
        self.assertEqual(
            cr.check_improvement_log_dates(log, date(2027, 1, 2)),
            ["IMPROVEMENT_LOG.md: IMP-001 invalid date 2027-13-40"],
        )

    def test_entries_without_date_line_skipped(self):
        log = "### IMP-001\n- 问题：早期格式没有日期行\n- 状态：已采用\n"
        self.assertEqual(cr.check_improvement_log_dates(log, date(2027, 1, 2)), [])


class ReadmeDocLinkTests(unittest.TestCase):
    def test_all_docs_linked_pass(self):
        readme = "见 [A](A.md) 与 [B](B.md)。\n"
        self.assertEqual(cr.check_readme_docs(readme, ["A.md", "B.md"]), [])

    def test_missing_doc_link_reported(self):
        readme = "见 [A](A.md)。\n"
        self.assertEqual(cr.check_readme_docs(readme, ["A.md", "B.md"]), ["README.md: missing link to B.md"])

    def test_plain_text_mention_not_enough(self):
        readme = "见 B.md 说明。\n"
        self.assertEqual(cr.check_readme_docs(readme, ["B.md"]), ["README.md: missing link to B.md"])

    def test_repository_readme_links_all_docs(self):
        readme = (cr.ROOT / "README.md").read_text(encoding="utf-8")
        doc_names = sorted(path.name for path in cr.ROOT.glob("*.md") if path.name != "README.md")
        self.assertTrue(doc_names)
        self.assertEqual(cr.check_readme_docs(readme, doc_names), [])


class TodayTests(unittest.TestCase):
    def test_current_day_is_utc8_today(self):
        expected = datetime.now(timezone(timedelta(hours=8))).date()
        self.assertEqual(cr.current_day(), expected)

    def test_parse_today_override(self):
        self.assertEqual(cr.parse_today(["--today", "2027-01-01"]), date(2027, 1, 1))

    def test_parse_today_invalid_exits(self):
        with self.assertRaises(SystemExit) as ctx:
            cr.parse_today(["--today", "bad"])
        self.assertEqual(ctx.exception.code, 2)


class FutureDateTests(unittest.TestCase):
    def test_no_errors_when_all_dates_not_in_future(self):
        entries = [("2026/01-January/python/2026-01-01-a.md", date(2026, 1, 1))]
        self.assertEqual(cr.check_future_dates(entries, date(2027, 1, 1)), [])

    def test_future_date_reported(self):
        entries = [("2027/01-January/open-source/2027-01-02-b.md", date(2027, 1, 2))]
        errors = cr.check_future_dates(entries, date(2027, 1, 1))
        self.assertEqual(len(errors), 1)
        self.assertIn("is in the future (today is 2027-01-01)", errors[0])

    def test_same_day_not_reported(self):
        entries = [("2027/01-January/open-source/2027-01-01-c.md", date(2027, 1, 1))]
        self.assertEqual(cr.check_future_dates(entries, date(2027, 1, 1)), [])

class LatestArticleTests(unittest.TestCase):
    def make_readme(self, entries):
        lines = ["## 最新文章", ""]
        for date_text, title, rel in entries:
            lines.append(f"- [{date_text} — {title}]({rel})")
        lines.append("")
        lines.append("## 按主题浏览")
        return "\n".join(lines) + "\n"

    def test_matching_latest_entries_pass(self):
        titles = {
            "2026/10-October/python/2026-10-03-c.md": "标题 C",
            "2026/10-October/python/2026-10-02-b.md": "标题 B",
            "2026/10-October/python/2026-10-01-a.md": "标题 A",
        }
        readme = self.make_readme([
            ("2026-10-03", "标题 C", "2026/10-October/python/2026-10-03-c.md"),
            ("2026-10-02", "标题 B", "2026/10-October/python/2026-10-02-b.md"),
        ])
        self.assertEqual(cr.check_readme_latest(readme, titles), [])

    def test_missing_newer_article_reported(self):
        titles = {
            "2026/10-October/python/2026-10-03-c.md": "标题 C",
            "2026/10-October/python/2026-10-02-b.md": "标题 B",
        }
        readme = self.make_readme([("2026-10-02", "标题 B", "2026/10-October/python/2026-10-02-b.md")])
        errors = cr.check_readme_latest(readme, titles)
        self.assertIn("README.md: latest articles missing 1 newer article(s), first: 2026/10-October/python/2026-10-03-c.md", errors)

    def test_older_article_reported(self):
        titles = {
            "2026/10-October/python/2026-10-03-c.md": "标题 C",
            "2026/10-October/python/2026-10-02-b.md": "标题 B",
            "2026/10-October/python/2026-10-01-a.md": "标题 A",
        }
        readme = self.make_readme([
            ("2026-10-03", "标题 C", "2026/10-October/python/2026-10-03-c.md"),
            ("2026-10-01", "标题 A", "2026/10-October/python/2026-10-01-a.md"),
        ])
        errors = cr.check_readme_latest(readme, titles)
        self.assertIn("README.md: latest articles include 1 older article(s), first: 2026/10-October/python/2026-10-01-a.md", errors)

    def test_title_and_order_mismatch_reported(self):
        titles = {
            "2026/10-October/python/2026-10-02-b.md": "标题 B",
            "2026/10-October/python/2026-10-01-a.md": "标题 A",
        }
        readme = self.make_readme([
            ("2026-10-01", "错误标题", "2026/10-October/python/2026-10-01-a.md"),
            ("2026-10-02", "标题 B", "2026/10-October/python/2026-10-02-b.md"),
        ])
        errors = cr.check_readme_latest(readme, titles)
        self.assertIn("README.md: latest article 2026/10-October/python/2026-10-01-a.md title does not match frontmatter title", errors)
        self.assertTrue(any("not in descending date order" in error for error in errors))

    def test_missing_section_reported(self):
        self.assertEqual(cr.check_readme_latest("# README\n", {}), ["README.md: missing 最新文章 section"])

class ReadmeStatsTests(unittest.TestCase):
    DATES = [date(2026, 1, 1), date(2026, 10, 7), date(2026, 10, 7), date(2027, 1, 1)]

    def make_readme(self, **overrides):
        values = {
            "latest": "2027-01-01",
            "earliest": "2026-01-01",
            "days": "3",
            "files": "4",
            "dups": "2026-10-07（2 篇）",
        }
        values.update(overrides)
        return (
            f"- 最后更新：{values['latest']}（最新归档文章日期：{values['latest']}）\n"
            f"- 起始日期：{values['earliest']}\n"
            f"- 日期覆盖：{values['earliest']} 至 {values['latest']}，共 {values['days']} 个已覆盖自然日；"
            f"现有文章文件 {values['files']} 篇。历史文件中 {values['dups']}，未擅自删除历史文件。\n"
        )

    def test_matching_stats_pass(self):
        self.assertEqual(cr.check_readme_stats(self.make_readme(), self.DATES, 4), [])

    def test_latest_date_mismatch_reported(self):
        errors = cr.check_readme_stats(self.make_readme(latest="2026-12-31"), self.DATES, 4)
        self.assertIn("README.md: 最后更新 2026-12-31 != latest article date 2027-01-01", errors)

    def test_earliest_date_mismatch_reported(self):
        errors = cr.check_readme_stats(self.make_readme(earliest="2026-01-02"), self.DATES, 4)
        self.assertIn("README.md: 起始日期 2026-01-02 != earliest article date 2026-01-01", errors)

    def test_day_and_file_counts_mismatch_reported(self):
        errors = cr.check_readme_stats(self.make_readme(days="4", files="5"), self.DATES, 4)
        self.assertIn("README.md: 已覆盖自然日 4 != actual 3", errors)
        self.assertIn("README.md: 现有文章文件 5 != actual 4", errors)

    def test_duplicate_dates_mismatch_reported(self):
        errors = cr.check_readme_stats(self.make_readme(dups="2026-10-08（2 篇）"), self.DATES, 4)
        self.assertIn(
            "README.md: 历史重复日期 {'2026-10-08': 2} != actual {'2026-10-07': 2}", errors
        )

    def test_missing_lines_reported(self):
        errors = cr.check_readme_stats("", self.DATES, 4)
        self.assertEqual(len(errors), 4)


class DependencyListTests(unittest.TestCase):
    def test_unique_dependencies_pass(self):
        self.assertEqual(cr.check_frontmatter_dependencies("2027/01-January/python/x.md", "[requests, numpy]"), [])

    def test_duplicate_dependency_reported(self):
        self.assertEqual(
            cr.check_frontmatter_dependencies("2027/01-January/python/x.md", "[requests, requests, numpy]"),
            ["2027/01-January/python/x.md: frontmatter dependencies contains duplicate item 'requests'"],
        )

    def test_empty_dependency_reported(self):
        self.assertEqual(
            cr.check_frontmatter_dependencies("2027/01-January/python/x.md", "[requests, ]"),
            ["2027/01-January/python/x.md: frontmatter dependencies contains an empty item"],
        )

    def test_empty_list_skips_dependency_checks(self):
        self.assertEqual(cr.check_frontmatter_dependencies("2027/01-January/python/x.md", "[]"), [])

    def test_repository_articles_have_unique_dependencies(self):
        for rel in cr.collect_articles():
            text = (cr.ROOT / rel).read_text(encoding="utf-8")
            frontmatter = cr.parse_frontmatter(text)
            self.assertEqual(cr.check_frontmatter_dependencies(rel, frontmatter.get("dependencies", "")), [], rel)


class FrontmatterTagTests(unittest.TestCase):
    def test_unique_tags_pass(self):
        self.assertEqual(cr.check_frontmatter_tags("2027/01-January/python/x.md", "[python, testing]"), [])

    def test_duplicate_tag_reported(self):
        self.assertEqual(
            cr.check_frontmatter_tags("2027/01-January/python/x.md", "[python, python, testing]"),
            ["2027/01-January/python/x.md: frontmatter tags contains duplicate tag 'python'"],
        )

    def test_empty_tag_reported(self):
        self.assertEqual(
            cr.check_frontmatter_tags("2027/01-January/python/x.md", "[python, ]"),
            ["2027/01-January/python/x.md: frontmatter tags contains an empty tag"],
        )

    def test_empty_list_skips_tag_checks(self):
        self.assertEqual(cr.check_frontmatter_tags("2027/01-January/python/x.md", "[]"), [])

    def test_repository_articles_have_unique_tags(self):
        for rel in cr.collect_articles():
            text = (cr.ROOT / rel).read_text(encoding="utf-8")
            frontmatter = cr.parse_frontmatter(text)
            self.assertEqual(cr.check_frontmatter_tags(rel, frontmatter.get("tags", "")), [], rel)


class ImprovementLogTests(unittest.TestCase):
    def test_sequential_entries_pass(self):
        log = "### IMP-001\n- 状态：已采用\n\n### IMP-002\n- 状态：候选\n"
        self.assertEqual(cr.check_improvement_log(log), [])

    def test_duplicate_number_reported(self):
        log = "### IMP-001\n- 状态：已采用\n\n### IMP-001\n- 状态：候选\n"
        self.assertEqual(cr.check_improvement_log(log), ["IMPROVEMENT_LOG.md: duplicate IMP-001"])

    def test_missing_number_reported(self):
        log = "### IMP-001\n- 状态：已采用\n\n### IMP-003\n- 状态：候选\n"
        self.assertEqual(cr.check_improvement_log(log), ["IMPROVEMENT_LOG.md: missing IMP-002"])

    def test_missing_status_reported(self):
        log = "### IMP-001\n- 问题：示例\n"
        self.assertEqual(cr.check_improvement_log(log), ["IMPROVEMENT_LOG.md: IMP-001 missing 状态"])


if __name__ == "__main__":
    unittest.main()
