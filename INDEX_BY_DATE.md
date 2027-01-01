# 按日期索引

## 2027-06-17

- [指标是在涨还是在抖：Mann-Kendall 趋势检验](2027/06-June/trends/2027-06-17-mann-kendall-trend.md) — trends

## 2027-06-16

- [私钥文件权限别是 644：敏感文件权限审计](2027/06-June/security/2027-06-16-secret-file-permissions.md) — security

## 2027-06-15

- [README 目录别和标题对不上：Markdown 锚点检查](2027/06-June/open-source/2027-06-15-markdown-toc-check.md) — open-source

## 2027-06-14

- [Webhook 投递失败别马上重试：按退避时间排队的重试队列](2027/06-June/automation/2027-06-14-webhook-retry-queue.md) — automation

## 2027-06-13

- [重命名别当成删了又加：解析 git diff --name-status -M](2027/06-June/git-github/2027-06-13-name-status-parse.md) — git-github

## 2027-06-12

- [配置对象别到处传 dict：dataclass 的不可变、校验与替换](2027/06-June/python/2027-06-12-dataclass-config.md) — python

## 2027-06-11

- [低优先级任务别饿死：优先级队列加等待老化](2027/06-June/engineering/2027-06-11-priority-aging-scheduler.md) — engineering

## 2027-06-10

- [工具返回的日志太长别整个塞回模型：头尾保留截断](2027/06-June/ai-tools/2027-06-10-tool-result-truncate.md) — ai-tools

## 2027-06-09

- [两个排名有多一致：Spearman 秩相关与并列处理](2027/06-June/trends/2027-06-09-spearman-rank-correlation.md) — trends

## 2027-06-08

- [yaml.load 不是 SafeLoader 就别用：YAML 反序列化安全审计](2027/06-June/security/2027-06-08-yaml-load-audit.md) — security

## 2027-06-07

- [Makefile 别写成一次性脚本：审计 .PHONY、重复目标与常见命令](2027/06-June/open-source/2027-06-07-makefile-audit.md) — open-source

## 2027-06-06

- [整点任务别一起冲：按哈希错峰分配调度偏移](2027/06-June/automation/2027-06-06-stagger-schedule.md) — automation

## 2027-06-05

- [reset 之后后悔了：解析 git reflog 找回丢失的提交](2027/06-June/git-github/2027-06-05-reflog-recovery.md) — git-github

## 2027-06-04

- [成绩排名别每次 sort：bisect 有序插入与分数段映射](2027/06-June/python/2027-06-04-bisect-sorted-scores.md) — python

## 2027-06-03

- [固定窗口会双倍突刺：滑动窗口日志限流实现](2027/06-June/engineering/2027-06-03-sliding-window-limiter.md) — engineering

## 2027-06-02

- [向量维度不齐别等检索报错：embedding 数据体检与余弦相似度](2027/06-June/ai-tools/2027-06-02-embedding-validator.md) — ai-tools

## 2027-06-01

- [均值被一个异常值带偏：用中位数与 MAD 做稳健异常检测](2027/06-June/trends/2027-06-01-robust-zscore.md) — trends

## 2027-05-31

- [请求头别直接拼用户输入：CRLF 注入与非法头名校验](2027/05-May/security/2027-05-31-header-injection-guard.md) — security

## 2027-05-30

- [npm 包名和版本别写错：审计 package.json 的必填字段](2027/05-May/open-source/2027-05-30-package-json-audit.md) — open-source

## 2027-05-29

- [定时抓取别每次全量下载：If-None-Match 与 304 条件请求缓存](2027/05-May/automation/2027-05-29-conditional-fetch-cache.md) — automation

## 2027-05-28

- [worktree 目录早删了 git 还记着：解析 git worktree list 清理孤儿工作区](2027/05-May/git-github/2027-05-28-worktree-audit.md) — git-github

## 2027-05-27

- [命令行字符串别用 split 切：shlex 解析引号、转义与安全拼接](2027/05-May/python/2027-05-27-shlex-command-line.md) — python

## 2027-05-26

- [分布式 ID 别用自增：雪花算法生成与解析](2027/05-May/engineering/2027-05-26-snowflake-id.md) — engineering

## 2027-05-25

- [模型说“根据资料 3”但资料只有 2 条：RAG 答案引用校验](2027/05-May/ai-tools/2027-05-25-citation-check.md) — ai-tools

## 2027-05-24

- [指标悄悄漂移别等告警爆表：CUSUM 累积和控制图](2027/05-May/trends/2027-05-24-cusum-control-chart.md) — trends

## 2027-05-23

- [CDN 脚本别裸奔：校验 Subresource Integrity 哈希与缺失检查](2027/05-May/security/2027-05-23-sri-check.md) — security

## 2027-05-22

- [Action 别用浮动 tag：检查 workflow 的 uses 是否固定到 SHA](2027/05-May/open-source/2027-05-22-action-pin-check.md) — open-source

## 2027-05-21

- [定时任务跑得好不好：用 JSONL 运行日志算成功率与耗时分位](2027/05-May/automation/2027-05-21-run-log-stats.md) — automation

## 2027-05-20

- [远端分支都删了本地还留着：解析 git for-each-ref 清理过期分支](2027/05-May/git-github/2027-05-20-stale-branch-audit.md) — git-github

## 2027-05-19

- [Base64 别用错变体：标准、URL-safe、无填充与严格校验](2027/05-May/python/2027-05-19-base64-codec.md) — python

## 2027-05-18

- [模块之间别互相 import：同步事件总线与异常隔离](2027/05-May/engineering/2027-05-18-event-bus.md) — engineering

## 2027-05-17

- [流式响应别只拼 content：增量 delta 与 tool_calls 分片合并](2027/05-May/ai-tools/2027-05-17-stream-assemble.md) — ai-tools

## 2027-05-16

- [使用量是不是太集中：Gini 系数与洛伦兹曲线](2027/05-May/trends/2027-05-16-gini-coefficient.md) — trends

## 2027-05-15

- [别被 URL 里的 @ 骗了：主机名解析与展示检查](2027/05-May/security/2027-05-15-url-host-check.md) — security

## 2027-05-14

- [README 徽章别指向不存在的 workflow：徽章链接检查](2027/05-May/open-source/2027-05-14-readme-badge-check.md) — open-source

## 2027-05-13

- [同一个 key 的任务别乱序：按 key 串行执行器](2027/05-May/automation/2027-05-13-keyed-executor.md) — automation

## 2027-05-12

- [发布前先看远端引用：解析 git ls-remote 输出](2027/05-May/git-github/2027-05-12-ls-remote-parse.md) — git-github

## 2027-05-11

- [JSON 重复键别静默覆盖：严格解析与重复键检测](2027/05-May/python/2027-05-11-json-duplicate-keys.md) — python

## 2027-05-10

- [并发更新别互相覆盖：版本号与 CAS 乐观锁](2027/05-May/engineering/2027-05-10-optimistic-lock.md) — engineering

## 2027-05-09

- [模型输出的 Markdown 表格怎么解析：对齐、转义与列数校验](2027/05-May/ai-tools/2027-05-09-markdown-table-parse.md) — ai-tools

## 2027-05-08

- [指标曲线别抖成锯齿：EWMA 指数加权移动平均与半衰期](2027/05-May/trends/2027-05-08-ewma-halflife.md) — trends

## 2027-05-07

- [压缩包别直接解压：ZIP 炸弹与危险成员预检](2027/05-May/security/2027-05-07-zip-bomb-check.md) — security

## 2027-05-06

- [赞助按钮别配错：校验 .github/FUNDING.yml](2027/05-May/open-source/2027-05-06-funding-yml-check.md) — open-source

## 2027-05-05

- [半夜别给用户发通知：安静时段与维护窗口判断](2027/05-May/automation/2027-05-05-quiet-hours.md) — automation

## 2027-05-04

- [仓库有没有损坏对象：解析 git fsck 输出做体检](2027/05-May/git-github/2027-05-04-git-fsck-audit.md) — git-github

## 2027-05-03

- [多个资源要清理别写层层嵌套 with：ExitStack 动态管理](2027/05-May/python/2027-05-03-exit-stack.md) — python

## 2027-05-02

- [海量定时任务别一个任务一个线程：时间轮定时器](2027/05-May/engineering/2027-05-02-timing-wheel.md) — engineering

## 2027-05-01

- [发给模型前的消息整理：合并连续角色与校验工具调用配对](2027/05-May/ai-tools/2027-05-01-message-normalize.md) — ai-tools

## 2027-04-30

- [P95 延迟到底怎么算：最近秩法与线性插值](2027/04-April/trends/2027-04-30-percentile-calc.md) — trends

## 2027-04-29

- [XML 解析前先拒绝 DOCTYPE 与实体声明：防 XXE 与实体炸弹](2027/04-April/security/2027-04-29-xml-xxe-guard.md) — security

## 2027-04-28

- [镜像别用 latest 跑 root：Dockerfile 静态审计](2027/04-April/open-source/2027-04-28-dockerfile-audit.md) — open-source

## 2027-04-27

- [崩溃后别丢任务记录：JSONL 追加日志与尾部截断恢复](2027/04-April/automation/2027-04-27-jsonl-wal-recovery.md) — automation

## 2027-04-26

- [别在冲突中途乱提交：检测仓库是否处于 merge/rebase 进行中](2027/04-April/git-github/2027-04-26-git-state-check.md) — git-github

## 2027-04-25

- [IP 网段别用字符串前缀判断：ipaddress 做 CIDR 校验与归属判断](2027/04-April/python/2027-04-25-cidr-check.md) — python

## 2027-04-24

- [读多写少别全用互斥锁：写优先的读写锁实现](2027/04-April/engineering/2027-04-24-rwlock.md) — engineering

## 2027-04-23

- [别再手写工具 JSON Schema：从 Python 函数签名自动生成](2027/04-April/ai-tools/2027-04-23-tool-schema-from-signature.md) — ai-tools

## 2027-04-22

- [供应商别只靠一家：HHI 集中度指数怎么算](2027/04-April/trends/2027-04-22-hhi-concentration.md) — trends

## 2027-04-21

- [源码里的隐形字符：检测零宽、双向控制符与标签字符](2027/04-April/security/2027-04-21-hidden-chars-check.md) — security

## 2027-04-20

- [行为准则别留占位符：CODE_OF_CONDUCT.md 检查](2027/04-April/open-source/2027-04-20-code-of-conduct-check.md) — open-source

## 2027-04-19

- [停机后错过一堆定时触发：补跑计划与上限](2027/04-April/automation/2027-04-19-catch-up-plan.md) — automation

## 2027-04-18

- [文件权限位别悄悄丢：解析 git diff --raw 检测可执行位与类型变化](2027/04-April/git-github/2027-04-18-raw-diff-mode-check.md) — git-github

## 2027-04-17

- [识别模型响应截断：finish_reason 归一化与处理建议](2027/04-April/ai-tools/2027-04-17-response-truncation-check.md) — ai-tools

## 2027-04-16

