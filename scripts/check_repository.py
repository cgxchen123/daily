#!/usr/bin/env python3
"""Repository quality gate for Daily-Tech-Share.

Checks that articles, indexes and README statistics stay consistent.
"""

import argparse
import re
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CST = timezone(timedelta(hours=8))

CATEGORIES = (
    "python",
    "ai-tools",
    "security",
    "git-github",
    "automation",
    "open-source",
    "engineering",
    "trends",
)
MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)
REQUIRED_FRONTMATTER = (
    "title", "date", "category", "tags", "difficulty",
    "reading_time", "python_version", "dependencies", "series",
)
DIFFICULTY_VALUES = ("beginner", "intermediate", "advanced")
READING_TIME_RE = re.compile(r"^\d+")
PYTHON_VERSION_RE = re.compile(r"^\d+\.\d+\+?$")
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
FENCE_RE = re.compile(r"^(`{3,}|~{3,}).*?^\1\s*$", re.S | re.M)
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
PYTHON_FENCE_RE = re.compile(r"^(`{3,})python[ \t]*\n(.*?)^\1\s*$", re.S | re.M)
FENCE_LINE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
TABLE_SEPARATOR_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$")


def current_day():
    return datetime.now(CST).date()


def parse_today(argv):
    parser = argparse.ArgumentParser(prog="check_repository.py", description="Repository quality gate for Daily-Tech-Share.")
    parser.add_argument(
        "--today",
        metavar="YYYY-MM-DD",
        help="override today's date for the future-date check (default: current date in UTC+8)",
    )
    args = parser.parse_args(argv)
    if args.today is None:
        return current_day()
    try:
        return date.fromisoformat(args.today)
    except ValueError:
        parser.error(f"invalid --today value: {args.today}")


def collect_articles():
    articles = []
    for year_dir in sorted(ROOT.iterdir()):
        if not (year_dir.is_dir() and re.fullmatch(r"\d{4}", year_dir.name)):
            continue
        for path in sorted(year_dir.rglob("*.md")):
            articles.append(path.relative_to(ROOT).as_posix())
    return articles


def parse_frontmatter(text):
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end == -1:
        return None
    data = {}
    for line in text[3:end].splitlines():
        match = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if match:
            data[match.group(1)] = match.group(2).strip()
    return data


def strip_code(text):
    text = FENCE_RE.sub("", text)
    return INLINE_CODE_RE.sub("", text)


def local_links(text):
    links = []
    for target in LINK_RE.findall(text):
        target = target.strip()
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        links.append(target)
    return links


def resolve_link(source, target):
    path_part = target.split("#")[0]
    if not path_part:
        return None
    return (source.parent / path_part).resolve()


def check_roadmap(roadmap, article_count, article_dates):
    errors = []
    match = re.search(r"(\d+) 篇文章", roadmap)
    if not match or int(match.group(1)) != article_count:
        errors.append("ROADMAP.md: article count does not match actual article count")
    if article_dates:
        earliest = min(article_dates).isoformat()
        latest = max(article_dates).isoformat()
        match = re.search(r"覆盖 (\d{4}-\d{2}-\d{2}) 至 (\d{4}-\d{2}-\d{2})", roadmap)
        if not match or match.groups() != (earliest, latest):
            errors.append(f"ROADMAP.md: date range does not match {earliest} to {latest}")
        match = re.search(r"共 (\d+) 个自然日", roadmap)
        if not match or int(match.group(1)) != len(set(article_dates)):
            errors.append("ROADMAP.md: natural day count does not match actual covered days")
    return errors


