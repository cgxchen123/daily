# 改进日志

## 2026-11-24

### IMP-011
- 日期：2026-11-24
- 问题：仓库文章日期覆盖停在 2026-10-22，2026-10-23 至 2026-11-23 连续缺少 32 个自然日；Daily-Tech-Share 第一轮自动化当时处于禁用状态。
- 证据等级：P0
- 根因：Git 递归树（truncated=false）显示 297 篇文章的最新日期为 2026-10-22；自动化读取结果明确返回 is_enabled=false。禁用状态形成的具体原因没有证据，故不作推断。
- 改进：重新启用第一轮任务，并建立错开约 12 小时的第二轮；两轮共用 main 的真实发布提交时间与同一 12 小时门禁。当前窗口只补最早缺失日期 2026-10-23，不批量追赶。
- 验证方式：回读自动化配置确认两轮均启用；回读 main、递归树、文章和索引；检查单次原子提交、ahead/behind、文章文件集合与历史文章 Blob SHA。
- 结果：自动化配置更新/创建已返回成功；本次只补入 2026-10-23 一篇，后续 31 个自然日仍待各自满足 12 小时窗口后逐篇补齐。
- 状态：候选，待后续独立轮次验证无副作用。


### IMP-012
- 日期：2026-11-24
- 问题：IMP-011 和 README 对日期缺口的起止日期存在一日偏差。
- 证据等级：P0
- 根因：将最新文章日期误当成首个缺失日期，并且未把任务当天纳入缺口统计。
- 改进：缺口按完整文章日期集合与起始日至当前日（含首尾）的日期集合做差集计算；最新文章日期只用于定位候选起点，不能直接当作缺失起点。
- 验证方式：本轮以未截断的远端递归树统计 298 篇文章、296 个唯一日期；补入 2026-10-24 后重新核对 299 篇文章、297 个唯一日期，以及 2026-10-25 至 2026-11-24 的剩余缺口。
- 结果：本次远端回读和索引集合校验通过；等待后续独立轮次复核。
- 状态：候选。


### IMP-013
- 日期：2026-11-24
- 问题：发布 2026-10-24 深度文章后，回溯自然周 2026-10-19 至 2026-10-25，发现轻量实用文数量未达到每周至少 2 篇的要求。
- 证据等级：P0
- 根因：发布前检查了新文章长度、重复度和日期缺口，但没有对目标自然周全部文章逐篇计算中文字符数并核对深度/轻量配额。
- 改进：增加发布前周配额预检：统计目标自然周文章正文的中文字符数（排除 Frontmatter，代码是否计入须统一口径），分别核对深度文与轻量文数量；若本篇发布后仍无法满足周配额，应停止发布并如实报告，不得为了补频率放宽门禁。
- 验证方式：本轮回读 2026-10-19 至 2026-10-24 六篇文章并统计正文中文字符数；下次发布前重新执行整周配额预检。
- 结果：本周现有文章中 2026-10-23 和 2026-10-24 达到深度文长度；2026-10-19 至 2026-10-22 均不足 800 个中文字符，轻量文为 0 篇。该问题在发布后发现，本次不修改任何历史文章，也不在当前 12 小时窗口追加文章。
- 状态：候选。

### IMP-014
- 日期：2026-11-26
- 问题：最早缺失目标日期 2026-10-25 所在自然周无法同时满足每周至少 2 篇深度文和 2 篇轻量实用文，导致补档发布门禁不可满足。
- 证据等级：P0
- 根因：周配额按目标日期所在自然周核算；该周仅剩 2026-10-25 一个缺失日期，而补档策略要求每轮只补最早缺失自然日且不得覆盖历史文章。2026-10-19 至 2026-10-24 已有六篇文章，但其中只有两篇达到深度文门槛，轻量实用文为零。
- 改进：记录规则冲突；本轮不放宽周配额、不批量补发、不重复添加同日文章、不修改历史文章。此项保持候选，等待明确处理策略。
- 验证方式：2026-11-26 08:15:26（UTC+08:00）读取 main 的未截断递归 Git tree（truncated=false），回读该自然周六篇文章 Blob；排除 Frontmatter 和围栏代码块后统计中文字符数，并核对分类覆盖。
- 结果：2026-10-19 为 436 字、10-20 为 483 字、10-21 为 482 字、10-22 为 490 字、10-23 为 1787 字、10-24 为 2563 字；深度文 2 篇、轻量实用文 0 篇、覆盖分类 5 类。即使 10-25 发布一篇 800–1200 字轻量文，也只能达到 1 篇轻量文；若发布深度文，轻量文仍为 0。故本轮不发布文章，不创建文章 Blob/Tree/Commit。
- 状态：候选，待明确历史补档周是否豁免周配额，或是否允许同一目标日期在不同 12 小时窗口增加第二篇文章。

## 2026-10-11

### IMP-010
- 问题：日期核对发现 2026-10-10 缺少文章。
- 证据等级：P0
- 根因：流程检查了 12 小时发布间隔，却没有独立检查自然日文章覆盖。
- 改动：补发 2026-10-10 的 engineering 文章并同步索引；将每日日期缺口检查记为候选改进。
- 验证方式：发布后递归读取 main 文章路径，核对 10-04 至 10-11 每日覆盖，并检查索引链接与历史文章 Blob SHA。
- 结果：通过（2026-10-11 本轮发布前复核）：递归树未截断；10-04 至 10-11 每天至少有一篇文章；10-10 补发文件存在；README 总数 9、主题索引与日期索引链接集合均与当前 9 篇文章路径一致；9 篇历史文章 Blob SHA 与远端快照一致。该日期覆盖检查仍保留为候选，等待后续独立任务继续验证。
- 状态：候选。

