# 文件保存位置智能推荐：完整工程实施与系统设计

> v3.0 · 2026-12-21 · 完整产品工程设计规格，不是已实现代码或运行报告  
> [调研依据](文件保存位置智能推荐调研报告.md)｜[产品设计](文件保存位置智能推荐调研与设计.md)｜[端到端测试计划](文件保存位置智能推荐端到端测试计划.md)

## 0. 目标、非目标和完成标准

### 0.1 目标

定义一个可支持桌面保存/导出、浏览器下载、移动用户授权入口及后置整理的完整产品工程：跨平台核心 API，平台适配、授权目录索引、候选检索、个性化排序、弃权、解释、内容 worker、用户确认的文件操作事务、撤销、数据治理、实验及运维。

### 0.2 关键安全性质

1. 推荐器不持有文件写权限，不直接执行 move/delete/rename；执行器只处理用户批准且再次校验过的 plan。
2. 任何返回目录都必须属于当前账户/工作区的有效 grant，且 adapter 声明能够导航到该 handle。无法证明授权时弃权。
3. 不联网、不读内容、不做后台整理是新安装默认值；每种内容类型和同步能力单独授权，组织策略可禁用且不能被用户绕过。
4. 文件名/路径/内容中的字符串不能成为路径或工具指令；folder 目标从授权候选 ID 中选出，模型不能自由生成文件系统 handle。
5. 用户的原始保存流程不能依赖推荐服务。模型、索引、同步、解析器故障均降级为原有 picker。
6. 内容移动默认不覆盖。执行和撤销都有 journal、幂等键、对象身份验证及恢复流程。

### 0.3 完成边界

命令行样例、合成 fixture、单元测试通过，不等于完整产品或平台支持。每个产品能力必须有实际 adapter、E2E 实际平台运行结果、权限/安全/恢复证据、兼容组合和回滚记录。全套 E2E 的 case ID 在 [E2E 计划](文件保存位置智能推荐端到端测试计划.md)中定义。本文伪代码、阈值和 JSON 示例均为规格，不是运行结果。

## 1. 系统上下文与能力边界

```text
Desktop Save/Export adapter ─┐
Browser Download adapter ────┤
Mobile Document adapter ─────┼─> Session / Operation coordinator
DMS / OEM partner adapter ───┘           │
                                          ├─> Policy & grant gate
                                          ├─> Recommendation API ─> Retrieval / Rank / Calibration / Abstain
                                          ├─> Local Index & event store
                                          ├─> Content jobs (opt-in, sandbox, no network)
                                          ├─> User review / move planner / executor / undo journal
                                          └─> Local diagnostics / opt-in encrypted profile sync
```

适配器通过 capability contract 声明能力，不通过平台名字推测：

`can_show_inline`, `can_get_actual_start`, `can_set_initial_folder`, `supports_start_folder_rollback`, `can_get_save_success`, `can_get_completed_download`, `can_list_granted_roots`, `can_watch_changes`, `supports_persistent_handle`, `supports_atomic_move`, `supports_cross_volume_recovery`, `supports_undo`, `supports_accessibility_tree`。

核心推荐只接受授权 `FolderHandle`、请求时点快照和显式授权特征。路径字符串不能跨平台作为持久对象 ID。URI/provider handle 可能不是 POSIX 路径，不能对其假设 `rename()` 或可写。

## 2. 推荐 API 与 Adapter 协议

### 2.1 强类型逻辑接口

```text
RecommendationRequest {
  request_id, session_id, input_version, opened_at_utc,
  workspace_id, surface_id, operation_kind,
  filename_at_open?, extension?, declared_mime?, source_code?, app_code?,
  actual_start_folder_id?, current_document_folder_id?,
  explicit_user_rules_snapshot_version?, preselect_opt_in,
  preselect_policy_version?, adapter_capabilities,
  policy_version, locale
}

RecommendationResponse {
  request_id, input_version, state,
  recommendations: [Recommendation] (0..3),
  primary_id?, decision_mode: show|preselect|abstain,
  preselect_eligible: bool, reason_code,
  policy/model/ranker/calibration versions,
  computed_at_utc, expires_at_utc, latency_ms
}

Recommendation {
  folder_id, opaque_navigation_handle, display_path,
  raw_score?, calibrated_probability?, rank,
  evidence_codes[], evidence_summary_localized,
  availability_checked_at, expiry, source: rule|model|history|hybrid
}
```

