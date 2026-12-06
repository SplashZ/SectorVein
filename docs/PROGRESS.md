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
