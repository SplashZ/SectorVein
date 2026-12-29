# SectorVein — 产业链投研可视化工作台唯一规格书（SPEC）

> **状态**：M0 冻结基线（变更须经人工确认并同步更新 `docs/PROGRESS.md`）
> **定位**：个人 / 小团队深度投研工作台（PC Web 优先），底层采用多主题通用产业链图谱架构，MVP 首期以 **华为昇腾（Ascend）产业链** 切入。

---

## 1. 产品目标与 MVP 范围红线

### 1.1 核心价值
1. **一眼看清身位**：通过自左向右的分层产业链流向图（上游 → 中游 → 下游）及泳道内细分赛道分组，明确每家 A 股公司在华为昇腾链中所处环节，以及直接供应、二级间接供应、股权参股的真实传导路径。
2. **个股深度速查**：点击任意节点即高亮其上下游穿透路径，并滑出右侧精炼投研抽屉，集中呈现**供应产品、市场份额、技术壁垒、证据来源与当前基本面（含近 4 季/近 3 年营收利润柱状图）**。
3. **持续可维护**：支持在 Web 界面内联新增/修改标的、供应产品、份额、壁垒、证据来源与上下游连线；定量行情与财报由多源自动降级同步管线维护，并支持手动补录与防覆盖锁定。

### 1.2 In-Scope（MVP 必做）
- **宽屏三层水平带流向图谱**（React Flow + 自上而下“上游 / 中游 / 下游”三条横向宽带 + 赛道列按地位排序 + 单赛道默认露出 Top 3 与 `+N 家更多` 折叠展开 + 缩放/拖拽/适应画布/可折叠小地图）
- **投研地位分级与视觉分化**：每家标的标记 `status_tier`（`CORE_LEADER` 核心龙头 / `KEY_PLAYER` 骨干主力 / `ELASTIC` 弹性关联），画布通过卡片视觉权重与 3 格绑定深度点呈现主次，抽屉顶部展示“本赛道顺位 + 全链地位”
- **路径高亮与上下游穿透**：点击节点双向追溯通往核心锚点（华为昇腾）及上下游邻接的完整链路，淡化无关节点，整条穿透路径平滑居中避开抽屉遮挡
- 顶部工具栏：主题切换（MVP 预置 `huawei-ascend`）、股票代码/简称/**拼音首字母逐字前缀**/细分环节搜索定位（命中折叠标的自动展开）、快速筛选（全部 / 仅看核心 / 仅直接供应 / 仅 A 股）、新增标的/关系入口、手动同步行情/财报按钮
- 右侧滑出式**精炼投研详情抽屉（6 大模块 + 链内身位卡）** + ECharts 近 4 季 / 近 3 年双 Tab 迷你柱状图
- 前端内联编辑闭环：编辑单股定位/地位/壁垒/产品/份额/证据/连线，新增 A 股代码自动拉取基础信息建档
- 三层数据管线：`jys-chain` 产业链发现与草稿导入适配器 + AkShare 多源降级行情/财报同步 + 证据驱动定性精修
- 华为昇腾全链条强相关 A 股标的（不设数量硬上限，严格按强相关性与可溯源依据全量收录）+ 关键非上市中继节点（如华鲲振宇、黄河信产等）+ Windows 一键启动脚本

