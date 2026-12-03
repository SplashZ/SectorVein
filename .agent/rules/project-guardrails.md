---
trigger: always_on
---

# 项目永久防漂移与质量门禁规则（investment）

在本工作区（`d:\Workspace\investment`）执行任何设计、开发、数据整理或修复任务时，必须严格遵守以下红线：

## 1. 唯一事实源优先（防遗忘与跑偏）
- 每次开始新里程碑或恢复会话前，必须先读取 `docs/SPEC.md`、`docs/DESIGN_SYSTEM.md` 和 `docs/PROGRESS.md`。
- 严禁擅自偏离 `docs/SPEC.md` 约定的字段名、API 契约、技术栈或提前塞入 Out-of-Scope 的 V2 功能。
- 每次仅聚焦推进一个里程碑；里程碑完成后必须更新 `docs/PROGRESS.md` 的验收记录并向用户汇报等待拍板。

## 2. 投研数据零幻觉与零敷衍红线
- 严禁在 `seed_*.json` 或数据库定性字段中写入 `TODO`、`TBD`、`待补充`、`暂无`、`示例`、`Lorem` 等占位敷衍内容。
- 严禁捏造无公开依据的精确百分比市场份额。若无法查证公开公告/研报的具体百分比口径，必须如实填写行业地位定性描述（如“核心主供/头部供应商（待草根调研补充精确份额）”）。
- 每一家 A 股标的必须附带至少 1 条结构化证据（`evidences`）及可信度评级（`CONFIRMED` / `HIGH` / `UNVERIFIED`）。
- 任何定量财务数据中出现的 `NaN`、`Inf` 或不适用的负 PE 必须清洗为 `null`，严禁伪造数字或让 JSON 序列化报错；绝不覆写 `manual_override=True` 的人工修正记录。

## 3. 视觉设计硬约束（杜绝默认丑界面）
- 所有前端页面与组件必须严格遵循 `docs/DESIGN_SYSTEM.md` 定义的“现代极简浅色研报风”色彩 Token、字体、等宽数字（`tabular-nums`）、分组泳道与连线规范。
- 严禁使用默认直角折线（`step` edge）或在默认全局态同时显示密密麻麻的连线文字标签；连线标签仅在聚焦穿透路径上浮现。
- ECharts 图表必须遵守去噪规范（去外框、去竖网格、圆角柱体、空态优雅兜底）。

## 4. 硬性验证门禁（不跑通不许宣布完成）
- 修改任何种子数据后，必须运行 `python scripts/validate_seed.py <seed_path>` 且退出码为 0。
- 修改后端代码后，必须运行 `pytest` 且全部通过。
- 修改前端代码后，必须运行 `npm run test`（Vitest）、`npx tsc --noEmit` 与 `npm run build` 且全部 0 报错。
- 凡涉及 UI 变更的里程碑，必须启动本地服务并使用浏览器实景验证：
  - 全程 0 `console.error`、0 未捕获异常、0 意外 `4xx/5xx` 网络请求；
  - 节点包围盒 0 重叠、选中展开抽屉后节点不被遮挡；
  - 必须附真实渲染截图供用户审阅。