- [分布漂移怎么量化：PSI 群体稳定性指标](2027/04-April/trends/2027-04-16-population-stability-index.md) — trends

## 2027-04-15

- [CONTRIBUTING.md 检查：环境搭建、测试与 PR 流程](2027/04-April/open-source/2027-04-15-contributing-check.md) — open-source

## 2027-04-14

- [gzip 解压也要设上限：防压缩炸弹的流式读取](2027/04-April/security/2027-04-14-gzip-limit.md) — security

## 2027-04-13

- [执行子进程别忘超时：subprocess.run 封装与输出截断](2027/04-April/automation/2027-04-13-run-command.md) — automation

## 2027-04-12

- [分支领先还是落后：解析 git rev-list --left-right --count](2027/04-April/git-github/2027-04-12-branch-divergence.md) — git-github

## 2027-04-11

- [协作式取消令牌：检查点、回调与取消原因](2027/04-April/engineering/2027-04-11-cancel-token.md) — engineering

## 2027-04-10

- [大文件哈希校验：hashlib.file_digest 与常量时间比较](2027/04-April/python/2027-04-10-file-digest-check.md) — python

## 2027-04-09

- [提取模型输出里的代码块：语言标签、嵌套围栏与未闭合处理](2027/04-April/ai-tools/2027-04-09-code-block-extract.md) — ai-tools

## 2027-04-08