### 1.3 已获批演进阶段（M6–M10，原 V2 能力分里程碑落地）
- **M6（数据韧性底座、目录去噪与异步 SSE 同步）**：分桶限速 `HostThrottle`、三态熔断 `CircuitBreaker`、线程安全代理上下文、行情扩展字段（换手率/成交额/流通市值/滞后与降级标记）、东财 `spt=1` 自动补齐行业、NFKC 归一化、板块目录伪概念过滤、异步任务队列与 SSE 进度流（断线降级轮询 + F5 续接）、离线诊断 `scripts/doctor.py` 与静态 AST 门禁 `scripts/check_static_gates.py`
- **M7（免鉴权情报与证据引擎）**：本地 `entity_intel_cache` TTL 缓存、东财券商研报 + 同花顺一致预期 EPS、东财个股新闻（含反爬 TLS 重试）、限售解禁/股东户数/主力资金流/业绩预告、A 股 Pre-ST 退市红线前瞻、证据 `90d/180d` 时效衰减与抽屉 3 Tab 懒加载架构
- **M8（批量智能导入与跨主题反查）**：剪贴板/CSV/Excel/可选 Vision 截图两段式批量导入、个股跨主题与所属外部概念反查
- **M9（同环节横向对比、热力图与论点复盘）**：机构级 A 股 Comps 横向对比大表（剔除负分母+中位数+缺项明示）、节点热力着色切换（涨跌幅/PE/资金流/纯度）、投资论点 `1M/3M/6M` 固定周期复盘、定性人工防覆盖锁与研报卡 PNG/Markdown 导出
- **M10（只读 MCP 与可选 AI 研报审计）**：严格只读 MCP stdio 服务、可选 AI 研报提取草稿 + `report_audit` 1% 容差数值防幻觉审计
- **M11（全链一键增量更新、失活节点审阅与双端时效重设计）**：顶部独立 **`全链更新`** 按钮（与单项快刷 `行情 | 财报` 物理隔离 + 防误触二次确认浮层 + `<1440px` 紧凑响应式守住单行 `56px`）、源直连与 SHA-256 快照指纹短路、防断崖骤降熔断（Sanity Drop Guard）、`origin_source` 溯源与五维失活量化评分、保护白名单与保守默认「降级沉底」两段式审阅台（有差异审阅提交后自动接力、无差异 `UP_TO_DATE` 自动直通后台链式同步 `FULL_SYNC`：行情 + 智能补齐缺失/全链重刷财报）、板块级真实 `last_financial_sync_at` 时效聚合、首页板块卡片「双轨时效底栏」与画布右下角「三段式时效状态铭牌」重排版

> 仍保持 Out-of-Scope：实盘/模拟下单与券商交易连接、多国回测与期权/加密引擎、多用户权限鉴权与云端多租户部署、画布自由拖拽建边。

---

## 2. 华为昇腾产业链分层拓扑规范

### 2.1 三大主泳道（`THEME_LAYERS`）
1. **`upstream`（上游：核心芯片与硬件零部件）**
   - 典型细分赛道：芯片设计与封测、高频高速 PCB / CCL / ABF 载板、液冷散热、服务器电源 / DrMOS、光通信 / 光模块、高速铜互连与连接器
2. **`midstream`（中游：昇腾核心锚点与整机硬件）**
   - **核心锚点（`CORE_ANCHOR`）**：`华为昇腾（Ascend）`（全场唯一不可删除的深色锚点）
   - **A 股整机与板卡**：昇腾整机 OEM/ODM、昇腾部件伙伴、APN 硬件伙伴、AI 服务器代工
   - **非上市中继实体（`UNLISTED`）**：如超聚变、华鲲振宇、华为数字能源等，用于承载 `A股公司 → 供货/参股中继实体 → 华为昇腾` 的真实间接穿透路径
3. **`downstream`（下游：算力基建与软件应用生态）**
   - 典型细分赛道：异构计算架构 / CANN / MindSpore 软件生态、智算中心与算力租赁运维、行业大模型与垂直应用

### 2.2 关联层级与连线语义
- **节点 `entity_type`**：`CORE_ANCHOR` | `A_SHARE` | `UNLISTED`
- **节点 `relation_tier`**（相对当前主题核心锚点的定位）：
  - `CORE`：核心锚点本身
  - `DIRECT`：直接供应 / 官方认证直接伙伴
  - `INDIRECT`：二级间接供应（经由整机厂或非上市中继实体传导）
  - `EQUITY`：股权参股 / 资本关联
- **边 `relation_type`**：
  - `DIRECT_SUPPLY`：直接供应 / 核心合作（聚焦态实线流光）
  - `INDIRECT_SUPPLY`：二级间接供应（聚焦态细腻虚线动画）
  - `EQUITY`：股权参股 / 关联（聚焦态琥珀色点划线）
  - `ECOSYSTEM`：生态合作 / 下游算力采购与应用适配（聚焦态青蓝色实线）
- **证据可信度 `credibility`**：
  - `CONFIRMED`（实锤）：华为官网伙伴名录 / 上市公司定期报告与临时公告 / 互动易明确回复
  - `HIGH`（高可信）：主流券商深度研报 / 权威行业拆解 / 韭研公社产业库高认可线索（无夸大标记）
  - `UNVERIFIED`（待验证）：市场传导线索或社区存在夸大质疑（`exaggerated_count > 0`），界面灰标警示

