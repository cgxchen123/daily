# 发布质量门禁

本文件定义“能不能发布”的最低验收标准。持续改进只能提高标准，不能降低标准。

## A. 内容

- 真实问题明确，读者知道为什么值得读。
- 文章达到当天类型的长度要求。
- 标题、摘要、正文、代码和 Frontmatter 相互一致。
- 不把模型猜测写成事实。
- 时效信息有当天可核验的一手来源。
- 不使用虚假测试结果、虚假性能数字或不存在的 API。
- 归档日期不得晚于发布当天：只写当天或过去日期，不预写未来文章；scripts/check_repository.py 会拒绝晚于今天（UTC+8）的文章日期。
- frontmatter 字段格式：difficulty 取 beginner / intermediate / advanced，reading_time 以数字开头（如 `8` 或 `5 min`），python_version 形如 `"3.11+"`；tags 为非空列表且标签不重复、不含空项，dependencies 为列表（可为 `[]`）且元素不重复、不含空项，series 为 `null` 或带双引号的字符串；scripts/check_repository.py 会校验这些格式。
- 文章必须有一级标题且与 frontmatter title 一致，缺失一级标题视为失败；scripts/check_repository.py 会校验。

## B. 代码

- 能在声明的 Python 版本中运行。
- import 完整。
- 代码块合并后仍然是一个完整程序，或明确说明各块的组合方式。
- pip 依赖与 Frontmatter 一致。
- 不包含密钥、令牌、真实个人信息或真实外部副作用。
- 关键路径至少执行一次；重要分支应有针对性测试。
- 文章中的 python 代码块必须能通过 Python 语法编译；shell 命令或输出不要标成 python；scripts/check_repository.py 会校验。
- 执行失败：禁止发布。

## C. Git / 仓库

发布前保存 baseline main SHA。

发布时：

1. 从 baseline HEAD 创建新 Tree。
2. 只修改本次任务明确允许的路径。
3. 创建单一提交。
4. force=false 更新 main。

发布后必须比较 baseline 与新 HEAD 的文件变更。

## D. 历史保护

任何历史文章只允许在明确修复任务中修改。

普通日更任务：

- 不覆盖；
- 不重命名；
- 不删除；
- 不重新格式化历史文章。

## E. 索引

README、INDEX_BY_TOPIC、INDEX_BY_DATE 中的每一个文章链接都必须能够在最新 main 上找到对应文件。

文章总数、分类数量和日期索引不得互相矛盾。

日期索引中每篇文章必须归在文件名日期对应的 `## YYYY-MM-DD` 标题下，主题索引中每篇文章必须归在所属分类的标题下，同一分类不得跨标题重复；日期索引标题按日期降序，主题索引每个分类内条目按日期降序；日期索引的 `## YYYY-MM-DD` 标题必须唯一且格式正确，每个日期标题与主题分类标题下至少有一篇文章；scripts/check_repository.py 会校验分组归属、标题唯一性与排序。

README「最新文章」列表必须按日期倒序列出最新的 N 篇文章（N 为列表条目数），每条日期与文件名日期一致、标题与 frontmatter title 一致；scripts/check_repository.py 会校验。

日期索引与主题索引中每篇文章链接的文字必须与文章 frontmatter title 一致；scripts/check_repository.py 会校验。

日期索引条目末尾的分类（`— category`）必须与文章 frontmatter 的 `category` 一致，条目格式为 `- [title](路径) — category`；scripts/check_repository.py 会校验。

主题索引条目的日期（`- YYYY-MM-DD — ...`）必须与链接文章文件名日期一致；scripts/check_repository.py 会校验。

日期索引中同一日期标题下的条目必须按链接文件名升序排列；scripts/check_repository.py 会校验。

文章正文的 Markdown 标题层级不得跳级（如 H1 后直接出现 H3）；scripts/check_repository.py 会校验。

文章正文的 Markdown 代码围栏（``` 或 ~~~）必须成对闭合，表格的表头行与分隔行列数必须一致；scripts/check_repository.py 会校验。

README 统计行的「最后更新 / 最新归档文章日期 / 起始日期 / 日期覆盖（起止日期、已覆盖自然日数、现有文章文件数） / 历史重复日期说明」必须与实际文章一致；scripts/check_repository.py 会校验。

## F. 证据等级

- P0：实际执行结果、Git 提交、文件回读。
- P1：官方文档、官方公告、CVE/NVD、作者原文。
- P2：可靠媒体或社区资料，用于补充背景。
- P3：模型记忆或未经验证的说法。

P3 不得单独支撑文章中的事实性结论。

## G. 规则变更

任何新规则都要记录：

- 问题；
- 证据；
- 根因；
- 改动；
- 验证方式；
- 状态。

没有验证结果的规则只能标记为“候选”。

改进日志 `IMPROVEMENT_LOG.md` 的 IMP 编号必须唯一且从 IMP-001 连续递增，每条记录包含「- 状态：」行；带「- 日期：」行的记录日期必须是合法 `YYYY-MM-DD` 且不晚于今天（UTC+8）；根目录的每个 `.md` 文档（README 自身除外）必须在 `README.md` 中以链接形式列出；scripts/check_repository.py 会校验。

