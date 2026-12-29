# SectorVein 项目里程碑进度与验收日志（PROGRESS）

> **接续指引（新对话或 `/compact` 后必读）**：
> 1. 先依次读取 `docs/SPEC.md`、`docs/DESIGN_SYSTEM.md` 与本文件；
> 2. 严格只推进当前状态为 `NEXT` 或 `IN_PROGRESS` 的单一里程碑；
> 3. 完成该里程碑全部硬性验收门禁并记录实测结果后，提交 Git 检查点，等待用户确认再进入下一里程碑。

---

## 里程碑总览

| 阶段 | 名称 | 状态 | 验收门禁摘要 |
| :--- | :--- | :--- | :--- |
| **M0** | 规范与门禁落盘 | `DONE` | 4 份唯一事实源文档齐备；`validate_seed.py` 正负向自测全绿；Git 初始化提交 |
| **M1** | 视觉样板与图谱穿透（视觉拍板关） | `DONE` | 后端骨架 + 11 家 A 股 + 1 非上市中继；路径穿透 Vitest 5/5 + API pytest 4/4；0 重叠/0 报错 + 浏览器高清截图已交付 |
| **M2** | 详情抽屉与 AkShare 多源同步 | `DONE` | 6 大投研模块抽屉 + ECharts 近 4 季/3 年双 Tab；多源降级与异常韧性测试 9/9 + 实盘 11/11 同步 + 浏览器 0 报错/截图验收 |
| **M3** | 前端编辑、手动锁定与快速建档闭环 | `DONE` | CRUD + 多主题隔离 + jys-chain 适配 pytest 14/14；浏览器 6 位代码建档/内联编辑/加边/财务锁定 → F5 硬刷新持久化与移出清理全通 |
| **M4** | 华为昇腾全链条强相关标的与终验 | `DONE` | 58 节点（55 强相关 A 股 + 2 非上市中继 + 1 锚点）`validate_seed.py` 0 错；55/55 实盘行情与财报全通；`scripts/dev.ps1` 冷启动冒烟 + 0 重叠/防遮挡浏览器终验截图已交付 |
| **M5** | 多板块入口、融合目录与防乱输自动建图 | `DONE` | 首页板块广场 + 单行导航切换 + 全量清除昇腾硬编码；471 项多渠道融合目录（异步初始化+7天刷新）；L1/L2/L3 防乱输漏斗 + 子进程建图；pytest 19/19 + Vitest 19/19 + 实景新建「网络安全」（37股）0 重叠截图验收 |
| **M6** | 数据韧性底座、目录去噪与异步 SSE 同步 | `DONE` | 线程安全代理上下文 + 分桶 `HostThrottle` / 三态 `CircuitBreaker` / 东财 `9201 vs 9501` 拒绝识别；行情扩充换手率/成交额/流通市值/降级标与北交所 `92xxxx` 修复；伪板块目录过滤 + `spt=1` 行业自动补全；异步 SSE 同步（202/409/断线降级轮询/F5续接）+ 诊断弹窗 + `doctor.py` / AST 静态门禁；pytest 27/27 + Vitest 26/26 + 实盘 55/55 自动降级与 0 重叠浏览器验收 |
| **M7** | 免鉴权情报与证据引擎（研报/一致预期/新闻/披露/Pre-ST） | `DONE` | 本地 `entity_intel_cache` TTL 与 Stale 兜底；东财研报+同花顺一致预期、新闻 `passportWeb` 反爬检测、解禁/股东户数/主力资金流/业绩预告分红子卡隔离、A 股 Pre-ST 排雷、证据 `90d/180d` 时效衰减与一键采纳；抽屉 3 Tab 严格懒加载；pytest 32/32 + Vitest 28/28 + 实盘浏览器验收 |
| **M8** | 批量智能导入（文本/CSV/Excel/可选截图）与跨主题反查 | `DONE` | 文本/CSV/Excel（UTF-8/16/GBK + ZIP 魔数）/可选 Vision 截图（零 Key 优雅降级+图片魔数校验）两段式审核入图 + NFKC 名称解析/歧义待选 + 本地跨主题与按需东财 `spt=3` 概念反查（过滤宽基伪概念）；pytest 35/35 + Vitest 30/30 + 浏览器实景 F5 闭环与 0 报错验收 |
| **M9** | 同环节横向对比（Comps）、画布热力图与论点复盘 | `DONE` | 28 位 Decimal 机构级 Comps（剔除负分母+P25/中位/P75+低样本/缺项披露）+ 5 模式低饱和画布热力着色（零几何变动+图例）+ `1M/3M/6M` 严格无前瞻投资论点复盘 + 定性 `manual_fields_json` 人工锁 + 2x PNG/Markdown 研报导出 + 友好中文降级提示；pytest 39/39 + Vitest 33/33 + 浏览器全链路验收 |
| **M10** | 只读 MCP Server 与可选 AI 研报防幻觉审计 | `DONE` | 28 位 Decimal 1% 容差 `report_audit`（含括号负数/占位词/无出处份额检测）+ 零 Key 优雅降级 `ai_extractor`（仅草稿+人工锁保护+PDF 魔数校验）+ 严格 6 工具只读 MCP stdio 服务（纯 stderr 日志/零 `print()`/脱敏错误）+ 抽屉 Tab 3 审计卡；pytest 42/42 + Vitest 34/34 + 全量终验通过 |
| **M11** | 智能增量拓扑刷新、失活节点审阅与双端时效重设计 | `DONE` | 幂等迁列（`topology_fingerprint`/`topology_updated_at`/`last_topology_check_at` + `origin_source`/`health_status`）+ 双源指纹短路与防断崖熔断 + 五维失活评分与保守默认降级审阅台 + 工具栏二次确认浮层 + 首页双轨时效底栏与画布三段式铭牌；pytest 48/48 + Vitest 37/37 + 实盘审阅入图与 0 重叠浏览器验收 |

---

## M0：规范与门禁落盘 Checklist

- [x] `docs/SPEC.md`：冻结功能边界、多主题数据模型、API 契约、三层数据管线（含 `jys-chain` 与多源降级）及防幻觉红线
- [x] `docs/DESIGN_SYSTEM.md`：固化现代极简浅色研报风 Token、排版、分组泳道、静默默认+聚焦流光连线及 ECharts 去噪规范
- [x] `docs/PROGRESS.md`：建立跨阶段交接进度表
- [x] `.agent/rules/project-guardrails.md`：写入工作区级永久防偷懒与防漂移护栏
- [x] `scripts/validate_seed.py`：实现种子数据必填项、占位符黑名单、6 位 A 股代码、无孤立节点及核心锚点连通性校验
- [x] `scripts/test_validate_seed.py`：运行正负向自测（验证脚本能准确拦截缺字段、含 `TBD` 占位符、断链、悬空边与非法代码）
- [x] 初始化 Git 仓库并提交 M0 检查点

---

## M1：视觉样板与图谱穿透 Checklist（已完成，待用户视觉拍板进 M2）