def check_frontmatter_fields(rel, frontmatter):
    errors = []
    difficulty = frontmatter.get("difficulty", "")
    if difficulty not in DIFFICULTY_VALUES:
        errors.append(f"{rel}: frontmatter difficulty must be one of {', '.join(DIFFICULTY_VALUES)}")
    reading_time = frontmatter.get("reading_time", "")
    if not READING_TIME_RE.match(reading_time):
        errors.append(f"{rel}: frontmatter reading_time must start with a number")
    python_version = frontmatter.get("python_version", "").strip("\"").strip("'")
    if not PYTHON_VERSION_RE.match(python_version):
        errors.append(f"{rel}: frontmatter python_version must look like 3.11+")
    tags = frontmatter.get("tags", "")
    if not (tags.startswith("[") and tags.endswith("]")) or tags == "[]":
        errors.append(f"{rel}: frontmatter tags must be a non-empty list")
    dependencies = frontmatter.get("dependencies", "")
    if not (dependencies.startswith("[") and dependencies.endswith("]")):
        errors.append(f"{rel}: frontmatter dependencies must be a list")
    series = frontmatter.get("series", "")
    if series != "null" and not (series.startswith('"') and series.endswith('"')):
        errors.append(f"{rel}: frontmatter series must be null or a quoted string")
    return errors


def check_frontmatter_tags(rel, tags):
    errors = []
    if not (tags.startswith("[") and tags.endswith("]")):
        return errors
    body = tags[1:-1].strip()
    if not body:
        return errors
    items = [item.strip() for item in body.split(",")]
    if any(not item for item in items):
        errors.append(f"{rel}: frontmatter tags contains an empty tag")
    seen = set()
    for item in items:
        if not item:
            continue
        if item in seen:
            errors.append(f"{rel}: frontmatter tags contains duplicate tag '{item}'")
        seen.add(item)
    return errors


def check_frontmatter_dependencies(rel, dependencies):
    errors = []
    if not (dependencies.startswith("[") and dependencies.endswith("]")):
        return errors
    body = dependencies[1:-1].strip()
    if not body:
        return errors
    items = [item.strip() for item in body.split(",")]
    if any(not item for item in items):
        errors.append(f"{rel}: frontmatter dependencies contains an empty item")
    seen = set()
    for item in items:
        if not item:
            continue
        if item in seen:
            errors.append(f"{rel}: frontmatter dependencies contains duplicate item '{item}'")
        seen.add(item)
    return errors


def check_title_heading(rel, title, text):
    end = text.find("\n---", 3)
    body = text[end + 4:] if end != -1 else text
    match = re.search(r"^# (.+?)\s*$", body, re.M)
    if not match:
        return [f"{rel}: missing H1 heading"]
    heading = match.group(1).strip().strip("\"").strip("'")
    clean_title = (title or "").strip().strip("\"").strip("'")
    if clean_title and heading != clean_title:
        return [f"{rel}: H1 heading does not match frontmatter title"]
    return []


def check_heading_levels(rel, text):
    end = text.find("\n---", 3)
    body = text[end + 4:] if end != -1 else text
    errors = []
    previous = None
    for match in re.finditer(r"^(#{1,6}) ", strip_code(body), re.M):
        level = len(match.group(1))
        if previous is not None and level > previous + 1:
            errors.append(f"{rel}: heading level jumps from H{previous} to H{level}")
        previous = level
    return errors


def _table_columns(line):
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return len(re.split(r"(?<!\\)\|", stripped))


def check_markdown_structure(rel, text):
    errors = []
    fence_char = ""
    fence_len = 0
    fence_start = 0
    cleaned = []
    for lineno, line in enumerate(text.splitlines(), 1):
        match = FENCE_LINE_RE.match(line)
        if fence_char:
            if (
                match
                and match.group(1)[0] == fence_char
                and len(match.group(1)) >= fence_len
                and not line.strip()[len(match.group(1)):].strip()
            ):
                fence_char = ""
            cleaned.append("")
            continue
        if match:
            fence_char = match.group(1)[0]
            fence_len = len(match.group(1))
            fence_start = lineno
            cleaned.append("")
            continue
        cleaned.append(line)
    if fence_char:
        errors.append(f"{rel}: unclosed code fence opened at line {fence_start}")
    for index in range(len(cleaned) - 1):
        header = cleaned[index]
        separator = cleaned[index + 1]
        if "|" not in header or not TABLE_SEPARATOR_RE.match(separator):
            continue
        header_cols = _table_columns(header)
        separator_cols = _table_columns(separator)
        if header_cols != separator_cols:
            errors.append(
                f"{rel}: table header has {header_cols} columns but separator has {separator_cols} (line {index + 1})"
            )
    return errors


