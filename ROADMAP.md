# 路线图

## 当前状态

- 312 篇文章，覆盖 2026-01-01 至 2026-11-06 共 310 个自然日（2026-10-07、2026-10-11 各有 2 篇，按 12 小时发布窗口规则保留）。
- 8 个固定分类：python、ai-tools、security、git-github、automation、open-source、engineering、trends。
- 质量门禁：`scripts/check_repository.py` 校验索引链接、frontmatter、文章总数与分类统计、本地链接与锚点；CI（`Quality Gate`）在推送和拉取请求时运行。
- 2026-11-07 起尚未归档文章，缺口待补。

## 近期

- 恢复更新或补档：按 `QUALITY_GATE.md` 与 `REGRESSION_CHECKLIST.md` 的要求补写 2026-11-07 之后的文章，每篇需要完整 frontmatter、可运行代码与索引同步，并在补档后更新 README 统计。
- 保持历史保护原则：不覆盖、不重命名、不删除历史文章；重复日期按发布窗口规则保留。

## 中期

- 在现有检查基础上评估示例代码执行校验（抽取文章代码块运行），作为候选改进记录到 `IMPROVEMENT_LOG.md`，验证有效后再纳入门禁。
- `frontmatter` 已有 `series` 字段，可评估生成按系列聚合的索引页。

## 边界

- 坚持 `QUALITY_GATE.md`：不编造 API、数据或测试结果，P3 级信息不单独支撑事实结论。
- 质量门禁只能提高标准，不能通过删除检查项或改写索引数字来“修正结果”。
