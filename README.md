# AI智能工艺平台智能体（Python + LangChain + FastAPI + Web UI）

可运行的端到端 Demo，包含两条能力链路：
- **BOM生成**：设计BOM -> 生产BOM（stage/make_buy/validation/diff/版本）
- **工艺生成**：规格或PBOM -> 工艺路线（operations/资源与工时估算/diff/版本）

系统支持：多轮对话修订、版本切换、JSON 导出、SQLite 持久化、LLM 可选（无 Key 自动 fallback）。

## 1. 项目结构

- `backend/main.py` FastAPI 入口 + 全 API + 静态页面
- `backend/agent/models.py` Pydantic 模型（Route/ProductionBOM/请求模型）
- `backend/agent/tools.py` normalize/generate/revise/validate 规则工具
- `backend/agent/chain.py` LangChain 结构化输出编排 + fallback 降级
- `backend/agent/diff.py` route_diff + pbom_diff
- `backend/agent/fallback.py` 无 LLM 规则链路封装
- `backend/agent/memory.py` rolling summary
- `backend/db/database.py` SQLite 表定义（sessions/pboms/routes）
- `backend/db/repo.py` 会话与版本存取
- `frontend/index.html` 首页 + BOM工作台 + 工艺工作台
- `frontend/app.js` 前端交互逻辑
- `frontend/styles.css` 样式
- `data/sample_design_bom.json` BOM 示例
- `data/sample_process_input.json` 工艺输入示例
- `data/sample_design_bom_from_rd.json` 由《研发BOM》转换的输入示例
- `data/prod_bom_structure.json` 由《生产BOM》提取的结构模板
- `data/sample_pbom_from_rd_using_prod_structure.json` 按生产模板生成的PBOM示例
- `tests/` schema/diff/api 冒烟测试

## 2. 环境要求

- Python 3.11+

## 3. 安装依赖

```bash
pip install -r requirements.txt
```

## 4. 环境变量（可选）

- `OPENAI_API_KEY`：配置后启用 LLM 结构化输出
- `OPENAI_MODEL`：默认 `gpt-4o-mini`
- `OPENAI_BASE_URL`：可选，自建网关时设置
- `PLATFORM_DB_URL`：SQLite/其他数据库连接（默认 `sqlite:///./route_agent.db`）

兼容旧变量：`ROUTE_AGENT_DB_URL`。

## 5. 启动

```bash
python -m uvicorn backend.main:app --reload
```

打开：
- [http://127.0.0.1:8000](http://127.0.0.1:8000)

## 6. UI 使用说明

### 6.1 首页
- 两个入口：`工艺生成` / `BOM生成`

### 6.2 BOM 工作台
1. 上传或粘贴 `data/sample_design_bom.json`
2. 点击 `生成PBOM`
3. 在对话框输入修订指令（例如：`把包装纸箱归到包装段`）
4. 右侧查看节点表、validation issues、diff、版本切换、导出

### 6.3 工艺工作台
1. 方式A：上传或粘贴 `data/sample_process_input.json` 后生成 Route
2. 方式B：直接点击 `一键使用 PBOM latest`
3. 对话修订（例如：`把热处理放到粗加工后、精加工前`、`把精加工工时改为1.0`）
4. 右侧查看工序表、diff、版本切换、导出

## 7. API 清单

### 7.1 会话
- `POST /api/session`

### 7.2 BOM
- `POST /api/pbom/generate`
- `POST /api/pbom/revise`
- `GET /api/pbom/latest?session_id=...`
- `GET /api/pbom/versions?session_id=...`
- `GET /api/pbom/version?session_id=...&version=...`
- `GET /api/pbom/export?session_id=...&version=...`

### 7.3 工艺
- `POST /api/route/generate`
- `POST /api/route/revise`
- `GET /api/route/latest?session_id=...`
- `GET /api/route/versions?session_id=...`
- `GET /api/route/version?session_id=...&version=...`
- `GET /api/route/export?session_id=...&version=...`

### 7.4 Copilot 建议（最小实现）
- `POST /api/copilot/suggest`

## 8. 可靠性与降级

- 输入：Pydantic + 业务校验，异常返回可读错误
- 输出：LLM 路径使用 PydanticOutputParser 强制结构化
- LLM 失败自动 retry 一次，仍失败则 fallback 规则引擎
- 未配置 LLM 时系统仍可完整运行
- BOM fallback 当前策略：
  - 只关注层级结构与数量
  - 优先使用 `data/prod_bom_structure.json` 的层级结构
  - 数量优先采用研发BOM（按 `part_no` 匹配），未命中时回退到生产模板数量

## 9. 测试

```bash
python -m pytest -q
```

覆盖：
- Route/PBOM schema 校验
- route_diff/pbom_diff 逻辑
- API 冒烟流（session -> pbom generate/revise -> route generate/revise -> versions）