- [Cronbach's alpha：多题项评测的一致性信度](2027/04-April/trends/2027-04-08-cronbach-alpha.md) — trends

## 2027-04-07

- [PR 模板检查：检查清单、测试说明与关联 issue](2027/04-April/open-source/2027-04-07-pr-template-check.md) — open-source

## 2027-04-06

- [任务进度与 ETA：滑动窗口估算剩余时间](2027/04-April/automation/2027-04-06-eta-tracker.md) — automation

## 2027-04-05

- [解析 git status --porcelain：暂存、未暂存与冲突分类](2027/04-April/git-github/2027-04-05-status-parse.md) — git-github

## 2027-04-04

- [上传文件别只看扩展名：魔数识别与一致性检查](2027/04-April/security/2027-04-04-file-signature-check.md) — security

## 2027-04-03

- [stale-while-revalidate 缓存：过期了也能先返回旧值](2027/04-April/engineering/2027-04-03-stale-cache.md) — engineering

## 2027-04-02

- [CSV 结构检查：BOM、重复表头与列数不一致](2027/04-April/python/2027-04-02-csv-schema-check.md) — python

## 2027-04-01

- [SECURITY.md 检查：支持版本、报告渠道与响应时限](2027/04-April/open-source/2027-04-01-security-policy-check.md) — open-source

## 2027-03-31

- [解析 Retry-After：秒数、HTTP 日期与等待上限](2027/03-March/automation/2027-03-31-retry-after.md) — automation

## 2027-03-30

- [多轮对话历史裁剪：token 预算与 system 消息保留](2027/03-March/ai-tools/2027-03-30-history-window.md) — ai-tools

## 2027-03-29

- [两模型评分差异显著吗：置换检验与 p 值](2027/03-March/trends/2027-03-29-permutation-test.md) — trends

## 2027-03-28

- [提交太大难评审：解析 numstat 审计提交规模](2027/03-March/git-github/2027-03-28-commit-size-audit.md) — git-github

## 2027-03-27

- [日志脱敏：邮箱、手机号与银行卡号的掩码规则](2027/03-March/security/2027-03-27-pii-mask.md) — security

## 2027-03-26

- [特性开关求值：白名单、百分比分桶与默认值](2027/03-March/engineering/2027-03-26-feature-flag.md) — engineering

## 2027-03-25

- [解析 PNG 文件头：签名、IHDR 字段与 CRC 校验](2027/03-March/python/2027-03-25-png-header.md) — python

## 2027-03-24

- [requirements.txt 固定版本检查：==、范围与未固定依赖](2027/03-March/open-source/2027-03-24-requirements-pin-check.md) — open-source

## 2027-03-23

- [任务断点续跑：JSON 检查点与原子写入](2027/03-March/automation/2027-03-23-checkpoint.md) — automation

## 2027-03-22

- [二项比例的置信区间：Wilson 公式与小样本](2027/03-March/trends/2027-03-22-wilson-interval.md) — trends

## 2027-03-21

- [工具调用参数校验：必填、类型、枚举与未知字段](2027/03-March/ai-tools/2027-03-21-tool-args-check.md) — ai-tools

## 2027-03-20

- [diff 里的空白错误：行尾空格、tab 前空格与 CRLF 混入](2027/03-March/git-github/2027-03-20-whitespace-diff-check.md) — git-github

## 2027-03-19

- [密码存储格式：PBKDF2 哈希、校验与参数审计](2027/03-March/security/2027-03-19-password-hash-check.md) — security

## 2027-03-18

- [AIMD 自适应并发限制：成功加性增，失败乘性减](2027/03-March/engineering/2027-03-18-aimd-limiter.md) — engineering

## 2027-03-17

- [SQLite 批量写入：UPSERT、分块提交与失败回滚](2027/03-March/python/2027-03-17-sqlite-batch.md) — python

## 2027-03-16

- [Issue 模板校验：frontmatter 字段与表单结构](2027/03-March/open-source/2027-03-16-issue-template-check.md) — open-source

## 2027-03-15

- [两个排名有多一致：Kendall's tau-b 与并列处理](2027/03-March/trends/2027-03-15-kendall-tau.md) — trends

## 2027-03-14

- [定时任务防重入：原子锁文件、过期接管与令牌释放](2027/03-March/automation/2027-03-14-single-instance-lock.md) — automation

## 2027-03-13

- [提交信息末尾的 trailer：解析 Signed-off-by 并校验 DCO](2027/03-March/git-github/2027-03-13-trailer-parse.md) — git-github

## 2027-03-12

- [HS256 JWT 校验：签名、算法白名单与声明检查](2027/03-March/security/2027-03-12-jwt-claims-check.md) — security

## 2027-03-11

- [提示词模板变量校验：缺失、多余与转义大括号](2027/03-March/ai-tools/2027-03-11-prompt-template-check.md) — ai-tools

## 2027-03-10

- [带过期时间的租约锁：获取、续约与抢占](2027/03-March/engineering/2027-03-10-lease-lock.md) — engineering

## 2027-03-09

- [金额分摊别用浮点数：Decimal 均分与按权重分配](2027/03-March/python/2027-03-09-money-split.md) — python

## 2027-03-08

- [git tag 版本序列校验：排序、重复与预发布](2027/03-March/git-github/2027-03-08-tag-sequence.md) — git-github

## 2027-03-07

- [拿到一个 LICENSE 文件：识别协议与版权年份](2027/03-March/open-source/2027-03-07-license-identify.md) — open-source

## 2027-03-06

- [成对比较怎么排名：Bradley-Terry 强度估计](2027/03-March/trends/2027-03-06-bradley-terry.md) — trends

## 2027-03-05

- [cron 表达式解析：算出下一次运行时间](2027/03-March/automation/2027-03-05-cron-next-run.md) — automation

## 2027-03-04

- [HTTP 安全响应头巡检：CSP、HSTS 与版本泄露](2027/03-March/security/2027-03-04-security-headers-audit.md) — security

## 2027-03-03

- [模型输出夹带解释文字：稳健提取 JSON 结果](2027/03-March/ai-tools/2027-03-03-json-output-extract.md) — ai-tools

## 2027-03-02

- [发布归档前检查 export-ignore：别把测试和 CI 配置打进源码包](2027/03-March/git-github/2027-03-02-export-ignore-check.md) — git-github

## 2027-03-01

- [CODEOWNERS 写错了谁来审：语法校验与归属匹配](2027/03-March/open-source/2027-03-01-codeowners-check.md) — open-source

## 2027-02-28

- [日志别一条一条发：按大小与时间批量聚合](2027/02-February/automation/2027-02-28-batcher.md) — automation

## 2027-02-27

- [评测跑三次分数不一样：找出不稳定的样本](2027/02-February/ai-tools/2027-02-27-eval-repeat.md) — ai-tools

## 2027-02-26

- [API Key 别用 random 生成：secrets 与熵校验](2027/02-February/security/2027-02-26-token-gen.md) — security

## 2027-02-25

- [100 条样本涨了 2 分算不算提升：bootstrap 置信区间](2027/02-February/trends/2027-02-25-bootstrap-ci.md) — trends

## 2027-02-24

- [依赖更新机器人没动静？检查 dependabot.yml](2027/02-February/open-source/2027-02-24-dependabot-audit.md) — open-source

## 2027-02-23

- [stash 越攒越多：清理遗留的临时保存](2027/02-February/git-github/2027-02-23-stash-audit.md) — git-github

## 2027-02-22

- [相同的模型请求别重复花钱：响应缓存](2027/02-February/ai-tools/2027-02-22-response-cache.md) — ai-tools

## 2027-02-21

- [配置文件改了三次只保存一次：事件去抖 Debouncer](2027/02-February/automation/2027-02-21-debounce.md) — automation

## 2027-02-20

- [用户给的 URL 别直接请求：SSRF 防护检查](2027/02-February/security/2027-02-20-ssrf-guard.md) — security

## 2027-02-19

- [缓存穿透别全打到数据库：布隆过滤器](2027/02-February/engineering/2027-02-19-bloom-filter.md) — engineering

## 2027-02-18

- [下个版本该升哪一位：从提交计算下一个版本号](2027/02-February/open-source/2027-02-18-next-version.md) — open-source

## 2027-02-17

- [删未跟踪文件前先看清单：git clean 干跑审查](2027/02-February/git-github/2027-02-17-clean-dryrun.md) — git-github

## 2027-02-16

- [Ctrl+C 别让任务停在半路：优雅停止标志与安全点退出](2027/02-February/automation/2027-02-16-graceful-shutdown.md) — automation

## 2027-02-15

- [评测集太大跑不完：分层抽样与固定种子](2027/02-February/ai-tools/2027-02-15-stratified-sample.md) — ai-tools

## 2027-02-14

- [下载文件名别直接拼路径：safe_join 防目录穿越](2027/02-February/security/2027-02-14-safe-path.md) — security

## 2027-02-13

- [CHANGELOG 别写成一锅粥：Keep a Changelog 格式检查](2027/02-February/open-source/2027-02-13-changelog-lint.md) — open-source

## 2027-02-12

- [审查记录别只留在 PR 评论里：git notes 状态汇总](2027/02-February/git-github/2027-02-12-review-notes.md) — git-github

## 2027-02-11

- [服务启动后别急着跑测试：等待端口与 HTTP 就绪](2027/02-February/automation/2027-02-11-wait-port.md) — automation

## 2027-02-10

- [编辑器设置别各写各的：.editorconfig 校验](2027/02-February/open-source/2027-02-10-editorconfig-audit.md) — open-source

## 2027-02-09

- [别等月底账单才发现：模型调用费用预算熔断](2027/02-February/ai-tools/2027-02-09-cost-budget.md) — ai-tools

## 2027-02-08

- [审查意见别单独堆提交：fixup! 与 autosquash 计划](2027/02-February/git-github/2027-02-08-fixup-plan.md) — git-github

## 2027-02-07

- [别再手工加 8 小时：用 zoneinfo 处理时区与夏令时](2027/02-February/python/2027-02-07-timezone-convert.md) — python

## 2027-02-06

- [模型和 API 都有退役日期：弃用日历检查](2027/02-February/trends/2027-02-06-deprecation-radar.md) — trends

## 2027-02-05

- [新贡献者的 PR 能不能合：CLA 签署检查](2027/02-February/open-source/2027-02-05-cla-check.md) — open-source

## 2027-02-04

- [登录后的 next 参数别乱跳：开放重定向校验](2027/02-February/security/2027-02-04-redirect-guard.md) — security

## 2027-02-03

- [git config 里别留这几个危险设置：配置审计](2027/02-February/git-github/2027-02-03-git-config-audit.md) — git-github

## 2027-02-02

- [Windows 上拉不下来？检查文件名的跨平台可移植性](2027/02-February/open-source/2027-02-02-portable-paths.md) — open-source

## 2027-02-01

- [模型一次要调多个工具：并发执行、保序与超时隔离](2027/02-February/ai-tools/2027-02-01-tool-fanout.md) — ai-tools

## 2027-01-31

- [默认配置加环境覆盖：配置分层合并与拼写校验](2027/01-January/automation/2027-01-31-config-merge.md) — automation

## 2027-01-30

- [同一个作者三个邮箱：用 .mailmap 归并贡献者身份](2027/01-January/git-github/2027-01-30-mailmap-audit.md) — git-github

## 2027-01-29

- [论文和软件怎么被正确引用：CITATION.cff 校验](2027/01-January/open-source/2027-01-29-citation-cff.md) — open-source

## 2027-01-28

- [别每次都新建连接：用资源池限制数量、超时等待与归还复用](2027/01-January/engineering/2027-01-28-resource-pool.md) — engineering

## 2027-01-27

- [Git 对象到底存了什么：手算 blob 哈希理解内容寻址](2027/01-January/git-github/2027-01-27-git-objects-blob-hash.md) — git-github

## 2027-01-26

- [配置改了什么一眼看清：用 difflib 生成统一差异与相似度](2027/01-January/python/2027-01-26-difflib-text-diff.md) — python

## 2027-01-25

- [别为同一段文本反复算向量：用内容寻址缓存 embedding 调用](2027/01-January/ai-tools/2027-01-25-embedding-cache.md) — ai-tools

## 2027-01-24

- [评测分数突然变高？先查评测集污染：用 n-gram 重叠做近似检测](2027/01-January/trends/2027-01-24-contamination-ngram-check.md) — trends

## 2027-01-23

- [别把 TLS 证书校验关掉：用默认上下文与配置审计守住连接](2027/01-January/security/2027-01-23-tls-context-audit.md) — security

## 2027-01-22

- [目录被改了什么？用哈希清单校验发布包与备份](2027/01-January/automation/2027-01-22-dir-manifest-verify.md) — automation

## 2027-01-21

- [发布前先审一遍 pyproject.toml：用 tomllib 检查必填字段与常见遗漏](2027/01-January/open-source/2027-01-21-pyproject-audit.md) — open-source

## 2027-01-20

- [相同请求别重复打下游：用 singleflight 合并并发调用](2027/01-January/engineering/2027-01-20-singleflight-request-coalescing.md) — engineering

## 2027-01-19

- [子模块配置别随手写：解析 .gitmodules 并审计路径与协议](2027/01-January/git-github/2027-01-19-gitmodules-audit.md) — git-github

## 2027-01-18

- [批处理别先转成 list：用 itertools.batched 与 islice 惰性分块](2027/01-January/python/2027-01-18-itertools-batched-chunks.md) — python

## 2027-01-17

- [模型当裁判也会偏心：用位置交换与长度统计检查裁判偏差](2027/01-January/ai-tools/2027-01-17-judge-bias-check.md) — ai-tools

## 2027-01-16

- [排序结果别只看对没对：用 nDCG@k 衡量多级相关性](2027/01-January/trends/2027-01-16-ndcg-at-k.md) — trends

## 2027-01-15

- [源文件别漏许可证头：用 SPDX 标识符扫描缺失与不一致](2027/01-January/open-source/2027-01-15-spdx-header-scan.md) — open-source

## 2027-01-14

- [用户输入写进日志前先清洗：防换行注入伪造日志行](2027/01-January/security/2027-01-14-log-injection-sanitize.md) — security

## 2027-01-13

- [大文件下载断了别从头来：用 HTTP Range 与 Content-Range 做断点续传](2027/01-January/automation/2027-01-13-http-range-resume.md) — automation

## 2027-01-12

- [团队共享 Git 钩子：用 core.hooksPath 统一 pre-commit 检查](2027/01-January/git-github/2027-01-12-precommit-hooks-path.md) — git-github

## 2027-01-11

- [缓存节点增减别全量迁移：用一致性哈希环与虚拟节点分散键](2027/01-January/engineering/2027-01-11-consistent-hash-ring.md) — engineering

## 2027-01-10

- [缓存别把对象锁死在内存里：用 WeakValueDictionary 做自动回收的缓存](2027/01-January/python/2027-01-10-weak-value-cache.md) — python

## 2027-01-09

- [主模型限流了别整个请求失败：按优先级回退到备用模型并记录尝试](2027/01-January/ai-tools/2027-01-09-model-fallback-chain.md) — ai-tools

## 2027-01-08

- [一致率 90% 不代表标注靠谱：用 Cohen's kappa 扣除随机一致](2027/01-January/trends/2027-01-08-cohen-kappa-agreement.md) — trends

## 2027-01-07

- [依赖版本范围别凭感觉写：解析 ^ 与 ~ 并判断版本是否满足](2027/01-January/open-source/2027-01-07-semver-range-matcher.md) — open-source

## 2027-01-06

- [CORS 别配成反射任意来源：写一个响应头审计器](2027/01-January/security/2027-01-06-cors-header-audit.md) — security

## 2027-01-05

- [合并冲突别把标记提交进去：写一个残留冲突标记扫描器](2027/01-January/git-github/2027-01-05-conflict-marker-scanner.md) — git-github

## 2027-01-04

- [任务依赖别靠手排顺序：用拓扑排序检测环并生成执行计划](2027/01-January/automation/2027-01-04-task-dag-topological-sort.md) — automation

## 2027-01-03

- [接口重试怕重复扣款：用幂等键缓存结果并检测请求冲突](2027/01-January/engineering/2027-01-03-idempotency-key-store.md) — engineering

## 2027-01-02

- [向量检索前先归一化：余弦相似度与 top-k 的几个坑](2027/01-January/ai-tools/2027-01-02-vector-search-normalization.md) — ai-tools

## 2027-01-01

- [引入依赖前先查许可证兼容性：用规则矩阵挡住 GPL/AGPL 混入宽松项目](2027/01-January/open-source/2027-01-01-license-compatibility-check.md) — open-source

## 2026-12-31

- [看起来一样的字符为什么不相等：比较与存储前先做 Unicode 规范化](2026/12-December/python/2026-12-31-unicode-normalization.md) — python

## 2026-12-30

- [.gitignore 别漏掉该忽略的：用简化匹配规则审计常见敏感与生成文件](2026/12-December/git-github/2026-12-30-gitignore-audit.md) — git-github

## 2026-12-29

- [别只要求 8 位加数字：用长度、黑名单与熵估算检查密码强度](2026/12-December/security/2026-12-29-password-strength-check.md) — security

## 2026-12-28

- [检索结果别只看最高分：用阈值与 top1-top2 间隔判断是否可信](2026/12-December/trends/2026-12-28-retrieval-confidence-gate.md) — trends

## 2026-12-27

- [批处理跑完别只打一行 done：用结果报告汇总成败与耗时](2026/12-December/automation/2026-12-27-batch-run-report.md) — automation

## 2026-12-26

- [JSON 序列化别堆 if：用 singledispatch 按类型扩展编码器](2026/12-December/python/2026-12-26-singledispatch-json-encoder.md) — python

## 2026-12-25

- [下游挂了别一直硬等：用断路器在失败过多时快速拒绝](2026/12-December/engineering/2026-12-25-circuit-breaker.md) — engineering

## 2026-12-24

- [代码生成评测别只看一次通过率：用 pass@k 的无偏估计衡量多次采样](2026/12-December/trends/2026-12-24-pass-at-k-estimator.md) — trends

## 2026-12-23

- [日志和导出别存成 JSON 数组：用 JSON Lines 逐行解析并报告行号](2026/12-December/python/2026-12-23-ndjson-stream-parse.md) — python

## 2026-12-22

- [下载链接别永久有效：用 HMAC 签名与过期时间保护资源 URL](2026/12-December/security/2026-12-22-signed-url-expiring-hmac.md) — security

## 2026-12-21

- [上下文快满了？用可解释的字符规则估算 token 并裁剪消息](2026/12-December/ai-tools/2026-12-21-token-estimate-and-trim.md) — ai-tools

## 2026-12-20

- [发布说明别手写：从规范提交生成分组 CHANGELOG](2026/12-December/open-source/2026-12-20-changelog-from-commits.md) — open-source

## 2026-12-19

- [缓存别只存不管：用 TTL 与 LRU 控制过期和容量](2026/12-December/engineering/2026-12-19-ttl-lru-cache.md) — engineering

## 2026-12-18

- [分支名别随手起：用脚本校验 type/slug 并自动从标题生成](2026/12-December/git-github/2026-12-18-branch-name-convention.md) — git-github

## 2026-12-17

- [重试别所有客户端一起冲：用 full/equal/decorrelated jitter 打散退避](2026/12-December/automation/2026-12-17-retry-backoff-jitter.md) — automation

## 2026-12-16

- [API Key 别自己拼随机数：用 secrets 生成、哈希存储与脱敏展示](2026/12-December/security/2026-12-16-secrets-api-key-lifecycle.md) — security

## 2026-12-15

- [关键词和向量分数不能直接相加：用 RRF 融合两路检索结果](2026/12-December/trends/2026-12-15-rrf-hybrid-retrieval.md) — trends

## 2026-12-14

- [日志文件别无限变大：用大小阈值与保留份数做轮转](2026/12-December/automation/2026-12-14-log-rotation-by-size.md) — automation

## 2026-12-13

- [开源仓库别缺治理文件：用一个脚本检查 README、LICENSE、贡献与安全说明](2026/12-December/open-source/2026-12-13-repo-governance-files-check.md) — open-source

## 2026-12-12

- [接口限流别用固定窗口：用令牌桶控制突发与平均速率](2026/12-December/engineering/2026-12-12-token-bucket-rate-limit.md) — engineering

## 2026-12-11

- [Agent 别在同一个工具调用上打转：用步数上限与重复调用检测兜底](2026/12-December/ai-tools/2026-12-11-agent-call-guard.md) — ai-tools

## 2026-12-10

- [别自己发明验证码算法：用 HOTP/TOTP 实现可验证的两步验证](2026/12-December/security/2026-12-10-totp-hotp-rfc6238.md) — security

## 2026-12-09

- [贡献者名单别手抄：解析 git log 并按邮箱合并作者](2026/12-December/git-github/2026-12-09-contributors-from-git-log.md) — git-github

## 2026-12-08

- [二进制协议别靠字符串拼：用 struct 解析帧、长度与 CRC 校验](2026/12-December/python/2026-12-08-struct-binary-frame-parser.md) — python

## 2026-12-07

- [模型说“90% 确定”真的准吗：用 ECE 衡量置信度校准](2026/12-December/trends/2026-12-07-confidence-calibration-ece.md) — trends

## 2026-12-06

- [流式响应别用 split 硬切：按规范解析 SSE 事件流](2026/12-December/ai-tools/2026-12-06-sse-event-stream-parser.md) — ai-tools

## 2026-12-05

- [批处理别一次开一百个线程：用有界线程池收集每个任务的成败](2026/12-December/automation/2026-12-05-bounded-batch-runner.md) — automation

## 2026-12-04

- [日志里缺请求 ID？用 contextvars 在线程和协程间传递上下文](2026/12-December/python/2026-12-04-contextvars-request-id.md) — python

## 2026-12-03

- [导出表格别让单元格变成公式：CSV 公式注入与防护前缀](2026/12-December/security/2026-12-03-csv-formula-injection-guard.md) — security

## 2026-12-02

- [RAG 检索别把相似片段都塞进去：用 MMR 做多样性重排](2026/12-December/trends/2026-12-02-mmr-diversity-rerank.md) — trends

## 2026-12-01

- [提示词模板别到线上才缺变量：渲染前校验占位符与多余参数](2026/12-December/ai-tools/2026-12-01-prompt-template-variables.md) — ai-tools

## 2026-11-30

- [扩展名会骗人：用魔数识别文件真实类型再决定是否接收](2026/11-November/security/2026-11-30-upload-magic-bytes-guard.md) — security

## 2026-11-29

- [评测分数差 2% 别急着换模型：用置信区间与配对检验判断差异是否可信](2026/11-November/trends/2026-11-29-eval-confidence-and-paired-test.md) — trends

## 2026-11-28

- [提交信息别随手写：用 Conventional Commits 校验器守住提交历史](2026/11-November/git-github/2026-11-28-commit-message-lint.md) — git-github

## 2026-11-27

- [环境变量别等跑一半才报错：启动前一次性校验必填项、类型与格式](2026/11-November/automation/2026-11-27-env-config-validate-at-startup.md) — automation

## 2026-11-26

- [模型调用客户端别写死网络：注入传输层与时钟，让重试和超时可测试](2026/11-November/ai-tools/2026-11-26-llm-client-injectable-transport-clock.md) — ai-tools

## 2026-11-25

- [JWT 校验别只解码不验签：固定算法白名单并检查 exp、nbf 与 aud](2026/11-November/security/2026-11-25-jwt-verify-algorithm-claims.md) — security

## 2026-11-24

- [文件编码别靠系统默认：显式 UTF-8、BOM 与换行处理](2026/11-November/python/2026-11-24-utf8-text-io-bom-newlines.md) — python

## 2026-11-23

- [提示词缓存别假设命中：从 usage 字段统计缓存命中率与节省](2026/11-November/trends/2026-11-23-prompt-cache-usage-report.md) — trends

## 2026-11-22

- [清理旧文件先别直接删：用保留窗口、dry-run 与路径边界保护](2026/11-November/engineering/2026-11-22-prune-files-safely.md) — engineering

## 2026-11-21

- [开源贡献要能追溯：用 DCO 签名检查每个提交的 Signed-off-by](2026/11-November/open-source/2026-11-21-dco-signoff-check.md) — open-source

## 2026-11-20

- [换行别让 diff 整文件变红：用 .gitattributes 与检查脚本统一文本换行](2026/11-November/git-github/2026-11-20-line-endings-check.md) — git-github

## 2026-11-19

- [cron 表达式别写错：写一个校验器与下次执行时间预览](2026/11-November/automation/2026-11-19-cron-expression-preview.md) — automation

## 2026-11-18

- [SQLite 写入别只靠自动提交：用显式事务与批量插入保证原子性](2026/11-November/python/2026-11-18-sqlite-explicit-transactions.md) — python

## 2026-11-17

- [给静态站点加 CSP 前先做审计：脚本来源、内联脚本与策略覆盖检查](2026/11-November/security/2026-11-17-csp-audit.md) — security

## 2026-11-16

- [翻页别用 offset：用稳定排序键实现游标分页](2026/11-November/engineering/2026-11-16-cursor-pagination.md) — engineering

## 2026-11-15

- [文件到达后别立刻处理：等文件稳定再读取](2026/11-November/automation/2026-11-15-wait-until-file-stable.md) — automation

## 2026-11-14

- [发布版本号要对得上：用脚本校验 tag、清单文件与 CHANGELOG 一致](2026/11-November/open-source/2026-11-14-release-version-consistency.md) — open-source

## 2026-11-13

- [RAG 切分要可复现：固定窗口、重叠与句子边界规则](2026/11-November/trends/2026-11-13-rag-chunking-reproducible.md) — trends

## 2026-11-12

- [流式响应别无限等：给首 token 与总时长设置独立超时预算](2026/11-November/ai-tools/2026-11-12-stream-first-token-total-timeout.md) — ai-tools

## 2026-11-11

- [别把密码明文存库：用 PBKDF2、随机盐与恒定时间比较实现可升级的密码哈希](2026/11-November/security/2026-11-11-password-pbkdf2-storage.md) — security

## 2026-11-10

- [同一错误刷屏会淹没日志：用去重计数与时间窗口保留信号](2026/11-November/engineering/2026-11-10-log-dedup-window.md) — engineering

## 2026-11-09

- [金额别用浮点数：用 Decimal 解析、整数分存储与明确的拆分规则](2026/11-November/python/2026-11-09-decimal-money-cents.md) — python

## 2026-11-08

- [合并前先预演冲突：用 git merge-tree 在 CI 里检查合并结果](2026/11-November/git-github/2026-11-08-merge-tree-conflict-preview.md) — git-github

## 2026-11-07

- [生成文件别手动改：用脚本和 CI 检查生成结果是否漂移](2026/11-November/automation/2026-11-07-generated-file-drift-check.md) — automation

## 2026-11-06

- [提交代码前先检查 Markdown 本地链接：给开源仓库加一个轻量守门器](2026/11-November/open-source/2026-11-06-markdown-local-link-checker.md) — open-source

## 2026-11-05

- [增量同步别只记最后运行时间：用 watermark 与重叠窗口接住迟到数据](2026/11-November/automation/2026-11-05-watermark-overlap-late-arrivals.md) — automation

## 2026-11-04

- [对象 ID 不是权限：用 owner_id 把每次数据库读取绑定到当前用户](2026/11-November/security/2026-11-04-object-level-authorization-owner-scope.md) — security

## 2026-11-03

- [工具结果回填上下文前，先脱敏并设置输出预算](2026/11-November/ai-tools/2026-11-03-sanitize-and-bound-tool-results.md) — ai-tools

## 2026-11-02

- [处理跨时区时间前，先拒绝无时区时间并统一 UTC](2026/11-November/python/2026-11-02-utc-timestamp-normalization.md) — python

## 2026-11-01

- [离线协作不是传文件：用最小 CRDT 看懂多端状态合并](2026/11-November/trends/2026-11-01-local-first-crdt-grow-only-set.md) — trends

## 2026-10-31

- [故障发生后才开日志太晚：用有界事件缓冲区保留现场](2026/10-October/engineering/2026-10-31-bounded-event-buffer.md) — engineering

## 2026-10-30

- [别在源码目录里测发布包：用临时虚拟环境验证 wheel 安装](2026/10-October/open-source/2026-10-30-python-wheel-installed-smoke-test.md) — open-source

## 2026-10-29

- [rebase 后别只看最终 diff：用 git range-diff 审查提交序列](2026/10-October/git-github/2026-10-29-git-range-diff-review-rebased-series.md) — git-github

## 2026-10-28

- [接收不可信 JSON 前，先限制体积和嵌套深度](2026/10-October/security/2026-10-28-bound-untrusted-json-size-depth.md) — security

## 2026-10-27

- [AI 工具调用先做离线回放：用 JSONL 回归适配器](2026/10-October/ai-tools/2026-10-27-ai-tool-call-offline-replay.md) — ai-tools

## 2026-10-26

- [批量重命名前先做计划：用 Python 预览冲突并回滚](2026/10-October/python/2026-10-26-python-safe-batch-rename.md) — python

## 2026-10-25

- [Agent 工作流别只记最终答案：用 trace_id 串起工具调用](2026/10-October/trends/2026-10-25-agent-workflow-trace-context.md) — trends

## 2026-10-24

- [Python 长任务如何优雅停机：完成当前任务，再从结果文件续跑](2026/10-October/engineering/2026-10-24-python-graceful-shutdown-batch-jobs.md) — engineering

## 2026-10-23

- [发布 Python wheel 前，先核对包内文件与 RECORD](2026/10-October/open-source/2026-10-23-python-wheel-record-auditor.md) — open-source

## 2026-10-22

- [发布前做一份可核验清单：版本、测试、变更与回滚边界](2026/10-October/engineering/2026-10-22-release-evidence-checklist.md) — engineering

## 2026-10-21

- [依赖漏洞扫描结果如何处理：从告警到可追踪修复](2026/10-October/security/2026-10-21-vulnerability-triage-record.md) — security

## 2026-10-20

- [批量处理 CSV 前先验证列名：避免静默丢数据](2026/10-October/python/2026-10-20-csv-header-validation.md) — python

## 2026-10-19

- [评估 RAG 别只看几个案例：建立可复现的检索测试集](2026/10-October/trends/2026-10-19-rag-retrieval-testset.md) — trends

## 2026-10-18

- [让配置错误尽早暴露：在程序启动时集中验证](2026/10-October/engineering/2026-10-18-startup-config-validation.md) — engineering

## 2026-10-17

- [引入开源依赖前先做清单：版本、许可证与来源都要留证](2026/10-October/open-source/2026-10-17-dependency-inventory.md) — open-source

## 2026-10-16

- [接口失败别无限重试：实现带上限的指数退避](2026/10-October/automation/2026-10-16-bounded-retry-backoff.md) — automation

## 2026-10-15

- [提交前先看清改了什么：用 Git diff 降低误提交](2026/10-October/git-github/2026-10-15-review-staged-diff.md) — git-github

## 2026-10-14

- [避免把 API 密钥写进仓库：用环境变量与启动前检查](2026/10-October/security/2026-10-14-environment-secret-check.md) — security

## 2026-10-13

- [让模型输出 JSON 更可靠：把解析、校验和重试分开](2026/10-October/ai-tools/2026-10-13-llm-json-contract.md) — ai-tools

## 2026-10-12

- [处理大文件别一次性读入内存：用 Python 流式校验 JSONL](2026/10-October/python/2026-10-12-jsonl-stream-validation.md) — python

## 2026-10-11

- [ai coding worktree isolation](2026/10-October/trends/2026-10-11-ai-coding-worktree-isolation.md) — trends
- [rag retrieval offline evaluation](2026/10-October/trends/2026-10-11-rag-retrieval-offline-evaluation.md) — trends

## 2026-10-10

- [python cli json errors](2026/10-October/engineering/2026-10-10-python-cli-json-errors.md) — engineering

## 2026-10-09

- [verify release sha256](2026/10-October/open-source/2026-10-09-verify-release-sha256.md) — open-source

## 2026-10-08

- [github actions permission auditor](2026/10-October/git-github/2026-10-08-github-actions-permission-auditor.md) — git-github

## 2026-10-07

- [idempotent job lock](2026/10-October/automation/2026-10-07-idempotent-job-lock.md) — automation
- [secret scanner](2026/10-October/security/2026-10-07-secret-scanner.md) — security

## 2026-10-06

- [ai output contract](2026/10-October/ai-tools/2026-10-06-ai-output-contract.md) — ai-tools

## 2026-10-05

- [file deduplicator](2026/10-October/python/2026-10-05-file-deduplicator.md) — python

## 2026-10-04

- [ai agent approval gateway](2026/10-October/trends/2026-10-04-ai-agent-approval-gateway.md) — trends

## 2026-10-03

- [用证据记录技术选型结论](2026/10-October/trends/2026-10-03-用证据记录技术选型结论.md) — trends

## 2026-10-02

- [为模型输出保留人工停止开关](2026/10-October/ai-tools/2026-10-02-为模型输出保留人工停止开关.md) — ai-tools

## 2026-10-01

- [建立发布证据清单](2026/10-October/engineering/2026-10-01-建立发布证据清单.md) — engineering

## 2026-09-30

- [检查开源发布包的许可证文件](2026/09-September/open-source/2026-09-30-检查开源发布包的许可证文件.md) — open-source

## 2026-09-29

- [发布后验证索引和文档链接](2026/09-September/automation/2026-09-29-发布后验证索引和文档链接.md) — automation

## 2026-09-28

- [为关键目录设置代码所有者](2026/09-September/git-github/2026-09-28-为关键目录设置代码所有者.md) — git-github

## 2026-09-27

- [限制导入数据的字段和行数](2026/09-September/security/2026-09-27-限制导入数据的字段和行数.md) — security

## 2026-09-26

- [用 unittest mock 隔离外部依赖](2026/09-September/python/2026-09-26-用-unittest-mock-隔离外部依赖.md) — python

## 2026-09-25

- [评估多模型路由的实际收益](2026/09-September/trends/2026-09-25-评估多模型路由的实际收益.md) — trends

## 2026-09-24

- [为模型回答建立引用核验步骤](2026/09-September/ai-tools/2026-09-24-为模型回答建立引用核验步骤.md) — ai-tools

## 2026-09-23

- [建立部署前后的验证清单](2026/09-September/engineering/2026-09-23-建立部署前后的验证清单.md) — engineering

## 2026-09-22

- [为项目建立弃用通知模板](2026/09-September/open-source/2026-09-22-为项目建立弃用通知模板.md) — open-source

## 2026-09-21

- [为批处理记录已完成的业务标识](2026/09-September/automation/2026-09-21-为批处理记录已完成的业务标识.md) — automation

## 2026-09-20

- [为发布说明分组记录变更](2026/09-September/git-github/2026-09-20-为发布说明分组记录变更.md) — git-github

## 2026-09-19

- [为公开下载内容设置缓存策略](2026/09-September/security/2026-09-19-为公开下载内容设置缓存策略.md) — security

## 2026-09-18

- [用 csv 模块显式处理换行](2026/09-September/python/2026-09-18-用-csv-模块显式处理换行.md) — python

## 2026-09-17

- [比较本地部署与云端推理成本](2026/09-September/trends/2026-09-17-比较本地部署与云端推理成本.md) — trends

## 2026-09-16

- [评估模型输出的事实一致性](2026/09-September/ai-tools/2026-09-16-评估模型输出的事实一致性.md) — ai-tools

## 2026-09-15

- [为接口错误设置稳定的错误码](2026/09-September/engineering/2026-09-15-为接口错误设置稳定的错误码.md) — engineering

## 2026-09-14

- [为项目提供最小安装与测试命令](2026/09-September/open-source/2026-09-14-为项目提供最小安装与测试命令.md) — open-source

## 2026-09-13

- [在写入前验证目标状态](2026/09-September/automation/2026-09-13-在写入前验证目标状态.md) — automation

## 2026-09-12

- [为仓库清理建立可追溯提交](2026/09-September/git-github/2026-09-12-为仓库清理建立可追溯提交.md) — git-github

## 2026-09-11

- [对重要导出操作记录审计事件](2026/09-September/security/2026-09-11-对重要导出操作记录审计事件.md) — security

## 2026-09-10

- [使用 pathlib 处理目录遍历](2026/09-September/python/2026-09-10-使用-pathlib-处理目录遍历.md) — python

## 2026-09-09

- [区分社区热度与生产成熟度](2026/09-September/trends/2026-09-09-区分社区热度与生产成熟度.md) — trends

## 2026-09-08

- [记录模型提示词与索引版本](2026/09-September/ai-tools/2026-09-08-记录模型提示词与索引版本.md) — ai-tools

## 2026-09-07

- [为关键路径设定资源预算](2026/09-September/engineering/2026-09-07-为关键路径设定资源预算.md) — engineering

## 2026-09-06

- [为 CSV 导入验证表头](2026/09-September/python/2026-09-06-为-CSV-导入验证表头.md) — python

## 2026-09-05

- [用证据清单决定是否采用新技术](2026/09-September/trends/2026-09-05-用证据清单决定是否采用新技术.md) — trends

## 2026-09-04

- [为模型生成代码设置执行隔离](2026/09-September/ai-tools/2026-09-04-为模型生成代码设置执行隔离.md) — ai-tools

## 2026-09-03

- [将业务指标和系统指标分开](2026/09-September/engineering/2026-09-03-将业务指标和系统指标分开.md) — engineering

## 2026-09-02

- [为项目设置安全报告流程](2026/09-September/open-source/2026-09-02-为项目设置安全报告流程.md) — open-source

## 2026-09-01

- [发布后回读验证远端结果](2026/09-September/automation/2026-09-01-发布后回读验证远端结果.md) — automation

## 2026-08-31

- [用最小权限管理自动化凭据](2026/08-August/git-github/2026-08-31-用最小权限管理自动化凭据.md) — git-github

## 2026-08-30

- [为配置变更增加审计记录](2026/08-August/engineering/2026-08-30-为配置变更增加审计记录.md) — engineering

## 2026-08-29

- [用生成器处理大型文本文件](2026/08-August/python/2026-08-29-用生成器处理大型文本文件.md) — python

## 2026-08-28

- [评估新技术的迁移与回滚路径](2026/08-August/trends/2026-08-28-评估新技术的迁移与回滚路径.md) — trends

## 2026-08-27

- [用固定评测集比较提示词变化](2026/08-August/ai-tools/2026-08-27-用固定评测集比较提示词变化.md) — ai-tools

## 2026-08-26

- [为发布制品计算哈希校验](2026/08-August/engineering/2026-08-26-为发布制品计算哈希校验.md) — engineering

## 2026-08-25

- [使用 dataclass 表达不可变结果](2026/08-August/python/2026-08-25-使用-dataclass-表达不可变结果.md) — python

## 2026-08-24

- [评估新工具的可观测性能力](2026/08-August/trends/2026-08-24-评估新工具的可观测性能力.md) — trends

## 2026-08-23

- [为工具调用设置明确超时](2026/08-August/ai-tools/2026-08-23-为工具调用设置明确超时.md) — ai-tools

## 2026-08-22

- [为数据导入设计校验与隔离](2026/08-August/engineering/2026-08-22-为数据导入设计校验与隔离.md) — engineering

## 2026-08-21

- [使用依赖更新机器人时审查变更](2026/08-August/open-source/2026-08-21-使用依赖更新机器人时审查变更.md) — open-source

## 2026-08-20

- [为任务增加运行时长监控](2026/08-August/automation/2026-08-20-为任务增加运行时长监控.md) — automation

## 2026-08-19

- [在发布说明中链接相关提交](2026/08-August/git-github/2026-08-19-在发布说明中链接相关提交.md) — git-github

## 2026-08-18

- [对接口定义稳定的错误结构](2026/08-August/engineering/2026-08-18-对接口定义稳定的错误结构.md) — engineering

## 2026-08-17

- [使用 functools lru cache 缓存纯函数](2026/08-August/python/2026-08-17-使用-functools-lru-cache-缓存纯函数.md) — python

## 2026-08-16

- [检查标准组织的正式发布文件](2026/08-August/trends/2026-08-16-检查标准组织的正式发布文件.md) — trends

## 2026-08-15

- [建立可复现的模型评测报告](2026/08-August/ai-tools/2026-08-15-建立可复现的模型评测报告.md) — ai-tools

## 2026-08-14

- [为系统建立明确的降级模式](2026/08-August/engineering/2026-08-14-为系统建立明确的降级模式.md) — engineering

## 2026-08-13

- [为日志增加关联 ID](2026/08-August/python/2026-08-13-为日志增加关联-ID.md) — python

## 2026-08-12

- [评估技术采用后的退出成本](2026/08-August/trends/2026-08-12-评估技术采用后的退出成本.md) — trends

## 2026-08-11

- [评估 AI 功能的人工修改幅度](2026/08-August/ai-tools/2026-08-11-评估-AI-功能的人工修改幅度.md) — ai-tools

## 2026-08-10

- [为数据修复脚本先做只读演练](2026/08-August/engineering/2026-08-10-为数据修复脚本先做只读演练.md) — engineering

## 2026-08-09

- [评估包发布是否可复现](2026/08-August/open-source/2026-08-09-评估包发布是否可复现.md) — open-source

## 2026-08-08

- [对失败重试设置总时限](2026/08-August/automation/2026-08-08-对失败重试设置总时限.md) — automation

## 2026-08-07

- [为仓库设置清晰的支持范围](2026/08-August/git-github/2026-08-07-为仓库设置清晰的支持范围.md) — git-github

## 2026-08-06

- [为下载任务定义访问边界](2026/08-August/engineering/2026-08-06-为下载任务定义访问边界.md) — engineering

## 2026-08-05

- [使用 logging 代替散落的 print](2026/08-August/python/2026-08-05-使用-logging-代替散落的-print.md) — python

## 2026-08-04

- [判断新 API 的升级风险](2026/08-August/trends/2026-08-04-判断新-API-的升级风险.md) — trends

## 2026-08-03

- [为模型输出设置事实来源约束](2026/08-August/ai-tools/2026-08-03-为模型输出设置事实来源约束.md) — ai-tools

## 2026-08-02

- [用状态机表达复杂流程](2026/08-August/engineering/2026-08-02-用状态机表达复杂流程.md) — engineering

## 2026-08-01

- [记录第三方代码的来源与修改](2026/08-August/open-source/2026-08-01-记录第三方代码的来源与修改.md) — open-source

## 2026-07-31

- [为自动化发布增加审批步骤](2026/07-July/automation/2026-07-31-为自动化发布增加审批步骤.md) — automation

## 2026-07-30

- [为版本升级准备回滚提交](2026/07-July/git-github/2026-07-30-为版本升级准备回滚提交.md) — git-github

## 2026-07-29

- [为文件上传设置大小和数量上限](2026/07-July/security/2026-07-29-为文件上传设置大小和数量上限.md) — security

## 2026-07-28

- [用 heapq 处理优先级任务](2026/07-July/python/2026-07-28-用-heapq-处理优先级任务.md) — python

## 2026-07-27

- [判断社区热度与生产成熟度的差异](2026/07-July/trends/2026-07-27-判断社区热度与生产成熟度的差异.md) — trends

## 2026-07-26

- [区分摘要忠实度与文字流畅度](2026/07-July/ai-tools/2026-07-26-区分摘要忠实度与文字流畅度.md) — ai-tools

## 2026-07-25

- [区分可恢复故障与不可恢复故障](2026/07-July/engineering/2026-07-25-区分可恢复故障与不可恢复故障.md) — engineering

## 2026-07-24

- [处理贡献者提交的敏感信息](2026/07-July/open-source/2026-07-24-处理贡献者提交的敏感信息.md) — open-source

## 2026-07-23

- [为发布任务建立恢复手册](2026/07-July/automation/2026-07-23-为发布任务建立恢复手册.md) — automation

## 2026-07-22

- [让变更索引与真实文件保持一致](2026/07-July/git-github/2026-07-22-让变更索引与真实文件保持一致.md) — git-github

## 2026-07-21

- [管理访问令牌的生命周期](2026/07-July/security/2026-07-21-管理访问令牌的生命周期.md) — security

## 2026-07-20

- [使用 deque 实现高效队列](2026/07-July/python/2026-07-20-使用-deque-实现高效队列.md) — python

## 2026-07-19

- [评估新技术的维护成熟度](2026/07-July/trends/2026-07-19-评估新技术的维护成熟度.md) — trends

## 2026-07-18

- [评估模型生成摘要的忠实度](2026/07-July/ai-tools/2026-07-18-评估模型生成摘要的忠实度.md) — ai-tools

## 2026-07-17

- [建立事故复盘而不是归责文化](2026/07-July/engineering/2026-07-17-建立事故复盘而不是归责文化.md) — engineering

## 2026-07-16

- [为项目发布归档校验和](2026/07-July/open-source/2026-07-16-为项目发布归档校验和.md) — open-source

## 2026-07-15

- [验证输出文件后再标记成功](2026/07-July/automation/2026-07-15-验证输出文件后再标记成功.md) — automation

## 2026-07-14

- [为敏感文件建立提交前检查](2026/07-July/git-github/2026-07-14-为敏感文件建立提交前检查.md) — git-github

## 2026-07-13

- [限制正则表达式的输入长度](2026/07-July/security/2026-07-13-限制正则表达式的输入长度.md) — security

## 2026-07-12

- [为异常补充上下文但保留原因](2026/07-July/python/2026-07-12-为异常补充上下文但保留原因.md) — python

## 2026-07-11

- [评估技术的退出与迁移路径](2026/07-July/trends/2026-07-11-评估技术的退出与迁移路径.md) — trends

## 2026-07-10

- [测试模型对越权请求的拒绝](2026/07-July/ai-tools/2026-07-10-测试模型对越权请求的拒绝.md) — ai-tools

## 2026-07-09

- [让错误码和用户文案分离](2026/07-July/engineering/2026-07-09-让错误码和用户文案分离.md) — engineering

## 2026-07-08

- [维护项目的支持范围说明](2026/07-July/open-source/2026-07-08-维护项目的支持范围说明.md) — open-source

## 2026-07-07

- [为网络失败设计有限重试](2026/07-July/automation/2026-07-07-为网络失败设计有限重试.md) — automation

## 2026-07-06

- [核对 CI 状态再合并 Pull Request](2026/07-July/git-github/2026-07-06-核对-CI-状态再合并-Pull-Request.md) — git-github

## 2026-07-05

- [检查归档解压路径穿越](2026/07-July/security/2026-07-05-检查归档解压路径穿越.md) — security

## 2026-07-04

- [用 contextlib 管理临时资源](2026/07-July/python/2026-07-04-用-contextlib-管理临时资源.md) — python

## 2026-07-03

- [用可复现实验评估开发工具](2026/07-July/trends/2026-07-03-用可复现实验评估开发工具.md) — trends

## 2026-07-02

- [为模型版本升级建立回归集](2026/07-July/ai-tools/2026-07-02-为模型版本升级建立回归集.md) — ai-tools

## 2026-07-01

- [将配置加载与业务逻辑分离](2026/07-July/engineering/2026-07-01-将配置加载与业务逻辑分离.md) — engineering

## 2026-06-30

- [评估停止维护依赖的替代路径](2026/06-June/open-source/2026-06-30-评估停止维护依赖的替代路径.md) — open-source

## 2026-06-29

- [让自动化覆盖未知远端修改时停止](2026/06-June/automation/2026-06-29-让自动化覆盖未知远端修改时停止.md) — automation

## 2026-06-28

- [使用工作树并行处理多个分支](2026/06-June/git-github/2026-06-28-使用工作树并行处理多个分支.md) — git-github

## 2026-06-27

- [在 CI 中阻止秘密文件进入提交](2026/06-June/security/2026-06-27-在-CI-中阻止秘密文件进入提交.md) — security

## 2026-06-26

- [为重复任务设计幂等键](2026/06-June/python/2026-06-26-为重复任务设计幂等键.md) — python

## 2026-06-25

- [识别营销术语与可验证能力](2026/06-June/trends/2026-06-25-识别营销术语与可验证能力.md) — trends

## 2026-06-24

- [评估合成数据的代表性偏差](2026/06-June/ai-tools/2026-06-24-评估合成数据的代表性偏差.md) — ai-tools

## 2026-06-23

- [通过灰度发布降低变更风险](2026/06-June/engineering/2026-06-23-通过灰度发布降低变更风险.md) — engineering

## 2026-06-22

- [评估双许可证的适用条件](2026/06-June/open-source/2026-06-22-评估双许可证的适用条件.md) — open-source

## 2026-06-21

- [为自动化流程增加心跳和告警](2026/06-June/automation/2026-06-21-为自动化流程增加心跳和告警.md) — automation

## 2026-06-20

- [为版本升级建立回滚提交](2026/06-June/git-github/2026-06-20-为版本升级建立回滚提交.md) — git-github

## 2026-06-19

- [为备份文件设置访问控制](2026/06-June/security/2026-06-19-为备份文件设置访问控制.md) — security

## 2026-06-18

- [用 hashlib 计算文件校验和](2026/06-June/python/2026-06-18-用-hashlib-计算文件校验和.md) — python

## 2026-06-17

- [判断新数据库是否适合真实工作负载](2026/06-June/trends/2026-06-17-判断新数据库是否适合真实工作负载.md) — trends

## 2026-06-16

- [为生成内容标注适用范围](2026/06-June/ai-tools/2026-06-16-为生成内容标注适用范围.md) — ai-tools

## 2026-06-15

- [为接口定义兼容性策略](2026/06-June/engineering/2026-06-15-为接口定义兼容性策略.md) — engineering

## 2026-06-14

- [通过测试矩阵说明平台支持范围](2026/06-June/open-source/2026-06-14-通过测试矩阵说明平台支持范围.md) — open-source

## 2026-06-13

- [为失败任务建立死信记录](2026/06-June/automation/2026-06-13-为失败任务建立死信记录.md) — automation

## 2026-06-12

- [处理误提交秘密后的撤销步骤](2026/06-June/git-github/2026-06-12-处理误提交秘密后的撤销步骤.md) — git-github

## 2026-06-11

- [安全处理 HTML 输出和转义](2026/06-June/security/2026-06-11-安全处理-HTML-输出和转义.md) — security

## 2026-06-10

- [避免可变默认参数导致状态泄漏](2026/06-June/python/2026-06-10-避免可变默认参数导致状态泄漏.md) — python

## 2026-06-09

- [分析多模态模型的失败类型](2026/06-June/trends/2026-06-09-分析多模态模型的失败类型.md) — trends

## 2026-06-08

- [测量检索结果的相关性与覆盖](2026/06-June/ai-tools/2026-06-08-测量检索结果的相关性与覆盖.md) — ai-tools

## 2026-06-07

- [为关键路径设定资源预算](2026/06-June/engineering/2026-06-07-为关键路径设定资源预算.md) — engineering

## 2026-06-06

- [为公共 API 建立兼容承诺](2026/06-June/open-source/2026-06-06-为公共-API-建立兼容承诺.md) — open-source

## 2026-06-05

- [为长任务报告进度与剩余量](2026/06-June/automation/2026-06-05-为长任务报告进度与剩余量.md) — automation

## 2026-06-04

- [使用最小权限的 GitHub Token](2026/06-June/git-github/2026-06-04-使用最小权限的-GitHub-Token.md) — git-github

## 2026-06-03

- [为数据导出实施范围限制](2026/06-June/security/2026-06-03-为数据导出实施范围限制.md) — security

## 2026-06-02

- [用 tempfile 写可靠的文件测试](2026/06-June/python/2026-06-02-用-tempfile-写可靠的文件测试.md) — python

## 2026-06-01

- [评估工具生态是否可持续](2026/06-June/trends/2026-06-01-评估工具生态是否可持续.md) — trends

## 2026-05-31

- [避免把秘密放入模型上下文](2026/05-May/ai-tools/2026-05-31-避免把秘密放入模型上下文.md) — ai-tools

## 2026-05-30

- [为关键状态变化保留审计记录](2026/05-May/engineering/2026-05-30-为关键状态变化保留审计记录.md) — engineering

## 2026-05-29

- [为项目提供最小运行示例](2026/05-May/open-source/2026-05-29-为项目提供最小运行示例.md) — open-source

## 2026-05-28

- [为异步任务设置取消与清理](2026/05-May/automation/2026-05-28-为异步任务设置取消与清理.md) — automation

## 2026-05-27

- [检查仓库体积与大文件历史](2026/05-May/git-github/2026-05-27-检查仓库体积与大文件历史.md) — git-github

## 2026-05-26

- [为管理接口增加最小权限控制](2026/05-May/security/2026-05-26-为管理接口增加最小权限控制.md) — security

## 2026-05-25

- [用 functools partial 固定常用参数](2026/05-May/python/2026-05-25-用-functools-partial-固定常用参数.md) — python

## 2026-05-24

- [评估新 API 的稳定性与兼容承诺](2026/05-May/trends/2026-05-24-评估新-API-的稳定性与兼容承诺.md) — trends

## 2026-05-23

- [用对抗样本测试输入鲁棒性](2026/05-May/ai-tools/2026-05-23-用对抗样本测试输入鲁棒性.md) — ai-tools

## 2026-05-22

- [建立可复现的故障报告模板](2026/05-May/engineering/2026-05-22-建立可复现的故障报告模板.md) — engineering

## 2026-05-21

- [核对构建包与源码标签一致](2026/05-May/open-source/2026-05-21-核对构建包与源码标签一致.md) — open-source

## 2026-05-20

- [为多阶段流程定义状态机](2026/05-May/automation/2026-05-20-为多阶段流程定义状态机.md) — automation

## 2026-05-19

- [使用签名提交强化来源可信度](2026/05-May/git-github/2026-05-19-使用签名提交强化来源可信度.md) — git-github

## 2026-05-18

- [避免把个人信息写入审计日志](2026/05-May/security/2026-05-18-避免把个人信息写入审计日志.md) — security

## 2026-05-17

- [为 CSV 字段做显式类型转换](2026/05-May/python/2026-05-17-为-CSV-字段做显式类型转换.md) — python

## 2026-05-16

- [比较本地部署与云端推理成本](2026/05-May/trends/2026-05-16-比较本地部署与云端推理成本.md) — trends

## 2026-05-15

- [区分置信措辞与真实概率](2026/05-May/ai-tools/2026-05-15-区分置信措辞与真实概率.md) — ai-tools

## 2026-05-14

- [为配置变更增加版本号](2026/05-May/engineering/2026-05-14-为配置变更增加版本号.md) — engineering

## 2026-05-13

- [区分许可证声明与商标授权](2026/05-May/open-source/2026-05-13-区分许可证声明与商标授权.md) — open-source

## 2026-05-12

- [避免失败重试造成重复扣费](2026/05-May/automation/2026-05-12-避免失败重试造成重复扣费.md) — automation

## 2026-05-11

- [理解 merge 与 rebase 的使用场景](2026/05-May/git-github/2026-05-11-理解-merge-与-rebase-的使用场景.md) — git-github

## 2026-05-10

- [为文件下载设置安全响应头](2026/05-May/security/2026-05-10-为文件下载设置安全响应头.md) — security

## 2026-05-09

- [使用 groupby 前先排序](2026/05-May/python/2026-05-09-使用-groupby-前先排序.md) — python

## 2026-05-08

- [评估软件供应链安全趋势](2026/05-May/trends/2026-05-08-评估软件供应链安全趋势.md) — trends

## 2026-05-07

- [为知识库更新建立索引版本](2026/05-May/ai-tools/2026-05-07-为知识库更新建立索引版本.md) — ai-tools

## 2026-05-06

- [为缓存定义失效策略](2026/05-May/engineering/2026-05-06-为缓存定义失效策略.md) — engineering

## 2026-05-05

- [检查包发布是否包含必要文件](2026/05-May/open-source/2026-05-05-检查包发布是否包含必要文件.md) — open-source

## 2026-05-04

- [记录每次运行的版本与参数](2026/05-May/automation/2026-05-04-记录每次运行的版本与参数.md) — automation

## 2026-05-03

- [设置提交模板统一审查信息](2026/05-May/git-github/2026-05-03-设置提交模板统一审查信息.md) — git-github

## 2026-05-02

- [限制正则表达式的灾难性回溯](2026/05-May/security/2026-05-02-限制正则表达式的灾难性回溯.md) — security

## 2026-05-01

- [用 heapq 处理 Top K 问题](2026/05-May/python/2026-05-01-用-heapq-处理-Top-K-问题.md) — python

## 2026-04-30

- [判断硬件选型要核对供货周期](2026/04-April/trends/2026-04-30-判断硬件选型要核对供货周期.md) — trends

## 2026-04-29

- [评估检索结果的相关性与覆盖](2026/04-April/ai-tools/2026-04-29-评估检索结果的相关性与覆盖.md) — ai-tools

## 2026-04-28

- [设计优雅关闭和资源释放](2026/04-April/engineering/2026-04-28-设计优雅关闭和资源释放.md) — engineering

## 2026-04-27

- [为开源项目定义弃用周期](2026/04-April/open-source/2026-04-27-为开源项目定义弃用周期.md) — open-source

## 2026-04-26

- [为自动化任务添加干运行模式](2026/04-April/automation/2026-04-26-为自动化任务添加干运行模式.md) — automation

## 2026-04-25

- [避免将构建产物提交进仓库](2026/04-April/git-github/2026-04-25-避免将构建产物提交进仓库.md) — git-github

## 2026-04-24

- [为外部 URL 请求防护 SSRF](2026/04-April/security/2026-04-24-为外部-URL-请求防护-SSRF.md) — security

## 2026-04-23

- [用 functools lru cache 缓存纯函数](2026/04-April/python/2026-04-23-用-functools-lru-cache-缓存纯函数.md) — python

## 2026-04-22

- [评估低代码平台的迁移成本](2026/04-April/trends/2026-04-22-评估低代码平台的迁移成本.md) — trends

## 2026-04-21

- [为模型失败分类并跟踪趋势](2026/04-April/ai-tools/2026-04-21-为模型失败分类并跟踪趋势.md) — ai-tools

## 2026-04-20

- [为服务依赖定义超时预算](2026/04-April/engineering/2026-04-20-为服务依赖定义超时预算.md) — engineering

## 2026-04-19

- [维护有用的 CHANGELOG](2026/04-April/open-source/2026-04-19-维护有用的-CHANGELOG.md) — open-source

## 2026-04-18

- [让发布任务具备幂等性](2026/04-April/automation/2026-04-18-让发布任务具备幂等性.md) — automation

## 2026-04-17

- [用 CODEOWNERS 明确审查责任](2026/04-April/git-github/2026-04-17-用-CODEOWNERS-明确审查责任.md) — git-github

## 2026-04-16

- [为敏感操作增加二次确认](2026/04-April/security/2026-04-16-为敏感操作增加二次确认.md) — security

## 2026-04-15

- [为网络请求设置明确超时](2026/04-April/python/2026-04-15-为网络请求设置明确超时.md) — python

## 2026-04-14

- [从维护成本评估新技术采用](2026/04-April/trends/2026-04-14-从维护成本评估新技术采用.md) — trends

## 2026-04-13

- [为 AI 自动化保留人工停止开关](2026/04-April/ai-tools/2026-04-13-为-AI-自动化保留人工停止开关.md) — ai-tools

## 2026-04-12

- [通过故障注入验证恢复能力](2026/04-April/engineering/2026-04-12-通过故障注入验证恢复能力.md) — engineering

## 2026-04-11

- [生成软件物料清单的用途](2026/04-April/open-source/2026-04-11-生成软件物料清单的用途.md) — open-source

## 2026-04-10

- [使用临时目录隔离任务产物](2026/04-April/automation/2026-04-10-使用临时目录隔离任务产物.md) — automation

## 2026-04-09

- [用 git blame 追踪代码背景](2026/04-April/git-github/2026-04-09-用-git-blame-追踪代码背景.md) — git-github

## 2026-04-08

- [限制登录失败速率](2026/04-April/security/2026-04-08-限制登录失败速率.md) — security

## 2026-04-07

- [用 context manager 管理资源](2026/04-April/python/2026-04-07-用-context-manager-管理资源.md) — python

## 2026-04-06

- [评估边缘计算场景的约束条件](2026/04-April/trends/2026-04-06-评估边缘计算场景的约束条件.md) — trends

## 2026-04-05

- [为 AI 功能建立非 AI 基线](2026/04-April/ai-tools/2026-04-05-为-AI-功能建立非-AI-基线.md) — ai-tools

## 2026-04-04

- [为数据库迁移准备回滚方案](2026/04-April/engineering/2026-04-04-为数据库迁移准备回滚方案.md) — engineering

## 2026-04-03

- [评估二进制依赖的来源可信度](2026/04-April/open-source/2026-04-03-评估二进制依赖的来源可信度.md) — open-source

## 2026-04-02

- [让失败步骤返回真实退出码](2026/04-April/automation/2026-04-02-让失败步骤返回真实退出码.md) — automation

## 2026-04-01

- [为 PR 描述提供验证证据](2026/04-April/git-github/2026-04-01-为-PR-描述提供验证证据.md) — git-github

## 2026-03-31

- [使用参数化查询防 SQL 注入](2026/03-March/security/2026-03-31-使用参数化查询防-SQL-注入.md) — security

## 2026-03-30

- [用 pathlib 统一文件路径操作](2026/03-March/python/2026-03-30-用-pathlib-统一文件路径操作.md) — python

## 2026-03-29

- [分析新协议的互操作性](2026/03-March/trends/2026-03-29-分析新协议的互操作性.md) — trends

## 2026-03-28

- [为多轮对话设定上下文预算](2026/03-March/ai-tools/2026-03-28-为多轮对话设定上下文预算.md) — ai-tools

## 2026-03-27

- [用背压保护下游服务](2026/03-March/engineering/2026-03-27-用背压保护下游服务.md) — engineering

## 2026-03-26

- [用贡献指南降低首次贡献门槛](2026/03-March/open-source/2026-03-26-用贡献指南降低首次贡献门槛.md) — open-source

## 2026-03-25

- [为流水线增加输入预检](2026/03-March/automation/2026-03-25-为流水线增加输入预检.md) — automation

## 2026-03-24

- [用 tag 标记可追溯发布版本](2026/03-March/git-github/2026-03-24-用-tag-标记可追溯发布版本.md) — git-github

## 2026-03-23

- [配置 CSRF 防护](2026/03-March/security/2026-03-23-配置-CSRF-防护.md) — security

## 2026-03-22

- [用 defaultdict 简化分组逻辑](2026/03-March/python/2026-03-22-用-defaultdict-简化分组逻辑.md) — python

## 2026-03-21

- [评估云服务价格的总成本](2026/03-March/trends/2026-03-21-评估云服务价格的总成本.md) — trends

## 2026-03-20

- [设计模型拒答测试](2026/03-March/ai-tools/2026-03-20-设计模型拒答测试.md) — ai-tools

## 2026-03-19

- [设计有界队列避免内存无限增长](2026/03-March/engineering/2026-03-19-设计有界队列避免内存无限增长.md) — engineering

## 2026-03-18

- [维护安全报告渠道](2026/03-March/open-source/2026-03-18-维护安全报告渠道.md) — open-source

## 2026-03-17

- [为 API 请求设置速率限制](2026/03-March/automation/2026-03-17-为-API-请求设置速率限制.md) — automation

## 2026-03-16

- [拆分大型改动便于审查](2026/03-March/git-github/2026-03-16-拆分大型改动便于审查.md) — git-github

## 2026-03-15

- [防止开放重定向](2026/03-March/security/2026-03-15-防止开放重定向.md) — security

## 2026-03-14

- [用 collections Counter 统计频次](2026/03-March/python/2026-03-14-用-collections-Counter-统计频次.md) — python

## 2026-03-13

- [区分路线图与已交付能力](2026/03-March/trends/2026-03-13-区分路线图与已交付能力.md) — trends

## 2026-03-12

- [评估模型延迟与成本](2026/03-March/ai-tools/2026-03-12-评估模型延迟与成本.md) — ai-tools

## 2026-03-11

- [定义可观测性黄金信号](2026/03-March/engineering/2026-03-11-定义可观测性黄金信号.md) — engineering

## 2026-03-10

- [建立依赖更新的定期检查](2026/03-March/open-source/2026-03-10-建立依赖更新的定期检查.md) — open-source

## 2026-03-09

- [用检查点恢复长时间批处理](2026/03-March/automation/2026-03-09-用检查点恢复长时间批处理.md) — automation

## 2026-03-08

- [处理合并冲突前先保存现场](2026/03-March/git-github/2026-03-08-处理合并冲突前先保存现场.md) — git-github

## 2026-03-07

- [配置 Cookie 的安全属性](2026/03-March/security/2026-03-07-配置-Cookie-的安全属性.md) — security

## 2026-03-06

- [用 zip 严格检查并行序列](2026/03-March/python/2026-03-06-用-zip-严格检查并行序列.md) — python

## 2026-03-05

- [统一开源工具的评价维度](2026/03-March/trends/2026-03-05-统一开源工具的评价维度.md) — trends

## 2026-03-04

- [为工具调用设置参数白名单](2026/03-March/ai-tools/2026-03-04-为工具调用设置参数白名单.md) — ai-tools

## 2026-03-03

- [用特性开关控制高风险发布](2026/03-March/engineering/2026-03-03-用特性开关控制高风险发布.md) — engineering

## 2026-03-02

- [用语义化版本表达兼容性变化](2026/03-March/open-source/2026-03-02-用语义化版本表达兼容性变化.md) — open-source

## 2026-03-01

- [区分可重试错误和永久错误](2026/03-March/automation/2026-03-01-区分可重试错误和永久错误.md) — automation

## 2026-02-28

- [用 bisect 缩小回归范围](2026/02-February/git-github/2026-02-28-用-bisect-缩小回归范围.md) — git-github

## 2026-02-27

- [为密码重置令牌设置一次性消费](2026/02-February/security/2026-02-27-为密码重置令牌设置一次性消费.md) — security

## 2026-02-26

- [用 enumerate 避免手动维护索引](2026/02-February/python/2026-02-26-用-enumerate-避免手动维护索引.md) — python

## 2026-02-25

- [将任务结果写入结构化日志](2026/02-February/automation/2026-02-25-将任务结果写入结构化日志.md) — automation

## 2026-02-24

- [用 cherry pick 移植修复](2026/02-February/git-github/2026-02-24-用-cherry-pick-移植修复.md) — git-github

## 2026-02-23

- [验证 Webhook 签名](2026/02-February/security/2026-02-23-验证-Webhook-签名.md) — security

## 2026-02-22

- [用 enumerate 管理索引](2026/02-February/python/2026-02-22-用-enumerate-管理索引.md) — python

## 2026-02-21

- [识别 AI 演示选择偏差](2026/02-February/trends/2026-02-21-识别-AI-演示选择偏差.md) — trends

## 2026-02-20

- [为提示注入设置授权门](2026/02-February/ai-tools/2026-02-20-为提示注入设置授权门.md) — ai-tools

## 2026-02-19

- [通过契约测试稳定模块边界](2026/02-February/engineering/2026-02-19-通过契约测试稳定模块边界.md) — engineering

## 2026-02-18

- [提交 Bug 前准备最小复现](2026/02-February/open-source/2026-02-18-提交-Bug-前准备最小复现.md) — open-source

## 2026-02-17

- [为每一步设置超时](2026/02-February/automation/2026-02-17-为每一步设置超时.md) — automation

## 2026-02-16

- [安全撤销已发布提交](2026/02-February/git-github/2026-02-16-安全撤销已发布提交.md) — git-github

## 2026-02-15

- [为重置链接设置有效期](2026/02-February/security/2026-02-15-为重置链接设置有效期.md) — security

## 2026-02-14

- [用生成器处理大型文本文件](2026/02-February/python/2026-02-14-用生成器处理大型文本文件.md) — python

## 2026-02-13

- [采用新框架前做最小试验](2026/02-February/trends/2026-02-13-采用新框架前做最小试验.md) — trends

## 2026-02-12

- [分离模型建议与工具权限](2026/02-February/ai-tools/2026-02-12-分离模型建议与工具权限.md) — ai-tools

## 2026-02-11

- [为关键操作定义验收条件](2026/02-February/engineering/2026-02-11-为关键操作定义验收条件.md) — engineering

## 2026-02-10

- [评估传递依赖攻击面](2026/02-February/open-source/2026-02-10-评估传递依赖攻击面.md) — open-source

## 2026-02-09

- [用锁防止任务重入](2026/02-February/automation/2026-02-09-用锁防止任务重入.md) — automation

## 2026-02-08

- [用 git log 定位回归](2026/02-February/git-github/2026-02-08-用-git-log-定位回归.md) — git-github

## 2026-02-07

- [避免异常泄露内部细节](2026/02-February/security/2026-02-07-避免异常泄露内部细节.md) — security

## 2026-02-06

- [用类型提示明确函数契约](2026/02-February/python/2026-02-06-用类型提示明确函数契约.md) — python

## 2026-02-05

- [阅读基准测试的前提条件](2026/02-February/trends/2026-02-05-阅读基准测试的前提条件.md) — trends

## 2026-02-04

- [识别 RAG 检索空结果](2026/02-February/ai-tools/2026-02-04-识别-RAG-检索空结果.md) — ai-tools

## 2026-02-03

- [区分存活检查和就绪检查](2026/02-February/engineering/2026-02-03-区分存活检查和就绪检查.md) — engineering

## 2026-02-02

- [处理上游项目停止维护的风险](2026/02-February/open-source/2026-02-02-处理上游项目停止维护的风险.md) — open-source

## 2026-02-01

- [避免定时任务并发运行](2026/02-February/automation/2026-02-01-避免定时任务并发运行.md) — automation

## 2026-01-31

- [写清楚提交信息的目的](2026/01-January/git-github/2026-01-31-写清楚提交信息的目的.md) — git-github

## 2026-01-30

- [限制上传文件扩展名](2026/01-January/security/2026-01-30-限制上传文件扩展名.md) — security

## 2026-01-29

- [数据类可变默认值陷阱](2026/01-January/python/2026-01-29-数据类可变默认值陷阱.md) — python

## 2026-01-28

- [用一手证据判断技术趋势](2026/01-January/trends/2026-01-28-用一手证据判断技术趋势.md) — trends

## 2026-01-27

- [为模型结构化输出加校验](2026/01-January/ai-tools/2026-01-27-为模型结构化输出加校验.md) — ai-tools

## 2026-01-26

- [用启动预检发现配置错误](2026/01-January/engineering/2026-01-26-用启动预检发现配置错误.md) — engineering

## 2026-01-25

- [审查依赖维护活跃度](2026/01-January/open-source/2026-01-25-审查依赖维护活跃度.md) — open-source

## 2026-01-24

- [为重试设置上限与退避](2026/01-January/automation/2026-01-24-为重试设置上限与退避.md) — automation

## 2026-01-23

- [用 diff check 发现空白错误](2026/01-January/git-github/2026-01-23-用-diff-check-发现空白错误.md) — git-github

## 2026-01-22

- [验证输入格式与语义](2026/01-January/security/2026-01-22-验证输入格式与语义.md) — security

## 2026-01-21

- [用 dataclass 管理配置对象](2026/01-January/python/2026-01-21-用-dataclass-管理配置对象.md) — python

## 2026-01-20

- [评估 AI 功能时先建立非 AI 基线](2026/01-January/trends/2026-01-20-evaluate-ai-feature-with-baseline.md) — trends

## 2026-01-19

- [给 API 令牌最小权限，并建立轮换和撤销流程](2026/01-January/security/2026-01-19-least-privilege-api-tokens.md) — security

## 2026-01-18

- [处理时间戳时优先使用带时区的 datetime](2026/01-January/python/2026-01-18-datetime-timezone-aware.md) — python

## 2026-01-17

- [用临时文件和原子替换避免写出半份配置](2026/01-January/automation/2026-01-17-atomic-file-write.md) — automation

## 2026-01-16

- [用分支保护减少直接推送到 main 的风险](2026/01-January/git-github/2026-01-16-protect-main-branch.md) — git-github

## 2026-01-15

- [引入开源项目之前，先核对许可证和使用方式](2026/01-January/open-source/2026-01-15-read-license-before-adopting.md) — open-source

## 2026-01-14

- [给程序错误定义稳定的错误码，别让调用方解析文案](2026/01-January/engineering/2026-01-14-structured-error-codes.md) — engineering

## 2026-01-13

- [把提示注入当作输入边界问题，而不是提示词技巧](2026/01-January/ai-tools/2026-01-13-llm-prompt-injection-boundary.md) — ai-tools

## 2026-01-12

- [避免命令注入：不要把用户输入拼进 shell 字符串](2026/01-January/security/2026-01-12-avoid-shell-injection.md) — security

## 2026-01-11

- [用 argparse 构建有明确错误提示的命令行工具](2026/01-January/python/2026-01-11-argparse-cli-validation.md) — python

## 2026-01-10

- [调用外部命令时必须处理超时与退出码](2026/01-January/automation/2026-01-10-subprocess-timeout-and-exit-code.md) — automation

## 2026-01-09

- [健康检查要区分进程存活与服务就绪](2026/01-January/engineering/2026-01-09-health-check-vs-readiness.md) — engineering

## 2026-01-08

- [文件上传必须限制大小和类型](2026/01-January/security/2026-01-08-validate-upload-size.md) — security

## 2026-01-07

- [读 CSV 时显式处理编码与错误策略](2026/01-January/python/2026-01-07-csv-encoding-detection.md) — python

## 2026-01-06

- [依赖版本要可复现：不要把安装结果交给运气](2026/01-January/open-source/2026-01-06-pin-dependencies.md) — open-source

## 2026-01-05

- [批处理任务要能安全重跑：从幂等性开始](2026/01-January/automation/2026-01-05-idempotent-file-processing.md) — automation

## 2026-01-04

- [撤销 Git 修改前，先分清暂存区和工作区](2026/01-January/git-github/2026-01-04-git-restore-staged-vs-worktree.md) — git-github

## 2026-01-03

- [日志需要排错信息，但不应该泄露密钥](2026/01-January/security/2026-01-03-redact-secrets-from-logs.md) — security

## 2026-01-02

- [拼接文件路径前先限制输入范围](2026/01-January/python/2026-01-02-safe-path-join.md) — python

## 2026-01-01

- [从一开始就把 Python 项目目录分清楚](2026/01-January/engineering/2026-01-01-python-project-layout.md) — engineering