- `state`：`recommended / abstained / timed_out / stale / unavailable / disabled / error`。Abstain 需稳定 reason code；不得将 exception 内容或路径塞入 reason。
- `decision_mode=preselect` 仅在 `preselect_opt_in=true`、policy 允许、校准与预选专用门槛通过、adapter 支持在面板可交互前设置起点且 start-folder rollback 可用时生效。默认 `decision_mode=show` 或 `abstain`；客户端不能自行用 raw score 推导预选。
- 预选是独立策略和独立实验臂：先于面板交互同步设置初始目录，保留原起点 handle 和恢复入口；不得在面板已可交互/用户已操作后异步跳转，不改变 filename 或触发写入。预选失败回到原起点；原起点不可恢复时取消预选并使用原生行为。
- `raw_score` 只供受控诊断；对未经校准的结果不生成 probability。客户端不能自行用 score 决定预选。
- 默认最多 3 项；策略、UI compact mode 和 feature flag 共同决定实际展示 0..3。一个 adapter 每个 `session_id + input_version` 最多展示一次，除非明确支持请求重算。
- Recommendation 的 handle 是短时、账户内、grant-bound capability，不可序列化到普通日志；导航前 adapter 向服务校验仍有效。
- 请求包含用户当前能看到/可读取的 minimal fields；不接收 OS 全局窗口标题、键盘活动、任意全路径 telemetry 或无关文档内容。

### 2.2 Session API

```text
open_session(request) -> session_id, request_version
update_input(session_id, input_version, changed_fields) -> invalidates prior response
get_recommendation(session_id, version, deadline) -> response
mark_shown(session_id, recommendation_id, visible_at) -> exposure event (only when actually visible)
record_action(session_id, action, folder_id?, operation_id?) -> accepted event
complete_save(session_id, final_folder_id, object_id, result, timestamp) -> idempotent event
cancel_session(session_id, reason) -> invalidate work
```

状态更新有 CAS/版本检查；旧请求结果不得覆盖新输入。Adapter 断开、窗口关闭、用户输入/手动导航、grant revoke 时取消计算。用户点击导航只记点击和导航；`save_succeeded` 由宿主/文件系统最终成功回调产生。没有成功回调的平台不能进入在线学习，需要另设计并验证标签来源。

### 2.3 SDR-C API

```text
observe_completed_file(grant_id, provider_object_id, version_stamp, origin)
request_content_scan(file_id, user_consent_id, content_type_allowlist, quota, cancel_token)
preview_organization_job(file_ids, destination_candidates, policy_version) -> immutable plan
confirm_organization_job(plan_id, user_action_token) -> operation_id
get_operation(operation_id) -> per_file state and safe reason codes
undo_operation(operation_id, file_id?, user_action_token) -> undo result
```

扫描 API 不能被 `recommendation abstained` 触发。只有用户授权且文件稳定时才可排队。`preview` 是只读计划；移动 API 只接受 immutable plan 和用户确认 token，执行时重新校验所有授权、对象版本和冲突。

## 3. 核心逻辑与状态机

### 3.1 SDR-F 路径

```text
request → validate capability/grant/workspace → snapshot input
        → parse filename/type → derive eligible folders
        → parallel bounded retrieval lanes → dedupe/fair merge
        → extract features → rank → calibrate if valid
        → display/preselect-specific policy → stale/availability check
        → adapter response → actual shown/navigation/final save events
        → update history exactly once on verified save success
```

错误优先级：`permission_revoked > input_stale > adapter_unsupported > index_unavailable > timeout > abstention`. 用户明确文件名/目录选择高于推荐结果。必须确定同一会话下的取消、重试、重复回调和并发窗口语义。

### 3.2 SDR-C 状态

`file_detected → waiting_stability → queued_opted_in → scanning_in_sandbox → analyzed_ephemeral → suggested → user_reviewed → immutable_plan → revalidated → executing → committed | per_file_failed | partial_failure → undo_available → undone | undo_conflict`。

任何 grant revoke、账户切换、文件版本变化或进程退出都导致授权和源对象重验；不能仅凭先前的 analysis result 执行操作。无可证明安全回滚的 provider 禁止开启 move action。

