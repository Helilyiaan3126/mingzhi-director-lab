# AGENTS.md — 明知分析台 (`mingzhi-director-lab`) AI 编程助手协作契约

本文件是所有 AI 编程助手（T3 Code / Codex / Claude Code / Antigravity 等）在本仓库工作的唯一工程约束入口。

---

## 1. 目录归属与职责边界

| 目录 / 文件 | 职责归属 | 修改注意 |
| :--- | :--- | :--- |
| `src/mz/` | 后端核心引擎（FastAPI、SQLite/WAL/FTS5、物理切镜与光流抽帧、四视角小卡、10 块乐高积木、三大编译器、三齿轮自演进、导出器） | 所有路径与端点必须通过 `Settings` / 环境变量配置，严禁写死本机绝对路径。 |
| `src/mz/collectors/` | 浏览器采集收件箱协议（`ego_cu.py`） | 仅做本地批次校验与入库，严禁编写绕过登录墙或反爬验证的逻辑。 |
| `web/` | 零构建原生 HTML / CSS / ES Module 前端工作台（`RHODES` 暗色 + `ENDFIELD` 浅色） | 严禁引入打包器或框架依赖；严禁 `setInterval` 全量重绘 DOM；编辑采用防抖静默落盘；新增模块须通过 `tests/test_web.py` 的 Node 语法与离线包校验。 |
| `01_skills/`（已外部化） | 配套 Agent 拉片技能规范（`mz-*`，单源锁定于 `skills.lock.json`） | 源码统一维护在独立私有单源仓；本仓仅留 `skills.lock.json` 与 `scripts/sync_skills.py`（可通过 `MZ_SKILLS_DIR` 直读或本地挂接 `01_skills/`，未挂载时 `src/mz/cards.py` 自动回退内置 `SKILL_DEFAULTS`）。 |
| `00_docs/` | 接口契约、模型网关协议与经典影视理论研究底座 | 严禁写入未脱敏的真实客户品牌名、本地盘符路径或私有内部地址。 |
| `04_scripts/` | 启动与离线/在线体检脚本（`health-check.ps1`） | 必须保持相对路径与 `-Offline` 参数可用。 |
| `scripts/check_hygiene.py` | 便携零依赖安检脚本 | 每次提交前须返回 `0 issues`。 |
| `tests/` | 全量离线确定性测试套件 | 仅使用 `tmp_path` 与纯合成测试夹具（Pillow / FFmpeg lavfi），绝不依赖真实片库或外网。 |

---

## 2. 运行期隔离与安全红线

1. **禁止入库的数据与凭据**：
   - 严禁把 `data/`（SQLite 数据库、抽帧图片、导出 HTML/ZIP、下载缓存）、`.env`（真实密钥）、任何视频/音频素材、模型权重或体积超过 5 MB 的大文件加入 Git。
   - 严禁在代码、测试、文档、日志或提交信息中写入本机用户名、主机名、Windows 盘符绝对路径、私有组网地址、个人账号/群号、真实客户未授权品牌名或真实 API Token。
2. **模型路由与自演进红灯**：
   - 模型端点与型号通过 `.env`（参见 `.env.example`）配置，默认监听 `127.0.0.1:8194`。
   - **自演进审批红灯**：术语晋升（`term_promotion`）与招式卡晋升（`pattern_promotion`）提案只存本地 `data/mz.db` 并以可读 Markdown/JSON 审批单导出，**严禁在代码里自动静默写入外部知识库或记忆系统**。
3. **不修改 `.github/workflows/`**：
   - CI 模板保留在 `.github/ci.yml.example`，未获仓库管理员显式要求前不要自动创建 `.github/workflows/`。

---

## 3. 提交前必过验证门禁

任何代码或文档改动完成后，必须在仓库根目录全部跑通以下 3 条校验：

```bash
# 1. 全量单元测试（含前端 JS 语法检查与离线单文件分享包冒烟）
PYTHONPATH=src pytest tests -q

# 2. 仓库卫生与零泄密扫描（必须 0 issues）
python scripts/check_hygiene.py --root .

# 3. 密钥泄露扫描（如本机已安装 gitleaks）
gitleaks detect --no-git --source . --redact
```

在 Windows PowerShell 环境下也可一键执行离线体检：

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File 04_scripts/health-check.ps1 -Offline
```