### IMP-009
- 问题：读取 `fetch_commit` 的标准化返回值时没有暴露 `tree.sha`，上轮因此把树读取能力缺口当成了停止条件。
- 证据等级：P0
- 根因：没有继续使用已连接 GitHub 工具提供的只读通用 `fetch`，读取 Git Data API 的 commit 和 recursive tree 资源。
- 改动：新增候选做法：当标准化提交响应不包含树字段时，先只读请求 `/git/commits/{sha}` 取得 tree SHA，再请求 `/git/trees/{tree_sha}?recursive=1` 核对完整目录；写入仍必须走 Blob → Tree → Commit → `update_ref(force=false)`。
- 验证方式：本轮从远端读取 commit `19801f0b59f801357c94c0d3261e62f849dc1d7b` 的 tree `8383748ada163565d200e160ad128165041ada55`，递归树返回 7 篇文章及所有根目录质量文件，`truncated=false`。
- 结果：2026-10-11 独立任务再次验证成功：通过只读 Git Data API 读取 commit `4004b1cc88d2abefc2051bcc6f34936f218ea788` 的 tree `5545d1f96d26d3bfe15ef7753c8a8653de767ad6`；递归树 `truncated=false`，识别出 9 篇文章及全部根目录质量文件，无写入副作用。
- 状态：已采用。

## 2026-10-07

### IMP-008
- 问题：安全类文章的“可运行”要求需要同时验证成功路径、命中路径和参数错误路径。
- 证据等级：P0
- 根因：仅执行静态语法检查不能证明退出码和安全门禁行为符合文章描述。
- 改进：安全扫描类示例至少执行一次无命中、一次命中和一次输入错误场景，并记录真实退出码。
- 验证方式：本次任务在隔离临时目录执行了无命中（0）、命中（1）和目录错误（2）场景，并通过 Python 编译检查。
- 结果：有效；未发现副作用。
- 状态：候选，等待后续连续任务验证。

## 2026-10-05

### IMP-007
- 问题：新的质量门禁和回归清单需要至少一次真实日更任务验证。
- 证据等级：P0
- 根因：规则文件存在，不等于自动任务真的按规则完成了一次发布。
- 改进：用本次 Python 日更验证 baseline SHA、受保护文章 SHA、代码真实执行、原子提交和发布后回读。
- 验证方式：本次任务使用单一 Tree、单一 Commit、force=false，并在发布后重新读取文章与三份索引。
- 结果：有效，待第二次连续日更后再升级相关候选规则。
- 状态：候选。

## 2026-10-04

### IMP-001
- 问题：首次自动发布留下了同日半成品，索引未完全同步。
- 证据等级：P0
- 根因：写入成功与完整交付没有绑定在同一个验收闭环里。
- 改进：发布后重新读取 main、文章和全部索引；同日文章先审计，不直接新建。
- 验证方式：今日修复任务重新读取并确认旧稿不存在、新稿和索引一致。
- 结果：有效。
- 状态：已采用。

### IMP-002
- 问题：趋势类事实存在“模型记忆冒充最新新闻”的风险。
- 证据等级：P0 + P1
- 根因：仅凭模型上下文无法证明事件发生日期。
- 改进：时效事实必须在当天进行一手来源核验，并检查发布日期。
- 验证方式：今日独立核验 DevDay 2026 / Dots 的官方发布日期。
- 结果：有效。
- 状态：已采用。

### IMP-003
- 问题：多文件发布容易出现部分成功。
- 证据等级：P0
- 根因：逐文件写入会形成中间状态。
- 改进：多文件默认使用 Git Tree + Commit，再非强制快进更新 main。
- 验证方式：今日使用单一 Tree、单一 Commit、force=false 更新 main。
- 结果：有效。
- 状态：已采用。

### IMP-004
- 问题：代码只做静态检查不足以证明文章“可运行”。
- 证据等级：P0
- 根因：缺失 import、代码块拼接错误等问题可能只在实际执行时暴露。
- 改进：能在本地沙盒执行的示例必须真实运行。
- 验证方式：今日 article code 返回码为 0。
- 结果：有效。
- 状态：已采用。

### IMP-005
- 问题：单次成功容易让系统把文件存在误认为整体正确。
- 证据等级：P0
- 根因：缺少发布前 baseline 与发布后完整集合对比。
- 改进：增加 QUALITY_GATE.md 和 REGRESSION_CHECKLIST.md。
- 验证方式：后续至少连续 2 次日更任务通过后再升级为已采用。
- 结果：待验证。
- 状态：候选。

### IMP-006
- 问题：规则持续增加后可能发生规则膨胀和互相矛盾。
- 证据等级：P0
- 根因：没有统一的证据等级、版本和退化机制。
- 改进：增加证据等级 P0-P3、规则版本和回滚要求。
- 验证方式：后续连续任务检查新增规则是否减少问题且未引入副作用。
- 结果：待验证。
- 状态：候选。

## 规则记录格式

详见 IMPROVEMENT_RECORD_SPEC.md。


## 2026-11-26

### IMP-015
- 日期：2026-11-26
- 问题：补档文章的归档日期与真实发布日不同，按归档日期核算周配额会把补档文章计入已结束的历史周，可能使后续补档长期无法启动。
- 证据等级：P0
- 根因：混用了 Frontmatter date（归档日期）与 Git commit committer date（实际成功发布时间）。本项目明确要求补档保留真实提交时间，不声称文章在归档日期当天发布；周配额的统计时间轴此前没有明确区分。
- 改进（候选）：自然周文章配额按成功文章提交的 committer date（Asia/Taipei）所在自然周统计；Frontmatter date 继续用于归档路径、索引和星期主题轮换。这是对统计时间轴的澄清，不豁免深度文、轻量文或分类配额。
- 验证方式：回读 main 最近提交，确认本周（2026-11-23 至 2026-11-29）已有两篇成功文章，实际提交时间分别为 2026-11-23T19:00:33Z 和 2026-11-24T13:13:19Z；分别回读文章并按排除 Frontmatter 与代码块的口径统计长度。
- 结果：本轮新增一篇 871 个中文字符的轻量实用文，归档日期为 2026-10-25、实际提交时间为 2026-11-26；本周进度为深度文 2 篇、轻量文 1 篇、分类 3 类，尚未宣称周配额完成。下一窗口应继续完成第二篇轻量文并补足第四个分类。
- 状态：候选，等待后续独立窗口验证。