### 3.3 文件稳定判定

Provider adapter 提供对象版本、大小、modified marker、完成事件或本地文件写入状态。优先使用 provider 完成回调；否则采用有限静默窗口，并重复读取元数据确认稳定。连续写入、重命名到最终名、下载取消和同步半成品均须区分。没有稳定判据的 provider 只允许用户主动选择扫描。

## 4. 数据模型、事件、保留与迁移

### 4.1 本地逻辑 schema

| 表/实体 | 主键/约束 | 重要字段与约束 |
|---|---|---|
| `schema_meta` | 单例，版本递增 | schema/index/model/rules versions，migration state/checksum |
| `account_scope` | `(tenant_id, local_user_id, workspace_id)` | OS/应用 profile 绑定、隔离密钥 ID；禁止跨账户共享同一统计行 |
| `root_grant` | opaque `grant_id` | provider、加密 handle、capabilities、grant/revoke time、policy/consent version |
| `folder` | opaque `folder_id` | grant_id、parent_id、加密 locator、display name、exists/writable/online/excluded、provider object ID/version |
| `folder_profile` | `(folder_id, profile_version)` | path/member tokens、type distribution、save frequency/recency、app/type/source affinities、freshness |
| `file_profile` | opaque file ID + version | folder ID、type、size bucket、mtime/version、可选临时 content features、source job、expiry |
| `save_session` | `session_id` | request/version/time/start ID/input snapshot encrypted or ephemeral/adapter/policy version/result state |
| `recommendation` | `recommendation_id` | session ID、0..3 folder ID、rank/raw score/probability if valid/evidence codes/show state/expiry |
| `interaction_event` | unique `event_id` | idempotent action type、session ID、folder ID、time、outcome/operation ref；event sequence monotonic per scope |
| `rule` | `rule_id` + version | selector、scope、destination ID、priority、enabled、source/owner、dry-run and conflict policy |
| `content_job` | `job_id` + file version | consent ID、type allowlist、quota、state、cancel flag、feature expiry；默认无正文列 |
| `operation_journal` | unique `operation_id`/step | source/destination handles encrypted、object/version/hash, plan, collision resolution, idempotency key, step/status/undo token |
| `experiment_assignment` | `(experiment, local subject)` | group/version/consent, expiry; no global identity |

### 4.2 事件语义

`save_session_opened`, `recommendation_computed`, `recommendation_shown`, `recommendation_clicked`, `navigation_changed`, `recommendation_returned`, `save_started`, `save_succeeded`, `save_failed`, `session_cancelled`, `file_stable`, `content_scan_started/completed/skipped`, `organize_reviewed`, `move_plan_created`, `move_executed/failed`, `undo_requested/completed/conflict`, `permission_granted/revoked`, `index_started/lagged/rebuilt`, `fallback_used`。

所有事件包含匿名本地 scope ID、run/session/event ID、schema/feature/policy version和稳定 reason code。区别 `computed != shown`, `clicked != saved`, `saved != correct`, `move proposed != move confirmed`, `move committed != undo available`。常规 telemetry 不含明文 filename/path/content/token/opaque handle 或自由文本。

### 4.3 写入和一致性

- SQLite/WAL 或平台等价事务 store。更新顺序：验证输入→写事件/事务行→commit→更新 cache；失败从持久状态重放。Event ID unique/idempotency key 唯一。
- 文件系统 watcher 是低延迟信号，不是唯一真相。持久 event cursor、溢出检测、coalesce、掉事件后 reconciliation；在无法恢复期间按 stale 处理并弃权。
- Move operation journal 是 source/destination provider、内容哈希/version、每一步进度及 undo token 的唯一执行真相。重启时通过对象状态和 journal 对账，不只看某一端文件存在。
- schema migration：事务升级或 versioned shadow DB；中断可恢复；用户文件完全在数据库 migration 外。坏 key/坏库时不降级明文读。

### 4.4 留存和数据删除

完整期限在产品/隐私/企业政策签核并展示给用户后配置，本文不擅自设置法律留存期限。至少支持：按类型/租户设置 expiry、自动清理 worker、单文件/目录/账户删除、derived-feature 删除、同步副本/key revoke、可验证删除状态。删除学习数据不删除用户原始文件，也不自动撤销此前已确认的文件移动。