- [x] 先基于 `jys-chain` 华为昇腾数据 + 公开权威信源，输出 11 家 A 股 + 1 非上市中继（华鲲振宇）样板清单与依据表并获用户确认
- [x] 搭建 `backend/`（FastAPI + SQLAlchemy 2.0 + SQLite + 幂等种子导入 + 读接口）
- [x] 搭建 `frontend/`（React 18 + TS + Vite + Tailwind + React Flow v12 浅色研报风泳道分组画布）
- [x] 实现并单测 `graphTraversal`（直接、二级中继、双向穿透、环路保护、双边路径去重、筛选防悬空边）
- [x] 实现顶部搜索定位、快速筛选（全部 / 仅直接供应 / 仅 A 股）、可折叠小地图与整条穿透路径防遮挡居中聚焦
- [x] 门禁通过：`validate_seed.py`、`pytest` (4/4)、`vitest` (5/5)、`tsc --noEmit` & `vite build` (0 错)、浏览器 0 报错/0 重叠 + 3 张高清实景截图

---

## M2：详情抽屉与 AkShare 多源同步 Checklist（已完成）

- [x] 实现右侧 `440px` 磨砂详情抽屉（6 大精炼模块 + 估值条 + 上下游邻接跳转 + 空态兜底）
- [x] 实现 ECharts 研报风近 4 季 / 近 3 年双 Tab 迷你柱状图（含负净利柔和绿色向下柱）
- [x] 实现 `DataProvider` 多源降级同步管线（东财批量行情→腾讯/新浪；东财单季/年报+研发率→新浪/Baostock；`BYPASS_PROXY_FOR_CN_DATA` 可配开关；`NaN`/负 PE 清洗；单股失败隔离；`manual_override` 保护）
- [x] 门禁通过：真实 11 家 A 股多源同步冒烟 + 异常韧性测试（pytest 9/9）+ 前端 Vitest 14/14 + 浏览器实操交互与 4 张高清截图验收

---

## M3：前端编辑与建档闭环 Checklist（已完成）

- [x] 实现写接口（实体增改删、关系增删、财务手动覆盖/解锁、6 位代码即时查询、`jys-chain` 导入预览/提交接口）
- [x] 实现详情内联编辑表单与“输入 6 位代码自动拉取建档”弹窗（支持产品/壁垒/证据/连线完整维护）
- [x] 实现财务指标手动补录与防覆盖锁定/解锁 UI
- [x] 门禁通过：后端 CRUD + 级联 + 多主题隔离 + jys 适配 `pytest` (14/14)；浏览器新增/编辑/加边/财务锁定 → F5 硬刷新持久化闭环验证与截图验收

---

## M4：华为昇腾全链条强相关标的与终验 Checklist（已完成）

- [x] 基于 `jys-chain` 华为昇腾超节点全量树 + 权威信源核验，不设数量上限、按强相关性筛选输出全量标的清单、剔除说明与证据出处表并获用户确认
- [x] 补齐 `backend/data/seed_ascend.json`（58 节点：1 核心锚点 + 2 非上市中继 + 55 A 股，60 条关系边）并通过 `validate_seed.py` 0 缺漏/0 占位/0 孤立校验
- [x] 编写 `scripts/dev.ps1` Windows 一键启动脚本并执行 `-ResetDb` 删库冷启动冒烟
- [x] 门禁通过：58 节点同屏 0 重叠 + Top-3 折叠展开首击无拦截 + `1440×900` 抽屉防遮挡 DOM 断言 + 55/55 实盘行情与财报同步 + 终验 5 张高清截图

---

## M5：多板块入口、融合目录与防乱输自动建图 Checklist（已完成）

- [x] 后端模型与迁移：`Theme` 增加 `source_type` / `external_code` 及存量 DB 幂等加列；新增 `sector_catalog`、`sector_search_cache` 与 `catalog_meta` 表；启动自动扫描 `seed_*.json` 与异步融合目录初始化（7 天过期刷新 + 手动刷新）
- [x] 防乱输三层漏斗与自动建图：独立子进程调用产业库（带超时）、L1 本地乱码/口语/归一化查重/每分钟 5 次限流/10 分钟正负缓存、L2 两段式候选确认、L3 >80 股 Top 60/全量选择、跨行业智能分层与龙头初判、按主题同步行情及自定义板块安全删除（含孤儿锚点清理）
- [x] 前端多板块体验：浅色研报风首页「产业链投研图谱工作台」（居中搜索+0ms 拼音联想+热门标签+已生成研报卡片网格）、画布 `← 全部板块` 与板块下拉切换 + URL/标题同步、全量清除 12 处“华为昇腾/Ascend”硬编码、跳过空泳道与中游对称翼排布
- [x] 门禁通过：后端 `pytest` 19/19 全绿 + 前端 `vitest` 19/19 / `tsc --noEmit` / `vite build` 0 错 + 浏览器实景测试（乱输拦截、别名查重、真实新建「网络安全」37 股并实时同步行情、多板块切换与 0 重叠截图验收）

---

## M6：数据韧性底座、目录去噪与异步 SSE 同步 Checklist（已完成）

- [x] 网络与采集底座：`config.py` 重构 `cn_data_network_context` 为引用计数线程安全锁；新增 `services/http_client.py`（分桶 `HostThrottle`、三态 `CircuitBreaker`、`Session(trust_env)` 无全局污染直连、`datacenter_rejection` 区分 `9201` 空与 `9501` 拒绝、敏感信息/路径脱敏 `ProviderRun` 追踪）
- [x] 模型迁列与数据提供者升级：`MarketSnapshot` 幂等迁列新增 `turnover_rate/amount/circ_mv/main_net_inflow/provider_timestamp/is_stale/fallback_from`；新增 `async_tasks` 表；修复北交所 `92xxxx` 前缀路由；接入 NFKC 名称归一、东财 `spt=1` 行业自动补全与全市场现货硬超时子进程包装
- [x] 板块目录去噪：`catalog_service.py` 引入 `_BROAD_BOARD_KEYWORDS` 过滤宽基/风格/地区伪概念并自动清理存量伪板块
- [x] 异步任务与 SSE 推送：`task_manager.py` + `routers/tasks.py`（`POST /api/tasks/sync` 202/409 含 `active_task_id`、`GET /api/tasks/{id}`、`GET /api/tasks/{id}/stream` SSE+15s 心跳、启动中断恢复、`GET /api/system/diagnostics`）；原 `/api/sync/*` 保持 100% 向后兼容
- [x] 前端集成与工程门禁：`useSyncTask.ts`（SSE + 1.5s 轮询自动降级 + `sessionStorage` F5 续接）、`DiagnosticsModal.tsx`、`TopToolbar` 收口 `更多` 菜单（保持单行 `56px`）、抽屉估值条展示换手率/成交额/流通市值与降级/滞后微标；新增 `scripts/check_static_gates.py`、`scripts/doctor.py` 与一键门禁 `scripts/verify_all.ps1`
- [x] 门禁通过：`scripts/verify_all.ps1` 7/7 全绿（种子自测 8/8、AST 静态门禁 0 违规、`doctor` 6/6 OK、后端 `pytest` 27/27、前端 `vitest` 26/26、`tsc && vite build` 0 错）+ 浏览器实景 QA（实盘东财触发限流→熔断器自动 `OPEN`→无缝降级 `tencent_qt` 55/55 同步成功、0 console error、0 重叠、抽屉防遮挡 `308.09px`）

---

## M7：免鉴权情报与证据引擎 Checklist（已完成）