## 2026-11-27

### IMP-016
- 日期：2026-11-27
- 问题：自然周深度文/轻量文配额的历史字符数记录无法用同一口径复现，可能导致错误判断是否达标。
- 证据等级：P0
- 根因：此前记录没有明确字符统计脚本和边界；将“中文字符数”与其他文本长度口径混用。
- 改进（候选）：统一统计正文中 U+4E00–U+9FFF 汉字数量；排除 Frontmatter、围栏代码块、行内代码、Markdown 链接语法和 URL。1500 及以上计深度文，800–1200 计轻量文，1201–1499 不计入任一配额。
- 验证方式：从 main 回读 2026-10-23、10-24、10-25 三篇文章 Blob，使用同一脚本复算；本篇发布前在 Python 3.13.5 沙盒执行完整测试，并以相同口径计数。
- 结果：复算为 10-23：1378、10-24：2215、10-25：873；本篇正文为 1809。按 IMP-015 候选的实际提交周口径，本周在本篇发布后为深度文 2 篇、轻量文 1 篇、分类 4 类；下一窗口应优先补 2026-10-27 的轻量实用文，届时再复核配额。
- 状态：候选，等待下一独立窗口验证无副作用。


## 2026-11-28

### IMP-017
- 日期：2026-11-28
- 问题：补档文章的归档日期与真实发布周不同，周配额统计轴需要独立验证；正文长度统计口径也需要跨轮次复算。
- 证据等级：P0
- 根因：Frontmatter date 用于历史归档，而 Git committer date 才表示实际成功发布时间；若混用两者，补档文章会被计入已经结束的历史周。字符统计若不统一排除代码围栏、行内代码和链接，也会造成深度/轻量分类漂移。
- 改进（候选）：沿用 IMP-015 的候选统计轴，以成功文章提交的 committer date（Asia/Taipei）归属自然周；沿用 IMP-016 的候选字符口径，统计正文 U+4E00–U+9FFF 汉字，排除 Frontmatter、围栏代码块、行内代码、Markdown 链接语法和 URL。归档日期仍只决定文章路径、星期主题与索引。
- 验证方式：回读 main 的真实提交记录和 2026-10-23 至 2026-10-26 四篇文章 Blob；统一复算为 1378、2215、873、1809 个汉字。当前实际提交周（2026-11-23 至 2026-11-29）在本篇之前为深度文 2 篇、轻量文 1 篇、分类 4 类；本篇草稿按同一口径为 829 个汉字。使用 Python 3.13.5 执行内置回归测试 7 项，全部通过；demo JSONL 回放退出码为 0。
- 结果：预检显示若本篇在当前提交周成功落库，周配额将达到深度文 2 篇、轻量文 2 篇、分类 5 类。提交时间与发布后索引/历史 SHA 验收仍以远端回读为准。
- 状态：候选，等待本轮远端回读及下一独立窗口复核。


## 2026-11-29

### IMP-018
- 日期：2026-11-29
- 问题：上传后的文章 Blob 中，非法 UTF-8 测试输入的转义与本地草稿不一致，导致测试用例没有实际命中 UTF-8 解码失败分支。
- 证据等级：P0
- 根因：跨工具传递 Markdown 字符串时，JavaScript 字符串转义改变了 Python bytes literal；本地测试针对草稿执行，未在发布后重新执行远端回读的最终代码块。
- 改进（候选）：发布后从远端回读最终文章 Blob，再提取实际代码块执行测试；构造非法字节时优先使用 bytes([0xFF])，避免多层字符串转义歧义。
- 验证方式：将测试改为 parse_untrusted_json(b'{"name":"' + bytes([0xFF]) + b'"}')，对最终文章代码执行 unittest，并回读最终 Blob SHA。
- 结果：修正后的本地回归测试 9 项全部通过；远端最终 Blob 与修正内容一致。
- 状态：候选，待后续独立轮次验证。


## 2026-12-04

### IMP-019
- 日期：2026-12-04
- 问题：README 的“最新文章”列表遗漏了已存在于 main、日期索引和主题索引中的 2026-11-02 文章。
- 证据等级：P0
- 根因：上轮生成 README 时只更新了统计与日期导航，没有把最新归档文章插入“最新文章”列表；发布后验收已发现但尚未修正。
- 改动：在 README“最新文章”列表顶部补入 2026-11-02 文章链接；不改动文章正文、两份索引、统计数字或历史文章。
- 验证方式：确认目标文章路径存在于完整递归 Git Tree；确认日期索引和主题索引均含该路径；发布后回读 README 并逐项验证链接路径与新 Blob SHA。
- 结果：本轮修复提交后回读验收为准。
- 状态：候选，等待后续独立窗口验证无副作用。

## 2027-01-01

### IMP-020
- 日期：2027-01-01
- 问题：ROADMAP.md 的当前状态停留在 312 篇文章、覆盖 2026-01-01 至 2026-11-06、缺口待补，与仓库实际的 367 篇文章、全年 365 个自然日全覆盖不一致。
- 证据等级：P0
- 根因：补档期间每轮只同步 README、INDEX_BY_DATE.md 与 INDEX_BY_TOPIC.md，没有同步 ROADMAP.md；check_repository.py 也没有校验 ROADMAP.md 的统计数字。
- 改进：更新 ROADMAP.md 的当前状态、近期与中期描述；在 scripts/check_repository.py 增加 check_roadmap()，校验 ROADMAP.md 的文章数、日期范围与自然日数同实际文章一致。
- 验证方式：运行 python scripts/check_repository.py 应输出 OK；check_roadmap() 对错误文章数、错误日期范围与错误自然日数应分别返回错误。
- 结果：本地 check_repository.py 通过；错误输入校验见本轮验证记录。
- 状态：已采用