def check_python_snippets(rel, text):
    errors = []
    for index, match in enumerate(PYTHON_FENCE_RE.finditer(text), start=1):
        try:
            compile(match.group(2), rel, "exec")
        except SyntaxError as exc:
            errors.append(
                f"{rel}: python code block #{index} has a syntax error: {exc.msg} (line {exc.lineno})"
            )
    return errors


def check_index_grouping(index_date, index_topic):
    errors = []
    heading = None
    for line in index_date.splitlines():
        if line.startswith("## "):
            match = re.match(r"^## (\d{4}-\d{2}-\d{2})\s*$", line)
            heading = match.group(1) if match else None
            continue
        if heading is None:
            continue
        for target in local_links(line):
            rel = target.split("#")[0]
            parts = rel.split("/")
            if len(parts) != 4:
                continue
            name_date = parts[-1][:10]
            if name_date != heading:
                errors.append(
                    f"INDEX_BY_DATE.md: {rel} listed under {heading} but filename date is {name_date}"
                )
    heading = None
    categories = {}
    owners = {}
    for line in index_topic.splitlines():
        if line.startswith("## "):
            heading = line[3:].strip() or None
            continue
        if heading is None:
            continue
        for target in local_links(line):
            rel = target.split("#")[0]
            parts = rel.split("/")
            if len(parts) != 4:
                continue
            category = parts[2]
            seen = categories.setdefault(heading, set())
            if seen and category not in seen:
                errors.append(
                    f"INDEX_BY_TOPIC.md: {rel} ({category}) listed under {heading} with {sorted(seen)[0]}"
                )
            seen.add(category)
            owner = owners.setdefault(category, heading)
            if owner != heading:
                errors.append(
                    f"INDEX_BY_TOPIC.md: category {category} listed under both {owner} and {heading}"
                )
    return errors


def check_topic_order(index_topic):
    errors = []
    heading = None
    previous = None
    for line in index_topic.splitlines():
        if line.startswith("## "):
            heading = line[3:].strip() or None
            previous = None
            continue
        match = re.match(r"^- (\d{4}-\d{2}-\d{2}) — ", line)
        if not match or heading is None:
            continue
        current = match.group(1)
        if previous is not None and current > previous:
            errors.append(
                f"INDEX_BY_TOPIC.md: {heading} entries are not in descending date order ({current} after {previous})"
            )
        previous = current
    return errors


TOPIC_ENTRY_RE = re.compile(r"^- (\d{4}-\d{2}-\d{2}) — \[([^\]]*)\]\(([^)]+)\)\s*$")


def check_topic_dates(index_topic, article_dates):
    errors = []
    for line in index_topic.splitlines():
        line = line.strip()
        if not re.match(r"^- \d{4}-\d{2}-\d{2}", line):
            continue
        match = TOPIC_ENTRY_RE.match(line)
        if not match:
            errors.append(f"INDEX_BY_TOPIC.md: malformed entry: {line}")
            continue
        listed_date, _, rel = match.groups()
        expected = article_dates.get(rel.split("#")[0])
        if expected is not None and listed_date != expected:
            errors.append(
                f"INDEX_BY_TOPIC.md: date {listed_date} for {rel} does not match filename date {expected}"
            )
    return errors


def _index_headings(index_text):
    entries = []
    current = None
    for line in index_text.splitlines():
        if line.startswith("## "):
            current = [line[3:].strip(), 0]
            entries.append(current)
        elif current is not None and local_links(line):
            current[1] += 1
    return entries


def check_index_headings(index_date, index_topic):
    errors = []
    entries = _index_headings(index_date)
    if not entries:
        errors.append("INDEX_BY_DATE.md: no date headings")
    seen = set()
    for heading, count in entries:
        if heading in seen:
            errors.append(f"INDEX_BY_DATE.md: duplicate date heading {heading}")
        seen.add(heading)
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", heading):
            errors.append(f"INDEX_BY_DATE.md: invalid date heading {heading}")
        elif count == 0:
            errors.append(f"INDEX_BY_DATE.md: empty date heading {heading}")
    entries = _index_headings(index_topic)
    if not entries:
        errors.append("INDEX_BY_TOPIC.md: no topic headings")
    seen = set()
    for heading, count in entries:
        if heading in seen:
            errors.append(f"INDEX_BY_TOPIC.md: duplicate topic heading {heading}")
        seen.add(heading)
        if count == 0:
            errors.append(f"INDEX_BY_TOPIC.md: empty topic heading {heading}")
    return errors


