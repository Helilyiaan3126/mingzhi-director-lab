# 明知分析台 (`mingzhi-director-lab`)

[English](./README_EN.md) | **简体中文**

![Visibility: Public](https://img.shields.io/badge/Visibility-Public-1f6feb)
![Python: 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab)
![Tests: 116 Passed](https://img.shields.io/badge/Tests-116%20Passed-2ea043)
![License: MIT](https://img.shields.io/badge/License-MIT-blue)
![Data Hygiene: Zero Real Media](https://img.shields.io/badge/Data%20Hygiene-Zero%20Real%20Media-8957e5)

> **定位一句话**：面向影视创作者与 AIGC 导演的 **「全自动拉片拆解 × 10 块乐高积木结构解剖 × 3 大提示词反推编译器 × 工业战术风导演工作台」**。
>
> **为什么造这个轮子**：AI 视频生成最怕“抽盲盒”——把一段好镜头扔给大模型反推，常常只能得到一坨不可控的散文形容词，换个角色、换套衣服或换个生成引擎就彻底崩盘。明知分析台把拉片拆成**先量尺寸、再拆零件、后过护栏重装**的流水线：先由确定性物理代码把静图与视频切分成统一的 **Visual Unit（视觉单元）**，按光流拐点自动抽出关键帧与联排图；再将每个镜头解剖为 **10 块可单独锁定或换皮的乐高积木（`B01–B10`）** 与 **四视角导演小卡（想法 / 拍法 / 剪法 / AIGC）**；最后通过带互斥词与帧网格校验的三大编译器，直接吐出不同引擎吃得懂的工程级提示词与离线分享包。
>
> **洁净室开源说明**：本仓库为**零真实片库、零私有凭据的脱敏开源版**——不含任何本地媒体素材、个人数据库或真实密钥；内置 **116 项纯合成离线测试**，任何机器克隆后 5 分钟内即可跑通全套校验并启动本地导演工作台。

---

## 目录导航

- [一、核心能力一览](#一核心能力一览)
- [二、系统架构与硬核机理深解](#二系统架构与硬核机理深解)
- [三、5 分钟零坑上手（Quick Start）](#三5-分钟零坑上手quick-start)
- [四、仓库目录地图与忽略边界](#四仓库目录地图与忽略边界)
- [五、高频操作速查表 (CLI & HTTP API)](#五高频操作速查表-cli--http-api)
- [六、二次开发、已知边界与合规说明](#六二次开发已知边界与合规说明)
- [七、配套文档索引与开源协议](#七配套文档索引与开源协议)

---

## 一、核心能力一览

| 能力域 | 它解决什么问题 | 对应核心源码 |
| :--- | :--- | :--- |
| **物理切镜与拐点抽帧** | 把图片与视频统一抽象为 `Visual Unit`；用 `PySceneDetect` 自动切镜、OpenCV Farneback 光流计算运动能量曲线并自适应抽取 3–8 张拐点关键帧，同步测算五色主色板、黑白九大影调与首尾帧清晰度（Laplacian 方差）。 | `src/mz/physics.py`、`src/mz/ingest.py` |
| **10 块乐高积木 × 四视角解剖** | 将单镜拆为 `B01–B10` 强校验积木（支持单块锁定与换皮 Remix），叠加两阶段四视角深度小卡（`D01–D03` 想法 / `S01–S05` 拍法 / `E01–E04` 剪法 / `AIGC` + `X01` 动态专题），并内置 `E04` 实景文字排雷门禁。 | `src/mz/llm_router.py`、`src/mz/cards.py` |
| **三大提示词编译器 + 包装反推** | 同一份乐高积木一键编译为 `static_asset`（通用静态+四槽参考）、`minimax_h3`（四块硬骨总谱+24fps 帧网格）、`seedance_25`（多图参考+3D 方块白模）；支持把 `E04` 包装结构编译为 **HyperFrames / Remotion** 动效提示词。 | `src/mz/compilers.py` |
| **三齿轮自演进与红灯审批** | 内置 **174 条**四视角中英种子术语；自动沉淀新词证据、跨作品聚类高频视听招式卡、按复刻打分算胜率并产出人工审批单（仅落盘本地，绝不静默写入外部知识库）。 | `src/mz/ontology_seed.py`、`src/mz/evolution.py` |
| **本地检索引擎与离线交付** | 基于 **SQLite WAL（Write-Ahead Logging，预写式日志）** 与 **FTS5（Full-Text Search 5，trigram 中文全文检索）** 毫秒级跨片检索；支持导出单文件离线 HTML 交互分享台、整片故事板 JPEG 与 AIGC 资产 ZIP 包。 | `src/mz/db.py`、`src/mz/exports.py`、`src/mz/server.py` |
| **零构建工业战术风工作台** | 纯原生 HTML/CSS/ES Module 前端，提供 `RHODES`（暗色审片终端）与 `ENDFIELD`（工业浅纸）双皮肤、逐帧审片与 A–B 循环、全景小卡墙（含「手写对答案」抽帧刷题模式）、术语招式库与演进导入台。 | `web/index.html`、`web/js/*.js`、`web/styles/*.css` |

---

## 二、系统架构与硬核机理深解

### 1. 端到端数据与编译链路

```mermaid
flowchart LR
    IN["视频 / 静图 / 直链 / Inbox 批次"] --> PHY["物理分析引擎 (physics.py)<br/>PySceneDetect 切镜 + 光流拐点抽帧<br/>主色板 / 九大影调 / ASR 转写"]
    PHY --> DB["SQLite WAL + FTS5 (db.py)<br/>Visual Unit 统一视觉单元库"]
    DB --> LEGO["10 块乐高解剖 + 四视角小卡<br/>(llm_router.py / cards.py)"]
    LEGO --> REMIX["积木锁定与换皮槽位<br/>remix_lego_blocks()"]
    REMIX --> C1["static_asset<br/>通用静态 + 四槽参考规划"]
    REMIX --> C2["minimax_h3<br/>四块总谱 + 17k+5 帧网格"]
    REMIX --> C3["seedance_25<br/>多图参考 + 3D 方块白模"]
    LEGO --> C4["E04 包装动势反推<br/>HyperFrames / Remotion"]
    DB --> EVO["三齿轮自演进 (evolution.py)<br/>术语晋升 / 跨片招式 / 红灯审批单"]
    C1 & C2 & C3 & C4 & EVO --> UI["零构建导演工作台 (:8194)<br/>RHODES 暗色 / ENDFIELD 浅色<br/>+ 单文件离线 HTML 分享包"]
```

### 2. 10 块乐高积木 (`B01–B10`) 与四视角小卡协议

所有分析对象（无论是单张参考静图还是视频中的单个镜头）都会被拆成 **10 块可独立锁定、可局部换皮** 的 Pydantic 强校验积木：

- **皮相与人设**：`B01_medium_style`（媒介与胶片质感）、`B02_subject_identity`（主体骨相锚点）、`B03_wardrobe_material`（服装结构与材质受光）、`B04_gaze_microexpr`（视线与微表情）。
- **空间与光学**：`B05_composition_optics`（景别 / 焦段视感 / 俯仰角 / 构图 / 物距）、`B06_lighting_atmosphere`（光质方向与氛围）、`B07_space_props`（前中后景与空间道具）。
- **时间与视听**：`B08_action_kinetics`（按镜头内相对秒数拆分重心、发力、反馈、余势的 `timeline`）、`B09_camera_motion`（机位轨迹与焦点转移）、`B10_audio_edit_logic`（实声源与大白话切点原因）。

在 `B01–B10` 之上，两阶段深度拆解会先汇总全片结构蓝图（`commercial_blueprint_json`），再结合前后相邻镜上下文生成**四视角小卡**：`想法 (D01–D03)`、`拍法 (S01–S05)`、`剪法 (E01–E04)` 与 `AIGC`（另设至多 1 张 `X01` 动态专题卡）。其中 `E04`（视觉包装与动势反推）配有严格防误报门禁——展台/球衣上的实景物理文字与普通底部对白字幕绝不误判为后期包装。

### 3. 三大提示词编译器与包装编译器对照

所有提示词在输出前都会经过 `clean_prompt()` 清洗（剥离旧式权重括号、LoRA 标签与命令行参数）及 `GuardrailLinter` 护栏检查（校验 `grain_denoise`、`skin_finish`、`dof_focus`、`light_hardness` 等互斥词组；触发 `error` 级护栏直接返回 `422` 拒绝产出）：

| 编译目标 | 核心输出形态 | 关键硬约束与护栏规则 |
| :--- | :--- | :--- |
| **`static_asset`** | `B01–B07` 中英文静态提示词 + `{主体}`/`{媒介风格}` 换皮模板 + 四槽参考规划（锁脸 / 体型衣装 / 高频材质 / 空间空景）。 | 自动剔除静图不适用的动态与音轨指令，输出可复用换皮模板。 |
| **`minimax_h3`** | 四段式中文总谱（`场景与首帧` / `机位与环境力场` / `时间轴` / `画风与音频`）+ 6 路风格导演路由 + 可选 `official_schema` 与 `polish_with_llm`。 | 强制对齐 **24fps `17k+5` 帧网格**；本机基线 `local_cobijada`（`1344×768`）**硬禁用慢动作/升格词**；云端基线 `cloud_u32`（`1920×1088`）；校验 `<Picture N>` 绑定与 900–1300 字建议区间；支持 `T2VA / Ref2VA / I2VA / FL2VA`。 |
| **`seedance_25`** | `@图N` / `@imageN` 多图分工参考提示词 + `blocking_script`（3D 坐标系方块白模与相机关键帧走位脚本）。 | 仅支持 `multi_reference`（最多 9 槽），**硬禁用首尾帧描述词**以防与多图职责绑定冲突。 |
| **`compile_packaging_prompt`** | 将 `E04` 图层栈（`z-index`、包围盒、逐段缓动、音频同步锚点）编译为 **HyperFrames (`gsap.timeline`)** 或 **Remotion (`Sequence` / `interpolate` / `spring`)** 提示词与逐帧验收检查清单。 | 校验帧区间不超出画布总帧数，自动推导动作中心 90% / 标题中心 80% 安全区与检查帧。 |

### 4. 三齿轮自演进机制（红灯人工审批）

`src/mz/evolution.py` 与 `src/mz/ontology_seed.py` 构成“越拉片越懂你，但绝不擅自乱改外部库”的三齿轮闭环：

1. **齿轮 ① 术语本体沉淀**：初始化自动写入 **174 条**四视角中英种子术语（`shoot: 72`、`edit: 54`、`aigc: 24`、`idea: 24`）。拉片抽出的新候选词（`candidate`）只要累计在 **≥3 个视觉单元**中出现证据（`PROMOTION_THRESHOLD = 3`），即自动生成 `term_promotion` 晋升提案；支持人工一键晋升（`promote`）、归档（`archive`）或同义合并（`merge`）。
2. **齿轮 ② 跨片招式卡聚类**：调用 `/api/patterns/cluster`（支持多模态模型聚类，失败或离线时自动退回确定性术语共现算法），仅当某个视听组合跨越 **≥2 部不同作品**时才凝聚为可复用招式卡（`pattern_cards`）。
3. **齿轮 ③ 复刻打分与红灯审批**：创作者实测复刻后可录入 **0–5 分**评分与笔记（`≥4 分` 记为成功 `WIN_SCORE = 4`）。当某招式累计 **≥3 次试验（`MIN_TRIALS = 3`）且胜率 ≥80%（`HIGH_WIN_RATE = 0.8`）** 时，自动生成 `pattern_promotion` 提案。所有提案标注 `requires_human_approval: true`，通过 `/api/proposals/export` 导出 Markdown + JSON 审批单供人工审核，绝不自动写入外部记忆系统。

### 5. 确定性代码 vs 多模态模型职责边界

| 阶段 | 确定性 Python / 前端代码负责 | OpenAI 兼容多模态模型负责（三档路由） |
| :--- | :--- | :--- |
| **切镜、抽帧与物理指标** | `PySceneDetect` 切镜、Farneback 光流曲线、3–8 帧拐点采样、五色主色板、九大影调、Laplacian 清晰度、`faster-whisper` 转写。 | 不介入（零模型幻觉，离线可独立运行 `--physical-only`）。 |
| **结构拆解与四视角推理** | Pydantic `extra="forbid"` 强 Schema 校验、时间轴递增校验、1 次自动 JSON 修复、证据 ID 白名单校验、`E04` 实景字排雷。 | `text`（默认 `group/dsv4.1flash`）做蓝图/修复/聚类；`batch_vision`（静图快拆）；`pro_vision`（视频联排精拆），支持失败回退链路。 |
| **提示词编译与自演进** | 乐高锁定换皮、互斥词 `GuardrailLinter`、H3 `17k+5` 帧网格、Seedance 白模、HyperFrames/Remotion 编译、胜率统计与红灯审批单。 | 仅在显式勾选 `polish_with_llm: true` 或 `use_llm: true` 时参与文本润色或跨片聚类（润色违规自动回退确定性稿）。 |

---

## 三、5 分钟零坑上手（Quick Start）

> **前置环境**：Python **3.11+**、**FFmpeg / FFprobe**（加入系统 `PATH`）、**Node.js 18+**（用于运行 `tests/test_web.py` 中的原生 ES Module 语法与离线分享包校验）。

### 1. 克隆、安装并跑通 116 项离线单测

```bash
# 1. 克隆仓库
git clone https://github.com/Helilyiaan3126/mingzhi-director-lab.git
cd mingzhi-director-lab

# 2. 创建隔离虚拟环境并安装核心依赖与 pytest
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS / Linux:      source .venv/bin/activate
pip install -e ".[test]"

# 3. 按需复制环境变量模板（不连接模型网关时也可先跑离线单测与物理拆片）
cp .env.example .env

# 4. 跑通全部 116 项离线确定性单测（使用纯合成 Pillow / FFmpeg 夹具）
pytest tests -q
```

### 2. 启动本地导演拉片工作台

```bash
# 方式 A：直接通过 Uvicorn 启动（默认监听 127.0.0.1:8194）
uvicorn mz.server:app --host 127.0.0.1 --port 8194

# 方式 B：使用内置 CLI 入口（自动读取 .env 中的 MZ_HOST / MZ_PORT）
mz serve

# 方式 C（Windows）：双击仓库根目录的「启动明知分析台.bat」，自动拉起服务并打开浏览器
```

启动后访问 **`http://127.0.0.1:8194`**，即可体验 `RHODES`（暗色审片终端）/ `ENDFIELD`（工业浅纸）双皮肤工作台、逐帧审片、全景小卡「手写对答案」刷题以及离线 HTML 分享包导出。

Windows 环境下还支持一键离线体检（自动校验 Python、FFmpeg、`check_hygiene.py` 与全量 `pytest`）：

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File 04_scripts/health-check.ps1 -Offline
```

### 3. `.env.example` 核心配置说明

| 环境变量 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `MZ_DATA_DIR` | `./data` | 运行期数据目录，保存 `mz.db`、抽帧、导入媒体、导出包与本地 ASR 模型缓存。 |
| `MZ_HOST` / `MZ_PORT` | `127.0.0.1` / `8194` | 本地 FastAPI 服务与 Web 工作台监听地址和端口。 |
| `MZ_LLM_BASE_URL` | `http://127.0.0.1:3425` | OpenAI Chat Completions 兼容多模态网关地址（亦兼容 `MZ_MAGPIE_BASE_URL` 别名）。 |
| `MZ_LLM_API_KEY` | `local` | 网关 `Bearer` 认证密钥；本机代理填 `local`，对接外部兼容 API 时替换为自己的密钥。 |
| `MZ_MODEL_TEXT` / `BATCH_VISION` / `PRO_VISION` | 见 `.env.example` | 文本修复/蓝图、静图批量视觉、视频精拆三档模型 ID，以及 `MZ_MODEL_FALLBACKS` 逗号分隔回退链。 |
| `MZ_LLM_CONCURRENCY` | `8` | 单次作品多镜头分析的并发线程上限（正整数）。 |
| `MZ_WHISPER_MODEL` / `MZ_QWEN3_ASR_URL` | `small` / `http://127.0.0.1:7867` | 本地 `faster-whisper` 模型规格与可选独立 Qwen3-ASR 转写服务地址。 |

---

## 四、仓库目录地图与忽略边界

```text
mingzhi-director-lab/
├── README.md / README_EN.md         # 中英文主文档
├── AGENTS.md                        # AI 编程助手协作契约与红线约束
├── CONTRIBUTING.md / CHANGELOG.md   # 团队协作指南与版本演进记录
├── pyproject.toml                   # Python 3.11+ 包配置与 mz CLI 入口
├── .env.example                     # 环境变量与模型网关配置模板
├── t3.example.json                  # T3 Code 快捷脚本模板（相对路径）
├── 启动明知分析台.bat                 # Windows 相对路径一键启动脚本
├── LICENSE                          # MIT 开源协议
├── .github/
│   ├── PULL_REQUEST_TEMPLATE.md     # 中文 PR 自检清单
│   └── ci.yml.example               # GitHub Actions CI 模板（按需手动启用）
│
├── src/mz/                          # 【后端核心引擎】
│   ├── config.py                    #   环境变量与 .env 读取、代理兼容与目录初始化
│   ├── db.py                        #   SQLite WAL Schema、FTS5 trigram 触发器与检索
│   ├── physics.py                   #   PySceneDetect 切镜、光流拐点抽帧、色板/影调与 ASR
│   ├── llm_router.py                #   三档 OpenAI 兼容多模态路由、JSON 修复与强校验
│   ├── cards.py                     #   四视角卡片字典、旧数据无损投影与 E04 门禁校验
│   ├── compilers.py                 #   static_asset / minimax_h3 / seedance_25 + 包装编译器
│   ├── ontology_seed.py             #   174 条四视角中英种子术语与互斥词表
│   ├── evolution.py                 #   术语统计晋升、跨片招式聚类、复刻打分与审批单导出
│   ├── ingest.py                    #   入库流水线、并发多镜分析与外部分析分片提交
│   ├── exports.py                   #   单文件离线 HTML 分享包、故事板 JPEG 与 AIGC ZIP 导出
│   ├── server.py                    #   FastAPI REST API、Range 206 媒体流与静态前端托管
│   ├── cli.py                       #   mz 命令行全套子命令入口
│   └── collectors/ego_cu.py         #   浏览器采集收件箱清单（manifest/metadata）校验与入库
│
├── web/                             # 【零构建原生前端导演工作台】
│   ├── index.html                   #   四视图骨架（大屏拉片 / 全景小卡 / 术语招式 / 演进导入）
│   ├── js/                          #   app / stage / inspector / cards-wall / lexicon / operations / ui / unit-summary / unit-edits
│   ├── styles/                      #   tokens.css（RHODES / ENDFIELD 主题变量）与 app.css
│   └── assets/                      #   等高线 SVG 与开源字体（Saira / Chakra Petch）
│
├── skills.lock.json                 # 【6 份配套拉片与采集 Agent Skills 单源锁定清单（mz-*）】
├── scripts/
│   ├── check_hygiene.py             # 便携零依赖防泄密与仓库卫生扫描器
│   └── sync_skills.py               # 单源技能同步脚本（支持 --source / MZ_SKILLS_DIR / --fetch-git）
│
├── 00_docs/                         # 后端接口契约、多模态网关协议与影视理论研究报告
├── 04_scripts/health-check.ps1      # 离线 / 在线环境与测试一键体检脚本
└── tests/                           # 116 项纯合成离线自动化测试（无真实片库依赖）
```

> **Git 严控忽略边界（本地运行生成，绝不提交入库）**：`data/`（含 `mz.db`、抽帧、导入视频与导出包）、`.env`、`.venv/`、`01_skills/`（由 `skills.lock.json` + `scripts/sync_skills.py` 单源按需挂载）、`00_design_refs/`、`*.db`、`*.sqlite*`、`*.key`、`*.pem`、`*cookie*`、`*.mp4` / `*.mov` / `*.wav` 等大体积媒体及可执行二进制文件。

---

## 五、高频操作速查表 (CLI & HTTP API)

### 1. 常用 CLI 命令（`mz` 或 `python -m mz.cli`）

```bash
# 启动本地 API 与前端工作台（默认 127.0.0.1:8194）
mz serve

# 导入本地视频或图片目录（加 --physical-only 可完全离线只做切镜、抽帧与色板分析）
mz ingest ./samples/clip.mp4 --title "雨夜镜头测试" --track 1 --physical-only

# 从公开视频链接下载并分析（依赖 yt-dlp，支持 --asr-engine whisper|qwen3|none）
mz download "https://example.com/public-clip" --track 2 --asr-engine none

# 校验并批量导入 data/inbox/ 收件箱批次
mz validate-inbox
mz scan-inbox --physical-only

# 导出某部作品的镜头证据 JSON / 回填外部分析分片（支持 --dry-run 预检）
mz export-work-units 1 --out ./work1-units.json
mz apply-analysis 1 --lego-file ./lego.json --lenses-file ./lenses.json --dry-run

# 导出单文件离线交互分析台 HTML 与整片故事板 JPEG
mz export-share --work-id 1 --out-dir ./data/exports
```

### 2. 核心 HTTP API 速查（完整 OpenAPI 文档见 `/docs`）

| 操作 | 方法与路径 | 说明 |
| :--- | :--- | :--- |
| 健康检查 | `GET /api/health` | 返回 `status`、`port`、`journal_mode`、`fts5` 与已注册编译器列表。 |
| 作品与异步导入 | `GET/POST /api/works`、`POST /api/works/ingest`、`POST /api/works/upload` | 导入/上传返回 `202` 与 `job_id`，通过 `GET /api/jobs/{job_id}` 查进度。 |
| 视觉单元与编辑 | `GET /api/works/{work_id}/units`、`GET/PATCH /api/units/{unit_id}` | 含原始媒体 Range 流、缩略图、拐点帧、联排图及 `four_lens_view`。 |
| 提示词与包装编译 | `POST /api/units/{unit_id}/compile`、`POST /api/units/{unit_id}/compile-packaging` | 支持 `static_asset` / `minimax_h3` / `seedance_25` 及 `hyperframes` / `remotion`。 |
| 四视角重析与复刻打分 | `POST /api/units/{unit_id}/analyze-lenses`、`POST /api/units/{unit_id}/repro` | 按需触发四视角深度重析，或录入 0–5 分复刻反馈驱动招式胜率统计。 |
| 全文检索与自演进 | `GET /api/search?q=...`、`GET /api/ontology`、`POST /api/patterns/cluster`、`POST /api/proposals/export` | FTS5 跨片检索、术语状态流转、招式聚类与红灯审批单导出。 |
| 资产与离线分享导出 | `GET /api/units/{unit_id}/export-aigc-pack`、`GET /api/works/{work_id}/storyboard`、`POST /api/export-share` | 一键打包参考帧 + 提示词 ZIP、故事板 JPEG 或单文件离线工作台 HTML。 |

---

## 六、二次开发、已知边界与合规说明

### 提 PR 前必跑门禁

```bash
PYTHONPATH=src pytest tests -q
python scripts/check_hygiene.py --root .
gitleaks detect --no-git --source . --redact
```

### 坦诚的已知边界与外部依赖说明

1. **多模态模型路由依赖**：`B01–B10` 自动解剖、四视角深度推理、全片蓝图与 LLM 润色依赖 OpenAI Chat Completions 兼容网关（默认读取 `MZ_LLM_BASE_URL`）。未配置模型网关时，**物理切镜、光流抽帧、主色板/影调提取、手写刷题、手动编辑、确定性提示词编译及全部 116 项单测均可完全离线运行**。
2. **本机音视频与前端工具依赖**：视频切镜与抽帧依赖本机安装 `ffmpeg` / `ffprobe` 与 Python 依赖 `scenedetect` / `opencv-python-headless`；前端 ES Module 语法与单文件离线包测试依赖 `Node.js`。
3. **音频转写降级策略**：默认采用本地 CPU `faster-whisper`（首次转写含音轨视频时下载模型至 `data/models/`）；选择 `qwen3` 时仅接入明确提供 `/v1/audio/transcriptions` 接口的服务，否则自动回退至 `faster-whisper` 并在任务 `warnings_json` 中如实记录原因。
4. **素材采集与版权合规**：单源技能 `mz-ego-collector`（见 [skills.lock.json](./skills.lock.json)）与 `src/mz/collectors/ego_cu.py` 仅用于整理用户拥有合法访问权限的公开参考素材；遇登录墙、二维码或反机器人验证时须立即停止并交由人工在可见浏览器中亲自处理，**严禁用于绕过任何访问控制或版权保护机制**。
5. **外部单源拉片技能与离线回退**：6 份 `mz-*` 拉片与采集技能统一维护在外部单源仓，本仓库通过 [`skills.lock.json`](./skills.lock.json) 与 [`scripts/sync_skills.py`](./scripts/sync_skills.py) 声明版本。维护者可通过环境变量 `MZ_SKILLS_DIR` 直读单源目录或运行同步脚本本地挂接 `01_skills/`（`.gitignore` 已忽略）；公开克隆在无私有技能仓权限时，`src/mz/cards.py` 自动优雅回退至内置 `SKILL_DEFAULTS` 摘要，离线单测不受影响。

---

## 七、配套文档索引与开源协议

| 文档 | 内容摘要 |
| :--- | :--- |
| [AGENTS.md](./AGENTS.md) | AI 编程助手目录归属、防泄密红线与提交前验证门禁 |
| [CONTRIBUTING.md](./CONTRIBUTING.md) | 分支规范、Conventional Commits、PR 清单与云端 CI 启用说明 |
| [CHANGELOG.md](./CHANGELOG.md) | 版本演进与洁净室脱敏发布记录 |
| [00_docs/backend-api.md](./00_docs/backend-api.md) | REST API 契约、导入参数与任务状态细节 |
| [00_docs/magpie_probe.md](./00_docs/magpie_probe.md) | OpenAI 兼容多模态网关三档路由协议说明 |
| [00_docs/research/](./00_docs/research/01_film_theory_and_books.md) | 经典影视理论炼化、四视角小卡字典与 GitHub Agent Skills 调研底座 |
| [skills.lock.json](./skills.lock.json) | 6 份配套四视角拉片、包装反推与收件箱采集技能（`mz-*`）单源锁定清单 |
| [scripts/sync_skills.py](./scripts/sync_skills.py) | 外部单源技能同步脚本（配合 `--source` 或 `MZ_SKILLS_DIR` 使用） |

本项目基于 **[MIT License](./LICENSE)** 开源（`© 2026 HeLilyian3126`）；前端内嵌字体 `Saira` 遵循 [SIL Open Font License](./web/assets/fonts/Saira-OFL.txt)。