---

## 3. 通用多主题数据模型（SQLite + SQLAlchemy 2.0）

**核心解耦原则**：公司静态信息、每日行情与历史财报挂载在全局 `entities` 上跨主题共享；公司在某条产业链中的泳道位置、供应产品、市场份额、技术壁垒、证据来源与上下游连线全部挂载在 `theme_id` 下严格隔离。

### 3.1 核心表结构

1. **`themes`**
   - `id` (PK), `slug` (UNIQUE, e.g. `huawei-ascend`), `name`, `description`, `core_entity_id` (FK -> `entities.id`, nullable on create then linked), `catalyst_summary` (TEXT, 当期产业催化摘要), `created_at`, `updated_at`
2. **`theme_layers`**
   - `id` (PK), `theme_id` (FK -> `themes.id`, CASCADE), `code` (`upstream` / `midstream` / `downstream`), `name`, `sort_order`
   - UNIQUE(`theme_id`, `code`)
3. **`entities`**
   - `id` (PK), `entity_type` (`A_SHARE` / `UNLISTED` / `CORE_ANCHOR`), `stock_code` (UNIQUE nullable, A 股为 6 位数字如 `000034`), `name` (NOT NULL), `industry` (申万行业, nullable), `created_at`, `updated_at`
4. **`theme_entities`**（标的在特定产业链中的研究档案）
   - `id` (PK), `theme_id` (FK, CASCADE), `entity_id` (FK, CASCADE), `layer_id` (FK -> `theme_layers.id`)
   - `sub_segment` (细分环节名，用于泳道内分组容器), `relation_tier` (`CORE` / `DIRECT` / `INDIRECT` / `EQUITY`)
   - `status_tier` (`CORE_LEADER` 核心龙头 / `KEY_PLAYER` 骨干主力 / `ELASTIC` 弹性关联，决定同赛道排序与视觉权重)
   - `credibility` (`CONFIRMED` / `HIGH` / `UNVERIFIED`)
   - `moat_tags_json` (JSON 数组，如 `["国产唯一","深度联合研发"]`)
   - `tech_barrier_md` (TEXT，技术壁垒与护城河详述，支持 Markdown)
   - `revenue_exposure` (STRING，昇腾业务营收占比估算或定性说明)
   - `jys_logic` (TEXT nullable，来自 `jys-chain` 的原始社区核心逻辑摘要)
   - `jys_exaggerated_count` (INT default 0)
   - `pos_x` / `pos_y` (FLOAT nullable，预留手工坐标微调)
   - `updated_at`
   - UNIQUE(`theme_id`, `entity_id`)
5. **`supplied_products`**
   - `id` (PK), `theme_entity_id` (FK -> `theme_entities.id`, CASCADE)
   - `product_name`, `target_customer` (直接交付对象如华为/超聚变/拓维信息), `market_share` (份额区间或行业地位描述), `description`
6. **`theme_relations`**
   - `id` (PK), `theme_id` (FK, CASCADE), `source_entity_id` (FK -> `entities.id`, CASCADE), `target_entity_id` (FK -> `entities.id`, CASCADE)
   - `relation_type` (`DIRECT_SUPPLY` / `INDIRECT_SUPPLY` / `EQUITY` / `ECOSYSTEM`)
   - `edge_label` (连线胶囊短标签，如 `高速背板连接器`、`昇腾整机`)
   - `strength` (`CORE` / `NORMAL`)
   - UNIQUE(`theme_id`, `source_entity_id`, `target_entity_id`, `relation_type`)
7. **`research_evidences`**
   - `id` (PK), `theme_entity_id` (FK -> `theme_entities.id`, CASCADE)
   - `source_type` (`OFFICIAL_PARTNER` / `ANNOUNCEMENT` / `HUDONGYI` / `REPORT` / `JYS_CHAIN` / `INTERVIEW`)
   - `title`, `url` (nullable), `excerpt` (关键摘录), `published_date` (nullable, `YYYY-MM-DD`)