## 5. 授权索引和跨平台文件身份

1. `FolderHandle` 为核心 opaque interface，操作 `display_path`, `parent`, `list_metadata`, `can_write`, `is_online`, `stat_version`, `navigate`, `atomic_move?`, `copy_verify_commit?`, `undo?`。能力由 provider 实现并声明。
2. 目录扫描只从 grants 出发；每次递归对每一个子对象重新做 scope check；字符串前缀不能证明包含关系；不穿越 symlink/junction/reparse point。
3. 文件身份优先稳定 provider object ID + generation/version。没有稳定 ID 时使用授权根内 canonical handle + size/mtime/content hash（按权限和成本可选），有歧义即失效，不模糊继承 grant。
4. watcher 事件在 handle 变化后使相关缓存、候选和内容 result 失效；显示和操作前至少做一次 provider revalidation。
5. 对 cloud placeholder/offline remote file：只读 provider metadata；不得自动下载内容。实际用户点击后按 provider 许可打开。
6. 父画像用被授权的直接成员或显式可配置子树策略；默认不让父目录继承所有后代敏感名称。用户排除某子树时其内容不进入祖先画像。
7. 大目录采用 bounded scan、增量和分页；用户取消响应及时。索引失败不阻断保存，不循环全盘重试。

## 6. 推荐检索、特征、排序和校准

### 6.1 召回通道

- 明确用户规则和收藏/固定目录（独立来源）；
- global / app / type / app×type / source 的 MRU 和频率；
- 路径 token、目录直接成员 token、短语/IDF 倒排；
- 字符 2–4 gram 词面相似；若后续上 embedding，独立 source 并跑离线/线上消融；
- 当前文档位置/祖先/项目根目录/同级，限定 provider、授权 root 和当前项目可用信号；
- SDR-C 内容 token/实体/主题和用户确认的标签（仅对应内容许可）。

每通道有独立 budget，按 round-robin/fair quota 合并，重复目录记录所有 recall sources；之后排序和可用性重验。全体候选数受资源预算限制，但截断不得让首个通道排空候选。正确目的地不在授权/存在集合时记录 `unavailable_target`，不召回越权路径。

### 6.2 目录 profile 和时效

目录统计需区分：磁盘当前成员元数据、成功保存行为、用户浏览行为、规则强制路由、下载来源和用户确认。推荐目的地 prior 只能从成功保存/明确规则反馈推导，不能把当前所在目录或读取目录等同保存偏好。time decay、窗口、近期项目切换、最大成员样本量和 IDF 版本写入配置。profile freshness 过期可局部重建；不能以今天的成员来回放过去请求。

### 6.3 排序方式

Feature contract 使用 typed feature names、missing mask 和版本。可比较：

- 透明规则/线性权重：cold-start、fallback、调试基线；
- logistic / pairwise ranker；
- GBDT/LambdaMART 或轻量离线训练后端侧推理；
- 局部 embedding 仅在多语言或真实词义失败被证实后加入。

学习目标应贴近用户效用而非原始路径标签：命中、导航节省、错误风险、建议是否与当前目录重复、层级替代、用户纠正和操作成本。分层分组避免重度用户主导。候选训练负例应来自实际展示的竞争候选；未曝光项不是可靠负反馈。一次点击非保存目标，一次改选不是永久禁止目录。

### 6.4 概率校准与弃权

不同 surface、SDR-F/SDR-C、候选数量、用户成熟度、文件类型和预选/展示动作分开校准。仅在独立时间测试集验证 calibration drift，才显示 probability；否则 raw score 不展示。接受候选阈值由 validation 上 coverage-risk 决定并按风险级别区分；模型外分布、margin 不足、索引陈旧、路径不可靠、非授权类型或没有有效证据均弃权。决策代码不是 ML 自由生成的目标；返回目录只能在 candidate IDs 范围内选择。

### 6.5 解释生成

只由实际特征组装：名称 token/phrase 匹配、目录历史（样本数足够时）、项目结构、扩展类型、明确规则、内容特征（有许可时）。不输出推测实体、PII、其他文档名或未经用户许可的目录内容。解释字段含 evidence IDs 供调试，UI 在本地本地化，不把自由生成文本当事实来源。