- [x] 后端缓存与采集服务：新增 `entity_intel_cache` 表与 `services/intel_service.py`（东财券商研报+同花顺一致预期 EPS、东财个股新闻含 `passportWeb` 反爬检测与重试及可选 Bocha/Tavily/SearXNG 兜底、披露面 5 子卡隔离 [限售解禁/股东户数/主力资金流/业绩预告快报/分红]、A 股主板/双创 Pre-ST 红线规则引擎与北交所明确拒绝、证据 `90d/180d` 读时时效衰减及零网络缓存态图谱风险微标）
- [x] API 契约与一键采纳：新增 `routers/intel.py`（`GET /api/entities/{id}/intel` 与 `POST /api/themes/{slug}/entities/{id}/evidences/adopt` 幂等去重入库）；升级 `routers/themes.py` 返回证据 `freshness/age_days` 与节点 `risk_badge`
- [x] 前端 3 Tab 懒加载抽屉：重构 `StockDetailDrawer.tsx` 为 `产业链档案`（零 `/intel` 请求 + 证据时效徽章）、`财务与预期`（ECharts + 按需一致预期/业绩预告/分红）与 `研报与披露`（`IntelResearchTab.tsx` 4 卡片 + 研报/新闻一键采纳为证据）；节点卡零尺寸变化微标增强
- [x] 门禁通过：`scripts/verify_all.ps1` 7/7 全绿（AST 0 违规、`doctor` 6/6 OK [15 表]、后端 `pytest` 32/32、前端 `vitest` 28/28、`tsc && vite build` 0 错）+ 浏览器实景 QA（Tab 1 `0` `/intel` 懒加载验证、实盘 12 篇研报/股东户数/主力资金流/Pre-ST 渲染、`passportWeb` 反爬优雅降级提示、一键采纳国金证券研报→F5 持久化、0 console error、0 重叠）

---

## M8：批量智能导入与跨主题反查 Checklist（已完成）

- [x] 后端批量解析与入图引擎：新增 `services/import_service.py` 与 `routers/imports.py`（`GET /api/import/capabilities`、`preview-text`、`preview-file`、`preview-image`、`commit`）；支持多分隔文本/GBK+UTF-16+UTF-8-SIG CSV/`.xlsx`（严格保留前导零、ZIP 魔数校验、拒收旧版 `.xls`）；NFKC 全角简称解析与严格 `AMBIGUOUS` 歧义待选；图片魔数校验 + 零 Key Vision 优雅降级；事务入图 + 单行错误隔离
- [x] 跨主题与外部概念反查：新增 `intel_service.fetch_entity_cross_themes()` 与 `GET /api/entities/{entity_id}/cross-themes`（默认纯 SQLite 零外网请求；`include_external=true` 按需拉取缓存化东财 `spt=3` 概念并复用 `is_broad_hotspot_board` 过滤宽基/风格/指数伪概念如 `标准普尔`/`深成500`）
- [x] 前端两段式导入与跨主题 UI：新增 `BulkImportModal.tsx`（3 输入 Tab、零 Key 提示、审核表格含歧义下拉确认/批量默认归属/自动连线锚点开关）、`bulkImportHelper.ts`；入口收口至 `TopToolbar` `更多` 菜单（保持单行 `56px`）；`StockDetailDrawer.tsx` Tab 1 新增 `跨主题收录与外部概念` 卡（本地多主题跳转 + 按需外部概念加载）；`SupplyChainCanvas.tsx` 优化 `ResizeObserver` `requestAnimationFrame` 防抖消除控制台提示
- [x] 门禁通过：`scripts/verify_all.ps1` 7/7 全绿（AST 0 违规、`doctor` 6/6 OK、后端 `pytest` 35/35、前端 `vitest` 30/30、`tsc && vite build` 0 错）+ 浏览器实景 QA（零 Key Vision 降级提示、文本解析 `002463` 可导入/`000034` 已在主题、批量入图→F5 硬刷新持久化→清理恢复 58 节点、Tab 1 `0` `/intel` 懒加载、`神州数码` 14 项精选外部概念加载无指数伪概念、0 console error、0 重叠、防遮挡 `639.18px`）

---

## M9：同环节横向对比、画布热力图与论点复盘 Checklist（已完成）

- [x] 机构级 A 股 Comps 与热力聚合：新增 `services/comps_service.py` 与 `routers/comps.py`（`GET /api/themes/{slug}/comps`），28 位 `Decimal` 精确计算 P25/中位数/P75/均值与相对溢价率，自动剔除负分母（亏损/负 PE、负 PB）并输出 `excluded_peers`、`<3` 家 `low_sample_warnings` 与 `omitted_metrics`；`/graph` 零外网补充 `pe_percentile_in_segment` / `purity_score` / `main_net_inflow_latest`
- [x] 投资论点与无前瞻固定周期复盘：新增 `investment_theses` 表、`services/thesis_service.py` 与 `routers/theses.py`，创建时自动锁定 `<= opened_date` 收盘价与沪深 300 基准，复盘严格按 `<= target_date` 交易日收盘（自动回溯节假日、绝不使用未来价、全源失败置 `UNAVAILABLE` 绝不写假 0%）
- [x] 定性防覆盖锁与友好降级提示：`ThemeEntity` 幂等迁列新增 `manual_fields_json`（编辑定性字段自动锁定、支持显式解锁）；优化 `sync_service.py` 降级 Toast 文案为清晰中文人话，避免原始英文异常截断透出
- [x] 前端 Comps、热力着色、论点与导出 UI：新增 `SegmentCompsModal.tsx`（含赛道标题快捷入口、顶置中位/四分位行、排序、剔除披露与 CSV/Markdown 导出）、`heatmapColors.ts`（5 模式低饱和色阶 + 动态图例，零卡片宽高变化）、`ThesisReviewSection.tsx` 及 `reportExport.ts`（零依赖 2x HiDPI Canvas 研报卡 PNG + 去空段 Markdown 导出）
- [x] 门禁通过：`scripts/verify_all.ps1` 7/7 全绿（AST 0 违规、`doctor` 6/6 OK [16 张表]、后端 `pytest` 39/39、前端 `vitest` 33/33、`tsc && vite build` 0 错）+ 浏览器实景 QA（5 模式热力切换全 0 重叠、英维克 2x PNG/Markdown 导出、真实 1M 节假日回溯复盘 `-29.9% / 超额 -21.4%` 与 F5 持久化/清理、55 股与散热/液冷 8 股 Comps 负分母剔除披露、0 console error、0 page error、0 4xx/5xx）

---

## M10：只读 MCP Server、可选 AI 研报抽取与防幻觉审计 Checklist（已完成 · 全路线图收官）

