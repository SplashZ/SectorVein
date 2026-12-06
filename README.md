# SectorVein

**SectorVein** 是一个面向个人与小团队的 **A 股多板块产业链投研图谱工作台**（现代极简浅色研报风），聚焦于“一眼看清上下游身位、秒查个股壁垒与基本面、零幻觉持续可维护”。

## 核心特性

- **多板块投研工作台首页**：内置 470+ 标准行业/概念与热门板块融合目录（支持 0ms 中文与拼音首字母联想）、三层防乱输与防资源浪费漏斗（L1 乱码/闲聊/别名去重 → L2 两段式候选核验 → L3 大板块规模弹性选择），支持一键生成新板块图谱并自动同步实盘行情。
- **宽屏三层水平带流向图谱**：自上而下按「上游 → 中游核心锚点 → 下游」展开，支持细分赛道 Top-3 折叠展开、三档地位分层（核心龙头 / 骨干主力 / 弹性关联）、三档地图级语义缩放（全景 / 标准 / 细节）、走廊防遮挡主干束线、悬停即亮与标签防重叠。
- **精炼投研详情抽屉（支持 `Esc` 退出）**：集中呈现板块身位卡、上下游穿透路径、供应产品与份额、技术壁垒与护城河、结构化证据链、实盘估值与 ECharts 近 4 季 / 近 3 年柱状图。
- **完整维护闭环与多源降级同步**：支持 6 位代码即时查股建档、内联编辑产品/壁垒/证据/连线、财务手动补录与 `manual_override` 防覆盖锁定；行情与财报管线具备多源自动降级、负 PE/`NaN` 清洗与单股失败隔离。

## 快速启动（Windows）

```powershell
# 常规启动（同时拉起 FastAPI :8000 与 Vite :5173）
powershell -ExecutionPolicy Bypass -File scripts/dev.ps1

# 删库重建冷启动（仅从预置精校种子重新初始化 SQLite）
powershell -ExecutionPolicy Bypass -File scripts/dev.ps1 -ResetDb
```

启动后访问：`http://127.0.0.1:5173/`（API 文档：`http://127.0.0.1:8000/docs`）。

## 技术栈

- **前端**：React 18 + TypeScript + Vite + Tailwind CSS + `@xyflow/react` (React Flow v12) + ECharts + TanStack Query + `pinyin-pro` + Vitest
- **后端**：Python 3.11+ + FastAPI + SQLAlchemy 2.0 + Pydantic v2 + SQLite (WAL) + AkShare + pytest

## 项目文档

- [docs/SPEC.md](docs/SPEC.md)：架构与 API 唯一规格书
- [docs/DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md)：现代极简浅色研报风视觉规范
- [docs/PROGRESS.md](docs/PROGRESS.md)：各阶段里程碑进度与验收日志