## 7. SDR-C 解析和文件操作实现

### 7.1 内容 worker

- 每格式独立 parser process/container，低权限、只读 mount、网络禁用、资源配额、限制线程和临时目录、签名依赖、SBOM 和 parser version。
- 实施字节数、页数、压缩比、解压文件数/路径、递归深度、解析时长、内存、图像像素、OCR 时长及取消限制。遇未知类型、加密、损坏、带宏文档、超限/错误时 skip，不尝试执行、运行宏或访问链接。
- 仅提取允许的 metadata/有限文本片段或 token；原文临时数据严格生命周期，默认不存到索引、不上 telemetry。OCR/媒体转写/视觉模型分别 consent 和预算。
- Job queue 按用户优先级、系统电量、前台/后台和网络策略执行；SDR-F 不能被后台队列阻塞。

### 7.2 Move/rename transaction

推荐引擎返回目的地 ID，不触发文件操作。`OperationPlanner` 生成 immutable plan：source provider/object/version, target folder ID, final name, conflict action, user confirmation, required capability, undo capability, expiry, policy version。UI 复核每项并确认后 `Executor` 再检查权限、ID/version、source/target、容量、冲突和 provider 在线。

- **同卷 atomic move**：使用 provider 原子能力；commit 后核对目标对象 identity/version 和内容 hash，并更新 index/journal。
- **跨卷 copy**：先复制到受限临时目标名、fsync/完成、校验哈希/metadata，再原子 promote 到最终名；最终目标确认后才清理源。源删除失败保留源并标 `duplicate_recovery_required`，不隐瞒双副本。
- **冲突**：默认跳过。保留两份是保留现有目标文件，并把源文件移动到另一个已确认名称；提交时原子检查新名称未被占用。替换必须由用户明确批准，先在同一受控空间保存被替换对象的可恢复副本，确认其身份、内容和必要元数据完整，再提交。不能安全恢复时禁用替换，不静默回退为覆盖。
- **新建目录**：计划中单列 `create_folder(parent_handle, proposed_name)`，预览不得创建；确认时复核父对象、合法名称及重名。若后续移动失败或撤销，只在确认目录由本次事务创建且仍为空时清理；不删除已有目录或新加入的文件。
- **部分批量失败**：每项状态独立；UI 显示 completed/skipped/failed；由计划指定是否继续；取消只阻止尚未进入不可分割提交点的动作，已提交项仍可逐项撤销。
- **撤销**：用 journal 验证对象及版本，按反向计划恢复。跨卷时目标对象 ID 可变，校验对应关系、字节和必要元数据；替换时还要恢复被替换对象。原位置冲突、目标变更、授权丢失或超出保留期限时不覆盖，提供人工处理。默认撤销期 7 天，执行确认前告知到期时间及副本占用；具体发布策略单独签署。
- **崩溃恢复**：先持久化操作意图，再执行副作用、核验盘面和更新阶段。跨卷阶段为 `PREPARED → COPIED → VERIFIED → DEST_DURABLE → SOURCE_REMOVED → COMPLETE`。崩溃后仅凭 journal 加对象身份/版本证明恢复；无法证明目标持久化、授权已撤销或对象状态不明时，保留已有副本并暂停。被替换对象或不可逆删除涉及的 provider 若不能保证这些条件，功能降为只读预览。

## 8. 安全和隐私实现要求

- Threat model：本地恶意文件/文件名、目录链接逃逸、TOCTOU、provider spoofing、同名对象替换、parser exploits、zip bomb、恶意模型/规则更新、跨租户 cache collision、日志 PII、失窃设备、同步重放、通知泄漏、用户明确拒绝后仍运行后台任务。
- 所有 handle 解引用过同一授权服务；UI、推荐器、content worker 和 executor 权限隔离。写权限只给 executor，executor 只接受审批 plan token。
- `filename`, `path`, `content` 均是不可信数据。对 UI context-safe encode；对 shell/SQL 绝不拼字符串；路径解析由 provider 验证；模型结果 schema allowlist 并做候选 ID 验证。
- 默认关闭云同步/telemetry；退出 telemetry 不影响核心产品；任何研究数据采集有独立 consent、字段清单、目的、期限和删除入口。
- Local DB 用 OS secure storage 管理数据密钥，静态加密；设备备份/OS cloud backup 默认排除敏感 DB 或使用可撤销加密。退出账号/换工作区清理 memory cache 和 handle token。
- 锁屏通知中性；崩溃 dump 不含文件名/路径/正文；诊断 bundle 默认只含原因码、版本、耗时 bucket、脱敏 trace。
- 模型/规则/解析器包签名、版本防回滚、供应链 SBOM、CVE response；shadow deploy 能快速关闭格式和 ranker。

