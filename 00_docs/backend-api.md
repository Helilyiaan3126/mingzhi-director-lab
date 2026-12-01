# 工单 #1 后端交接

在项目根目录运行以下命令。

```powershell
.\.venv\Scripts\python.exe -m mz.cli serve
.\.venv\Scripts\python.exe -m pytest -v
```

API 监听 `127.0.0.1:8194`，接口模型见 `/docs` 和 `/openapi.json`。网页入口读取 `web/index.html`，可以直接引用 `web/` 下的 CSS 和 JS。缺少首页时显示 API 入口。

| 操作 | 方法与路径 |
| --- | --- |
| 健康检查 | `GET /api/health` |
| 作品列表、新建 | `GET /api/works`、`POST /api/works` |
| 作品详情、更新、删除 | `GET/PATCH/DELETE /api/works/{work_id}` |
| 本地地址、目录、路径数组或下载地址导入 | `POST /api/works/ingest`、`POST /api/works/{work_id}/ingest` |
| 浏览器文件上传 | `POST /api/works/upload?filename=sample.mp4` |
| 扫描 inbox、重分析 | `POST /api/works/inbox/scan`、`POST /api/works/{work_id}/reanalyze` |
| 工作进度 | `GET /api/jobs/{job_id}`、`GET /api/jobs?work_id={work_id}` |
| 视觉单元 | `GET /api/works/{work_id}/units`、`GET/PATCH /api/units/{unit_id}` |
| 提示词编译、复刻反馈 | `POST /api/units/{unit_id}/compile`、`POST /api/units/{unit_id}/repro` |
| 原始媒体与 Range | `GET/HEAD /api/sources/{source_id}/media`、`GET/HEAD /api/works/{work_id}/media` |
| 缩略图、联排图与关键帧 | `GET /api/units/{unit_id}/thumbnail`、`/contact-sheet`、`/frames/{index}` |
| HTML 与 AIGC 包 | `GET /api/works/{work_id}/export`、`GET /api/units/{unit_id}/export-aigc-pack` |
| 中文或英文检索 | `GET /api/search?q=...`，可给 `work_id` |
| 术语列表与整理 | `GET /api/ontology`、`POST /api/ontology/{term_id}/{promote,archive,merge}` |
| 招式卡列表与聚类 | `GET /api/patterns`、`POST /api/patterns/cluster` |
| 提案列表、导出审批单 | `GET /api/proposals`、`POST /api/proposals/export` |

导入请求例子为 `{"path":"./samples/gallery","title":"光影练习","track":1}`。同一请求选 `path`、`paths` 或 `url` 中的一种。可用 `source_metadata_path` 绑定 CSV 或 JSON，CSV 使用 `filename`、`file` 或 `path` 列，JSON 用文件名或路径作键，业务字段作为值对象。上传把 `File` 直接作为请求正文，发送原始二进制，Content-Type 可用 `application/octet-stream`、`image/*` 或 `video/*`。可用查询参数 `work_id` 追加文件。

上传的 `tier`、`analyze`、`asr_engine` 和 `source_metadata_path` 使用查询参数。Inbox 扫描使用同名 JSON 字段。分析档位 `tier` 可选 `batch_vision` 或 `pro_vision`。

导入、上传和重分析返回 `202` 以及 `work_id`、`job_id`。任务状态为 `queued`、`running`、`completed` 或 `failed`，进度为 0–1。ASR 和视觉模型的降级原因在 `warnings_json`。使用 `analyze: false` 时保留物理分析，跳过外部多模态模型。使用 `asr_engine: "none"` 时跳过转写。Qwen3 选项只调用明确提供 `/v1/audio/transcriptions` 接口的服务（通过 `MZ_QWEN3_ASR_URL` 配置，默认 `http://127.0.0.1:7867`）；若服务不在线或缺少独立转写接口（如仅暴露 Gradio UI）则自动回退至本地 `faster-whisper`。

作品详情提供 `sources[].media_url`。单元返回对应原始媒体、缩略图、联排图与关键帧 URL。提交编译时用 `target` 指定 `static_asset`、`minimax_h3` 或 `seedance_25`。`locks` 支持积木编号或完整键，`overrides` 按积木合并字段，`options.references` 按顺序传入含 `role` 的参考槽。H3 默认确定性编译，显式传 `polish_with_llm: true` 才请求润色。编译拒绝返回 `422` 及 `lint` 检查结果。静图四槽是参考图规划，Seedance 的白模 JSON 提供方块和相机的时间调度。

复刻评分范围为 0–5，传 `null` 可清空。新术语有 3 个视觉单元证据时生成晋升提案。招式卡至少覆盖两部作品，评分达到 4 计入复刻成功，累计至少 3 次评分且成功率达到 80% 时生成招式提案。提案的 Markdown 和 JSON 放在 `data/exports/`，返回可下载 URL。

本地素材保留原路径。上传和下载放入 `data/media/`，派生图放入 `data/frames/`。离线 HTML 内嵌素材和报告，可用浏览器直接打开。内嵌视频的播放支持取决于浏览器对原始容器与编码的支持。

