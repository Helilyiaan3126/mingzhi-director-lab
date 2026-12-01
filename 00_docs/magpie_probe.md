# OpenAI 兼容多模态网关接口协议说明（默认 `http://127.0.0.1:3425`）

> 用途：供 `src/mz/llm_router.py` 按 OpenAI Chat Completions 兼容协议调用。网关地址、密钥与三档模型 ID 均可通过 `.env`（参见 `.env.example`）中的 `MZ_LLM_BASE_URL`、`MZ_LLM_API_KEY`、`MZ_MODEL_*` 环境变量覆盖。

## 1. 可用模型与实测协议矩阵

| 定位 | Magpie `model` ID | 实测端点 | 请求格式 | 关键注意事项 |
| :--- | :--- | :--- | :--- | :--- |
| **Tier 2 · 文本清洗 / 术语归一 / 跨片招式聚类** | `group/dsv4.1flash` | `POST /v1/chat/completions` | OpenAI Chat Completions (`messages`) | 支持推理字段 `reasoning_content`；务必给足 `max_tokens`（如 `4096`），避免思考消耗完 token 导致 `content` 为空。 |
| **Tier 2.5 · 高通量视觉拼图初拆 / 结构化提取** | `codex/gpt-6.2-sol` | `POST /v1/chat/completions` 与 `POST /v1/responses` **均 200 通过** | `/v1/chat/completions`: `image_url: {"url": "data:image/png;base64,..."}`<br>`/v1/responses`: `input_image` + `image_url: "data:..."` | `/v1/chat/completions` 直接返回标准 `choices[0].message.content`，可与 Tier 2/3 共用同一套调用适配器；`/v1/responses` 作为原生备选。 |
| **Tier 3 · 顶级多模态视频/图像精拆** | `antigravity/gemini-4-hydrogen`（主力）<br>`ai-studio/gemini-4-hydrogen`（备选）<br>`group/claude-opus`（备选） | `POST /v1/chat/completions` | `messages` 内带 `text` + 多个 `image_url`（或视频/多帧拼图） | **必须传入足够大的 `max_tokens`（建议 `4096–8192`）**：实测 `max_tokens=50` 时 `ai-studio/gemini-4-hydrogen` 与 `group/claude-opus` 会先输出 `reasoning_content` 导致 `content` 截断为空；`antigravity/gemini-4-hydrogen` 直接在 `content` 完整输出。 |

## 2. 严禁模型红线
- **严禁使用** `gemini-3.8-flash`（已在宿主环境禁用）。
- 所有 `Authorization` Header 传入 `Bearer local` 即可，`Content-Type: application/json`。