## 9. 反馈、规则和个人化更新

每个用户拥有独立 scope；不同 event strength：

| 行为 | 可学习内容 | 不应推导 |
|---|---|---|
| 保存成功到目录 | 该请求特征到最终目录的正反馈；更新 MRU/type/app/source 统计 | 原推荐一定正确或模型被接受 |
| 点击推荐后成功保存在该目录 | 该请求上 recommendation-navigation-save 关联 | 永久设置为默认目录 |
| 点击后返回/改到别处 | 当前推荐的弱负反馈/纠正事件，按场景设置 weight | 该目录对所有文件一律错误 |
| 未点击但最终保存到建议目录 | 命中但未点击；可用于离线标签 | 用户采纳了推荐 UI |
| 取消/失败/未曝光/超时 | 系统和任务 outcome | 负样本或弃权被用户拒绝 |
| 撤销移动/明确“总是不推荐” | 强纠正/显式规则或负偏好，确认 scope | 超出用户明确选择的类型、项目或时间范围 |

所有重复 webhook/watcher/callback 使用 idempotency key；延迟/乱序成功事件按 completion timestamp 记录。训练/线上在线计数在账户内持续更新；复杂 ranker 在本地/服务端的更新策略需各自 consent。默认不跨用户训练和传播个人目录信息。

## 10. 测试、评估和数据质量

### 10.1 测试层级

- Unit/property: unicode tokenize、score、校准、边界、错误码、状态机和 transaction invariants。
- Contract: adapter capability、FolderHandle/provider、ranker schema、event schema、policy service、storage migration。
- Integration: DB/WAL、watcher/overflow、index rebuild、sandbox process、job cancellation、move journal、secure store。
- E2E: 以 `文件保存位置智能推荐端到端测试计划.md` 中 F/C/I/S/P IDs 为唯一用例清单；在真实 host、OS、provider 运行，测试请求至最终字节一致和撤销。
- Chaos/fault: DB full/corrupt、disk full、power loss、process kill、permission revoke race、provider offline、duplicate/out-of-order event、parser crash、sync conflict。
- A11y/i18n/perf/security/upgrade: 在每个声明支持的矩阵执行，而非只跑通一个 demo。

### 10.2 离线回放

- 每次预测用 request-time snapshot + 当时前序成功事件；写入结果后才更新；同 timestamp 先全部预测后按确定序更新。
- Train、validation、calibration、test 按用户和时间隔离；阈值只在验证集选择。冻结测试集一次性评估，报告分层与置信区间。
- Baseline：actual initial folder、global MRU、app MRU、app×type MRU、frequency、rules、lexical-only、content-only、full。所有方法共享相同 label/window/scope/eligibility。
- 指标分子、分母和 N/A 写入报告；曝光、点击、导航、保存、正确、撤销不混为一个 outcome。每用户平均和 event-weighted 分开报告。
- 阻断 leakage：篡改未来文件名/目录成员后，过去预测完全不变；评估忽略 current terminal tree、模拟器 state 和最终 saved filename。

### 10.3 线上体验

SDR-F 对照原生入口/当前 MRU；Top-1 和 Top-3 分开；preselect 单独研究。SDR-C 在同一授权样本上比较 name/history 与 name/history/content；explicit rule 和自动执行不是普通推荐实验。按用户分组，预注册主指标、护栏、样本量、分析周期、停止条件。采纳率只做诊断，不作独立胜出条件。

## 11. 可观察性、告警、回退

### 11.1 关键 SLI

