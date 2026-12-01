# 版本演进记录 (`CHANGELOG.md`)

所有重要功能变更、架构演进与安全脱敏记录均在此归档，版本号遵循 [语义化版本 (SemVer)](https://semver.org/)。

---

## [Unreleased]

### Changed
- 将 `mz-*` 6 份拉片与采集 Agent Skills 迁出至统一外部单源仓，本仓保留 `skills.lock.json` 与 `scripts/sync_skills.py`（`.gitignore` 忽略本地挂载目录 `01_skills/`）。
- `src/mz/cards.py` 支持通过 `MZ_SKILLS_DIR` 直读外部单源技能目录；未挂载或无私有仓权限时自动回退内置 `SKILL_DEFAULTS`。

## [0.1.0] - 2026-12-01

### 首次公开开源发布（洁净室脱敏版）

- **全自动拉片与物理视觉提取引擎 (`src/mz/physics.py`, `src/mz/db.py`, `src/mz/ingest.py`)**
  - 统一将静图与视频分镜抽象为视觉单元（`Visual Unit`），基于 `SQLite WAL + FTS5 trigram` 实现中英文极速全文检索。
  - 集成 `PySceneDetect` 切镜检测、Farneback 光流运动能量曲线、自适应拐点抽帧（短静镜 3 帧、长镜/高动量镜 5–8 帧）、五色主色板、黑白九大影调与首尾帧清晰度测量。
  - 支持本地 `faster-whisper` 与可选 OpenAI 兼容 Qwen3-ASR 语音转写（不可用时自动优雅降级），支持多图/视频目录批量入库、浏览器上传、`yt-dlp` 直链下载与多路并发分析。
- **10 块乐高积木解剖 × 四视角小卡体系 (`src/mz/llm_router.py`, `src/mz/cards.py`, `src/mz/ontology_seed.py`)**
  - 落地 `B01–B10` 乐高积木强 Schema 校验与自修复路由，内置 **174 条**涵盖「想法 / 拍法 / 剪法 / AIGC」四视角的中英专业种子术语与互斥词典。
  - 落地两阶段四视角深度拆解（全片结构蓝图 → `D01–D03` / `S01–S05` / `E01–E04` / `X01` 证据驱动卡片），并支持无损兼容旧版 `B01–B10` 投影视图与 `E04` 实景文字防误报四级门禁。
- **三大提示词编译器 + 包装动效反推编译器 (`src/mz/compilers.py`)**
  - `static_asset`：通用静态中英文提示词 + 换皮模板 + 四槽参考规划（锁脸 / 体型衣装 / 高频材质 / 空景）。
  - `minimax_h3`：MiniMax H3 四块硬骨总谱、24fps 帧网格对齐（`17k+5`）、6 路风格导演路由、本机 `local_cobijada` 禁慢动作硬护栏与官方 Schema 输出。
  - `seedance_25`：Seedance 2.5 多图职责绑定（最多 9 槽）与 3D 方块白模空间走位脚本。
  - `compile_packaging_prompt`：将 `E04` 图层栈与动势时间轴编译为 **HyperFrames (GSAP)** 或 **Remotion (React)** 可执行提示词与验收检查帧清单。
- **三齿轮自演进与红灯人工审批 (`src/mz/evolution.py`)**
  - 术语提取与晋升（≥3 视觉单元触发提案）、跨片招式卡聚类（≥2 部作品、评分 ≥4 计胜、≥3 次且胜率 ≥80% 触发提案）、审批单导出（本地只读落盘，绝不自动回写外部系统）。
- **零构建工业战术风导演工作台 (`web/`, `src/mz/exports.py`)**
  - 原生 HTML/CSS/ES Module，内置 `RHODES` 暗色审片终端与 `ENDFIELD` 工业浅纸双皮肤、大屏拉片 / 全景小卡（含抽帧手写对答案）/ 术语招式 / 演进导入四视图、单文件离线 HTML 分享包与整片故事板 JPEG 导出。
- **采集外挂、拉片技能与便携工程化 (`src/mz/collectors/ego_cu.py`, `01_skills/`, `04_scripts/`)**
  - 配套 6 份 `mz-*` 拉片与采集技能文档、收件箱批次协议（`validate-inbox` / `scan-inbox`）、全面环境变量与 `.env` 参数化配置、`-Offline` 离线体检脚本及全套脱敏卫生门禁。

### 安全与洁净室脱敏范围

- 彻底剥离本地真实片库媒体（`data/`）、外部视觉参考图与虚拟环境，仓库 100% 脱离本机路径独立运行。
- 所有网关地址、模型 ID、监听端口与数据目录全面参数化至 `.env.example` 与 `Settings.from_env()`。
- 全面清理文档、前端占位符、测试夹具与技能手册中的硬编码盘符路径与私有品牌样例名。
