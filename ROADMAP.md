# 路线图

## 当前状态

- 370 篇文章，覆盖 2026-01-01 至 2027-01-02 共 367 个自然日（2026-10-07、2026-10-11、2027-01-02 各有 2 篇，按 12 小时发布窗口规则保留）。
- 8 个固定分类：python、ai-tools、security、git-github、automation、open-source、engineering、trends。
- 质量门禁：`scripts/check_repository.py` 校验索引链接、分组归属、索引标题唯一性、索引标题与文章 title 一致性与日期排序、主题索引条目日期与文件名日期一致、日期索引分类后缀与 frontmatter category 一致、日期索引同日条目按文件名升序、frontmatter（含字段格式、tags/dependencies 重复与空项）与必需的一级标题一致、正文标题层级不跳级、Markdown 代码围栏闭合与表格列数一致、python 代码块语法、文章总数与分类统计、本地链接与锚点、README 统计行与最新文章列表、ROADMAP 状态、改进日志编号与改进记录日期、README 链接根目录全部文档；CI（`Quality Gate`）在推送和拉取请求时运行。
- 2026 年全年 365 个自然日已全部覆盖，2027-01-01 起继续每日更新；历史重复日期保留。

## 近期

- 2027 年起按既有节奏持续每日更新：按分类轮换与 `QUALITY_GATE.md` 写作，每篇需要完整 frontmatter、可运行代码与索引同步，并在发布后更新 README 统计与 ROADMAP 状态。
- 保持历史保护原则：不覆盖、不重命名、不删除历史文章；重复日期按发布窗口规则保留。

## 中期

- 示例代码校验已先做语法层（`check_python_snippets`，覆盖 255 个 python 代码块）；执行校验因副作用与依赖风险仍为候选，评估结果记录到 `IMPROVEMENT_LOG.md`。
- `frontmatter` 已有 `series` 字段，可评估生成按系列聚合的索引页。

## 边界

- 坚持 `QUALITY_GATE.md`：不编造 API、数据或测试结果，P3 级信息不单独支撑事实结论。
- 质量门禁只能提高标准，不能通过删除检查项或改写索引数字来“修正结果”。
