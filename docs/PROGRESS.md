# 项目里程碑进度与验收日志（PROGRESS）

> **接续指引（新对话或 `/compact` 后必读）**：
> 1. 先依次读取 `docs/SPEC.md`、`docs/DESIGN_SYSTEM.md` 与本文件；
> 2. 严格只推进当前状态为 `NEXT` 或 `IN_PROGRESS` 的单一里程碑；
> 3. 完成该里程碑全部硬性验收门禁并记录实测结果后，提交 Git 检查点，等待用户确认再进入下一里程碑。

---

## 里程碑总览

| 阶段 | 名称 | 状态 | 验收门禁摘要 |
| :--- | :--- | :--- | :--- |
| **M0** | 规范与门禁落盘 | `DONE` | 4 份唯一事实源文档齐备；`validate_seed.py` 正负向自测全绿；Git 初始化提交 |
| **M1** | 视觉样板与图谱穿透（视觉拍板关） | `NEXT` | 后端骨架 + 8–10 家全链路真实样本；路径穿透 Vitest 单测 + API pytest；0 重叠/0 报错 + 浏览器高清截图拍板 |
| **M2** | 详情抽屉与 AkShare 多源同步 | `PENDING` | 6 大投研模块抽屉 + ECharts 近 4 季/3 年双 Tab；多源降级与异常韧性测试；浏览器实操 + 0 报错 + 截图验收 |
| **M3** | 前端编辑、手动锁定与快速建档闭环 | `PENDING` | CRUD + 多主题隔离 pytest；前端新增/修改/删边/手动覆盖财务 → F5 硬刷新持久化核对 |
| **M4** | 华为昇腾 25–40 家全链条标的与终验 | `PENDING` | 全量标的通过 `validate_seed.py`；30+ 节点 0 重叠 & 抽屉防遮挡 DOM 断言；`scripts/dev.ps1` 冷启动冒烟 + 终验截图 |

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

## M1：视觉样板与图谱穿透 Checklist（待启动）

- [ ] 先基于 `jys-chain` 华为昇腾数据 + 公开权威信源，输出 8–10 家跨上中下游（含非上市中继节点）样板清单与依据表供用户复核
- [ ] 搭建 `backend/`（FastAPI + SQLAlchemy 2.0 + SQLite + 种子导入 + 读接口）
- [ ] 搭建 `frontend/`（React 18 + TS + Vite + Tailwind + React Flow v12 浅色研报风泳道分组画布）
- [ ] 实现并单测 `graphTraversal`（直接、二级中继、双向穿透、环路保护、筛选防悬空边）
- [ ] 实现顶部搜索定位与快速筛选（全部 / 仅直接供应 / 仅 A 股）
- [ ] 门禁通过：`validate_seed.py`、`pytest`、`vitest`、`tsc --noEmit`、`vite build`、浏览器 0 报错/0 重叠 + 高清视觉截图拍板

---

## M2：详情抽屉与 AkShare 多源同步 Checklist（待启动）

- [ ] 实现右侧 `440px` 磨砂详情抽屉（6 大精炼模块 + 上下游邻接跳转 + 空态兜底）
- [ ] 实现 ECharts 研报风近 4 季 / 近 3 年双 Tab 迷你柱状图
- [ ] 实现 `DataProvider` 多源降级同步管线（东财批量行情→新浪/腾讯；东财财报→Baostock/新浪；`BYPASS_PROXY_FOR_CN_DATA` 可配开关；`NaN`/负 PE 清洗；单股失败隔离；`manual_override` 保护）
- [ ] 门禁通过：真实多股同步冒烟 + 异常韧性测试 + 浏览器实操交互与截图验收

---

## M3：前端编辑与建档闭环 Checklist（待启动）

- [ ] 实现写接口（实体增改删、关系增删、财务手动覆盖/解锁、`jys-chain` 导入预览接口）
- [ ] 实现详情内联编辑表单与“输入 6 位代码自动拉取建档”弹窗
- [ ] 实现财务指标手动补录与防覆盖锁定 UI
- [ ] 门禁通过：后端 CRUD + 级联 + 多主题隔离 `pytest`；浏览器新增/编辑/F5 硬刷新持久化闭环验证

---

## M4：昇腾 25–40 家全链条标的与终验 Checklist（待启动）

- [ ] 基于 `jys-chain` 华为昇腾超节点全量树 + 权威信源核验，输出 25–40 家精选标的清单与依据表供用户确认
- [ ] 补齐 `backend/data/seed_ascend.json` 并通过 `validate_seed.py` 0 缺漏/0 占位/0 孤立校验
- [ ] 编写 `scripts/dev.ps1` Windows 一键启动脚本并执行删库冷启动冒烟
- [ ] 门禁通过：30+ 节点同屏 0 重叠 + 分组容器包裹 + `1440×900` 抽屉防遮挡 DOM 断言 + 终验高清截图

---

## 验收记录日志

- **2026-12-03 · M0 通过**：
  - 落盘 `docs/SPEC.md`、`docs/DESIGN_SYSTEM.md`、`docs/PROGRESS.md`、`.agent/rules/project-guardrails.md`、`.gitignore`、`scripts/validate_seed.py`、`scripts/test_validate_seed.py`。
  - 门禁实测：`python scripts/test_validate_seed.py` — `Ran 8 tests in 0.002s -> OK`（涵盖正向合法种子校验，以及 `TBD`/中文占位符、缺证据、非法 6 位代码、孤立节点、无效单边中继节点、悬空边与重复边 7 类负向拦截）。
  - Git 本地仓库（`main` 分支）已初始化并提交 M0 检查点。