- [x] 防幻觉数值审计引擎：新增 `services/report_audit.py`，实现 28 位 `Decimal` 财务数值提取（支持 `亿/万亿/倍/%/元` 及会计括号负数如 `(2.5亿)`）、与 SQLite `MarketSnapshot` / `FinancialReport` 1% 容差交叉核验（超差一票否决 `FAIL`）、占位符黑名单拦截与无出处精确百分比市场份额黄标警示
- [x] 可选 AI 研报抽取（零 Key 优雅降级）：新增 `services/ai_extractor.py` 与 `routers/ai_audit.py`（`GET /api/ai/capabilities`、`POST .../audit-text`、`ai-extract`、`ai-extract-pdf`、`ai-apply`）；未配 `LLM_API_KEY` 时返回 `configured=false` 并仍运行免费数值审计；配置后支持容错 JSON 修复、PDF `%PDF-` 魔数校验、草稿绝不自动入库、采纳时严格遵守 `manual_fields_json` 人工锁
- [x] 严格只读 MCP stdio 服务：新增 `backend/app/mcp_server.py`（`python -m app.mcp_server`），严格白名单暴露 6 个只读工具（`list_themes` / `get_theme_graph` / `trace_entity_paths` / `get_entity_detail` / `compare_segment_peers` / `search_sector_catalog`），0 写工具、0 `print()`（AST 门禁强制校验）、纯 `stderr` 日志、错误返回 `isError=true` 且路径脱敏、`mcp` 未装时优雅退出
- [x] 前端抽屉 Tab 3 与文档终版：新增 `AiAuditDraftCard.tsx` 与 `auditFormat.ts` 嵌入「研报与披露」顶部；同步更新 `SPEC.md`、`PROGRESS.md`、`backend/.env.example` 与 `README.md`（含 M6–M10 全量特性与只读 MCP 客户端接入指南）
- [x] 最终全量总门禁通过：`scripts/verify_all.ps1` 7/7 全绿（种子自测 8/8、种子校验 PASS、AST 静态门禁 0 违规含 `[MCP]`、`doctor` 6/6 OK [16 张表]、后端 `pytest` 42/42、前端 `vitest` 34/34、`tsc && vite build` 0 错）+ 浏览器实景终验（`1.6.0-m10` 诊断校验、`英维克` 实时 1% 容差 `FAIL` 拦截与 `PASS` 核验、零 Key AI 降级 HTTP 200、Tab 1 `0` `/intel`、35 卡 0 重叠、防遮挡 `308.09px`、0 console error、0 4xx/5xx）

---

## M11：智能增量拓扑刷新、失活节点审阅与双端时效重设计 Checklist（已完成）

- [x] 模型与无损迁移：`Theme` 幂等迁列新增 `topology_fingerprint` / `topology_updated_at`（回填存量时间）/ `last_topology_check_at`；`ThemeEntity` 幂等迁列新增 `origin_source`（按 `SEED` / `AUTO_JYS` / `AUTO_EM` / `MANUAL` 溯源回填）/ `last_seen_in_source_at` / `health_status` / `health_reasons_json`；全写路径（建图/种子/CRUD/批量导入/证据采纳/AI草稿应用）联动刷新 `topology_updated_at`
- [x] 高效·稳定·精准增量引擎：新增 `services/topology_refresh_service.py` 与 `routers/topology.py`（`POST .../topology/refresh-preview`、`POST .../topology/refresh-commit`、`PATCH .../entities/{id}/health`），落地绑定源直连、SHA-256 快照指纹短路、差集腾讯行情批查与落库复用、上游断崖骤降熔断（Sanity Drop Guard）、五维失活量化评分、保护白名单（人工锁/活跃论点/近期实锤/`VERIFIED_KEEP`）、保守默认「降级沉底」与提交前连通性自愈（0 孤立节点/0 悬空边）
- [x] 双端时效重排版与防误触审阅 UI：独立拆出浅靛蓝 **`全链更新`** 按钮（与纯白单项快刷 `行情 | 财报` 物理隔离 + 三步策略二次确认浮层 + `<1400px` 紧凑响应式稳守 `1280px+` 单行 `56px`）；落地后端原生锁定 `theme_slug` 的 `FULL_SYNC` 链式异步任务（`UP_TO_DATE` 零阻断直通 / `HAS_DIFF` 审阅落库后自动接力同步行情 + `补齐缺失` 或 `全链重刷` 财报）与板块级真实 `last_financial_sync_at` / `missing_financials_count`；重设计 `SectorHubPage.tsx` 研报封面卡「双轨时效底栏」与 `App.tsx` 右下角「三段式时效状态铭牌」（含翠绿 `图谱最新 / 已核验最新` 态）及 React Flow v12 `initialWidth/initialHeight` 零闪白修复
- [x] 全量门禁与实盘浏览器 QA 通过：`scripts/verify_all.ps1` 7/7 全绿（`doctor` 16 表扩展列齐全、后端 `pytest` 49/49、前端 `vitest` 38/38、`tsc && vite build` 0 错）+ 隔离端 `1440×900` & `1280×800` 实景验证（单行 `56px` 零溢出、二次确认精准展示 `缺 12 家` / `缺 31 家` 财报差集、`UP_TO_DATE` 无弹窗直通 `FULL_SYNC` 37/37 成功、全程 0 闪白、0 重叠、0 console error、0 4xx/5xx）

---

## 验收记录日志

- **2026-12-03 · M0 通过**：
  - 落盘 `docs/SPEC.md`、`docs/DESIGN_SYSTEM.md`、`docs/PROGRESS.md`、`.agent/rules/project-guardrails.md`、`.gitignore`、`scripts/validate_seed.py`、`scripts/test_validate_seed.py`。
  - 门禁实测：`python scripts/test_validate_seed.py` — `Ran 8 tests in 0.002s -> OK`（涵盖正向合法种子校验，以及 `TBD`/中文占位符、缺证据、非法 6 位代码、孤立节点、无效单边中继节点、悬空边与重复边 7 类负向拦截）。
  - Git 本地仓库（`main` 分支）已初始化并提交 M0 检查点。
- **2026-12-03 · M1 通过（待用户视觉拍板）**：
  - 种子门禁：`python scripts/validate_seed.py backend/data/seed_ascend.json` → `PASS`（3 泳道、13 节点 [11 A 股 + 1 核心锚点 + 1 非上市中继]、15 条关系边、0 错误 0 警告）。
  - 后端门禁：`pytest backend/tests/test_api_m1.py -v` → `4 passed in 1.79s`。
  - 前端门禁：`npm run test --prefix frontend` → `5 passed (5)`；`npm run build --prefix frontend`（`tsc --noEmit && vite build`）→ 0 报错构建通过。
  - 浏览器实景 QA（`1440×900`，`http://127.0.0.1:5173/`）：全程 `0` console error、`0` 4xx/5xx 网络失败、`13/13` 卡片包围盒 `0` 重叠；实测并修复小地图遮挡、同列斜穿连线、整条路径居中防抽屉遮挡与双边路径去重，复验通过。
- **2026-12-04 · M1.5 宽屏地位分层与拼音搜索升级通过**：
  - 架构升级：16:9 **宽屏三层水平带**（上游多赛道横排 → 中游华为昇腾居中对称翼 → 下游横排）、单赛道 **Top 3 折叠收起**（`+N 家更多`，搜索自动展开）、后端新增 `status_tier`（核心龙头 / 骨干主力 / 弹性关联）与自动赛道排位（`segment_rank / segment_total / layer_total`）、抽屉新增 **“板块与赛道身位卡”**、工具栏新增 **`仅看核心`** 筛选与基于 `pinyin-pro` 的**拼音首字母逐字前缀搜索**（含多音字）。
  - 门禁全绿：`python scripts/test_validate_seed.py`（8/8）、`python scripts/validate_seed.py backend/data/seed_ascend.json`（PASS 0 错）、`pytest backend/tests/test_api_m1.py -v`（4/4）、`npm run test --prefix frontend`（8/8，含拼音首字母与 `仅看核心` 单测）、`npm run build --prefix frontend`（`tsc --noEmit && vite build` 0 错）。
  - 浏览器实景 QA：0 console error、0 4xx/5xx 失败、13/13 卡片 0 重叠；实测验证 `s` → `sz` 逐字拼音下拉、`神州数码` 双向穿透、`四川长虹` 水平中继穿透（含 `ResizeObserver` 防遮挡居中复验通过，距抽屉 56px 留白）及 `仅看核心`（13→5 龙头骨架）。
