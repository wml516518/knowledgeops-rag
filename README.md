# KnowledgeOps RAG

面向技术团队的文档问答演示。把部署手册、接口说明和故障排查笔记导入知识库后，可以用自然语言提问，并检查答案依据的原文片段。例如，问「Render 构建成功但服务启动失败，应该先检查什么？」，除了答案，还能看到命中的手册、片段编号和相似度。

这里的 RAG（检索增强生成）是**先检索资料，再根据资料回答**。作品重点展示文档如何进入索引、检索如何选择上下文，以及访客如何核对回答，而不是训练或微调模型。

## 可以体验什么

- **文档索引**：上传 PDF、TXT 或 Markdown，添加标签，查看后台索引状态和索引后的片段数。可选将原文件另存到 Supabase Storage。
- **带证据的问答**：模型只返回带来源 ID 和原文引句的结论。后端校验来源和引句，校验失败会隐藏回答；页面同时标出校验边界，避免把“引用存在”误认为“结论一定正确”。
- **历史和文档管理**：在当前页面会话中回看问答，或删除文档及关联索引片段。重置会清空所连数据库中的文档索引及问答记录，只适用于专用演示库。
- **失败透明**：文档库、Embedding 或问答服务不可用时直接返回错误状态，不再用内置样例伪装成真实 RAG 结果。
- **质量反馈与追踪**：每次回答记录检索片段、校验状态和耗时；用户可以标记回答有帮助或填写问题类型，供后续人工复核。

## 工作原理

```text
文档 → FastAPI 提取文字 → 分块 → DashScope 向量化 → Supabase pgvector
问题 → DashScope 向量化 → pgvector 查找相近片段 → DeepSeek 生成答案
                                             └─→ 前端展示原文片段
```

1. **解析与分块**：PDF 使用 pypdf 提取已有文字；TXT 和 Markdown 按 UTF-8 读取。文本按字符切分，每块默认最多 1,200 字符，相邻块重叠 160 字符；大文档会自动扩大块长，但单块最多 6,000 字符，以符合 Embedding 服务的输入限制。上传文件最大 5 MB，片段数量会按文本长度自动扩展；纯扫描件没有文字层时，需要先做 OCR。
2. **向量索引**：DashScope `text-embedding-v3` 默认生成 1,024 维向量；Supabase Postgres 保存文档元数据、原文片段和对应向量。原文件只在勾选保存时上传到 Storage，**无论是否勾选，可检索的文字片段都保存在数据库中**。
3. **混合检索**：问题通过同一个嵌入模型转成向量。`match_document_chunks_hybrid_v2` 合并最多 20 个向量候选和关键词候选，要求文档的 Embedding 模型与维度同当前设置一致，再按 Reciprocal Rank Fusion 排序，默认返回至多 5 个片段。必须先应用最新 SQL 后再部署后端；缺少新函数时会明确返回服务不可用，避免绕过模型一致性过滤。
4. **受约束的生成**：聊天模型只接收命中片段，并要求以 JSON 返回“结论、来源 ID、原文引句”。后端拒绝虚构的来源 ID 和不存在的引句；第一次失败会重试一次，仍失败则返回“资料不足/已隐藏”，不展示模型的未引用自由文本。相似度表示检索匹配程度，不是答案正确率。

## 本地运行

准备 Python 3.10+ 和 Node.js 20+。以下两个命令块分别从仓库根目录执行，服务需同时运行。

**后端（FastAPI）：**

```bash
cd backend
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**前端（React、TypeScript、Vite）：**

```bash
cd frontend
npm ci
cp .env.example .env
npm run dev
```

打开 [本地工作台](http://localhost:5173)，输入问题后打开 `Sources` 查看被实际引用的片段；`依据溯源` 中可核对每条结论对应的原文引句。也可通过 [FastAPI 接口文档](http://127.0.0.1:8000/docs) 或 `curl http://127.0.0.1:8000/api/health` 检查后端是否在运行。健康接口只报告进程及模型配置，不证明模型和数据库可用。

### 启用真实索引和问答

1. 在专用 Supabase 项目的 SQL Editor 中执行 [`supabase/schema.sql`](supabase/schema.sql)，创建表、向量索引、检索函数和运行时设置表。以后若仓库中的 SQL 脚本新增表，也需要重新执行一次。若需要保存原文件，再创建与 `SUPABASE_STORAGE_BUCKET` 同名的非公开存储桶。
2. 若数据库此前已经初始化，也需要重新执行最新 [`supabase/schema.sql`](supabase/schema.sql)，以增加混合检索、回答追踪和反馈表。随后按 [`backend/.env.example`](backend/.env.example) 填写 `SUPABASE_URL`、`SUPABASE_SERVICE_ROLE_KEY`、`EMBEDDING_API_KEY`、`CHAT_API_KEY` 和 `SETTINGS_ADMIN_PASSWORD`。环境变量里的 Base URL 和模型作为默认值；页面 `Settings` 保存的覆盖值写入 Supabase，嵌入模型和维度保存前会先做连通性检查。设置写入需要管理员口令。向量维度必须与数据库的 `vector(1024)` 一致；更换嵌入模型或维度后，需删除并用同一模型重新索引文档。
3. 重启后端，上传 [`supabase/seed_documents/`](supabase/seed_documents/) 中的 Markdown 示例之一。这些文件不会被 SQL 脚本自动导入。用 `render-deploy-runbook.md` 试问 `What should I check when a Render deploy fails after build?`，查看答案和 `Sources` 是否指向刚上传的手册。