INDEX_TITLE_RE = re.compile(r"\[([^\]]*)\]\(([^)]+)\)")


def check_index_titles(index_date, index_topic, article_titles):
    errors = []
    for name, text in (("INDEX_BY_DATE.md", index_date), ("INDEX_BY_TOPIC.md", index_topic)):
        for title, rel in INDEX_TITLE_RE.findall(text):
            rel = rel.split("#")[0]
            expected = article_titles.get(rel)
            if expected is not None and title.strip() != expected:
                errors.append(f"{name}: title for {rel} does not match frontmatter title")
    return errors


INDEX_DATE_ENTRY_RE = re.compile(r"^- \[([^\]]*)\]\(([^)]+)\) — ([a-z-]+)\s*$")


def check_index_date_categories(index_date, article_categories):
    errors = []
    for line in index_date.splitlines():
        line = line.strip()
        if not line.startswith("- ["):
            continue
        match = INDEX_DATE_ENTRY_RE.match(line)
        if not match:
            errors.append(f"INDEX_BY_DATE.md: malformed entry: {line}")
            continue
        rel = match.group(2).split("#")[0]
        expected = article_categories.get(rel)
        if expected is not None and match.group(3) != expected:
            errors.append(
                f"INDEX_BY_DATE.md: category {match.group(3)} for {rel} does not match frontmatter category {expected}"
            )
    return errors


def check_index_date_order(index_date):
    errors = []
    heading = None
    previous = None
    for line in index_date.splitlines():
        if line.startswith("## "):
            heading = line[3:].strip() or None
            previous = None
            continue
        if heading is None:
            continue
        match = INDEX_DATE_ENTRY_RE.match(line.strip())
        if not match:
            continue
        rel = match.group(2).split("#")[0]
        name = rel.split("/")[-1]
        if previous is not None and name < previous:
            errors.append(
                f"INDEX_BY_DATE.md: {heading} entries are not in ascending filename order ({name} after {previous})"
            )
        previous = name
    return errors


LATEST_ITEM_RE = re.compile(r"^- \[(\d{4}-\d{2}-\d{2}) — (.+)\]\(([^)]+)\)$")


def check_readme_latest(readme, article_titles):
    errors = []
    match = re.search(r"^## 最新文章\s*$(.*?)^## ", readme, re.S | re.M)
    if not match:
        return ["README.md: missing 最新文章 section"]
    entries = []
    for line in match.group(1).splitlines():
        line = line.strip()
        if not line.startswith("- "):
            continue
        item = LATEST_ITEM_RE.match(line)
        if not item:
            errors.append(f"README.md: malformed latest article entry: {line}")
            continue
        entries.append(item.groups())
    if not entries:
        return errors + ["README.md: no latest article entries"]
    seen = set()
    for date_text, title, rel in entries:
        if rel in seen:
            errors.append(f"README.md: duplicate latest article entry {rel}")
        seen.add(rel)
        if rel not in article_titles:
            errors.append(f"README.md: latest article links to unknown article {rel}")
            continue
        if rel.split("/")[-1][:10] != date_text:
            errors.append(f"README.md: latest article {rel} date {date_text} does not match filename")
        expected_title = article_titles[rel]
        if expected_title and title != expected_title:
            errors.append(f"README.md: latest article {rel} title does not match frontmatter title")
    dates = [date_text for date_text, _, _ in entries]
    for previous, current in zip(dates, dates[1:]):
        if current > previous:
            errors.append(
                f"README.md: latest articles are not in descending date order ({current} after {previous})"
            )
    ordered = sorted(article_titles, key=lambda rel: (rel.split("/")[-1][:10], rel), reverse=True)
    expected = ordered[: len(entries)]
    missing = sorted(set(expected) - seen)
    extra = sorted(seen - set(expected))
    if missing:
        errors.append(f"README.md: latest articles missing {len(missing)} newer article(s), first: {missing[0]}")
    if extra:
        errors.append(f"README.md: latest articles include {len(extra)} older article(s), first: {extra[0]}")
    return errors