- **2026-12-04 · M1.6 地图级三档语义缩放（LOD）与赛道飞入特写通过**：
  - 交互升级：引入不跳变坐标的**三档语义缩放（`zoomLod.ts`：`全景 < 72%` 宏观大字地标与主干流向 / `标准 72%–108%` 标准卡 / `细节 ≥ 108%` 原地展开主供产品与连线品类标签）**、点击任意赛道标题平滑飞入 `122%` 细节特写，及左下角 `视角：全景 | 标准 | 细节` 地图缩放标尺。
  - 门禁全绿：`npm run test --prefix frontend`（**12/12 PASSED**，含 `zoomLod.test.ts` 4 项阈值单测）、`npm run build --prefix frontend`（`tsc --noEmit && vite build` 0 错）。
  - 浏览器实景 QA：0 console error、0 4xx/5xx 失败；实测 `全景 60%`（13/13 `macro` 大字无代码 + 0 重叠）、`标准 82%`（13/13）、点击 `昇腾整机OEM` 飞入 `细节 122%`（13/13 `detail` + 11/11 主供产品行 + 15/15 连线标签）。
- **2026-12-04 · M2 详情抽屉、ECharts 迷你柱状图与多源降级同步通过**：
  - 后端同步管线：`backend/app/config.py`（`.env` `BYPASS_PROXY_FOR_CN_DATA` 开关）、`backend/app/services/data_providers.py`（行情主源 `akshare_em` [带 5 分钟限流冷却] → 自动降级 `tencent_qt` → `akshare_sina`；财报主源东财单季/年报+单次轻量研发费拉取 → 自动降级新浪摘要 → Baostock；`NaN`/`Inf`/负 PE 严格清洗为 `null`）、`backend/app/services/sync_service.py`（单股异常隔离、指数退避重试、`manual_override=True` 硬锁定保护、`sync_logs` 留痕）、`backend/app/routers/sync.py`（`POST /api/sync/market`、`POST /api/sync/financials`、`GET /api/sync/status`）及 `main.py` 可选 APScheduler 盘后调度。
  - 前端 6 大模块抽屉与可视化：`StockDetailDrawer.tsx`（含实时股价/涨跌幅/市值/PE/PB 估值条、6 格当期核心指标与空值悬停说明）、`FinancialMiniChart.tsx`（ECharts 去噪柱状图、`近 4 季度` / `近 3 年度` 双 Tab、负归母净利柔和绿色向下柱、空态一键同步兜底）及 `TopToolbar.tsx` / `App.tsx` 一键同步与北京时间状态条。
  - 门禁全绿：
    - 后端：`pytest backend/tests/ -v` → **9/9 PASSED**（含降级链、全源断网保留历史快照、`NaN`/负 PE 清洗、单股隔离、`manual_override=True` 防覆盖保护与代理环境变量还原）；
    - 实盘冒烟：11 家昇腾 A 股行情自动降级 `tencent_qt` 4.2s **11/11 成功**（泰嘉股份/川润股份负 PE 自动清洗为 `null`），近 4 季/3 年财报（含研发费用率）27.0s **11/11 成功**；
    - 前端：`npm run test --prefix frontend` → **14/14 PASSED**（含 `financialFormat.test.ts` ECharts 去噪与 UTC→本地时间断言）；`npm run build --prefix frontend`（`tsc --noEmit && vite build`）→ **0 报错**；
    - 浏览器实景 QA（`1440×900`，`http://127.0.0.1:5173/`）：`0` console error、`0` 4xx/5xx 失败、`13/13` 卡片 `0` 重叠、`华丰科技` 防遮挡留白 `144.6px`、实测 `近 4 季度` ↔ `近 3 年度` 切换、`川润股份` 负 PE 清洗 `—` 与绿色向下负净利柱、点击工具栏 `同步行情` 弹出自动降级成功 Toast 并刷新北京时间状态条。
- **2026-12-04 · M3 前端编辑、手动锁定与快速建档闭环通过**：
  - 后端写接口与适配：`backend/app/routers/mutations.py`（`GET /api/stocks/lookup/{code}`、`POST/PUT/DELETE /api/themes/{slug}/entities`、`POST/DELETE /api/themes/{slug}/relations`、`PUT /api/entities/{id}/financials` 锁定/解锁、`POST /api/themes/{slug}/import-jys`）与 `backend/app/services/jys_adapter.py`（支持 Mode A 离线标准化/缓存 JSON 与 Mode B `JysClient`，自动过滤 `fake_count > 0`、降级 `exaggerated_count > 0` 为 `UNVERIFIED`、区分 6 位 A 股与非上市实体）。
  - 前端编辑闭环：`AddEntityModal.tsx`（输入 6 位代码自动拉取股票简称与实盘估值建档）、`EntityEditForm.tsx`（抽屉内联编辑定位/壁垒/产品/证据列表）、`StockDetailDrawer.tsx`（上下游关系边增删、二步确认移出主题）与 `FinancialOverridePanel.tsx`（财务手动补录与 `manual_override` 锁定/解锁）。
  - 门禁全绿：
    - 后端：`pytest backend/tests/ -v` → **14/14 PASSED**（含原子子表替换、核心锚点禁删、多主题隔离与非破坏性移出、财务锁定防覆盖/解锁恢复同步、`jys-chain` 假股过滤与夸大降级）；
    - 前端：`npm run test --prefix frontend` → **16/16 PASSED**；`npm run build --prefix frontend`（`tsc --noEmit && vite build`）→ **0 报错**；
    - 浏览器实景 F5 闭环 QA（`1440×900`，`http://127.0.0.1:5173/`）：`0` console error、`0` 4xx/5xx 失败；实测输入 `002463` 自动识别 `沪电股份` 实盘估值并入图（13→14 卡片 0 重叠）→ 内联修改壁垒 → 新增 `沪电股份→神州数码` 边并穿透下游 `科华数据` → 手动补录并锁定 `2026Q3`（`45.68亿 / 9.12亿 / 含锁定`）→ F5 硬刷新 100% 持久化 → UI 移出清理恢复 13 卡片。