8. **`market_snapshots`**
   - `id` (PK), `entity_id` (FK -> `entities.id`, CASCADE), `trade_date` (`YYYY-MM-DD`)
   - `close_price`, `pct_chg` (%), `total_mv` (亿元), `pe_ttm` (nullable), `pb` (nullable)
   - `data_source` (e.g. `akshare_em` / `akshare_sina` / `manual`), `updated_at`
   - UNIQUE(`entity_id`, `trade_date`)
9. **`financial_reports`**
   - `id` (PK), `entity_id` (FK -> `entities.id`, CASCADE)
   - `report_period` (如 `2026Q3`、`2025FY`), `period_type` (`QUARTER` / `ANNUAL`)
   - `revenue` (亿元), `revenue_yoy` (%), `net_profit` (归母净利润亿元), `net_profit_yoy` (%)
   - `gross_margin` (%), `net_margin` (%), `rd_ratio` (%), `roe` (%)
   - `manual_override` (BOOL default False，开启后自动同步跳过该记录)
   - `data_source`, `updated_at`
   - UNIQUE(`entity_id`, `report_period`, `period_type`)
10. **`sync_logs`**
    - `id` (PK), `sync_type` (`MARKET` / `FINANCIALS` / `JYS_IMPORT`), `status` (`SUCCESS` / `PARTIAL` / `FAILED`)
    - `total_count`, `success_count`, `failed_items_json`, `provider_used`, `started_at`, `finished_at`, `message`

---

## 4. 三层数据获取架构与防幻觉铁律

### 4.1 层级分工
1. **产业链发现与草稿初建层（`jys-chain` Adapter）**
   - 通过松耦合适配器 `backend/app/services/jys_adapter.py` 对接本地仓库 `d:\Workspace\jys-chain`：
     - 模式 A：直接读取 `jys-chain` 导出的标准化 JSON（零浏览器依赖，适合离线/快速导入）；
     - 模式 B：调用 `jys_crawler.JysClient` 按关键词按需拉取（复用其本机 Edge/Chrome 采集与缓存）。
   - 导入规则：默认 `exclude_fake=True`（过滤社区标假股）；自动识别非 6 位 A 股代码的实体为 `UNLISTED` 或跳过；将 `exaggerated_count > 0` 的标的初始可信度降级为 `UNVERIFIED` 并警示。
2. **定量行情与基本面层（多源自动降级 `DataProvider`）**
   - **日行情与估值**：主源 `AkShare 东财全市场批量接口`（1 次请求拿全 A 股，< 3 秒）→ 失败自动降级 `AkShare 新浪/腾讯个股接口` → 全失败保留 SQLite 上次成功快照并触发前端滞后告警。
   - **定期财报**：主源 `AkShare 东财财务指标 + 利润表` → 失败降级 `Baostock / 新浪财务摘要` → 全失败保留历史快照并在 `sync_logs` 记录失败代码供单股重试。
   - **网络与限流**：默认跟随当前本地网络环境，预留 `.env` 开关 `BYPASS_PROXY_FOR_CN_DATA=false`（遇代理断连可一键切换国内财经源直连）；财报串行限流（1–2 秒/股 + 指数退避重试），仅周更或按需触发。
   - **数值清洗与手动锁定**：所有 `NaN`、`Inf`、负 PE 等异常值统一清洗为 `null`（前端展示 `—` 并悬停说明原因）；凡 `manual_override=True` 的记录受保护，自动同步不得覆盖。
3. **定性深度投研层（防幻觉铁律）**
   - 每家 A 股标的必须携带至少 1 条 `RESEARCH_EVIDENCES`，严禁写入 `TODO`、`TBD`、`待补充`、`示例` 等占位文本。
   - **市场份额禁编造红线**：无公开研报或公告口径佐证时，严禁捏造精确百分比市场份额，必须诚实标注行业地位（如 `核心主供 / 头部供应商（待草根调研补充精确份额）`）。
   - M1（样板期）与 M4（全量扩充期）种子数据入库前，须输出《标的清单 + 层级定位 + 核心证据出处表》供人工复核；不设数量硬上限，以真实强相关与可溯源依据为唯一收录标准。

---

## 5. 核心 API 契约（FastAPI `/api`）