README_DUP_RE = re.compile(r"(\d{4}-\d{2}-\d{2})（(\d+) 篇）")


def check_readme_stats(readme, article_dates, article_count):
    errors = []
    if not article_dates:
        return errors
    earliest = min(article_dates).isoformat()
    latest = max(article_dates).isoformat()
    match = re.search(r"最后更新：(\d{4}-\d{2}-\d{2})（最新归档文章日期：(\d{4}-\d{2}-\d{2})）", readme)
    if not match:
        errors.append("README.md: missing 最后更新 statistics line")
    else:
        if match.group(1) != latest:
            errors.append(f"README.md: 最后更新 {match.group(1)} != latest article date {latest}")
        if match.group(2) != latest:
            errors.append(
                f"README.md: 最新归档文章日期 {match.group(2)} != latest article date {latest}"
            )
    match = re.search(r"起始日期：(\d{4}-\d{2}-\d{2})", readme)
    if not match:
        errors.append("README.md: missing 起始日期 line")
    elif match.group(1) != earliest:
        errors.append(f"README.md: 起始日期 {match.group(1)} != earliest article date {earliest}")
    match = re.search(
        r"日期覆盖：(\d{4}-\d{2}-\d{2}) 至 (\d{4}-\d{2}-\d{2})，共 (\d+) 个已覆盖自然日；现有文章文件 (\d+) 篇",
        readme,
    )
    if not match:
        errors.append("README.md: missing 日期覆盖 statistics line")
    else:
        start, end, days, files = match.groups()
        if (start, end) != (earliest, latest):
            errors.append(f"README.md: 日期覆盖 {start} 至 {end} != {earliest} 至 {latest}")
        if int(days) != len(set(article_dates)):
            errors.append(f"README.md: 已覆盖自然日 {days} != actual {len(set(article_dates))}")
        if int(files) != article_count:
            errors.append(f"README.md: 现有文章文件 {files} != actual {article_count}")
    actual_dups = {
        day.isoformat(): count for day, count in sorted(Counter(article_dates).items()) if count > 1
    }
    match = re.search(r"历史文件中 (.+?)，未擅自删除历史文件", readme)
    if not match:
        errors.append("README.md: missing 重复日期说明")
    else:
        listed = {day: int(count) for day, count in README_DUP_RE.findall(match.group(1))}
        if listed != actual_dups:
            errors.append(f"README.md: 历史重复日期 {listed} != actual {actual_dups}")
    return errors


def check_readme_docs(readme, doc_names):
    errors = []
    for name in sorted(doc_names):
        if f"]({name})" not in readme:
            errors.append(f"README.md: missing link to {name}")
    return errors


def check_improvement_log(log_text):
    errors = []
    numbers = [int(n) for n in re.findall(r"^### IMP-(\d+)", log_text, re.M)]
    if not numbers:
        return ["IMPROVEMENT_LOG.md: no IMP entries found"]
    seen = set()
    for number in numbers:
        if number in seen:
            errors.append(f"IMPROVEMENT_LOG.md: duplicate IMP-{number:03d}")
        seen.add(number)
    for number in range(1, max(numbers) + 1):
        if number not in seen:
            errors.append(f"IMPROVEMENT_LOG.md: missing IMP-{number:03d}")
    for block in re.split(r"^(?=### IMP-)", log_text, flags=re.M):
        match = re.match(r"### IMP-(\d+)", block)
        if match and "- 状态：" not in block:
            errors.append(f"IMPROVEMENT_LOG.md: IMP-{int(match.group(1)):03d} missing 状态")
    return errors