- **2026-12-04 · M4 华为昇腾 58 节点全链条扩充与终验通过（v1.0.0-mvp）**：
  - 强相关全量标的库：`backend/data/seed_ascend.json` 经 `jys-chain` 华为昇腾超节点全量树与公开公告/华为伙伴名录交叉核验，在剔除 15 家假股/ST/弱相关/非 A 股后，扩充至 **58 节点（1 核心锚点 `华为昇腾` + 2 非上市中继 `华鲲振宇`/`黄河信产` + 55 强相关 A 股：上游 29 / 中游 12 / 下游 14）与 60 条关系边**；同步升级 `jys_adapter.py` 兼容原始 `stock_tree.data` 结构，并为 `TencentQuoteMarketProvider` / `SinaQuoteMarketProvider` 增加 50 股分片批查以支持大规模标的同步。
  - 一键交付脚本：新增 `scripts/dev.ps1`（支持 `-ResetDb` 删库冷启动与 `-SkipBrowser`，自动校验种子、就绪探活并优雅清理子进程）。
  - 终验细节修复：为 `SupplyChainEdge` 增加 `interactionWidth={0}` + `pointerEvents: 'none'` 彻底消除连线拦截赛道展开按钮问题；修正 `RelayEntityNode` 副标题按实体 `moat_tags[0]` 动态呈现伙伴级别；微调 `MID_ANCHOR_GAP_X = 136` 改善中继连线标签留白。
  - 门禁全绿：
    - 种子门禁：`python scripts/validate_seed.py backend/data/seed_ascend.json` → **PASS（0 错误，0 警告）**；`python scripts/test_validate_seed.py` → **8/8 OK**；
    - 后端门禁：`pytest backend/tests/ -v` → **15/15 PASSED**；
    - 前端门禁：`npm run test --prefix frontend` → **16/16 PASSED**；`npm run build --prefix frontend`（`tsc --noEmit && vite build`）→ **0 报错**（主入口 `117.75 KB`）；
    - 冷启动与实盘全量同步：`scripts/dev.ps1 -ResetDb -SkipBrowser` 从零建库通过；`POST /api/sync/market`（`tencent_qt` 分片）**55/55 成功（0 失败）**；`POST /api/sync/financials`（`akshare_em`）**55/55 成功（385 条 4Q/3Y 季度年报，0 失败）**；
    - 浏览器 58 节点终验 QA（`1440×900`，`http://127.0.0.1:5173/`）：`0` console error、`0` 4xx/5xx 失败；Top-3 默认折叠态（35 卡）、展开多赛道（40–44 卡）与 `仅看核心`（8 卡）均 **0 重叠**；首击 `散热/液冷 展开其余 +5 家` 一次通过无遮挡；实测 `远东传动 → 黄河信产（认证级）→ 华为昇腾`（防遮挡 `56.0px`）与 `英维克`（核心龙头 `1/8`、防遮挡 `336.5px`、ECharts `363×210` 渲染正常）并交付 5 张高清终验截图。
- **2026-12-06 · M5 多板块工作台入口、多渠道融合目录与防乱输自动建图通过（v1.1.0-m5）**：
  - 后端架构升级：`models.py` 为 `Theme` 增加 `source_type`/`external_code` 并新增 `sector_catalog`/`sector_search_cache`/`catalog_meta` 表；`database.py` 增加存量 SQLite 幂等加列迁移；`seed_loader.py` + `main.py` 自动扫描加载 `seed_*.json` 并在启动时非阻塞异步初始化融合目录（每 7 天过期更新）；`jys_adapter.py` 改为跨 `.venv` 独立子进程调用并升级为跨行业通用分层与均衡分布；`catalog_service.py` + `routers/catalog.py` 实现 L1/L2/L3 防乱输三层漏斗、智能龙头初判、按主题行情同步及安全删除（含孤儿锚点清理）。
  - 前端多板块工作台：新增 `SectorHubPage.tsx` 与 `sectorSearch.ts`（浅色研报风首页、0ms 拼音联想、热门快捷标签、零数据源文案透出、分步建图进度条、已生成研报卡片网格与二步删除）；升级 `TopToolbar.tsx`（`← 全部板块` + 板块下拉切换器 + 单行防折行）与 `App.tsx`（`?theme=` URL 与 `document.title` 同步、按主题定向同步）；清除前端全部 12 处“华为昇腾/Ascend”硬编码并优化 `graphLayout.ts` 跳过空泳道与中游对称分翼。
  - 门禁全绿：
    - 后端：`pytest backend/tests/ -v` → **19/19 PASSED**；
    - 前端：`npm run test --prefix frontend` → **19/19 PASSED**；`npm run build --prefix frontend`（`tsc --noEmit && vite build`）→ **0 报错**；
    - 浏览器实景 QA（`1440×900`，`http://127.0.0.1:5173/`）：`0` console error、`0` 4xx/5xx 失败、零数据源名称透出；实测 471 项本地融合板块库、`今天吃什么` 毫秒级 L1 拦截、`华为昇腾概念` 别名查重直达、`wlaq` 拼音联想真实新建「网络安全」（37 家 A 股、5 细分赛道、37/37 实时行情同步、0 重叠、单行工具栏最大高度 `32px`、`绿盟科技` 抽屉防遮挡 `591.4px`）以及 `华为昇腾 ↔ 网络安全` 下拉切换与首页双卡片展示，交付 4 组高清截图。
- **2026-12-23 · M6 数据韧性底座、目录去噪与异步 SSE 同步通过（v1.2.0-m6）**：
  - 工程底座与容错升级：落地线程安全引用计数 `cn_data_network_context`、`services/http_client.py`（分桶 `HostThrottle`、三态 `CircuitBreaker`、独立 `Session(trust_env)`、`datacenter_rejection` 9201/9501 识别、脱敏 `ProviderRun`）、`MarketSnapshot` 7 项扩展列幂等迁移与 `async_tasks` 持久化任务表、北交所 `92xxxx` 前缀修复、NFKC 名称归一化、东财 `spt=1` 行业自动补全、`_BROAD_BOARD_KEYWORDS` 伪板块目录过滤，以及 `POST /api/tasks/sync` + SSE 流式进度（`202/409`、15s 心跳、前端自动降级 1.5s 轮询与 F5 续接）和 `GET /api/system/diagnostics`。
  - 自动化校验与静态门禁：新增 `scripts/check_static_gates.py`（AST 检查时区感知时间、集中配置、安全 YAML 与 MCP stdout 纯净）、`scripts/doctor.py`（离线健康自检）及 `scripts/verify_all.ps1` 一键 7 关总门禁。
  - 门禁全绿（`scripts/verify_all.ps1`）：
    - 种子门禁：`test_validate_seed.py` **8/8 OK**，`validate_seed.py seed_ascend.json` **PASS（58 节点 / 60 边，0 错）**；
    - 静态与环境门禁：`check_static_gates.py` **0 违规**；`doctor.py --offline` **6/6 OK**；
    - 后端门禁：`pytest backend/tests/ -v` → **27/27 PASSED**（含 M6 8 项并发/熔断/限速/东财拒绝/伪板块过滤/旧库无损迁移/409+SSE+重启恢复测试）；
    - 前端门禁：`npm run test --prefix frontend` → **26/26 PASSED**；`npm run build --prefix frontend`（`tsc --noEmit && vite build`）→ **0 报错**；
    - 浏览器实景 QA（`http://127.0.0.1:5173/?theme=huawei-ascend`）：`0` console error、`0` 4xx/5xx 失败、顶部工具栏单行 `56px`（最高按钮 `32px`）、`35` 可见卡片 `0` 重叠；实盘点击同步行情触发 `POST /api/tasks/sync`（`202`）与 SSE 进度推送，真实东财限流后 `eastmoney_spot` 熔断器立即转 `OPEN`（冷却 `149.9s`）并无缝降级 `tencent_qt` 同步 **55/55 成功**；选中 `英维克`（防遮挡留白 `308.09px`）清晰呈现 `已降级` 标与 `换手率 2.15% / 成交额 7.73亿 / 流通市值 352.86亿`；打开 `系统健康与数据源诊断` 弹窗完整展示 `v1.2.0-m6`、SQLite WAL、熔断器表与脱敏调用耗时（无本地路径泄漏）。
