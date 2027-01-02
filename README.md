# Daily-Tech-Share

每日技术分享：面向开发者的可运行技术实践、工程经验与趋势观察。

## 仓库统计

- 总文章数：370 <!-- repo-doctor:count 370 "2026/**/*.md" "2027/**/*.md" -->
- 最后更新：2027-01-02（最新归档文章日期：2027-01-02）
- 覆盖分类：python、ai-tools、security、git-github、automation、open-source、engineering、trends
- 分类统计：python 51、ai-tools 45、security 46、git-github 42、automation 46、open-source 42、engineering 50、trends 48
- 起始日期：2026-01-01
- 日期覆盖：2026-01-01 至 2027-01-02，共 367 个已覆盖自然日；现有文章文件 370 篇。2026 年全年 365 天已全部覆盖；历史文件中 2026-10-07（2 篇）、2026-10-11（2 篇）、2027-01-02（2 篇），未擅自删除历史文件。

## 最新文章

- [2027-01-02 — 启动脚本别用 sleep 猜时间：轮询等待依赖端口就绪并设置总时限](2027/01-January/automation/2027-01-02-wait-for-port-ready.md)
- [2027-01-02 — 模型生成的 Python 别直接 exec：用 AST 白名单检查导入与危险调用](2027/01-January/ai-tools/2027-01-02-model-code-ast-check.md)
- [2027-01-01 — 引入依赖前先查许可证兼容性：用规则矩阵挡住 GPL/AGPL 混入宽松项目](2027/01-January/open-source/2027-01-01-license-compatibility-check.md)
- [2026-12-31 — 看起来一样的字符为什么不相等：比较与存储前先做 Unicode 规范化](2026/12-December/python/2026-12-31-unicode-normalization.md)
- [2026-12-30 — .gitignore 别漏掉该忽略的：用简化匹配规则审计常见敏感与生成文件](2026/12-December/git-github/2026-12-30-gitignore-audit.md)
- [2026-12-29 — 别只要求 8 位加数字：用长度、黑名单与熵估算检查密码强度](2026/12-December/security/2026-12-29-password-strength-check.md)
- [2026-12-28 — 检索结果别只看最高分：用阈值与 top1-top2 间隔判断是否可信](2026/12-December/trends/2026-12-28-retrieval-confidence-gate.md)
- [2026-12-27 — 批处理跑完别只打一行 done：用结果报告汇总成败与耗时](2026/12-December/automation/2026-12-27-batch-run-report.md)
- [2026-12-26 — JSON 序列化别堆 if：用 singledispatch 按类型扩展编码器](2026/12-December/python/2026-12-26-singledispatch-json-encoder.md)
- [2026-12-25 — 下游挂了别一直硬等：用断路器在失败过多时快速拒绝](2026/12-December/engineering/2026-12-25-circuit-breaker.md)
- [2026-12-24 — 代码生成评测别只看一次通过率：用 pass@k 的无偏估计衡量多次采样](2026/12-December/trends/2026-12-24-pass-at-k-estimator.md)
- [2026-12-23 — 日志和导出别存成 JSON 数组：用 JSON Lines 逐行解析并报告行号](2026/12-December/python/2026-12-23-ndjson-stream-parse.md)
- [2026-12-22 — 下载链接别永久有效：用 HMAC 签名与过期时间保护资源 URL](2026/12-December/security/2026-12-22-signed-url-expiring-hmac.md)
- [2026-12-21 — 上下文快满了？用可解释的字符规则估算 token 并裁剪消息](2026/12-December/ai-tools/2026-12-21-token-estimate-and-trim.md)
- [2026-12-20 — 发布说明别手写：从规范提交生成分组 CHANGELOG](2026/12-December/open-source/2026-12-20-changelog-from-commits.md)
- [2026-12-19 — 缓存别只存不管：用 TTL 与 LRU 控制过期和容量](2026/12-December/engineering/2026-12-19-ttl-lru-cache.md)
- [2026-12-18 — 分支名别随手起：用脚本校验 type/slug 并自动从标题生成](2026/12-December/git-github/2026-12-18-branch-name-convention.md)
- [2026-12-17 — 重试别所有客户端一起冲：用 full/equal/decorrelated jitter 打散退避](2026/12-December/automation/2026-12-17-retry-backoff-jitter.md)
- [2026-12-16 — API Key 别自己拼随机数：用 secrets 生成、哈希存储与脱敏展示](2026/12-December/security/2026-12-16-secrets-api-key-lifecycle.md)
- [2026-12-15 — 关键词和向量分数不能直接相加：用 RRF 融合两路检索结果](2026/12-December/trends/2026-12-15-rrf-hybrid-retrieval.md)
- [2026-12-14 — 日志文件别无限变大：用大小阈值与保留份数做轮转](2026/12-December/automation/2026-12-14-log-rotation-by-size.md)
- [2026-12-13 — 开源仓库别缺治理文件：用一个脚本检查 README、LICENSE、贡献与安全说明](2026/12-December/open-source/2026-12-13-repo-governance-files-check.md)
- [2026-12-12 — 接口限流别用固定窗口：用令牌桶控制突发与平均速率](2026/12-December/engineering/2026-12-12-token-bucket-rate-limit.md)
- [2026-12-11 — Agent 别在同一个工具调用上打转：用步数上限与重复调用检测兜底](2026/12-December/ai-tools/2026-12-11-agent-call-guard.md)
- [2026-12-10 — 别自己发明验证码算法：用 HOTP/TOTP 实现可验证的两步验证](2026/12-December/security/2026-12-10-totp-hotp-rfc6238.md)
- [2026-12-09 — 贡献者名单别手抄：解析 git log 并按邮箱合并作者](2026/12-December/git-github/2026-12-09-contributors-from-git-log.md)
- [2026-12-08 — 二进制协议别靠字符串拼：用 struct 解析帧、长度与 CRC 校验](2026/12-December/python/2026-12-08-struct-binary-frame-parser.md)
- [2026-12-07 — 模型说“90% 确定”真的准吗：用 ECE 衡量置信度校准](2026/12-December/trends/2026-12-07-confidence-calibration-ece.md)
- [2026-12-06 — 流式响应别用 split 硬切：按规范解析 SSE 事件流](2026/12-December/ai-tools/2026-12-06-sse-event-stream-parser.md)
- [2026-12-05 — 批处理别一次开一百个线程：用有界线程池收集每个任务的成败](2026/12-December/automation/2026-12-05-bounded-batch-runner.md)
- [2026-12-04 — 日志里缺请求 ID？用 contextvars 在线程和协程间传递上下文](2026/12-December/python/2026-12-04-contextvars-request-id.md)
- [2026-12-03 — 导出表格别让单元格变成公式：CSV 公式注入与防护前缀](2026/12-December/security/2026-12-03-csv-formula-injection-guard.md)
- [2026-12-02 — RAG 检索别把相似片段都塞进去：用 MMR 做多样性重排](2026/12-December/trends/2026-12-02-mmr-diversity-rerank.md)
- [2026-12-01 — 提示词模板别到线上才缺变量：渲染前校验占位符与多余参数](2026/12-December/ai-tools/2026-12-01-prompt-template-variables.md)
- [2026-11-30 — 扩展名会骗人：用魔数识别文件真实类型再决定是否接收](2026/11-November/security/2026-11-30-upload-magic-bytes-guard.md)
- [2026-11-29 — 评测分数差 2% 别急着换模型：用置信区间与配对检验判断差异是否可信](2026/11-November/trends/2026-11-29-eval-confidence-and-paired-test.md)
- [2026-11-28 — 提交信息别随手写：用 Conventional Commits 校验器守住提交历史](2026/11-November/git-github/2026-11-28-commit-message-lint.md)
- [2026-11-27 — 环境变量别等跑一半才报错：启动前一次性校验必填项、类型与格式](2026/11-November/automation/2026-11-27-env-config-validate-at-startup.md)
- [2026-11-26 — 模型调用客户端别写死网络：注入传输层与时钟，让重试和超时可测试](2026/11-November/ai-tools/2026-11-26-llm-client-injectable-transport-clock.md)
- [2026-11-25 — JWT 校验别只解码不验签：固定算法白名单并检查 exp、nbf 与 aud](2026/11-November/security/2026-11-25-jwt-verify-algorithm-claims.md)
- [2026-11-24 — 文件编码别靠系统默认：显式 UTF-8、BOM 与换行处理](2026/11-November/python/2026-11-24-utf8-text-io-bom-newlines.md)
- [2026-11-23 — 提示词缓存别假设命中：从 usage 字段统计缓存命中率与节省](2026/11-November/trends/2026-11-23-prompt-cache-usage-report.md)
- [2026-11-22 — 清理旧文件先别直接删：用保留窗口、dry-run 与路径边界保护](2026/11-November/engineering/2026-11-22-prune-files-safely.md)
- [2026-11-21 — 开源贡献要能追溯：用 DCO 签名检查每个提交的 Signed-off-by](2026/11-November/open-source/2026-11-21-dco-signoff-check.md)
- [2026-11-20 — 换行别让 diff 整文件变红：用 .gitattributes 与检查脚本统一文本换行](2026/11-November/git-github/2026-11-20-line-endings-check.md)
- [2026-11-19 — cron 表达式别写错：写一个校验器与下次执行时间预览](2026/11-November/automation/2026-11-19-cron-expression-preview.md)
- [2026-11-18 — SQLite 写入别只靠自动提交：用显式事务与批量插入保证原子性](2026/11-November/python/2026-11-18-sqlite-explicit-transactions.md)
- [2026-11-17 — 给静态站点加 CSP 前先做审计：脚本来源、内联脚本与策略覆盖检查](2026/11-November/security/2026-11-17-csp-audit.md)
- [2026-11-16 — 翻页别用 offset：用稳定排序键实现游标分页](2026/11-November/engineering/2026-11-16-cursor-pagination.md)
- [2026-11-15 — 文件到达后别立刻处理：等文件稳定再读取](2026/11-November/automation/2026-11-15-wait-until-file-stable.md)
- [2026-11-14 — 发布版本号要对得上：用脚本校验 tag、清单文件与 CHANGELOG 一致](2026/11-November/open-source/2026-11-14-release-version-consistency.md)
- [2026-11-13 — RAG 切分要可复现：固定窗口、重叠与句子边界规则](2026/11-November/trends/2026-11-13-rag-chunking-reproducible.md)
- [2026-11-12 — 流式响应别无限等：给首 token 与总时长设置独立超时预算](2026/11-November/ai-tools/2026-11-12-stream-first-token-total-timeout.md)
- [2026-11-11 — 别把密码明文存库：用 PBKDF2、随机盐与恒定时间比较实现可升级的密码哈希](2026/11-November/security/2026-11-11-password-pbkdf2-storage.md)
- [2026-11-10 — 同一错误刷屏会淹没日志：用去重计数与时间窗口保留信号](2026/11-November/engineering/2026-11-10-log-dedup-window.md)
- [2026-11-09 — 金额别用浮点数：用 Decimal 解析、整数分存储与明确的拆分规则](2026/11-November/python/2026-11-09-decimal-money-cents.md)
- [2026-11-08 — 合并前先预演冲突：用 git merge-tree 在 CI 里检查合并结果](2026/11-November/git-github/2026-11-08-merge-tree-conflict-preview.md)
- [2026-11-07 — 生成文件别手动改：用脚本和 CI 检查生成结果是否漂移](2026/11-November/automation/2026-11-07-generated-file-drift-check.md)
- [2026-11-06 — 提交代码前先检查 Markdown 本地链接：给开源仓库加一个轻量守门器](2026/11-November/open-source/2026-11-06-markdown-local-link-checker.md)
- [2026-11-05 — 增量同步别只记最后运行时间：用 watermark 与重叠窗口接住迟到数据](2026/11-November/automation/2026-11-05-watermark-overlap-late-arrivals.md)
- [2026-11-04 — 对象 ID 不是权限：用 owner_id 把每次数据库读取绑定到当前用户](2026/11-November/security/2026-11-04-object-level-authorization-owner-scope.md)
- [2026-11-03 — 工具结果回填上下文前，先脱敏并设置输出预算](2026/11-November/ai-tools/2026-11-03-sanitize-and-bound-tool-results.md)
- [2026-11-02 — 处理跨时区时间前，先拒绝无时区时间并统一 UTC](2026/11-November/python/2026-11-02-utc-timestamp-normalization.md)
- [2026-11-01 — 离线协作不是传文件：用最小 CRDT 看懂多端状态合并](2026/11-November/trends/2026-11-01-local-first-crdt-grow-only-set.md)
- [2026-10-31 — 故障发生后才开日志太晚：用有界事件缓冲区保留现场](2026/10-October/engineering/2026-10-31-bounded-event-buffer.md)
- [2026-10-30 — 别在源码目录里测发布包：用临时虚拟环境验证 wheel 安装](2026/10-October/open-source/2026-10-30-python-wheel-installed-smoke-test.md)
- [2026-10-29 — rebase 后别只看最终 diff：用 git range-diff 审查提交序列](2026/10-October/git-github/2026-10-29-git-range-diff-review-rebased-series.md)
- [2026-10-28 — 接收不可信 JSON 前，先限制体积和嵌套深度](2026/10-October/security/2026-10-28-bound-untrusted-json-size-depth.md)
- [2026-10-27 — AI 工具调用先做离线回放：用 JSONL 回归适配器](2026/10-October/ai-tools/2026-10-27-ai-tool-call-offline-replay.md)
- [2026-10-26 — 批量重命名前先做计划：用 Python 预览冲突并回滚](2026/10-October/python/2026-10-26-python-safe-batch-rename.md)
- [2026-10-25 — Agent 工作流别只记最终答案：用 trace_id 串起工具调用](2026/10-October/trends/2026-10-25-agent-workflow-trace-context.md)
- [2026-10-24 — Python 长任务如何优雅停机：完成当前任务，再从结果文件续跑](2026/10-October/engineering/2026-10-24-python-graceful-shutdown-batch-jobs.md)
- [2026-10-23 — 发布 Python wheel 前，先核对包内文件与 RECORD](2026/10-October/open-source/2026-10-23-python-wheel-record-auditor.md)
- [2026-10-22 — 发布前做一份可核验清单：版本、测试、变更与回滚边界](2026/10-October/engineering/2026-10-22-release-evidence-checklist.md)
- [2026-10-21 — 依赖漏洞扫描结果如何处理：从告警到可追踪修复](2026/10-October/security/2026-10-21-vulnerability-triage-record.md)
- [2026-10-20 — 批量处理 CSV 前先验证列名：避免静默丢数据](2026/10-October/python/2026-10-20-csv-header-validation.md)
- [2026-10-19 — 评估 RAG 别只看几个案例：建立可复现的检索测试集](2026/10-October/trends/2026-10-19-rag-retrieval-testset.md)
- [2026-10-18 — 让配置错误尽早暴露：在程序启动时集中验证](2026/10-October/engineering/2026-10-18-startup-config-validation.md)
- [2026-10-17 — 引入开源依赖前先做清单：版本、许可证与来源都要留证](2026/10-October/open-source/2026-10-17-dependency-inventory.md)
- [2026-10-16 — 接口失败别无限重试：实现带上限的指数退避](2026/10-October/automation/2026-10-16-bounded-retry-backoff.md)