| 方法与路径 | 说明 |
| :--- | :--- |
| `GET /api/health` | 健康检查，返回 DB 状态与当前版本 |
| `GET /api/themes` | 获取全部产业链主题列表 |
| `GET /api/themes/{slug}/graph` | 一次返回主题元数据、3 大泳道、全部节点（聚合最新行情、市值、涨跌幅、细分赛道、产品数）及全部有向边 |
| `GET /api/themes/{slug}/entities/{entity_id}` | 返回标的完整详情：定位、穿透路径摘要、供应产品与份额、技术壁垒、证据列表、上下游邻接节点、最新行情与近 4 季/近 3 年财报 |
| `POST /api/themes/{slug}/entities` | 新增标的到当前主题（若为新 A 股 6 位代码，自动创建全局 `entities` 并可异步/同步拉取基础行情） |
| `PUT /api/themes/{slug}/entities/{entity_id}` | 更新标的在当前主题下的定位、壁垒、供应产品列表、证据列表（全量替换子列表事务提交） |
| `DELETE /api/themes/{slug}/entities/{entity_id}` | 从当前主题移除该标的（级联清理主题内产品、证据与相关连线，不误删跨主题共享的 `entities`） |
| `PUT /api/entities/{entity_id}/financials` | 手动补录或修正某报告期财务指标并设置 `manual_override=True`（支持传 `manual_override=False` 解锁） |
| `POST /api/themes/{slug}/relations` | 新增一条上下游或股权关系边 |
| `DELETE /api/themes/{slug}/relations/{relation_id}` | 删除指定关系边 |
| `POST /api/sync/market` | 手动触发当前主题全部（或指定 `stock_codes`）日频行情与估值同步 |
| `POST /api/sync/financials` | 手动触发全部（或指定 `stock_codes`）季/年报同步 |
| `GET /api/sync/status` | 返回最近一次行情与财报同步时间、数据源、成功数及失败列表 |
| `POST /api/themes/{slug}/import-jys` | 从 `jys-chain` JSON 文件或实时抓取结果生成/预览候选标的草稿 |
| `DELETE /api/themes/{slug}` | 删除自定义板块（受保护的精校主题需传 `force=true`；级联删主题表并清理仅归属该主题的孤儿锚点，保留跨主题共享 A 股与行情/财报） |
| `GET /api/catalog/sectors` | 查询本地多渠道融合板块目录（支持中文/拼音检索、热门快捷词与目录元数据；不暴露底层渠道名） |
| `POST /api/catalog/refresh` | 手动刷新本地融合板块目录（异步/防重入） |
| `POST /api/themes/preflight` | 新板块建图前置校验（L1 本地乱码/口语/别名归一化查重/频控/10 分钟正负向缓存 → L2 联网检索真实产业链候选与成分股规模） |
| `POST /api/themes/generate` | 确认命中候选后自动生成新主题（独立子进程调用产业库、跨行业智能分层与龙头初判、支持 >80 股选 Top 60 或全量、入库后自动同步该主题实时行情） |
| `POST /api/tasks/sync` | 异步提交行情（`MARKET`）、财报（`FINANCIALS`）或板块全链组合（`FULL_SYNC`：行情 + 智能补齐缺失/全量财报）同步任务（返回 `202` + `task_id`；并发互斥返回 `409` 并携带 `active_task_id`） |
| `GET /api/tasks/{task_id}` | 查询异步同步任务最新进度快照（支持 SSE 断线降级轮询与 F5 恢复） |
| `GET /api/tasks/{task_id}/stream` | SSE 实时流式推送逐股同步进度（含 15s 心跳与终态关闭） |
| `GET /api/system/diagnostics` | 返回脱敏后的离线健康诊断、数据源熔断器状态与近期 `ProviderRun` 诊断摘要 |
| `GET /api/entities/{entity_id}/intel` | 按需懒加载个股免费公开情报（`reports` 东财券商研报+同花顺一致预期、`news` 东财个股新闻+反爬检测/可选搜索降级、`disclosures` 限售解禁/股东户数/主力资金流/业绩预告分红、`pre_st` A股退市红线前瞻），内置 SQLite TTL 与 Stale 缓存兜底 |
| `POST /api/themes/{slug}/entities/{entity_id}/evidences/adopt` | 一键将券商研报或新闻采纳为去重后的 `ResearchEvidence` 持久化入库（自动计算 `freshness` 时效标） |
| `GET /api/import/capabilities` | 返回批量导入运行能力（是否配置 `VISION_API_KEY`、文件/图片大小上限与单次行数上限） |
| `POST /api/themes/{slug}/import/preview-text` | 粘贴文本/代码表批量解析预览（自动保留前导零、NFKC 全角归一、本地+东财简称解析、严格 `AMBIGUOUS` 人工确认与主题查重） |
| `POST /api/themes/{slug}/import/preview-file` | 上传 `.csv`/`.txt`/`.xlsx` 批量解析预览（自动兼容 UTF-8/UTF-16/GBK、ZIP 魔数校验与旧版 `.xls` 明确拒收） |
| `POST /api/themes/{slug}/import/preview-image` | 上传研报/自选截图批量识别预览（PNG/JPEG/WebP 魔数防伪校验；未配 `VISION_API_KEY` 时零 Key 优雅降级；强制进入人工审核表） |
| `POST /api/themes/{slug}/import/commit` | 两段式批量确认入图（事务提交 + 单行错误隔离 + 可选自动连线核心锚点与入图行情同步） |
| `GET /api/entities/{entity_id}/cross-themes` | 反查标的跨主题收录（默认 `include_external=false` 仅查本地 SQLite 零外网请求；`include_external=true` 按需反查经宽基伪概念过滤后的东财所属概念板块并标记已建图可跳转主题） |
| `GET /api/themes/{slug}/comps` | 机构级 A 股同环节横向对比（支持 `sub_segment`/`layer_code`/`entity_ids` 切片、28 位高精度 `Decimal` 统计中位数/P25/P75/均值、自动剔除负分母并输出 `excluded_peers`、`<3` 家低样本警示与 `omitted_metrics` 缺项披露） |
| `GET /api/themes/{slug}/entities/{entity_id}/theses` | 获取该标的在当前主题下的投资论点列表及 `1M/3M/6M` 复盘快照 |
| `POST /api/themes/{slug}/entities/{entity_id}/theses` | 创建投资论点，自动锁定开仓日（`<= opened_date`）收盘价与沪深 300 基准价 |
| `POST /api/theses/{thesis_id}/review` | 执行到期周期（`1M/3M/6M`）严格无前瞻复盘（仅取 `<= target_date` 最近交易日收盘价；全源失败置 `UNAVAILABLE` 绝不写假 0%） |
| `PATCH /api/theses/{thesis_id}` | 更新投资论点状态（`ACTIVE`/`CLOSED`/`INVALIDATED`）、证伪条件或复盘结语 |
| `DELETE /api/theses/{thesis_id}` | 删除指定投资论点 |
| `GET /api/ai/capabilities` | 返回可选 AI 研报提取、PDF 解析与 MCP SDK 运行能力及审计容差阈值（默认 `1.0%`） |
| `POST /api/themes/{slug}/entities/{entity_id}/audit-text` | 零 Key 确定性防幻觉审计（28 位 `Decimal` 1% 容差数值交叉核验 + 会计括号负数识别 + 禁用占位词拦截 + 无出处精确份额黄标） |
| `POST /api/themes/{slug}/entities/{entity_id}/ai-extract` | 可选 LLM 研报结构化草稿提取（未配 `LLM_API_KEY` 时零 Key 优雅降级并仍执行免费审计；强制过 `report_audit`，绝不自动写库） |
| `POST /api/themes/{slug}/entities/{entity_id}/ai-extract-pdf` | 上传 PDF 研报提取草稿（`%PDF-` 魔数校验 + 可选 `pypdf` 降级提示 + 强制防幻觉审计） |
| `POST /api/themes/{slug}/entities/{entity_id}/ai-apply` | 人工确认采纳草稿（默认跳过 `manual_fields_json` 人工锁字段并硬拒含占位词草稿） |
| `POST /api/themes/{slug}/topology/refresh-preview` | 增量拓扑刷新只读预览（源直连/自动解析绑定、完整性防断崖熔断、SHA-256 指纹短路、差集腾讯行情批查、五维失活评分与双锁合并预览，0 业务表脏写） |
| `POST /api/themes/{slug}/topology/refresh-commit` | 提交人工确认的增量拓扑变更（单事务原子入图/追加证据/降级沉底/移出主题、连通性自愈补边、复用预取行情落库并刷新 `topology_updated_at`） |
| `PATCH /api/themes/{slug}/entities/{entity_id}/health` | 抽屉快捷更新节点健康审阅状态（如一键标记 `VERIFIED_KEEP` 确认有效常驻并解除失活警示） |