- **2026-12-23 · M7 免鉴权情报与证据引擎通过（v1.3.0-m7）**：
  - 情报底座与风控：新增 `EntityIntelCache` SQLite TTL 缓存表（命中 0 网络、上游失败自动回退 `STALE_CACHE`）；落地 `services/intel_service.py`（东财券商研报 + 同花顺一致预期 EPS 独立降级、东财个股新闻 `passportWeb` 静默降级识别与重试 + 可选 Bocha/Tavily/SearXNG 兜底、限售解禁/股东户数/主力资金流/业绩预告快报/分红 5 子卡隔离、主板/创业板/科创板 Pre-ST 红线排雷引擎、证据 `90d/180d` 读时时效衰减及零网络缓存态 `risk_badge`）与 `routers/intel.py`。
  - 前端 3 Tab 研报抽屉：重构 `StockDetailDrawer.tsx` + 新增 `IntelResearchTab.tsx`（`产业链档案` / `财务与预期` / `研报与披露` 严格按需懒加载、证据时效徽章与一键采纳去重入库）。
  - 门禁全绿（`scripts/verify_all.ps1`）：
    - 静态与环境门禁：`check_static_gates.py` **0 违规**；`doctor.py --offline` **6/6 OK（15 张表）**；种子门禁 **8/8 OK + PASS**；
    - 后端门禁：`pytest backend/tests/ -v` → **32/32 PASSED**（含 M7 5 项 TTL/Stale/THS 降级/`passportWeb` 重试/披露子卡隔离/Pre-ST 边界/采纳幂等测试）；
    - 前端门禁：`npm run test --prefix frontend` → **28/28 PASSED**；`npm run build --prefix frontend`（`tsc --noEmit && vite build`）→ **0 报错**；
    - 浏览器实景 QA（`http://127.0.0.1:5173/?theme=huawei-ascend`）：`0` console error、`0` 4xx/5xx 失败、`35` 卡 `0` 重叠、顶部工具栏单行 `56px`；选中 `英维克`（防遮挡 `308.09px`）在 Tab 1 验证 `0` `/intel` 懒加载请求与证据时效徽章（`123天 · 老化` / `20天内`）；切 Tab 2 渲染 ECharts（`364×210`）与真实业绩预告/快报/2026 分红；切 Tab 3 拉取实盘 12 篇券商研报、主力资金流（`-0.77亿 / 5日 -2.79亿`）、未来 90 天无解禁、近 4 期股东户数筹码趋于集中（`-5.2% / -7.0% / -10.0%`）、`主板 · 常规区间` Pre-ST 评估与东财 `passportWeb` 反爬显式降级提示；实测一键采纳国金证券研报→切回 Tab 1（`52天内`）→ F5 硬刷新 100% 持久化。
- **2026-12-23 · M8 批量智能导入与跨主题反查通过（v1.4.0-m8）**：
  - 批量导入与安全校验：新增 `backend/app/services/import_service.py` 与 `backend/app/routers/imports.py`，落地剪贴板/多分隔文本、多编码 CSV（UTF-8-SIG/UTF-16/GBK）、`.xlsx`（保留前导零 + ZIP 魔数防伪 + 拒收旧版 `.xls`）及可选 Vision 截图（PNG/JPEG/WebP 魔数防伪 + 未配 `VISION_API_KEY` 零 Key 优雅降级）两段式预览审核入图；支持 NFKC 全角归一、歧义候选强制人工确认与单行错误隔离。
  - 跨主题反查与体验打磨：新增 `GET /api/entities/{entity_id}/cross-themes`（默认纯本地 SQLite 查询，`include_external=true` 按需拉取缓存化东财 `spt=3` 概念并扩充 `_BROAD_BOARD_KEYWORDS` 剔除 `标准普尔`/`深成500`/`沪深300` 等指数伪概念）；前端交付 `BulkImportModal.tsx`（收口于 `更多` 菜单保持单行 `56px`）、抽屉 Tab 1 `跨主题收录与外部概念` 卡，并以 `requestAnimationFrame` 优化 `SupplyChainCanvas.tsx` `ResizeObserver` 消除控制台提示。
  - 门禁全绿（`scripts/verify_all.ps1`）：
    - 静态与环境门禁：`check_static_gates.py` **0 违规**；`doctor.py --offline` **6/6 OK（15 张表）**；种子门禁 **8/8 OK + PASS（58 节点 / 60 边）**；
    - 后端门禁：`pytest backend/tests/ -v` → **35/35 PASSED**（含 M8 3 项编码/前导零/伪文件拦截、NFKC/歧义/图片魔数/零 Key Vision、HTTP 批量提交与跨主题测试）；
    - 前端门禁：`npm run test --prefix frontend` → **30/30 PASSED**（含 `bulkImportHelper.test.ts`）；`npm run build --prefix frontend`（`tsc --noEmit && vite build`）→ **0 报错**；
    - 浏览器实景 QA（`1440×900`，`http://127.0.0.1:5173/?theme=huawei-ascend`）：`0` console error、`0` page error、`0` 4xx/5xx 失败、工具栏单行 `56px`（最高按钮 `32px`）、`35` 卡 `0` 重叠；验证零 Key 截图降级提示、粘贴 `002463 沪电股份`（可导入）+ `000034 神州数码`（已在主题）两段式入图（55→56 股 0 重叠）→ F5 硬刷新持久化 → 移出恢复 58 节点；抽屉 Tab 1 验证 `0` `/intel` 请求与 `神州数码`（防遮挡 `639.18px`）按需加载 14 项精选外部概念（`智算中心（AIDC）`/`算力租赁`/`华为昇腾` 等，彻底剔除 `标准普尔`/`深成500`）。
- **2026-12-23 · M9 同环节横向对比、画布热力图与论点复盘通过（v1.5.0-m9）**：
  - 后端量化与追踪底座：新增 `services/comps_service.py`（28 位 `Decimal` 中位数/四分位/溢价率、负分母剔除披露、`low_sample_warnings`、`omitted_metrics` 及 `/graph` 零外网热力指标）、`services/thesis_service.py` + `investment_theses` 表（严格 `<= target_date` 交易日收盘复盘，节假日自动回溯，全源故障置 `UNAVAILABLE` 绝不写假 0%）、`ThemeEntity.manual_fields_json` 幂等迁列与定性防覆盖锁，并顺手优化 `sync_service.py` 降级 Toast 为简洁中文人话。
  - 前端可视化与导出闭环：新增 `SegmentCompsModal.tsx`（含赛道标题快捷入口、中位/四分位基准行、排序、剔除披露与 CSV/Markdown 导出）、`heatmapColors.ts`（5 模式低饱和热力着色 + 左下角动态图例条，卡片宽高零改动）、`ThesisReviewSection.tsx` 与 `reportExport.ts`（2x HiDPI Canvas 研报卡 PNG 与去空段 Markdown 导出）。
  - 门禁全绿（`scripts/verify_all.ps1`）：
    - 静态与环境门禁：`check_static_gates.py` **0 违规**；`doctor.py --offline` **6/6 OK（16 张表）**；种子门禁 **8/8 OK + PASS（58 节点 / 60 边）**；
    - 后端门禁：`pytest backend/tests/ -v` → **39/39 PASSED**（含 M9 4 项 Comps 精确统计/负分母剔除、论点防前瞻/节假日回溯/断网不写假 0%、定性人工锁与中文降级提示回归）；
    - 前端门禁：`npm run test --prefix frontend` → **33/33 PASSED**（11 文件，含 `heatmapColors.test.ts` 与 `reportExport.test.ts`）；`npm run build --prefix frontend`（`tsc --noEmit && vite build`）→ **0 报错**；
    - 浏览器实景 QA（`1440×900`，隔离验证端 `http://127.0.0.1:5174/?theme=huawei-ascend`）：`0` console error、`0` page error、`0` 4xx/5xx 失败、工具栏单行 `56px`（最高按钮 `32px`）；5 种热力模式切换 `35` 卡均 **0 重叠**；`英维克`（防遮挡 `308.09px`，Tab 1 `0` `/intel` 请求）实测导出 2x PNG（`329 KB`）与 Markdown（`2.6 KB`）；实测创建 `2026-10-01` 投资论点并真实执行 1M 节假日回溯复盘（`2026-10-30` 收盘 `-29.9%`，超额沪深300 `-21.4%`，3M/6M 保持未到期）→ F5 持久化验证 → 删除清理；打开同环节 Comps 核验全链 55 家（PE 中位 `47.0x`，剔除 16 项披露）与「散热/液冷」8 家（PE 中位 `51.2x`，剔除川润股份/科创新源 2 项负分母披露）。
