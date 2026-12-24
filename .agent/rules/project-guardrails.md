---
trigger: always_on
---

# 项目永久防漂移与质量门禁规则（SectorVein）

在本工作区（`d:\Workspace\sectorVein`）执行任何设计、开发、数据整理或修复任务时，必须严格遵守以下红线：

## 1. 唯一事实源优先（防遗忘与跑偏）
- 每次开始新里程碑或恢复会话前，必须先读取 `docs/SPEC.md`、`docs/DESIGN_SYSTEM.md` 和 `docs/PROGRESS.md`。
- 严禁擅自偏离 `docs/SPEC.md` 约定的字段名、API 契约、技术栈或擅自引入未列入规划的功能。
- 每次仅聚焦推进一个里程碑；里程碑完成后必须更新 `docs/PROGRESS.md` 的验收记录并向用户汇报等待拍板。

## 2. 投研数据零幻觉与零敷衍红线
- 严禁在 `seed_*.json` 或数据库定性字段中写入 `TODO`、`TBD`、`待补充`、`暂无`、`示例`、`Lorem` 等占位敷衍内容。
- 严禁捏造无公开依据的精确百分比市场份额。若无法查证公开公告/研报的具体百分比口径，必须如实填写行业地位定性描述（如“核心主供/头部供应商（待草根调研补充精确份额）”）。
- 每一家 A 股标的必须附带至少 1 条结构化证据（`evidences`）及可信度评级（`CONFIRMED` / `HIGH` / `UNVERIFIED`）。
- 任何定量财务/复盘数据中出现的 `NaN`、`Inf`、不适用的负 PE 或上游缺失值必须清洗为 `null`（或显式 `UNAVAILABLE` 状态），严禁伪造数字（如用 `0%` 替代缺失收益）或让 JSON 序列化报错。
- 严格保护人工双锁：自动同步、批量导入与 AI 抽取绝不可覆写定量锁（`FinancialReport.manual_override=True`）或定性锁（`ThemeEntity.manual_fields_json` 中已锁定字段）。

## 3. 视觉设计硬约束（杜绝默认丑界面）
- 所有前端页面与组件必须严格遵循 `docs/DESIGN_SYSTEM.md` 定义的“现代极简浅色研报风”色彩 Token、字体、等宽数字（`tabular-nums`）、分组泳道与连线规范。
- 严禁使用默认直角折线（`step` edge）或在默认全局态同时显示密密麻麻的连线文字标签；连线标签仅在聚焦穿透路径上浮现。
- 顶部工具栏必须保持单行 `56px`（次要操作收口至「更多」菜单）；画布 `ResizeObserver` 回调须经 `requestAnimationFrame` 节流，避免控制台循环告警。
- ECharts 图表必须遵守去噪规范（去外框、去竖网格、圆角柱体、空态优雅兜底）。
- **面向用户的降级与报错文案卫生**：UI Toast / 提示条严禁直接透出原始或截断的 Python/英文异常类名、堆栈、内部熔断桶名或本地文件路径；必须转换为清晰简洁的中文人话摘要，详细脱敏诊断统一收口到 `/api/system/diagnostics`。

## 4. 工程底座与运行时不变量
- **虚拟环境抗路径迁移调用**：调用后端 `.venv` 工具一律使用 `backend/.venv/Scripts/python.exe -m <module>`（如 `-m uvicorn`、`-m pytest`、`-m pip`），严禁硬编码直接执行 `.venv/Scripts/*.exe` 包装器（目录移动/重命名后其内嵌绝对路径会直接崩溃）。
- **静态门禁不变量（`scripts/check_static_gates.py` 强制校验）**：
  - `[DT]`：`backend/app/` 内禁止 `datetime.utcnow()` 与无时区 `datetime.now()`，一律使用 `datetime.now(timezone.utc)`；
  - `[ENV]`：环境变量读取统一收口于 `backend/app/config.py`，其他业务模块禁止直接 `os.getenv` / `os.environ`；
  - `[YAML]`：禁止不安全的 `yaml.load()`，必须使用 `yaml.safe_load()`；
  - `[MCP]`：`backend/app/mcp_server.py` 严禁任何裸 `print()`（避免污染 stdio JSON-RPC），仅允许 `stderr` 日志与只读白名单工具。
- **敏感配置与非破坏性数据边界**：禁止将 `investment.db`、`.env` 或运行缓存纳入 Git；涉及无 Key 外部能力（LLM / Vision / 搜索）必须零 Key 优雅降级返回合法结构而非抛 `500`。

## 5. 硬性验证门禁（不跑通不许宣布完成）
- 任意跨模块或交付前修改，必须运行一键总门禁 `powershell -ExecutionPolicy Bypass -File scripts/verify_all.ps1` 且 **7/7 全绿（Exit 0）**（覆盖种子校验、AST 静态门禁、`doctor.py --offline`、后端 `pytest`、前端 `vitest`、`tsc --noEmit` 与 `vite build`）。
- 局部开发期可按需先跑对应子检查（`validate_seed.py` / `python -m pytest` / `npm run test`），但宣布完成前仍以 `verify_all.ps1` 全绿为准。
- 凡涉及 UI 变更的里程碑，必须启动本地服务并使用浏览器实景验证：
  - 若默认 `8000/5173` 端口已被占用，优先使用独立隔离端口（如 `8001/5174`）验证并在结束后清理测试写入数据与临时进程，不干扰用户运行中实例；
  - 全程 0 `console.error`、0 未捕获异常、0 意外 `4xx/5xx` 网络请求；
  - 节点包围盒 0 重叠、顶部工具栏单行不换行、选中展开抽屉后节点不被遮挡；
  - 必须附真实渲染截图供用户审阅。