---

## 7. M5 多板块入口与防乱输建图规范（用户拍板增补）

1. **首页「投研板块工作台」**：
   - 默认入口展示居中搜索建图输入栏、热门板块快捷标签、「刷新板块库」按钮及已生成板块研报卡片网格（板块名、`精校研报/自动生成` 来源徽章、一句话逻辑摘要、A 股数/赛道数/核心龙头代表名、该主题最近行情同步时间、自定义板块二步删除）。
   - 图谱左上角升级为 `← 全部板块` 返回入口 + 快速板块切换下拉框，同步 URL 路径/参数并动态更新 `document.title`；清除前端所有“华为昇腾/Ascend”硬编码文案，全部改为动态主题名与层级名。
2. **多渠道融合板块目录（`sector_catalog` + 负向/正向检索缓存）**：
   - 后台静默融合行业/概念全量词库与热门/前瞻产业链榜单，首次启动异步建库 + 每 7 天静默过期更新 + 手动刷新；前端全程零数据源透出，仅展示中性标签（`行业` / `概念` / `热门` / `已生成`）。
3. **三层防乱输与防资源浪费门禁**：
   - **L1 本地毫秒级硬拦截**：长度 `2–16` 字符、拦截纯数字/纯符号/重复乱码/口语问句；后缀归一化（去除 `概念/板块/产业链/主题/行业`）匹配已有主题 `name/slug/external_code` 直接引导跳转；全局单生成任务并发锁 + 每分钟最多 5 次联网检索 + 同词 10 分钟正/负向缓存。
   - **L2 两段式确认**：命中目录项点选或未收录词通过 L1 后主动触发联网检索，必须命中真实产业链且有效 A 股 ≥ 3 只才允许确认建图。
   - **L3 大板块弹性保护与按主题同步**：候选成分股 > 80 只时在确认弹窗提供 `精选前 60 家（按成交额/热度）`（默认）与 `全量导入` 二选一；新建完成后仅自动同步该板块实时行情，财报按需触发；图谱内同步按钮固定按当前 `theme_slug` 定向同步。