def check_improvement_log_dates(log_text, today):
    errors = []
    for block in re.split(r"^(?=### IMP-)", log_text, flags=re.M):
        match = re.match(r"### IMP-(\d+)", block)
        if not match:
            continue
        date_match = re.search(r"^- 日期：(.+)$", block, re.M)
        if not date_match:
            continue
        value = date_match.group(1).strip()
        try:
            parsed = date.fromisoformat(value)
        except ValueError:
            errors.append(f"IMPROVEMENT_LOG.md: IMP-{int(match.group(1)):03d} invalid date {value}")
            continue
        if parsed > today:
            errors.append(
                f"IMPROVEMENT_LOG.md: IMP-{int(match.group(1)):03d} date {value} is in the future (today is {today.isoformat()})"
            )
    return errors


def check_future_dates(dated_articles, today):
    errors = []
    for rel, file_date in dated_articles:
        if file_date > today:
            errors.append(f"{rel}: date {file_date.isoformat()} is in the future (today is {today.isoformat()})")
    return errors


def main(argv=None):
    errors = []
    today = parse_today(sys.argv[1:] if argv is None else argv)
    articles = collect_articles()
    if not articles:
        print("FAIL: no articles found")
        return 1

    article_set = set(articles)
    category_counts = Counter()
    article_dates = []
    dated_articles = []
    article_titles = {}
    article_date_by_rel = {}
    article_categories = {}

    for rel in articles:
        path = ROOT / rel
        text = path.read_text(encoding="utf-8")
        parts = rel.split("/")
        filename = parts[-1]

        if len(parts) != 4:
            errors.append(f"{rel}: expected YYYY/MM-Month/category/file.md layout")
            continue
        year, month_folder, category, _ = parts
        match = re.match(r"^(\d{4})-(\d{2})-(\d{2})-.+\.md$", filename)
        if not match:
            errors.append(f"{rel}: filename must start with YYYY-MM-DD-")
            continue
        file_year, file_month, file_day = match.groups()
        try:
            file_date = date(int(file_year), int(file_month), int(file_day))
        except ValueError:
            errors.append(f"{rel}: invalid date in filename")
            continue
        article_dates.append(file_date)
        dated_articles.append((rel, file_date))
        expected_folder = f"{file_month}-{MONTHS[int(file_month) - 1]}"
        if year != file_year or month_folder != expected_folder:
            errors.append(f"{rel}: path does not match date {file_date.isoformat()}")
        if category not in CATEGORIES:
            errors.append(f"{rel}: unknown category {category}")
        category_counts[category] += 1

        frontmatter = parse_frontmatter(text)
        if frontmatter is None:
            errors.append(f"{rel}: missing frontmatter block")
            continue
        for key in REQUIRED_FRONTMATTER:
            if not frontmatter.get(key):
                errors.append(f"{rel}: frontmatter missing {key}")
        article_titles[rel] = (frontmatter.get("title") or "").strip().strip("\"").strip("'")
        article_date_by_rel[rel] = file_date.isoformat()
        article_categories[rel] = category
        if frontmatter.get("date") and frontmatter["date"] != file_date.isoformat():
            errors.append(f"{rel}: frontmatter date does not match filename")
        if frontmatter.get("category") and frontmatter["category"] != category:
            errors.append(f"{rel}: frontmatter category does not match directory")
        errors.extend(check_frontmatter_fields(rel, frontmatter))
        errors.extend(check_frontmatter_tags(rel, frontmatter.get("tags", "")))
        errors.extend(check_frontmatter_dependencies(rel, frontmatter.get("dependencies", "")))
        errors.extend(check_title_heading(rel, frontmatter.get("title", ""), text))
        errors.extend(check_heading_levels(rel, text))
        errors.extend(check_markdown_structure(rel, text))
        errors.extend(check_python_snippets(rel, text))

        cleaned = strip_code(text)
        for target in local_links(cleaned):
            resolved = resolve_link(path, target)
            if resolved is not None and not resolved.exists():
                errors.append(f"{rel}: broken local link {target}")

    errors.extend(check_future_dates(dated_articles, today))

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    errors.extend(check_readme_latest(readme, article_titles))
    errors.extend(check_readme_stats(readme, article_dates, len(articles)))
    root_docs = sorted(path.name for path in ROOT.glob("*.md") if path.name != "README.md")
    errors.extend(check_readme_docs(readme, root_docs))
    index_date = (ROOT / "INDEX_BY_DATE.md").read_text(encoding="utf-8")
    index_topic = (ROOT / "INDEX_BY_TOPIC.md").read_text(encoding="utf-8")

    for name, text in (("README.md", readme), ("INDEX_BY_DATE.md", index_date), ("INDEX_BY_TOPIC.md", index_topic)):
        source = ROOT / name
        for target in local_links(text):
            resolved = resolve_link(source, target)
            if resolved is not None and not resolved.exists():
                errors.append(f"{name}: broken link {target}")

    for name, text in (("INDEX_BY_DATE.md", index_date), ("INDEX_BY_TOPIC.md", index_topic)):
        links = [target.split("#")[0] for target in local_links(text)]
        duplicates = [item for item, count in Counter(links).items() if count > 1]
        for item in duplicates:
            errors.append(f"{name}: duplicate link {item}")
        linked = set(links)
        for rel in sorted(article_set - linked):
            errors.append(f"{name}: missing article {rel}")
        for rel in sorted(linked - article_set):
            errors.append(f"{name}: links to unknown article {rel}")

    errors.extend(check_index_grouping(index_date, index_topic))
    errors.extend(check_topic_order(index_topic))
    errors.extend(check_topic_dates(index_topic, article_date_by_rel))
    errors.extend(check_index_headings(index_date, index_topic))
    errors.extend(check_index_titles(index_date, index_topic, article_titles))
    errors.extend(check_index_date_categories(index_date, article_categories))
    errors.extend(check_index_date_order(index_date))

    headings = re.findall(r"^## (\d{4}-\d{2}-\d{2})$", index_date, re.M)
    if headings != sorted(headings, reverse=True):
        errors.append("INDEX_BY_DATE.md: date headings are not in descending order")
    topic_headings = {
        re.sub(r"[^\w\s-]", "", heading.strip().lower()).replace(" ", "-")
        for heading in re.findall(r"^## (.+)$", index_topic, re.M)
    }
    for target in local_links(readme):
        if "#" not in target:
            continue
        file_part, anchor = target.split("#", 1)
        if file_part == "INDEX_BY_DATE.md" and anchor not in headings:
            errors.append(f"README.md: anchor {target} not found in INDEX_BY_DATE.md")
        elif file_part == "INDEX_BY_TOPIC.md" and anchor not in topic_headings:
            errors.append(f"README.md: anchor {target} not found in INDEX_BY_TOPIC.md")

    match = re.search(r"总文章数：(\d+)", readme)
    if not match or int(match.group(1)) != len(articles):
        errors.append("README.md: 总文章数 does not match actual article count")

    match = re.search(r"覆盖分类：(.+)", readme)
    if match:
        listed = {item.strip() for item in match.group(1).split("、") if item.strip()}
        if listed != set(CATEGORIES):
            errors.append("README.md: 覆盖分类 does not match fixed categories")

    match = re.search(r"分类统计：(.+)", readme)
    if match:
        listed = dict(re.findall(r"([\w-]+) (\d+)", match.group(1)))
        actual = {key: str(value) for key, value in category_counts.items()}
        if listed != actual:
            errors.append(f"README.md: 分类统计 {listed} != actual {actual}")

    if article_dates:
        latest = max(article_dates).isoformat()
        latest_paths = [
            rel for rel in articles
            if rel.split("/")[-1].startswith(latest)
        ]
        for rel in latest_paths:
            if rel not in readme:
                errors.append(f"README.md: latest article {rel} not listed")

    roadmap = (ROOT / "ROADMAP.md").read_text(encoding="utf-8")
    errors.extend(check_roadmap(roadmap, len(articles), article_dates))
    improvement_log = (ROOT / "IMPROVEMENT_LOG.md").read_text(encoding="utf-8")
    errors.extend(check_improvement_log(improvement_log))
    errors.extend(check_improvement_log_dates(improvement_log, today))

    if errors:
        print(f"FAIL: {len(errors)} issue(s)")
        for error in errors:
            print(" -", error)
        return 1

    print(
        f"OK: {len(articles)} articles, {len(category_counts)} categories, "
        f"indexes in sync, README statistics match"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