### IMP-021
- 日期：2027-01-01
- 问题：仓库曾把文章预写到 2027-06-18 等未来日期（晚于当天 2027-01-01 的文章共 168 篇），与真实日期不符。
- 证据等级：P0
- 根因：此前按日期递增批量生成文章时没有以当天日期为上限，发布后也没有检查文章日期是否超过当天。
- 改进：撤下 168 篇日期晚于 2027-01-01 的文章（内容保留在 git 历史），同步 INDEX_BY_DATE.md、INDEX_BY_TOPIC.md、README.md 与 ROADMAP.md 统计；确立规则：daily 只写当天或过去日期，不预写未来。修复 api_update.py：删除条目若不在远端树中则跳过，避免推送报 422。
- 验证方式：运行 python scripts/check_repository.py 输出 OK；远端 main 的 2027 目录只保留 01-January，2027/06-June 返回 404；GitHub Actions check-repository 成功。
- 结果：check_repository.py 输出 OK: 368 articles, 8 categories, indexes in sync, README statistics match；远端 main 74558e5；CI run 53079709081 success。
- 状态：已采用

### IMP-022
- 日期：2027-01-01
- 问题：README 缺少「快速开始 / 用法 / 贡献 / 许可证」章节，仓库缺少 .gitignore，repo-doctor 扫描报 5 个 warning。
- 证据等级：P0
- 根因：README 以文章索引为主，未补充使用与治理章节；仓库此前没有提交忽略规则。
- 改进：README 末尾新增快速开始、用法、贡献、许可证 4 个章节；新增 .gitignore（__pycache__/、*.py[cod]、.DS_Store、Thumbs.db）；不改动文章、索引与统计。
- 验证方式：python scripts/check_repository.py 输出 OK；repo-doctor 扫描 daily 输出 0 findings；GitHub Actions check-repository 成功。
- 结果：check_repository.py OK；repo-doctor 0 findings；远端 main ce188b9；CI run 53082918486 success。
- 状态：已采用

### IMP-023
- 日期：2027-01-01
- 问题：IMPROVEMENT_LOG 的 IMP-021 已确立「只写当天或过去日期」规则，但 QUALITY_GATE.md 与 CONTRIBUTING.md 没有写入这条约束，规则只存在于日志里。
- 证据等级：P0
- 根因：未来日期文章纠正后只更新了日志与索引，没有把新约束固化到发布门禁与发布规范。
- 改动：QUALITY_GATE.md 的 A. 内容新增「归档日期不得晚于发布当天：只写当天或过去日期，不预写未来文章」；CONTRIBUTING.md 发布规范新增第 4 条同一规则，后续条目顺延为 5–7。
- 验证方式：运行 python scripts/check_repository.py 输出 OK；repo-doctor 扫描 daily 输出 0 findings；检查两个文件保持 CRLF。
- 结果：check_repository.py OK；repo-doctor 0 findings；CI check-repository success。
- 状态：已采用

### IMP-024
- 日期：2027-01-01
- 问题：IMPROVEMENT_LOG 的 IMP-021 与 IMP-023 已确立「只写当天或过去日期」规则并写入 QUALITY_GATE.md 与 CONTRIBUTING.md，但 scripts/check_repository.py 只校验路径与文件名的日期格式，不比较当前日期，未来日期文章仍能通过本地与 CI 门禁。
- 证据等级：P0
- 根因：日期校验只做了格式与目录一致性，没有与当天日期比较；规则只停留在文档层面。
- 改动：scripts/check_repository.py 增加 current_day()（UTC+8）与 --today YYYY-MM-DD 参数，main() 对 file_date > today 的文章报错并返回 1；QUALITY_GATE.md 与 CONTRIBUTING.md 的日期规则补充脚本门禁说明。
- 验证方式：python scripts/check_repository.py 输出 OK；--today 2026-12-31 应报 2027-01-01 文章为未来日期并返回 1；--today 2027-01-01 输出 OK；--today bad 返回 2；repo-doctor 扫描 daily 输出 0 findings。
- 结果：check_repository.py OK；--today 2026-12-31 报 1 issue 返回 1；--today 2027-01-01 OK；--today bad 返回 2；repo-doctor 0 findings。
- 状态：已采用

### IMP-025
- 日期：2027-01-01
- 问题：daily README 的「总文章数」只由 scripts/check_repository.py 校验；IMPROVEMENT_LOG 的 IMP-024 新增的未来日期检查也没有写入 REGRESSION_CHECKLIST.md 的发布后断言。
- 证据等级：P0
- 根因：README 统计行没有给 repo-doctor 的 stale-counts 检查提供标记；回归清单停留在旧版断言。
- 改动：README 的「总文章数：368」行追加 repo-doctor:count 标记（368 与 "2026/**/*.md" "2027/**/*.md"），让 repo-doctor 的 stale-counts 校验总数；REGRESSION_CHECKLIST.md 发布后断言新增第 12 条「所有文章日期不晚于今天（UTC+8），scripts/check_repository.py 通过」。
- 验证方式：python scripts/check_repository.py 输出 OK；repo-doctor 扫描 daily 输出 0 findings（stale-counts 计数 368 一致）；临时把标记数字改成 999 时 repo-doctor 报 count mismatch，改回 368 后恢复 0 findings。
- 结果：check_repository.py OK；repo-doctor 扫描 daily 0 findings；临时 999 报 count mismatch 后改回 368 恢复 0 findings。
- 状态：已采用

### IMP-026
- 日期：2027-01-01
- 问题：daily 的 scripts/check_repository.py 是唯一的质量门禁脚本，但没有单元测试，check_roadmap、frontmatter 解析、未来日期检查等逻辑只能靠整仓运行间接覆盖。
- 证据等级：P0
- 根因：仓库此前没有测试文件与测试步骤，CI 只执行整仓检查。
- 改动：新增 scripts/test_check_repository.py（unittest，14 项），覆盖 parse_frontmatter、strip_code、local_links、check_roadmap 三种错误、current_day、parse_today 与 check_future_dates；把 main() 中的未来日期检查抽为 check_future_dates(dated_articles, today)；quality-gate.yml 新增「Run script unit tests」步骤；README 用法补充测试命令。
- 验证方式：python -m unittest discover -s scripts -p "test_*.py" 全部通过；python scripts/check_repository.py 输出 OK；repo-doctor 扫描 daily 输出 0 findings。
- 结果：14 项脚本单元测试通过；check_repository.py OK；repo-doctor 0 findings。
- 状态：已采用