- **2026-12-23 · M10 只读 MCP Server、可选 AI 研报抽取与防幻觉审计通过（v1.6.0-m10 · 全量终验）**：
  - 防幻觉审计与可选 AI：落地 `services/report_audit.py`（28 位 `Decimal` 1% 容差数值交叉核验、会计括号负数 `(2.5亿)`、占位词拦截、无出处精确份额黄标）、`services/ai_extractor.py` + `routers/ai_audit.py`（零 Key 优雅降级、容错 JSON 修复、PDF 魔数校验、草稿绝不自动入库、遵守 `manual_fields_json` 人工锁）及前端 Tab 3 `AiAuditDraftCard.tsx`。
  - 严格只读 MCP Server：落地 `backend/app/mcp_server.py`（6 工具只读白名单、0 写工具、纯 `stderr` 日志与 0 `print()`、路径脱敏错误、`mcp` 缺省优雅退出）并更新 `README.md` 接入指南。
  - 全量总门禁全绿（`scripts/verify_all.ps1`）：
    - 静态与环境门禁：`check_static_gates.py` **0 违规（DT / ENV / YAML / MCP）**；`doctor.py --offline` **6/6 OK（16 张表）**；种子门禁 **8/8 OK + PASS（58 节点 / 60 边）**；
    - 后端门禁：`pytest backend/tests/ -v` → **42/42 PASSED**（含 M10 3 项防幻觉容差/负数/份额、零 Key AI 与人工锁、MCP 只读白名单/6 工具/脱敏/`stdout` 纯净测试）；
    - 前端门禁：`npm run test --prefix frontend` → **34/34 PASSED**（12 文件，含 `auditFormat.test.ts`）；`npm run build --prefix frontend`（`tsc --noEmit && vite build`）→ **0 报错**；
    - 浏览器实景终验（`1440×900`，隔离端 `http://127.0.0.1:5174/?theme=huawei-ascend`）：`0` console error、`0` page error、`0` 4xx/5xx（50/50 请求）、单行工具栏 `56px`（最高 `32px`）、`35` 卡 `0` 重叠、诊断弹窗验证 `v1.6.0-m10`；`英维克`（防遮挡 `308.09px`，Tab 1 `0` `/intel`）切 Tab 3 展开审计卡，实测篡改数值（`950亿 / PE 18倍 / 市占率 72%`）即时触发 `FAIL` 拦截（对比库内 `397.57亿` / `80.89x`）+ `份额复核` 黄标，实测真实市值 `397.57亿` 返回 `PASS (0.00% ≤ 1.0%)`，点击 AI 提取验证零 Key 优雅降级 HTTP `200`。
- **2026-12-29 · M11 智能增量拓扑刷新、失活节点审阅与双端时效重设计通过（v1.7.0-m11）**：
  - 后端增量拓扑引擎与溯源迁列：`database.py` + `models.py` 幂等扩展 `themes`（`topology_fingerprint` / `topology_updated_at` / `last_topology_check_at`）与 `theme_entities`（`origin_source` / `last_seen_in_source_at` / `health_status` / `health_reasons_json`）并无损回填存量数据；新增 `services/topology_refresh_service.py` 与 `routers/topology.py`，支持源直连、SHA-256 快照指纹短路、差集腾讯实时行情批查与入图直接落库复用、防断崖骤降保护（Sanity Drop Guard）、五维失活打分 + 白名单保护 + 保守默认「降级沉底」以及提交前孤立节点自愈补边。
  - 前端双端时效重排版与防误触体验：`TopToolbar.tsx` 升级 `行情 | 财报 | 拓扑` 三联胶囊 + 防误触二次确认浮层 + 板块切换菜单图谱更新时间；`SectorHubPage.tsx` 重设计研报卡片「双轨时效底栏」（`图谱更新` + `行情同步` + 右对齐胶囊按钮）；`App.tsx` 升级右下角「三段式时效状态铭牌」；新增 `TopologyRefreshModal.tsx` 三栏审阅台、节点零尺寸变动 `待复核` 微标与抽屉一键确认常驻有效。
  - 全量总门禁全绿（`scripts/verify_all.ps1`）：
    - 静态与环境门禁：`check_static_gates.py` **0 违规（DT / ENV / YAML / MCP）**；`doctor.py --offline` **6/6 OK（16 张表，M6–M11 扩展列齐全）**；种子门禁 **8/8 OK + PASS（58 节点 / 60 边）**；
    - 后端门禁：`pytest backend/tests/ -v` → **48/48 PASSED**（新增 `test_topology_refresh_m11.py` 5 项全链路测试：差集行情复用与指纹短路、防断崖拦截、`SEED/MANUAL` 溯源免疫与双锁/活跃论点保护、中继移除连通性自愈、旧库无损迁列回填）；
    - 前端门禁：`npm run test --prefix frontend` → **37/37 PASSED**（13 文件，新增 `topologyRefreshHelper.test.ts`）；`npm run build --prefix frontend`（`tsc --noEmit && vite build`）→ **0 报错**；
    - 浏览器实景 QA（`1440×900`，隔离端 `http://127.0.0.1:5174/` + 临时数据库副本）：全程 `0` console error、`0` page error、`0` HTTP 4xx/5xx；首页卡片双轨时效底栏清晰无折行；画布工具栏严格单行 `56px`（三联按钮均 `28px` 高）；点击「拓扑」弹出二次确认浮层（`0` 提前请求），点击「确认拉取比对」实盘拉取 67 家上游成分识别出 `12 新增 / 10 线索更新 / 0 失活` 并原子提交入图（新增 1 家复用预取行情 + 更新 10 家线索，图谱与切换菜单更新时间同步刷新为 `12-29 18:39`）；提交前后 `35` 张可见卡片包围盒均 **`0` 重叠**，选中 `英维克` 抽屉防遮挡余量 `382.65px`、右下角三段式铭牌自动左移避让 `16px`。