- 保存面板可交互和 recommendation response P50/P95/P99；stale/timeout/error/fallback；每适配器成功回调和输入缺失。
- Index freshness、watcher cursor lag、reconciliation diff、folder unavailable、cache rebuild、权限拒绝和 keychain errors。
- SDR-C queue age、scan skip/error、parser crash/limit hit、用户审核完成情况；execute/undo success, partial failure, conflict, recovered journal。
- CPU/memory/energy、DB size、同步失败（用户 opt-in 后）、按 release/provider/OS 的 crash-free session。

所有告警只用聚合和非敏感字段。任何策略不能监控“为了准确率不得不上传文件名”。

### 11.2 回退级别

1. Ranker/model disabled → 规则/MRU 或弃权。
2. Index stale/unavailable → 不展示，原 picker 不变。
3. Content parser/格式有风险 → 停止该格式 job，队列任务标 skip，不影响 SDR-F。
4. Move/undo 不可靠 → 禁止新执行，保留 journal 和源文件，对未决项人工处理。
5. Privacy/security incident → kill switch 停相关 worker、sync 和 telemetry；不清理可能需要恢复的 journal，先安全盘点。
6. 平台 capability 变化 → adapter 禁止内联 UI，回退到宿主原生入口；不能重用另一平台 capability 假设。

## 12. 平台适配职责和验证

| Adapter | 输出/输入职责 | 特殊实现 |
|---|---|---|
| Windows desktop | request snapshot、位置区/自有 UI、save callback、handle resolution | 实测 IFileDialog AddPlace/SetDefaultFolder/SetFolder；reparse point/junction；USN/ReadDirectoryChangesW drop reconcile；long path；文件占用/ACL |
| macOS desktop | save panel/context、安全作用域 URL、文件协调器与结果 | NSSavePanel 自定义边界；bookmark start/stop；FSEvents 不可靠 PID 不做身份来源；File Provider/iCloud placeholder |
| Linux desktop | portal/native UI 与 file handle | GNOME/KDE portal version；Flatpak/Snap sandbox；inotify overflow；文件系统能力检测 |
| Chromium/Firefox browser | download completed/filename/source host、用户 permission、extension UI | 不假设网页能访问任意目录；分别测 Ask where to save、auto download、interrupted download、private browsing；browser APIs 与版本 |
| Android | SAF URI + persistable grant + provider result | `ACTION_CREATE_DOCUMENT`, `EXTRA_INITIAL_URI` 为 provider/系统控制；URI 无 path；进程死亡后 grant recovery；MediaStore 不做无授权扫描 |
| iOS/iPadOS | document picker/file provider URL/coordination | scoped URL 生命周期、File Provider offline、系统权限撤销；不假设跨 App 全盘 watcher |
| OEM/Enterprise | managed policy、签名、audit, custom system integration | contract/policy version/attestation；没有正式 SDK 或明确 grant 则视 unsupported |

所有平台必须运行 E2E 计划第 6 节 adapter 契约测试；平台文档引用不是实机 pass。

## 13. 构建、发布和执行任务

### 13.1 Monorepo 建议

```text
product/
  api-contracts/                  # protobuf/OpenAPI/JSON schema, generated clients
  core/                           # language-neutral contract; shared algorithm library
  index-store/                    # schema/migrations/encryption
  recommendation/                 # parsing, retrieval, rank, calibration, policy
  content-worker/                 # isolated parsers and type registry
  file-operations/                # planner, provider executor, journal, undo
  adapters/{windows,macos,linux,browser,android,ios,enterprise}/
  ui/{desktop,browser,mobile}/
  experiments/                    # local replay, metrics, consent-gated reports
  test-fixtures/                  # synthetic only, manifest-controlled
  tests/{unit,contract,integration,e2e,security,performance}/
  ops/{dashboards,alerts,runbooks,feature-flags}/
```

核心语言与 UI framework 要在 repo/组织栈确认后锁定；不能因原型是 Python 就默认生产核心 Python。跨平台共享需以能力接口和行为契约为准，native adapter 保留 provider-specific semantics。

### 13.2 实施顺序是依赖图，不缩小最终范围