## 按主题浏览

- [Python](INDEX_BY_TOPIC.md#python)
- [AI Tools](INDEX_BY_TOPIC.md#ai-tools)
- [Security](INDEX_BY_TOPIC.md#security)
- [Git / GitHub](INDEX_BY_TOPIC.md#git--github)
- [Automation](INDEX_BY_TOPIC.md#automation)
- [Open Source](INDEX_BY_TOPIC.md#open-source)
- [Engineering](INDEX_BY_TOPIC.md#engineering)
- [Trends](INDEX_BY_TOPIC.md#trends)

## 按日期浏览

- [2027-01-01](INDEX_BY_DATE.md#2027-01-01)
- [2026-12-31](INDEX_BY_DATE.md#2026-12-31)
- [2026-12-30](INDEX_BY_DATE.md#2026-12-30)
- [2026-12-29](INDEX_BY_DATE.md#2026-12-29)
- [2026-12-28](INDEX_BY_DATE.md#2026-12-28)
- [2026-12-27](INDEX_BY_DATE.md#2026-12-27)
- [2026-12-26](INDEX_BY_DATE.md#2026-12-26)
- [2026-12-25](INDEX_BY_DATE.md#2026-12-25)
- [2026-12-24](INDEX_BY_DATE.md#2026-12-24)
- [2026-12-23](INDEX_BY_DATE.md#2026-12-23)
- [2026-12-22](INDEX_BY_DATE.md#2026-12-22)
- [2026-12-21](INDEX_BY_DATE.md#2026-12-21)
- [2026-12-20](INDEX_BY_DATE.md#2026-12-20)
- [2026-12-19](INDEX_BY_DATE.md#2026-12-19)
- [2026-12-18](INDEX_BY_DATE.md#2026-12-18)
- [2026-12-17](INDEX_BY_DATE.md#2026-12-17)
- [2026-12-16](INDEX_BY_DATE.md#2026-12-16)
- [2026-12-15](INDEX_BY_DATE.md#2026-12-15)
- [2026-12-14](INDEX_BY_DATE.md#2026-12-14)
- [2026-12-13](INDEX_BY_DATE.md#2026-12-13)
- [2026-12-12](INDEX_BY_DATE.md#2026-12-12)
- [2026-12-11](INDEX_BY_DATE.md#2026-12-11)
- [2026-12-10](INDEX_BY_DATE.md#2026-12-10)
- [2026-12-09](INDEX_BY_DATE.md#2026-12-09)
- [2026-12-08](INDEX_BY_DATE.md#2026-12-08)
- [2026-12-07](INDEX_BY_DATE.md#2026-12-07)
- [2026-12-06](INDEX_BY_DATE.md#2026-12-06)
- [2026-12-05](INDEX_BY_DATE.md#2026-12-05)
- [2026-12-04](INDEX_BY_DATE.md#2026-12-04)
- [2026-12-03](INDEX_BY_DATE.md#2026-12-03)
- [2026-12-02](INDEX_BY_DATE.md#2026-12-02)
- [2026-12-01](INDEX_BY_DATE.md#2026-12-01)
- [2026-11-30](INDEX_BY_DATE.md#2026-11-30)
- [2026-11-29](INDEX_BY_DATE.md#2026-11-29)
- [2026-11-28](INDEX_BY_DATE.md#2026-11-28)
- [2026-11-27](INDEX_BY_DATE.md#2026-11-27)
- [2026-11-26](INDEX_BY_DATE.md#2026-11-26)
- [2026-11-25](INDEX_BY_DATE.md#2026-11-25)
- [2026-11-24](INDEX_BY_DATE.md#2026-11-24)
- [2026-11-23](INDEX_BY_DATE.md#2026-11-23)
- [2026-11-22](INDEX_BY_DATE.md#2026-11-22)
- [2026-11-21](INDEX_BY_DATE.md#2026-11-21)
- [2026-11-20](INDEX_BY_DATE.md#2026-11-20)
- [2026-11-19](INDEX_BY_DATE.md#2026-11-19)
- [2026-11-18](INDEX_BY_DATE.md#2026-11-18)
- [2026-11-17](INDEX_BY_DATE.md#2026-11-17)
- [2026-11-16](INDEX_BY_DATE.md#2026-11-16)
- [2026-11-15](INDEX_BY_DATE.md#2026-11-15)
- [2026-11-14](INDEX_BY_DATE.md#2026-11-14)
- [2026-11-13](INDEX_BY_DATE.md#2026-11-13)
- [2026-11-12](INDEX_BY_DATE.md#2026-11-12)
- [2026-11-11](INDEX_BY_DATE.md#2026-11-11)
- [2026-11-10](INDEX_BY_DATE.md#2026-11-10)
- [2026-11-09](INDEX_BY_DATE.md#2026-11-09)
- [2026-11-08](INDEX_BY_DATE.md#2026-11-08)
- [2026-11-07](INDEX_BY_DATE.md#2026-11-07)
- [2026-11-06](INDEX_BY_DATE.md#2026-11-06)
- [2026-11-05](INDEX_BY_DATE.md#2026-11-05)
- [2026-11-04](INDEX_BY_DATE.md#2026-11-04)
- [2026-11-03](INDEX_BY_DATE.md#2026-11-03)
- [2026-11-02](INDEX_BY_DATE.md#2026-11-02)
- [2026-11-01](INDEX_BY_DATE.md#2026-11-01)
- [2026-10-29](INDEX_BY_DATE.md#2026-10-29)
- [2026-10-28](INDEX_BY_DATE.md#2026-10-28)
- [2026-10-27](INDEX_BY_DATE.md#2026-10-27)
- [2026-10-26](INDEX_BY_DATE.md#2026-10-26)
- [2026-10-25](INDEX_BY_DATE.md#2026-10-25)
- [2026-10-24](INDEX_BY_DATE.md#2026-10-24)
- [2026-10-23](INDEX_BY_DATE.md#2026-10-23)
- [2026-10-22](INDEX_BY_DATE.md#2026-10-22)
- [2026-10-21](INDEX_BY_DATE.md#2026-10-21)
- [2026-10-20](INDEX_BY_DATE.md#2026-10-20)
- [2026-10-19](INDEX_BY_DATE.md#2026-10-19)
- [2026-10-18](INDEX_BY_DATE.md#2026-10-18)
- [2026-10-17](INDEX_BY_DATE.md#2026-10-17)
- [2026-10-16](INDEX_BY_DATE.md#2026-10-16)
- [2026-10-15](INDEX_BY_DATE.md#2026-10-15)
- [2026-10-14](INDEX_BY_DATE.md#2026-10-14)
- [2026-10-13](INDEX_BY_DATE.md#2026-10-13)
- [2026-10-12](INDEX_BY_DATE.md#2026-10-12)
- [2026-10-11](INDEX_BY_DATE.md#2026-10-11)
- [2026-10-10](INDEX_BY_DATE.md#2026-10-10)
- [2026-10-09](INDEX_BY_DATE.md#2026-10-09)
- [2026-10-08](INDEX_BY_DATE.md#2026-10-08)
- [2026-10-07](INDEX_BY_DATE.md#2026-10-07)
- [2026-10-06](INDEX_BY_DATE.md#2026-10-06)
- [2026-10-05](INDEX_BY_DATE.md#2026-10-05)
- [2026-10-04](INDEX_BY_DATE.md#2026-10-04)
## 工程化机制

- [持续改进机制](CONTINUOUS_IMPROVEMENT.md)
- [改进日志](IMPROVEMENT_LOG.md)
- [发布质量门禁](QUALITY_GATE.md)
- [回归检查清单](REGRESSION_CHECKLIST.md)
- [改进记录规范](IMPROVEMENT_RECORD_SPEC.md)
- [路线图](ROADMAP.md)

## 写作原则

优先真实问题、可复现实验和可验证事实；不编造 API、数据、测试结果或项目能力。文章中的第三方事实尽量引用官方文档或一手公告。

## 目录规范

文章路径采用 YYYY/YYYY-MM-Month/category/YYYY-MM-DD-kebab-case-short-title.md。固定分类：python、ai-tools、security、git-github、automation、open-source、engineering、trends。

## 运行要求

示例代码明确标注 Python 版本和依赖。涉及外部服务时，区分本地可运行示例与接入真实服务所需的额外配置。

## 快速开始

- 想先看最近更新：直接读上面的「最新文章」或打开 [INDEX_BY_DATE.md](INDEX_BY_DATE.md)。
- 按主题找文章：看「按主题浏览」或 [INDEX_BY_TOPIC.md](INDEX_BY_TOPIC.md)。
- 本地校验索引与统计是否一致（需要 Python 3）：

```bash
python scripts/check_repository.py
```

## 用法

- 每篇文章路径为 `YYYY/YYYY-MM-Month/category/YYYY-MM-DD-kebab-case-short-title.md`，frontmatter 包含 `title`、`date`、`category`、`tags`、`difficulty`、`reading_time`、`python_version`、`dependencies`、`series` 字段；其中 `difficulty` 取 `beginner` / `intermediate` / `advanced`，`reading_time` 以数字开头（如 `8` 或 `5 min`），`python_version` 形如 `"3.11+"`，`tags` 为非空列表、`dependencies` 为列表、`series` 为 `null` 或带双引号字符串，scripts/check_repository.py 会校验这些格式；文章必须有一级标题且与 frontmatter `title` 一致；文章中的 `python` 代码块必须能通过语法编译。
- 文章里的代码块按 `python_version` 与 `dependencies` 标注环境，示例尽量只用标准库或写明第三方依赖。
- 新增或修改文章后运行 `python scripts/check_repository.py`，确认文章数、分类统计、日期索引、主题索引（含每个分类内条目按日期降序、主题索引条目日期与文件名日期一致、索引标题唯一且每个标题下至少有一篇文章、索引链接文字与文章 frontmatter title 一致、日期索引条目末尾的分类与文章 frontmatter category 一致、文章正文标题层级不跳级、Markdown 代码围栏成对闭合且表格表头与分隔行列数一致）与 README 一致；README「最新文章」列表需按日期倒序列出最新 N 篇，日期与标题与文章一致；README 统计行（最后更新、起始日期、日期覆盖、重复日期说明）需与实际文章一致。
- 修改 `scripts/` 下的脚本后运行 `python -m unittest discover -s scripts -p "test_*.py"`，确认脚本单元测试通过。

## 贡献

写作与发布规范见 [CONTRIBUTING.md](CONTRIBUTING.md)：只使用固定分类、发布前检查当天是否已有文章、已发布历史文章默认只读。提交前请运行 `python scripts/check_repository.py` 并同步 [INDEX_BY_DATE.md](INDEX_BY_DATE.md)、[INDEX_BY_TOPIC.md](INDEX_BY_TOPIC.md) 与 README 统计。

## 安全

发现安全问题请按 [SECURITY.md](SECURITY.md) 私下报告，不要在公开 issue 中粘贴密钥、Token 或个人信息。

## 许可证

[MIT](LICENSE)


<!-- repo-stats:start -->
## 仓库数据

[![Stars](https://img.shields.io/github/stars/cgxchen123/daily?style=flat-square&label=Stars)](https://github.com/cgxchen123/daily/stargazers) [![Forks](https://img.shields.io/github/forks/cgxchen123/daily?style=flat-square&label=Forks)](https://github.com/cgxchen123/daily/forks) [![Watchers](https://img.shields.io/github/watchers/cgxchen123/daily?style=flat-square&label=Watchers)](https://github.com/cgxchen123/daily/watchers)

| 指标 | 数量 |
| --- | ---: |
| 收藏（Stars） | 0 |
| 关注（Watchers） | 0 |
| 复刻（Forks） | 0 |
| 最近 14 天浏览（独立访客） | 0（0） |
| 累计浏览 | 0 |
| 最近 14 天克隆（独立克隆） | 1559（256） |
| 累计克隆 | 1559 |

<sub>数据来自 GitHub Traffic API；最近 14 天由 GitHub 提供，累计值由每日自动记录。最后更新：2027-01-03</sub>
<!-- repo-stats:end -->
