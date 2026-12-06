<div align="center">

# SectorVein

**现代极简浅色研报风 · A 股多板块产业链投研图谱工作台**

*一眼看清上下游身位 · 悬停秒穿传导路径 · 零幻觉证据链与实盘财报闭环*

[![License: MIT](https://img.shields.io/badge/License-MIT-2563EB.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61DAFB.svg?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6.svg?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![SQLite](https://img.shields.io/badge/SQLite-WAL-0F172A.svg?logo=sqlite&logoColor=white)](https://www.sqlite.org/)

<br />

<img src="docs/images/hub-overview.png" alt="SectorVein 多板块投研工作台首页" width="100%" />

</div>

---

## 为什么做 SectorVein？

在做 A 股行业与主题深度投研时，传统 Excel 表格或行情软件的概念列表往往存在三个痛点：

1. **看不清上下游身位**：几十家概念股平铺成一张长表，分不清谁是上游卡脖子器件、谁是中游整机核心、谁只是二级间接供货或股权参股。
2. **概念真假难辨、维护成本高**：市场题材频繁轮动，想快速搭建新板块图谱却容易混入蹭热点标的；手工查行情、翻季报耗时费力。
3. **传统流程图工具丑且难用**：节点一多连线就变成“蜘蛛网”，卡片遮挡连线、放大后标签叠成一团，根本没法当作日常研报桌面。

**SectorVein** 对标 *Stripe Dashboard / Linear Light / 顶级券商深度专题研报* 的极简美学，用**宽屏三层水平带 + 走廊束线路由 + 多源实盘同步 + 可溯源证据链**，把产业链投研做成真正顺手的个人与小团队桌面工作台。

---

## 产品实景一览

### 1. 多板块投研工作台（470+ 标准目录 + 防乱输自动建图）
支持中文与拼音首字母 0ms 即时联想（如输入 `wlaq` 秒出「网络安全」），内置 **L1 本地乱码/闲聊/别名去重 → L2 两段式真实产业链核验 → L3 大板块规模弹性选择**三层漏斗，确认后自动过滤异常标的、智能分层建图并同步该板块实盘行情。

> 已在首页直观展示各板块来源标识（`精校研报` / `自动生成`）、收录 A 股数、细分赛道数、核心龙头代表与最近同步时间；跨板块共享个股行情与财报缓存。

### 2. 宽屏三层水平带与走廊防遮挡主干图谱
<img src="docs/images/ascend-overview.png" alt="SectorVein 华为昇腾 58 节点全景产业链图谱" width="100%" />

- **防遮挡走廊束线路由**：静默态自动束合为地铁图式竖向走廊与带间主干道，彻底告别斜穿卡片与蜘蛛网；
- **地位视觉分化 & Top-3 收折**：按 `核心龙头 / 骨干主力 / 弹性关联` 分级排布，单赛道默认展示 Top 3 并支持一键展开，配合 `仅看核心 / 仅直接供应 / 仅 A 股` 瞬时过滤；
- **三档地图级语义缩放（LOD）**：`全景` 看核心地标、`标准` 看估值与身位、`细节` 原地展示主供产品，点击任意赛道标题平滑飞入特写。

### 3. 悬停即亮、双边防重叠穿透与右侧研报抽屉（支持 `Esc` 退出）
<img src="docs/images/penetration-drawer.png" alt="华丰科技双边防重叠路径穿透与投研详情抽屉" width="100%" />

- **零闪烁悬停预览**：鼠标滑过任意卡片即点亮其专属传导路径与品类胶囊，移开自动恢复；点击卡片锁定聚焦、自动平移避开右侧 `440px` 磨砂抽屉，按 **`Esc`** 一键退出；
- **双向并行边标签自动防碰撞**：如 `华丰科技` 同时存在 `高速背板连接器`（直接供应）与 `哈勃持股 2.95%`（股权参股），标签自动上下错峰排布，放大缩小均 0 重叠；
- **支持非上市中继实体穿透**：完整还原 `A 股标的 → 非上市中继（如华鲲振宇/黄河信产）→ 核心锚点` 的真实二级传导链路。

### 4. 去噪 ECharts 财务柱图与可溯源研究证据链
<img src="docs/images/financial-evidence.png" alt="ECharts 近4季度与近3年度营收净利柱状图及证据链" width="100%" />

- **ECharts 研报风双 Tab 柱状图**：支持 `近 4 季度` / `近 3 年度` 切换（营收 + 归母净利 + 同比悬浮卡，亏损自动呈柔和绿色向下延展，负 PE / `NaN` 严格清洗为 `—`）；
- **全流程内联维护与防覆盖锁定**：支持输入 6 位股票代码自动拉取估值建档、内联增改产品/份额/壁垒/证据/上下游连线；手动补录的财务指标可开启 `manual_override` 锁定，自动同步绝不覆盖。

---

## 核心特性速览

| 维度 | 能力说明 |
| :--- | :--- |
| **多板块引擎** | SQLite 多主题解耦架构（跨板块共享个股行情与财报缓存）；支持 `seed_*.json` 精校种子自动导入与按需自动生成新板块 |
| **防资源浪费漏斗** | L1 毫秒级乱码/闲聊/别名归一化拦截 + 10 分钟正负向检索缓存 + 单任务并发锁 + 每分钟频控 + >80 股弹性选择 Top 60 / 全量 |
| **多源自动降级同步** | 行情主源东财批量 → 自动降级腾讯分片 / 新浪；财报东财单季年报 + 研发费率 → 降级新浪 / Baostock；单股失败隔离不中断全批 |
| **零幻觉数据门禁** | 内置 `scripts/validate_seed.py` 拦截占位符、非法股票代码、缺证据链与孤立节点，确保每家 A 股标的皆有结构化证据支撑 |
| **开箱即用体验** | 顶部 `← 全部板块` 与板块下拉无缝切换、URL 与标签页标题同步、Windows 一键启停脚本 `scripts/dev.ps1` |

---

## 快速开始

### 环境要求
- **Python 3.11+**
- **Node.js 18+**（npm）

### 1. 克隆与安装依赖

```powershell
git clone https://github.com/vitaminbat/SectorVein.git
cd SectorVein

# 初始化后端虚拟环境并安装依赖
python -m venv backend\.venv
.\backend\.venv\Scripts\pip.exe install -r backend\requirements.txt

# 安装前端依赖
npm install --prefix frontend
```

### 2. 一键启动（Windows 推荐）

直接双击根目录 **`start.bat`**，或在终端运行：

```powershell
# 一键启动（自动检测端口冲突并避让空闲端口，按 Ctrl+C 或直接关闭窗口均自动彻底退出前后端）
.\start.bat

# 删库重建冷启动（清空本地 SQLite 并从预置精校种子重新初始化）
.\start.bat -ResetDb

# 指定固定端口且不允许自动漂移
.\start.bat -BackendPort 8010 -FrontendPort 5180 -StrictPort
```

### 3. 手动启动（macOS / Linux / 跨平台）

```bash
# 终端 1：启动后端 API（http://127.0.0.1:8000）
cd backend && uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# 终端 2：启动前端工作台（http://127.0.0.1:5173）
cd frontend && npm run dev
```

启动完成后访问：
- **工作台界面**：`http://127.0.0.1:5173/`
- **OpenAPI 接口文档**：`http://127.0.0.1:8000/docs`

### 可选配置（`backend/.env`）
复制 [backend/.env.example](backend/.env.example) 为 `backend/.env` 可按需调整：
- `BYPASS_PROXY_FOR_CN_DATA=true`：若本机代理导致国内财经接口断连，可开启直连；
- `FINANCIAL_SYNC_DELAY_SECONDS=1.0`：批量同步财报时的单股礼貌间隔；
- `ENABLE_SCHEDULER=true`：开启交易日 15:35 盘后自动同步行情。

---

## 项目结构与测试门禁

```text
SectorVein/
├── backend/                     # FastAPI + SQLAlchemy 2.0 + SQLite (WAL)
│   ├── app/
│   │   ├── routers/             # themes / catalog / mutations / sync API
│   │   ├── services/            # 融合板块目录、防乱输漏斗、多源降级同步、产业库适配
│   │   ├── models.py            # 多主题解耦数据模型
│   │   └── seed_loader.py       # 幂等种子导入器
│   ├── data/seed_ascend.json    # 预置精校样板：华为昇腾 58 节点全链条图谱
│   └── tests/                   # pytest 自动化测试套件
├── frontend/                    # React 18 + TypeScript + Vite + Tailwind
│   └── src/
│       ├── components/hub/      # 多板块工作台首页与防乱输建图交互
│       ├── components/graph/    # React Flow v12 宽屏泳道、走廊束线与语义缩放
│       ├── components/drawer/   # 6 模块投研抽屉、ECharts 柱图与内联编辑
│       └── utils/               # 走廊路由、标签防碰撞、路径穿透、拼音匹配
├── scripts/
│   ├── dev.ps1                  # Windows 一键启动与冷启动脚本
│   └── validate_seed.py         # 种子数据完整性与拓扑连通性硬门禁
└── docs/                        # SPEC 规格书、设计规范、验收日志与产品截图
```

运行全套自动化测试：

```powershell
# 种子校验器自测与校验
python scripts/test_validate_seed.py
python scripts/validate_seed.py backend/data/seed_ascend.json

# 后端 pytest 套件
backend\.venv\Scripts\pytest.exe backend\tests\ -v

# 前端 Vitest 单测 + TypeScript 类型检查 + 生产构建
npm run test --prefix frontend
npm run build --prefix frontend
```

---

## 开源协议与免责声明

- 本项目基于 **[MIT License](LICENSE)** 开源，欢迎自由使用、二次开发与贡献 PR。
- **免责声明**：本工具内置数据及实时同步的行情/财报仅用于个人行业研究与信息可视化整理，**不构成任何投资建议**。股市有风险，决策请以交易所正式公告与上市公司定期报告为准。