| Workstream | 交付 | 出口门槛 |
|---|---|---|
| A 产品/平台合同 | 需求、capability、授权、样本/事件和 threat model | 实际宿主具备所需输入/最终成功回调或定义经验证替代标签 |
| B 数据与索引 | RootGrant、provider handle、profile、watcher、reconcile、清除和 migration | grant 境界和清除测试过；可重建一致 |
| C 保存前产品 | session adapter、Top-3/弃权、解释、反馈、规则和 UI | 实际 host E2E、A11y、原流程 fallback 过 |
| D 排序/评估 | baseline、时序回放、校准、模型版本、online experiment | leakage 无；同 coverage 增益有证据；阈值冻结 |
| E 内容工作流 | parser sandbox、consent、type registry、queue、preview | 恶意文件限制、撤权、取消和数据生命周期过 |
| F 文件事务 | plan/confirm、provider executor、journal、冲突、跨卷恢复、undo | no-loss/no-overwrite、crash recovery E2E 过 |
| G 多端 | browser/mobile/provider adapters | 每一声明组合的 adapter + 真机 E2E |
| H GA/运营 | flag、观测、安全/隐私、迁移、回滚、支持/事故 playbook | 发布签核，P0/P1 E2E 全部 PASS |

### 13.3 CI/CD 必须运行

- Every PR：schema compatibility、static analysis、dependency/SBOM/secret scans、unit/property/contract、migration interruption、synthetic fixture isolation、future-leak tests、critical E2E smoke。
- Nightly：全平台支持矩阵、故障注入、parser malicious fixtures、cross-account, keychain, watcher recovery, move/undo, A11y, load/soak。
- Release candidate：固定 build/device/provider matrix + E2E evidence，security/privacy/legal/QA/product signoffs。缺运行记录标 `NOT RUN`，不当作绿灯。
- 发布器只允许签名构建，model/rules/parser/schema versions 可追踪；逐阶段 rollout、可回滚 flags、kill switch 已在同一 release candidate 实际试过。

### 13.4 发布与运维

阶段：内部 synthetic → opt-in dogfood → 用户分组实验 → 平台逐步 GA。每阶段冻结指标、scope、样本和护栏。Shadow 仅运行推荐时不得展示、写入、学习或访问额外数据。内容/同步功能默认独立 flag。模型退化可即时关闭；错误移动不能通过回滚模型自动反向移动用户文件。

事故 runbook：P0 权限/数据泄露、文件丢失或覆盖；P1 错建议/高撤销、索引陈旧、parser 崩溃；P2 性能/个别 provider 不兼容。每种给出 owner、kill switch、影响判断、证据保存、用户沟通和修复后回归 E2E；不写明文 PII 到 incident channel。

## 14. 项目验收检查表

- [ ] 产品范围包含 SDR-F、SDR-C、规则/操作、所有已声明 surface 和跨账户治理，且每个 feature 有授权/关闭路径。
- [ ] 每个平台 adapter capability 有真实版本验证；unsupported 明确安全回退。
- [ ] API contract 和数据库 schema/migrations 版本化；重复事件和旧响应幂等/失效行为通过测试。
- [ ] index 全生命周期、事件时点、权限撤销、watcher 漏事件与全量 reconcile 通过。
- [ ] ranker 有真实基线和离线/在线结果，阈值、校准、覆盖和风险可复现；合成数据未被用作产品收益证据。
- [ ] 内容 worker 沙箱、限制、撤权、取消、无网络和保留清理通过。
- [ ] 文件操作 plan、确认、对象/版本复核、冲突、同卷/跨卷、崩溃恢复、undo conflict 和重启恢复通过。
- [ ] telemetry/privacy 数据清单、网络抓包、屏蔽、账户隔离、导出与删除验证通过。
- [ ] E2E 计划所有 P0/P1 在每个相应支持环境实际运行并 PASS；未覆盖矩阵不宣称支持。
- [ ] 无障碍、localization、performance、soak、升级和 rollout/rollback 结果有记录。
- [ ] 正式 GA release record 由产品、工程、QA、隐私、安全、SRE 负责人签核；未执行项目为 NOT RUN。

## 附录 A：原型 CLI 的地位

原有 Python CLI 是对纯函数逻辑、候选公平召回、时序回放、指标分母和 fixture 防护的**工程参考实现**，不负责模拟真实操作系统授权、窗口可见、adapter 回调、provider URI、文件事务或用户收益。应保留它作为测试工具，但不得称作完整产品。其参数、模型阈值、测试数据和实际结果都需随生产工程/设备矩阵实证更新；完整用户端到端验收以独立 E2E 文档为准。