4. **工程稳定性约束**：
   - 跨虚拟环境通过独立子进程（`jys-chain/.venv` + 35s 超时）调用产业库，避免依赖冲突与事件循环阻塞；
   - `Theme` 表新增 `source_type`、`external_code` 字段并通过 `init_db()` 幂等 `PRAGMA table_info` 迁移兼容存量 `investment.db`；
   - 后端启动自动扫描并幂等导入 `backend/data/seed_*.json`；画布布局自动跳过 0 节点空泳道。

---

## 6. 技术栈与目录结构约定

- **前端**：React 18 + TypeScript + Vite + Tailwind CSS + `@xyflow/react` (React Flow v12) + ECharts + TanStack Query + Zustand + Lucide Icons + Vitest
- **后端**：Python 3.11+ + FastAPI + SQLAlchemy 2.0 + Pydantic v2 + SQLite + AkShare (+ Baostock/新浪降级) + APScheduler + pytest + httpx

```text
d:/Workspace/investment/
├── .agent/rules/project-guardrails.md   # 工作区永久防漂移与防偷懒规则
├── docs/
│   ├── SPEC.md                          # 本文档（唯一规格书）
│   ├── DESIGN_SYSTEM.md                 # 现代极简浅色研报风设计规范
│   └── PROGRESS.md                      # 里程碑进度与验收日志
├── scripts/
│   ├── validate_seed.py                 # 种子数据完整性与拓扑连通性硬门禁
│   ├── test_validate_seed.py            # 校验脚本正负向自动化测试
│   └── dev.ps1                          # Windows 一键启动前后端（M4）
├── backend/                             # FastAPI + SQLite + 多源同步 + jys 适配（M1起）
└── frontend/                            # React + React Flow + ECharts（M1起）
```
