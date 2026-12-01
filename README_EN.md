# MingZhi Director Lab (`mingzhi-director-lab`)

English | [简体中文](./README.md)

![Visibility: Public](https://img.shields.io/badge/Visibility-Public-1f6feb)
![Python: 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab)
![Tests: 116 Passed](https://img.shields.io/badge/Tests-116%20Passed-2ea043)
![License: MIT](https://img.shields.io/badge/License-MIT-blue)
![Data Hygiene: Zero Real Media](https://img.shields.io/badge/Data%20Hygiene-Zero%20Real%20Media-8957e5)

> **One-Line Positioning**: An **automated AIGC shot decompiler, 10-block visual Lego breakdown engine, multi-engine prompt compiler (`static_asset` / `MiniMax H3` / `Seedance 2.5` + `HyperFrames` / `Remotion`), and zero-build tactical director workbench**.
>
> **Why This Exists**: Treating AI video generation like a slot machine—asking an LLM to turn a clip into a wall of prose—breaks as soon as you swap a character, costume, lighting rig, or target video engine. MingZhi Director Lab separates **deterministic measurement**, **structured cinematic anatomy**, and **guardrailed compilation**: first, local computer-vision code slices stills and videos into unified **Visual Units** with optical-flow inflection keyframes, 5-color palettes, and tonal keys; next, each unit is decomposed into **10 lockable/swappable Lego blocks (`B01–B10`)** plus **Four-Lens director cards** (`Idea / Shoot / Edit / AIGC`); finally, deterministic compilers with mutex-term linters and frame-grid math emit engine-ready prompts and standalone offline HTML review bundles.
>
> **Clean-Room Open-Source Release**: Zero real media libraries, zero local databases, and zero private credentials are included. All **116 offline automated tests** run purely on synthetic fixtures generated on the fly with Pillow and FFmpeg.

---

## Table of Contents

- [1. Core Capabilities](#1-core-capabilities)
- [2. Architecture & Engineering Mechanics](#2-architecture--engineering-mechanics)
- [3. 5-Minute Quick Start](#3-5-minute-quick-start)
- [4. Repository Map & Ignored Boundaries](#4-repository-map--ignored-boundaries)
- [5. CLI & HTTP API Cookbook](#5-cli--http-api-cookbook)
- [6. Development, Known Boundaries & Compliance](#6-development-known-boundaries--compliance)
- [7. Documentation Index & License](#7-documentation-index--license)

---

## 1. Core Capabilities

| Capability Domain | What It Solves | Key Source Files |
| :--- | :--- | :--- |
| **Physical Shot Detection & Inflection Keyframes** | Unifies still images and video shots as `Visual Unit` records; runs `PySceneDetect` shot boundary detection, Farneback optical-flow energy curves, adaptive 3–8 inflection keyframe sampling, 5-color median-cut palettes, 9 monochrome tonal keys, and start/end Laplacian sharpness metrics. | `src/mz/physics.py`, `src/mz/ingest.py` |
| **10-Block Lego Anatomy × Four-Lens Cards** | Decomposes every visual unit into strict Pydantic-validated `B01–B10` blocks (lockable and remixable per slot) plus a two-stage Four-Lens breakdown (`D01–D03` Idea, `S01–S05` Shoot, `E01–E04` Edit, `AIGC`, and optional `X01` topic card) with anti-false-positive gating for `E04` overlays. | `src/mz/llm_router.py`, `src/mz/cards.py` |
| **3 Prompt Compilers + Motion Packaging Compiler** | Compiles the same Lego blocks into `static_asset` (bilingual prompt + remix template + 4 reference slots), `minimax_h3` (4-section score + 24fps `17k+5` frame grid + cobijada guardrails), and `seedance_25` (multi-reference up to 9 slots + 3D box blocking script); compiles `E04` specs into **HyperFrames / Remotion** prompts and frame checkpoints. | `src/mz/compilers.py` |
| **Three-Gear Self-Evolution (Human-Approval Gate)** | Ships with **174 canonical bilingual cinematography/AIGC terms**; tracks new candidate term evidence, clusters cross-work reusable visual patterns, computes reproduction win rates from 0–5 scores, and exports local Markdown/JSON approval bundles without silently mutating external knowledge bases. | `src/mz/ontology_seed.py`, `src/mz/evolution.py` |
| **SQLite WAL + FTS5 Search & Offline Exports** | Millisecond CJK/English full-text search via SQLite **WAL (Write-Ahead Logging)** and **FTS5 trigram** triggers; exports standalone zero-network interactive HTML bundles, full-work JPEG storyboards, and AIGC reference ZIP packs. | `src/mz/db.py`, `src/mz/exports.py`, `src/mz/server.py` |
| **Zero-Build Tactical Director Workbench** | Native HTML/CSS/ES Module UI with `RHODES` (dark review terminal) and `ENDFIELD` (industrial light paper) skins, frame-stepped playback + A–B looping, contact-sheet wall with blind recall quiz mode, lexicon/pattern browser, and approval queue. | `web/index.html`, `web/js/*.js`, `web/styles/*.css` |

---

## 2. Architecture & Engineering Mechanics

### 1. End-to-End Pipeline

```mermaid
flowchart LR
    IN["Video / Still / Public URL / Inbox Batch"] --> PHY["Physical Analyzer (physics.py)<br/>PySceneDetect + Farneback Flow Keyframes<br/>Palette / Tonal Key / ASR"]
    PHY --> DB["SQLite WAL + FTS5 (db.py)<br/>Unified Visual Unit Store"]
    DB --> LEGO["10-Block Lego + Four-Lens Cards<br/>(llm_router.py / cards.py)"]
    LEGO --> REMIX["Per-Block Locking & Swapping<br/>remix_lego_blocks()"]
    REMIX --> C1["static_asset<br/>Bilingual Prompt + 4 Ref Slots"]
    REMIX --> C2["minimax_h3<br/>4-Section Score + 17k+5 Grid"]
    REMIX --> C3["seedance_25<br/>Multi-Ref + 3D Box Blocking"]
    LEGO --> C4["E04 Packaging Compiler<br/>HyperFrames / Remotion"]
    DB --> EVO["Three-Gear Evolution (evolution.py)<br/>Terms / Patterns / Approval Bundles"]
    C1 & C2 & C3 & C4 & EVO --> UI["Zero-Build Director UI (:8194)<br/>RHODES Dark / ENDFIELD Light<br/>+ Standalone Offline HTML Share"]
```

### 2. The 10 Visual Lego Blocks (`B01–B10`) & Four-Lens System

- **Look & Subject**: `B01_medium_style`, `B02_subject_identity`, `B03_wardrobe_material`, `B04_gaze_microexpr`.
- **Space & Optics**: `B05_composition_optics` (structured `shot_size`, `focal_feel`, `camera_angle`, `composition`, `camera_distance`), `B06_lighting_atmosphere`, `B07_space_props`.
- **Time & Audio-Edit**: `B08_action_kinetics` (shot-relative `timeline` beats with weight shift, exertion, response, follow-through), `B09_camera_motion`, `B10_audio_edit_logic` (`sound_sources` + plain-language cut rationale).

Layered over `B01–B10`, the two-stage Four-Lens pipeline first establishes a whole-work structural blueprint (`commercial_blueprint_json`) and then evaluates each shot alongside its previous/next neighbor digests to produce evidence-backed cards (`D01–D03`, `S01–S05`, `E01–E04`, `X01`). Physical on-set text (booth signs, jersey numbers) and standard bottom dialogue subtitles are explicitly filtered out of `E04` packaging cards.

### 3. Compiler Matrix & Guardrails

Every prompt passes through `clean_prompt()` (stripping legacy weighting syntax, LoRA tags, and CLI flags) and `GuardrailLinter` (enforcing mutex term groups such as `grain_denoise`, `skin_finish`, `dof_focus`, and `light_hardness`; `error`-severity violations fail fast with HTTP `422`):

| Target Compiler | Output Artifact | Hard Constraints & Guardrails |
| :--- | :--- | :--- |
| **`static_asset`** | Bilingual `B01–B07` prompt + `{subject}`/`{medium_style}` remix template + 4-slot reference plan (`identity`, `silhouette`, `texture`, `environment`). | Strips motion/audio directives automatically for clean still generation. |
| **`minimax_h3`** | 4-section Chinese director score + 6 style-director routes + optional `official_schema` and opt-in `polish_with_llm`. | Snaps duration to **24fps `17k+5` frame grid**; `local_cobijada` (`1344×768`) **hard-blocks slow-motion / overcrank terms**; `cloud_u32` (`1920×1088`); validates `<Picture N>` slots across `T2VA / Ref2VA / I2VA / FL2VA`. |
| **`seedance_25`** | Multi-reference `@imageN` / `@图N` prompt + `blocking_script` (3D box actor coordinates & camera trajectory keyframes). | Enforces `multi_reference` mode (up to 9 role-bound slots) and **blocks first/last-frame endpoint phrasing**. |
| **`compile_packaging_prompt`** | Translates `E04` layer stacks (`z-index`, normalized bounding boxes, segment eases, audio sync cues) into **HyperFrames (`gsap.timeline`)** or **Remotion (`Sequence` / `interpolate` / `spring`)** build prompts + frame checkpoints. | Validates layer/timeline intervals against canvas total frames and enforces 90% action / 80% title safe areas. |

### 4. Three-Gear Self-Evolution (Red-Light Human Approval)

1. **Gear 1 — Ontology Term Promotion**: Seeds **174 canonical bilingual terms** (`shoot: 72`, `edit: 54`, `aigc: 24`, `idea: 24`). Newly extracted `candidate` terms reaching **≥3 visual units** (`PROMOTION_THRESHOLD = 3`) generate a `term_promotion` proposal; supports manual `promote`, `archive`, and `merge`.
2. **Gear 2 — Cross-Work Pattern Clustering**: `/api/patterns/cluster` synthesizes reusable `pattern_cards` spanning **≥2 distinct works** via LLM or deterministic co-occurrence fallback.
3. **Gear 3 — Reproduction Win-Rate & Approval Gate**: Users log 0–5 reproduction feedback (`≥4` counts as a win). Patterns with **≥3 trials and ≥80% win rate** trigger a `pattern_promotion` proposal (`requires_human_approval: true`), exported locally to Markdown + JSON approval sheets—never silently pushed into external memory systems.

---

## 3. 5-Minute Quick Start

> **Prerequisites**: **Python 3.11+**, **FFmpeg / FFprobe** on `PATH`, and **Node.js 18+** (required by `tests/test_web.py` for ES Module syntax checks and standalone offline bundle smoke testing).

```bash
# 1. Clone the repository
git clone https://github.com/Helilyiaan3126/mingzhi-director-lab.git
cd mingzhi-director-lab

# 2. Create a virtual environment and install package + test dependencies
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS / Linux:      source .venv/bin/activate
pip install -e ".[test]"

# 3. Copy the environment template (optional for offline tests & physical-only breakdown)
cp .env.example .env

# 4. Run all 116 deterministic offline tests (100% synthetic Pillow / FFmpeg fixtures)
pytest tests -q

# 5. Launch the local director workbench (default: http://127.0.0.1:8194)
uvicorn mz.server:app --host 127.0.0.1 --port 8194
# Or use the CLI entrypoint (reads MZ_HOST / MZ_PORT from .env):
mz serve
```

On Windows PowerShell, you can run the offline health check (Python + FFmpeg + hygiene scan + full `pytest`):

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File 04_scripts/health-check.ps1 -Offline
```

### Environment Variables (`.env.example`)

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `MZ_DATA_DIR` | `./data` | Runtime directory for `mz.db`, extracted keyframes, uploaded media, exports, and ASR model cache. |
| `MZ_HOST` / `MZ_PORT` | `127.0.0.1` / `8194` | Local FastAPI and Web workbench bind address and port. |
| `MZ_LLM_BASE_URL` | `http://127.0.0.1:3425` | OpenAI Chat Completions compatible multimodal gateway URL (also accepts `MZ_MAGPIE_BASE_URL`). |
| `MZ_LLM_API_KEY` | `local` | Bearer token for the multimodal gateway (replace with your own key for remote endpoints). |
| `MZ_MODEL_TEXT` / `BATCH_VISION` / `PRO_VISION` | See `.env.example` | Three-tier model IDs plus comma-separated `MZ_MODEL_FALLBACKS`. |
| `MZ_LLM_CONCURRENCY` | `8` | Max parallel worker threads for multi-shot analysis (positive integer). |
| `MZ_WHISPER_MODEL` / `MZ_QWEN3_ASR_URL` | `small` / `http://127.0.0.1:7867` | Local `faster-whisper` model size and optional standalone OpenAI-compatible Qwen3-ASR endpoint. |

---

## 4. Repository Map & Ignored Boundaries

```text
mingzhi-director-lab/
├── README.md / README_EN.md         # Chinese primary & English full documentation
├── AGENTS.md                        # Engineering contract for AI coding agents
├── CONTRIBUTING.md / CHANGELOG.md   # Contribution guide & release changelog
├── pyproject.toml                   # Python packaging & mz CLI entrypoint
├── .env.example                     # Portable environment configuration template
├── t3.example.json                  # Portable T3 Code quick-script manifest
├── 启动明知分析台.bat                 # Windows relative-path one-click launcher
├── LICENSE                          # MIT License
├── .github/
│   ├── PULL_REQUEST_TEMPLATE.md     # PR self-check template
│   └── ci.yml.example               # GitHub Actions CI template (copy manually to enable)
├── src/mz/                          # Core backend package (config, db, physics, llm_router, cards, compilers, ontology_seed, evolution, ingest, exports, server, cli, collectors/ego_cu)
├── web/                             # Zero-build native HTML/CSS/JS tactical workbench (RHODES / ENDFIELD)
├── skills.lock.json                 # Single-source lock manifest for 6 companion mz-* skills
├── 00_docs/                         # REST API contract, multimodal gateway protocol & film-theory research
├── 04_scripts/health-check.ps1      # Offline & online environment/test health check
├── scripts/
│   ├── check_hygiene.py             # Stdlib-only hygiene & secret/path scanner
│   └── sync_skills.py               # Single-source skill sync script (--source / MZ_SKILLS_DIR / --fetch-git)
└── tests/                           # 116 deterministic offline pytest tests
```

**Strictly Git-Ignored Runtime Artifacts**: `data/`, `.env`, `.venv/`, `01_skills/` (materialized on demand via `skills.lock.json`), `00_design_refs/`, `*.db`, `*.sqlite*`, `*.key`, `*.pem`, `*cookie*`, raw video/audio media (`*.mp4`, `*.mov`, `*.wav`, etc.), and binary executables.

---

## 5. CLI & HTTP API Cookbook

```bash
# Start local workbench server
mz serve

# Ingest local video/image directory (use --physical-only to skip LLM calls completely)
mz ingest ./samples/clip.mp4 --title "Rain Shot Study" --track 1 --physical-only

# Download a public video via yt-dlp and analyze
mz download "https://example.com/public-clip" --track 2 --asr-engine none

# Validate and ingest structured data/inbox/ batches
mz validate-inbox
mz scan-inbox --physical-only

# Export shot evidence JSON or validate/apply external sharded analysis JSON
mz export-work-units 1 --out ./work1-units.json
mz apply-analysis 1 --lego-file ./lego.json --lenses-file ./lenses.json --dry-run

# Export standalone offline HTML workbench + full-work JPEG storyboards
mz export-share --work-id 1 --out-dir ./data/exports
```

Key REST endpoints (full interactive OpenAPI spec at `/docs`):
- `GET /api/health` — SQLite WAL/FTS5 status and registered compilers.
- `GET/POST /api/works`, `POST /api/works/ingest`, `POST /api/works/upload`, `GET /api/jobs/{job_id}` — async ingestion (`202 Accepted`) and progress tracking.
- `GET/PATCH /api/units/{unit_id}`, `POST /api/units/{unit_id}/compile`, `POST /api/units/{unit_id}/compile-packaging`, `POST /api/units/{unit_id}/analyze-lenses`, `POST /api/units/{unit_id}/repro` — unit inspection, Lego remixing, prompt/packaging compilation, and reproduction scoring.
- `GET /api/search?q=...`, `GET /api/ontology`, `POST /api/patterns/cluster`, `POST /api/proposals/export`, `POST /api/export-share` — FTS5 search, self-evolution management, and offline bundle export.

---

## 6. Development, Known Boundaries & Compliance

Before opening a pull request, all three checks must pass cleanly:

```bash
PYTHONPATH=src pytest tests -q
python scripts/check_hygiene.py --root .
gitleaks detect --no-git --source . --redact
```

**Known Boundaries & External Dependencies**:
1. **Multimodal LLM Gateway**: Automatic `B01–B10` extraction, Four-Lens deep analysis, work blueprints, and opt-in LLM polishing require an OpenAI Chat Completions compatible endpoint configured via `MZ_LLM_BASE_URL` / `MZ_LLM_API_KEY`. Without a gateway, physical shot detection, optical-flow keyframing, palette/tonal metrics, blind quiz mode, manual editing, deterministic prompt compilation, and all 116 tests still run 100% offline.
2. **Media & JS Runtime**: Video probing/decoding requires `ffmpeg` / `ffprobe` plus `scenedetect` and `opencv-python-headless`; frontend module and offline-bundle tests require `Node.js`.
3. **ASR Fallback**: Defaults to local CPU `faster-whisper` (downloads models into `data/models/` on first audio transcription). `qwen3` mode only calls endpoints advertising `POST /v1/audio/transcriptions` and gracefully falls back to `faster-whisper` otherwise.
4. **Collection Compliance**: The `mz-ego-collector` skill (pinned in [`skills.lock.json`](./skills.lock.json)) and `src/mz/collectors/ego_cu.py` are strictly for organizing publicly accessible or authorized reference materials; login walls, QR prompts, and anti-bot challenges must be handed off to a human in a visible browser and never bypassed.
5. **External Single-Source Skills & Offline Fallback**: The 6 companion `mz-*` skills are maintained in a separate private single-source repository and declared via [`skills.lock.json`](./skills.lock.json) + [`scripts/sync_skills.py`](./scripts/sync_skills.py). Maintainers can set `MZ_SKILLS_DIR` or materialize `01_skills/` locally (gitignored); public clones without access gracefully fall back to built-in `SKILL_DEFAULTS` in `src/mz/cards.py`.

---

## 7. Documentation Index & License

- [AGENTS.md](./AGENTS.md) — AI coding assistant boundaries and verification gates
- [CONTRIBUTING.md](./CONTRIBUTING.md) — Branching, commit conventions, and enabling GitHub Actions CI
- [CHANGELOG.md](./CHANGELOG.md) — Release history and clean-room sanitization notes
- [00_docs/backend-api.md](./00_docs/backend-api.md) — Detailed REST API contract
- [00_docs/magpie_probe.md](./00_docs/magpie_probe.md) — Multimodal gateway protocol notes
- [00_docs/research/](./00_docs/research/01_film_theory_and_books.md) — Film theory distillation, Four-Lens card dictionary, and GitHub skills survey
- [skills.lock.json](./skills.lock.json) — Single-source lock manifest for 6 companion `mz-*` skills
- [scripts/sync_skills.py](./scripts/sync_skills.py) — Skill sync helper (`--source` / `MZ_SKILLS_DIR` / `--fetch-git`)

Licensed under the **[MIT License](./LICENSE)** (`© 2026 HeLilyian3126`). Bundled `Saira` font files are licensed under the [SIL Open Font License](./web/assets/fonts/Saira-OFL.txt).