### IMP-027
- 日期：2027-01-01
- 问题：scripts/check_repository.py 只检查索引链接集合是否与文章集合一致、有无重复与未知文章，不检查文章在日期索引/主题索引中的分组归属；文章被放进错误日期标题或错误分类标题下仍能通过门禁。
- 证据等级：P0
- 根因：索引一致性检查停留在「集合相等」层面，没有解析 `## ` 分组标题与链接的对应关系。
- 改动：scripts/check_repository.py 新增 check_index_grouping(index_date, index_topic)：日期索引中链接文件名日期前缀必须等于所在 `## YYYY-MM-DD` 标题；主题索引中同一标题下文章分类必须一致，同一分类不得出现在多个标题下；main() 调用该函数。scripts/test_check_repository.py 新增 4 项测试；QUALITY_GATE.md E 节、REGRESSION_CHECKLIST.md 第 13 条与 ROADMAP 检查说明同步。
- 验证方式：python scripts/check_repository.py 输出 OK；python -m unittest discover -s scripts -p "test_*.py" 18 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK（368 篇文章，索引分组 0 错误）；18 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-028
- 日期：2027-01-01
- 问题：scripts/check_repository.py 只检查 frontmatter 必填字段非空以及 date/category 与路径一致，不校验 difficulty、reading_time、python_version 的取值或格式；新文章把 difficulty 写成任意字符串、reading_time 写成非数字、python_version 写成不完整版本号仍能通过门禁。
- 证据等级：P0
- 根因：frontmatter 校验停留在「存在且非空」，没有字段格式规则。
- 改动：scripts/check_repository.py 新增 check_frontmatter_fields(rel, frontmatter)：difficulty 必须是 beginner / intermediate / advanced 之一，reading_time 必须以数字开头（如 `8` 或 `5 min`），python_version 去掉引号后必须形如 `3.11+`；main() 调用该函数。scripts/test_check_repository.py 新增 4 项测试；README 用法、QUALITY_GATE.md A 节、REGRESSION_CHECKLIST.md 第 14 条与 ROADMAP 检查说明同步。
- 验证方式：python scripts/check_repository.py 输出 OK（现有 368 篇全部通过）；python -m unittest discover -s scripts -p "test_*.py" 22 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK（368 篇文章，frontmatter 字段格式 0 错误）；22 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-029
- 日期：2027-01-01
- 问题：scripts/check_repository.py 不检查文章一级标题与 frontmatter title 是否一致；新文章改标题时只改一处仍能通过门禁，索引标题与正文标题会不一致。
- 证据等级：P0
- 根因：frontmatter 校验只覆盖字段本身，没有比对正文一级标题。
- 改动：scripts/check_repository.py 新增 check_title_heading(rel, title, text)：在 frontmatter 之后的正文里找第一个 `# ` 一级标题，存在时必须与 frontmatter title 一致（去掉首尾引号比较），没有一级标题的历史文章豁免；main() 调用该函数。scripts/test_check_repository.py 新增 3 项测试；README 用法、QUALITY_GATE.md A 节、REGRESSION_CHECKLIST.md 第 15 条与 ROADMAP 检查说明同步。
- 验证方式：python scripts/check_repository.py 输出 OK（现有 368 篇全部通过：363 篇一级标题一致、5 篇无一级标题豁免）；python -m unittest discover -s scripts -p "test_*.py" 25 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK；25 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-030
- 日期：2027-01-01
- 问题：scripts/check_repository.py 不检查文章里的 python 代码块能否编译；2026-08-19 的《在发布说明中链接相关提交》把 shell 命令 `git log --oneline -10` 标成了 python，长期未被发现。
- 证据等级：P0
- 根因：门禁只校验 frontmatter、标题、索引与链接，没有解析代码块语言标记与语法。
- 改动：scripts/check_repository.py 新增 check_python_snippets(rel, text)：抽取 ```python 代码块用 compile() 校验语法，报错含块序号与行号；main() 调用。修正 2026-08-19 文章代码块语言标记 python → bash（仅改标记，不改内容）。scripts/test_check_repository.py 新增 4 项测试；QUALITY_GATE.md B 节、README 用法、REGRESSION_CHECKLIST.md 第 16 条与 ROADMAP 检查说明同步。
- 验证方式：python scripts/check_repository.py 输出 OK（368 篇全部通过，255 个 python 代码块可编译）；python -m unittest discover -s scripts -p "test_*.py" 29 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK；29 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-031
- 日期：2027-01-01
- 问题：scripts/check_repository.py 只检查 frontmatter 必填字段存在与 difficulty/reading_time/python_version 格式，不校验 tags、dependencies、series 的列表与引号格式；2026-10-29 的《rebase 后别只看最终 diff》把 series 写成未加引号的 `Git 变更审查`，与其余文章不一致。
- 证据等级：P0
- 根因：frontmatter 字段格式校验未覆盖列表字段与字符串引号约定。
- 改动：scripts/check_repository.py 的 check_frontmatter_fields 增加 tags 必须是非空列表、dependencies 必须是列表、series 必须是 null 或带双引号字符串；修正 2026-10-29 文章 series 为带引号字符串（仅补引号，不改内容）。scripts/test_check_repository.py 新增 3 项测试；QUALITY_GATE.md A 节、README 用法与 REGRESSION_CHECKLIST.md 第 17 条同步。
- 验证方式：python scripts/check_repository.py 输出 OK（368 篇全部通过）；python -m unittest discover -s scripts -p "test_*.py" 32 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK；32 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-032
- 日期：2027-01-01
- 问题：scripts/check_repository.py 只校验日期索引的 `## YYYY-MM-DD` 标题降序，不校验主题索引每个分类内条目是否按日期降序；手工插入旧文章时可能破坏排序而门禁无感。
- 证据等级：P0
- 根因：索引排序检查只覆盖日期索引标题。
- 改动：scripts/check_repository.py 新增 check_topic_order(index_topic)：主题索引每个分类标题下的条目日期必须非递增（同日多篇允许），main() 调用。scripts/test_check_repository.py 新增 4 项测试；QUALITY_GATE.md、README 用法、REGRESSION_CHECKLIST.md 第 18 条与 ROADMAP 检查说明同步。
- 验证方式：python scripts/check_repository.py 输出 OK（现有 8 个分类条目均为日期降序）；python -m unittest discover -s scripts -p "test_*.py" 36 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK；36 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-033
- 日期：2027-01-01
- 问题：scripts/check_repository.py 的 check_title_heading 在文章缺少一级标题时直接跳过，5 篇历史文章（2026-10-25、2026-10-26、2026-10-27、2026-10-28、2026-11-01）没有 `# ` 标题却通过门禁，与其余文章结构不一致。
- 证据等级：P0
- 根因：标题检查只在存在 H1 时比较是否与 frontmatter title 一致，未把缺失 H1 当作错误。
- 改动：scripts/check_repository.py 的 check_title_heading 在缺失 H1 时返回 missing H1 heading 错误；为 5 篇历史文章按 frontmatter title 补一级标题（有补档说明的放在引用之后，仅补标题行，不改正文）。scripts/test_check_repository.py 更新缺失标题测试并新增引号 title 匹配测试（36 → 37 项）；README、QUALITY_GATE.md、REGRESSION_CHECKLIST.md 第 15 条与 ROADMAP 同步。
- 验证方式：python scripts/check_repository.py 输出 OK（368 篇全部通过）；python -m unittest discover -s scripts -p "test_*.py" 37 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK；37 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-034
- 日期：2027-01-01
- 问题：scripts/check_repository.py 只检查 README 中的文章总数、分类统计、最新日期文章出现与本地链接存在，不校验 README「最新文章」列表是否为最新 N 篇、日期倒序、标题与 frontmatter title 一致；手工维护列表可能漏掉新文章或标题过期。
- 证据等级：P0
- 根因：README 最新文章列表没有纳入门禁。
- 改动：scripts/check_repository.py 新增 check_readme_latest(readme, article_titles)：解析「## 最新文章」条目，校验格式、重复、未知文章、日期与文件名一致、标题与 frontmatter title 一致、日期非递增，且条目集合等于按日期倒序的最新 N 篇；main() 调用。scripts/test_check_repository.py 新增 LatestArticleTests 5 项（37 → 42）；README 用法、QUALITY_GATE.md E 节、REGRESSION_CHECKLIST.md 第 19 条与 ROADMAP 同步。
- 验证方式：python scripts/check_repository.py 输出 OK（现有 80 条最新文章全部通过）；python -m unittest discover -s scripts -p "test_*.py" 42 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK；42 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-035
- 日期：2027-01-01
- 问题：scripts/check_repository.py 不校验 IMPROVEMENT_LOG.md 的 IMP 编号与记录结构；手工追加改进记录时可能出现跳号、重复编号或漏写状态行。
- 证据等级：P0
- 根因：改进日志没有纳入质量门禁。
- 改动：scripts/check_repository.py 新增 check_improvement_log(log_text)：校验 IMP 编号唯一、从 IMP-001 连续无缺号、每条记录包含「- 状态：」行；main() 读取 IMPROVEMENT_LOG.md 并调用。scripts/test_check_repository.py 新增 ImprovementLogTests 4 项（42 → 46）；IMPROVEMENT_RECORD_SPEC.md、QUALITY_GATE.md G 节、REGRESSION_CHECKLIST.md 第 20 条与 ROADMAP 同步。
- 验证方式：python scripts/check_repository.py 输出 OK（现有 IMP-001 至 IMP-034 连续且均有状态行）；python -m unittest discover -s scripts -p "test_*.py" 46 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK；46 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-036
- 日期：2027-01-01
- 问题：scripts/check_repository.py 校验 README 的总文章数、分类统计与最新文章列表，但不校验 README 统计行的「最后更新 / 最新归档文章日期 / 起始日期 / 日期覆盖（起止日期、已覆盖自然日数、现有文章文件数） / 历史重复日期说明」；文章增减后这些手写数字可能过期。
- 证据等级：P0
- 根因：README 统计行只有总文章数与分类统计纳入门禁。
- 改动：scripts/check_repository.py 新增 check_readme_stats(readme, article_dates, article_count)：校验最后更新与最新归档文章日期等于最新文章日期、起始日期等于最早文章日期、日期覆盖的起止日期/自然日数/文章文件数正确、历史重复日期列表与实际重复日期及篇数一致；main() 调用。scripts/test_check_repository.py 新增 ReadmeStatsTests 6 项（46 → 52）；README 用法、QUALITY_GATE.md E 节、REGRESSION_CHECKLIST.md 第 21 条与 ROADMAP 同步。
- 验证方式：python scripts/check_repository.py 输出 OK（368 篇文章、2026-01-01 至 2027-01-01、366 个自然日、重复日期 2026-10-07 与 2026-10-11）；python -m unittest discover -s scripts -p "test_*.py" 52 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK；52 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-037
- 日期：2027-01-01
- 问题：scripts/check_repository.py 校验索引链接集合、分组归属与日期排序，但不校验索引标题本身：重复的 `## YYYY-MM-DD` 标题、空标题（标题下没有文章）、非日期格式的日期索引标题都不会报错。
- 证据等级：P0
- 根因：索引检查只覆盖每篇文章的归属与排序，没有覆盖标题集合。
- 改动：scripts/check_repository.py 新增 check_index_headings(index_date, index_topic)：日期索引标题必须唯一、格式为 YYYY-MM-DD 且每个标题下至少有一篇文章，主题索引标题必须唯一且每个分类标题下至少有一篇文章，缺标题也报错；main() 调用。scripts/test_check_repository.py 新增 IndexHeadingTests 6 项（52 → 58）；README 用法、QUALITY_GATE.md E 节、REGRESSION_CHECKLIST.md 第 22 条与 ROADMAP 同步。
- 验证方式：python scripts/check_repository.py 输出 OK（366 个日期标题与 8 个分类标题均唯一且非空）；python -m unittest discover -s scripts -p "test_*.py" 58 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK；58 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-038
- 日期：2027-01-01
- 问题：scripts/check_repository.py 校验 README「最新文章」标题与 frontmatter title 一致，但不校验 INDEX_BY_DATE.md 与 INDEX_BY_TOPIC.md 中文章链接文字；实际有 17 篇历史文章（2026-02 至 2026-10）的索引标题是早期英文 slug 或去标点写法，与 frontmatter title 不一致。
- 证据等级：P0
- 根因：索引检查只覆盖链接集合、分组与排序，没有覆盖链接文字。
- 改动：scripts/check_repository.py 新增 check_index_titles(index_date, index_topic, article_titles)：两个索引中每篇文章的链接文字必须等于 frontmatter title，否则报「title for <rel> does not match frontmatter title」；main() 调用。修正 INDEX_BY_DATE.md 与 INDEX_BY_TOPIC.md 中 17 篇文章的链接文字（只改索引标题，不改文章内容）。scripts/test_check_repository.py 新增 IndexTitleTests 4 项（58 → 62）；README 用法、QUALITY_GATE.md E 节、REGRESSION_CHECKLIST.md 第 23 条与 ROADMAP 同步。
- 验证方式：python scripts/check_repository.py 输出 OK（368 篇文章在两个索引中的标题全部与 frontmatter title 一致）；python -m unittest discover -s scripts -p "test_*.py" 62 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK；62 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-039
- 日期：2027-01-01
- 问题：scripts/check_repository.py 校验文章必需的一级标题与 frontmatter title 一致，但不校验正文标题层级；文章若在 H1 后直接跳到 H3 等跳级写法，门禁无感。
- 证据等级：P0
- 根因：标题检查只覆盖 H1 与 title 的一致性。
- 改动：scripts/check_repository.py 新增 check_heading_levels(rel, text)：取 frontmatter 之后的正文并剥离代码块，相邻标题级别递增超过 1 时报「heading level jumps from Hn to Hm」；main() 调用。scripts/test_check_repository.py 新增 HeadingLevelTests 4 项（62 → 66）；README 用法、QUALITY_GATE.md E 节、REGRESSION_CHECKLIST.md 第 24 条与 ROADMAP 同步。
- 验证方式：python scripts/check_repository.py 输出 OK（368 篇文章正文标题层级无跳级）；python -m unittest discover -s scripts -p "test_*.py" 66 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK；66 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-040
- 日期：2027-01-01
- 问题：scripts/check_repository.py 校验正文标题层级与 python 代码块语法，但不校验代码围栏是否闭合、Markdown 表格列数是否一致；未闭合围栏会让后续正文被当作代码块，表格错列会导致渲染错乱。
- 证据等级：P0
- 根因：Markdown 结构检查只覆盖标题层级。
- 改动：scripts/check_repository.py 新增 check_markdown_structure(rel, text)：按行跟踪 ``` / ~~~ 围栏（关闭行须同字符且不短于打开行），文件结束仍在围栏内报「unclosed code fence opened at line N」；剥离代码块后对表头行与分隔行比较列数（忽略转义 \|），不一致报「table header has X columns but separator has Y (line N)」；main() 调用。scripts/test_check_repository.py 新增 MarkdownStructureTests 4 项（66 → 70）；README 用法、QUALITY_GATE.md E 节、REGRESSION_CHECKLIST.md 第 25 条与 ROADMAP 同步。
- 验证方式：python scripts/check_repository.py 输出 OK（368 篇文章围栏闭合、表格列数一致）；python -m unittest discover -s scripts -p "test_*.py" 70 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK；70 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-041
- 日期：2027-01-02
- 问题：scripts/check_repository.py 校验日期索引的标题、分组与链接文字，但不校验日期索引条目末尾的「— category」后缀与文章 frontmatter category 是否一致；分类改动后索引后缀可能过期而门禁不报。
- 证据等级：P0
- 根因：索引检查只覆盖标题、分组归属与链接文字。
- 改动：scripts/check_repository.py 新增 check_index_date_categories(index_date, article_categories)：解析日期索引中以「- [」开头的条目，校验格式为 `- [title](路径) — category` 且 category 等于文章 frontmatter category，格式不符报「malformed entry」，不一致报「category X for 路径 does not match frontmatter category Y」；main() 传入由文章目录（已与 frontmatter 校验一致）构建的分类映射。scripts/test_check_repository.py 新增 IndexDateCategoryTests 4 项（70 → 74）；README 用法、ROADMAP、QUALITY_GATE.md E 节与 REGRESSION_CHECKLIST.md 第 26 条同步。
- 验证方式：python scripts/check_repository.py 输出 OK（369 篇文章日期索引分类后缀一致）；python -m unittest discover -s scripts -p "test_*.py" 74 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK；74 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-042
- 日期：2027-01-02
- 问题：scripts/check_repository.py 校验主题索引的分组归属、日期降序与标题文字，但不校验条目行首日期与链接文章文件名日期是否一致；主题索引日期写错时门禁不报。
- 证据等级：P0
- 根因：主题索引检查只覆盖分类归属、排序与标题。
- 改动：scripts/check_repository.py 新增 check_topic_dates(index_topic, article_dates)：解析主题索引条目 `- YYYY-MM-DD — [title](路径)`，校验行首日期等于文件名日期，格式不符报「malformed entry」，不一致报「date X for 路径 does not match filename date Y」；main() 传入由文章列表构建的「路径 → 文件名日期」映射。scripts/test_check_repository.py 新增 TopicDateTests 4 项（74 → 78）；README 用法、ROADMAP、QUALITY_GATE.md E 节与 REGRESSION_CHECKLIST.md 第 27 条同步。
- 验证方式：python scripts/check_repository.py 输出 OK（369 篇文章主题索引日期与文件名一致）；python -m unittest discover -s scripts -p "test_*.py" 78 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK；78 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-043
- 日期：2027-01-02
- 问题：scripts/check_repository.py 校验日期索引的分组归属、日期标题与分类后缀，但不校验同一日期标题下多篇条目的顺序；同一天存在两篇文章时日期索引顺序写乱门禁不报。
- 证据等级：P0
- 根因：日期索引检查只覆盖标题、日期与分类，没有分组内顺序检查。
- 改动：scripts/check_repository.py 新增 check_index_date_order(index_date)：解析日期索引条目 `- [title](路径) — category`，在同一 `## YYYY-MM-DD` 标题下比较链接文件名，出现比前一条更小的文件名时报「entries are not in ascending filename order」；main() 调用该检查。scripts/test_check_repository.py 新增 IndexDateOrderTests 4 项（78 → 82）；ROADMAP、QUALITY_GATE.md E 节与 REGRESSION_CHECKLIST.md 第 28 条同步。
- 验证方式：python scripts/check_repository.py 输出 OK（369 篇文章日期索引同日条目按文件名升序）；python -m unittest discover -s scripts -p "test_*.py" 82 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK；82 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-044
- 日期：2027-01-02
- 问题：scripts/check_repository.py 校验文章日期不晚于今天，但不校验 IMPROVEMENT_LOG.md 中各 IMP 记录的「- 日期：」行；改进记录写成未来日期或非法日期时门禁不报。
- 证据等级：P0
- 根因：改进日志检查只覆盖编号唯一/连续与状态行。
- 改动：scripts/check_repository.py 新增 check_improvement_log_dates(log_text, today)：解析每条 IMP 记录的 `- 日期：` 行，日期非法报「invalid date」，晚于今天（UTC+8）报「date X is in the future」；没有日期行的历史条目跳过；main() 传入 today 调用。scripts/test_check_repository.py 新增 ImprovementLogDateTests 4 项（82 → 86）；ROADMAP、QUALITY_GATE.md G 节与 REGRESSION_CHECKLIST.md 第 29 条同步。
- 验证方式：python scripts/check_repository.py 输出 OK（369 篇文章与改进记录日期合法且不晚于今天）；python -m unittest discover -s scripts -p "test_*.py" 86 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK；86 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-045
- 日期：2027-01-02
- 问题：根目录新增或改名文档后，README 可能漏掉链接，读者无法从首页找到该文档；门禁只校验 README 本地链接不悬空，不校验覆盖全部根目录文档。
- 证据等级：P0
- 根因：README 链接检查是单向的（README → 目标存在），没有反向覆盖检查。
- 改动：scripts/check_repository.py 新增 check_readme_docs(readme, doc_names)：根目录每个 `.md`（README.md 自身除外）必须在 README 中以 `(文件名)` 链接出现，缺失报「README.md: missing link to 文件名」；main() 收集根目录 Markdown 后调用。scripts/test_check_repository.py 新增 ReadmeDocLinkTests 4 项（86 → 90）；ROADMAP、QUALITY_GATE.md G 节与 REGRESSION_CHECKLIST.md 第 30 条同步。
- 验证方式：python scripts/check_repository.py 输出 OK（10 个根目录文档均在 README 链接）；python -m unittest discover -s scripts -p "test_*.py" 90 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK；90 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-046
- 日期：2027-01-02
- 问题：部分历史文章的 frontmatter tags 含重复标签（如 `engineering, engineering, verification`），门禁只校验 tags 是非空列表，不检查重复与空项，36 篇文章的重复标签一直未被发现。
- 证据等级：P0
- 根因：check_frontmatter_fields 只检查 tags 的方括号与非空，没有解析列表元素。
- 改动：scripts/check_repository.py 新增 check_frontmatter_tags(rel, tags)：解析 tags 列表元素，空项报「contains an empty tag」，重复项报「contains duplicate tag 'xxx'」；main() 调用该检查；修复 36 篇历史文章重复的 engineering 标签（tags 行去重，不改正文）。scripts/test_check_repository.py 新增 FrontmatterTagTests 5 项（90 → 95）；ROADMAP、QUALITY_GATE.md A 节与 REGRESSION_CHECKLIST.md 第 17 条同步。
- 验证方式：python scripts/check_repository.py 输出 OK（369 篇文章 tags 无重复与空项）；python -m unittest discover -s scripts -p "test_*.py" 95 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK；95 项测试通过；repo-doctor 0 findings。
- 状态：已采用

### IMP-047
- 日期：2027-01-02
- 问题：文章 frontmatter 的 dependencies 列表与 tags 一样只校验方括号，不检查元素重复与空项；写错依赖列表（如重复条目）时门禁不报。
- 证据等级：P0
- 根因：check_frontmatter_fields 只检查 dependencies 的方括号，没有解析列表元素。
- 改动：scripts/check_repository.py 新增 check_frontmatter_dependencies(rel, dependencies)：解析 dependencies 列表元素，空项报「contains an empty item」，重复项报「contains duplicate item 'xxx'」；空列表 `[]` 跳过；main() 调用该检查。scripts/test_check_repository.py 新增 DependencyListTests 5 项（95 → 100）；ROADMAP、QUALITY_GATE.md A 节与 REGRESSION_CHECKLIST.md 第 17 条同步。
- 验证方式：python scripts/check_repository.py 输出 OK（369 篇文章 dependencies 无重复与空项）；python -m unittest discover -s scripts -p "test_*.py" 100 项通过；repo-doctor 扫描 daily 0 findings。
- 结果：check_repository.py OK；100 项测试通过；repo-doctor 0 findings。
- 状态：已采用