密钥与服务角色令牌只放在后端环境。前端只需要 `VITE_API_BASE_URL`，不要把密钥写入任何 `VITE_*` 变量。

## 准确性评测

固定评测集位于 [`backend/evaluation/cases.json`](backend/evaluation/cases.json)，包含 53 条问题：33 条应从示例文档回答，20 条应拒答。它覆盖语义改写、精确词、资料缺口和无关问题。

在真实后端启动并导入 `supabase/seed_documents/` 后运行：

```bash
cd backend
python evaluation/run_eval.py \
  --base-url http://127.0.0.1:8000 \
  --output rag-eval-report.json \
  --min-status-accuracy 0.90 \
  --min-retrieval-hit-rate 0.85
```

报告会统计状态判断、目标文档命中、答案关键词覆盖和安全拒答。更换模型、提示词、分块策略或检索参数后应重跑并比较报告。关键词覆盖与引句校验是代理指标，不能证明每条结论在语义上完全被原文支持；高风险场景仍需人工抽查。

评测会实际调用 53 次问答接口，产生 Embedding 与聊天模型调用费用。

## 仓库结构和部署

| 路径 | 职责 |
| --- | --- |
| [`frontend/`](frontend/) | 问答、文档、来源、本次页面会话的历史和运行时模型设置；`npm run build` 产出 `dist/` |
| [`backend/`](backend/) | FastAPI 上传与问答接口，负责解析、分块、向量化、检索和模型调用 |
| [`supabase/`](supabase/) | Postgres / pgvector 建表脚本及可手动导入的示例文档 |
| [`render.yaml`](render.yaml) | Render 后端部署配置；前端静态构建配置位于 [`frontend/netlify.toml`](frontend/netlify.toml) |

部署前端时，将 `VITE_API_BASE_URL` 设为后端根地址（无需加 `/api`），并在后端 `ALLOWED_ORIGINS` 中加入前端的准确来源（协议和域名）。主要接口为 `GET /api/health`、`GET/PUT /api/settings`、`GET /api/documents`、`POST /api/documents`（multipart 上传）、`POST /api/ask`（JSON 提问）和 `POST /api/answers/{trace_id}/feedback`。`PUT /api/settings` 只保存 Base URL、模型和维度，不保存 API Key。

文档上传通过校验后，`POST /api/documents` 返回 `202 Accepted` 和 `processing`。后端在发送响应后生成向量并写入索引；前端轮询 `GET /api/documents`，显示 `indexed`（已索引）或 `failed`（索引失败）。只有索引完成后文档才可被检索。任务在当前后端进程内执行；若服务在完成前重启，状态可能停留在索引中，需要删除该条目再上传。

**使用边界**：当前实现是共享演示，不提供访客数据隔离，删除和重置接口也未加鉴权。不应上传内部文档、个人数据或密钥；需要接入真实团队资料时，先增加鉴权、数据隔离、配额并限制写入接口。真实模式下，片段会发送到嵌入服务，问题和命中的片段会发送到聊天模型。

## 测试

- 前端：在 `frontend/` 执行 `npm test`。
- 后端：在 `backend/` 激活虚拟环境后执行 `pytest`，覆盖分块、文件校验、混合检索、引用校验、异常透明、反馈接口和 53 条评测数据的完整性。

## 运行时模型设置

页面 `Settings` 用于切换 OpenAI 兼容的 Embedding 和 Chat Base URL / 模型，并可设置 Embedding 维度。保存嵌入配置前，后端会用当前环境中的 API Key 做一次真实连通性检查；保存成功后新请求立即使用新配置。

页面写入需要 `SETTINGS_ADMIN_PASSWORD` 中配置的管理员口令，前端通过 `X-Settings-Password` 请求头发送，后端使用常量时间比较校验，口令不会写入 Supabase 或浏览器存储。模型配置保存在 Supabase 的 `runtime_settings` 单行表中，只包含 Base URL、模型和维度；API Key 与 Supabase 凭据仍只来自环境变量。服务重启后会重新加载这行配置，因此不会退回环境变量默认值。

Render 的环境变量会跨服务重启和重新部署保留；除非删除服务、删除变量或在 Render 面板中修改，否则不会丢失。但环境变量不能在网页中直接修改，所以页面可编辑值使用 Supabase 持久化，环境变量只负责默认值和密钥。更换嵌入模型或维度后，仍必须用同一模型重新索引文档。
