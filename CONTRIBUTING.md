# 贡献指南 (`CONTRIBUTING.md`)

欢迎一起完善 **明知分析台 (`mingzhi-director-lab`)**！为了保持代码简洁、前端零构建与零隐私泄密，提交代码前请先阅读以下约定。

---

## 一、开发分支与提交规范

1. **分支命名**：从最新 `main` 切出短生命周期分支：
   - 新能力：`feat/<简短主题>`（如 `feat/seedance-camera-bezier`）
   - 缺陷修复：`fix/<简短主题>`（如 `fix/contact-sheet-dpi`）
   - 文档与理论词典：`docs/<简短主题>`
   - 重构或测试补充：`refactor/<简短主题>` / `test/<简短主题>`
2. **提交信息（Conventional Commits）**：
   - 格式：`<type>(<scope>): <简明描述>`
   - 示例：`feat(compilers): add 9:16 safe-area check for E04 packaging`
   - 常用类型：`feat`、`fix`、`docs`、`refactor`、`test`、`chore`。

---

## 二、本地开发与测试环境

前置依赖：**Python 3.11+**、**FFmpeg / FFprobe**（已加入 `PATH`）、**Node.js 18+**（用于前端 ES Module 语法与离线包单测）。

```bash
git clone https://github.com/Helilyiaan3126/mingzhi-director-lab.git
cd mingzhi-director-lab

python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS / Linux:      source .venv/bin/activate

pip install -e ".[test]"
cp .env.example .env   # 按需修改模型网关地址与端口
```

---

## 三、提 PR 前的强制门禁

所有 PR 在推送前必须在本地全部通过以下检查：

1. **全套自动化单测全绿**（零真实媒体依赖，全部使用合成夹具）：
   ```bash
   pytest tests -q
   ```
2. **仓库脱敏与卫生检查零告警**：
   ```bash
   python scripts/check_hygiene.py --root .
   ```
3. **密钥扫描零发现**（推荐安装 `gitleaks`）：
   ```bash
   gitleaks detect --no-git --source . --redact
   ```
4. **Windows 一键离线体检**（可选）：
   ```powershell
   pwsh -NoProfile -ExecutionPolicy Bypass -File 04_scripts/health-check.ps1 -Offline
   ```

---

## 四、核心协作守则

- **零真实数据入库**：测试请使用 `Pillow` 生成合成静图或 `ffmpeg -f lavfi` 生成合成视频片段（参考 `tests/conftest.py`），绝不提交真实电影截图、客户商片或本地数据库。
- **前端零构建铁律**：`web/` 坚持纯原生 HTML + CSS + ES Module，避免引入重型构建链，并确保在 `RHODES`（暗色）与 `ENDFIELD`（浅色）双主题及 390px 窄屏下无横向溢出。
- **双语文档同步**：修改 CLI 参数、HTTP 接口、编译器选项或环境变量时，请同步更新 `README.md` 与 `README_EN.md`。

---

## 五、如何启用 GitHub Actions 云端 CI

本仓库默认提供云端 CI 模板 [`.github/ci.yml.example`](./.github/ci.yml.example)。当你的 Fork 或主仓账号具备 GitHub `workflow` 权限时，直接复制为 `.github/workflows/ci.yml` 并推送即可自动在每次 Push / PR 时跑通卫生扫描、FFmpeg 合成测试与全套 `pytest`：

```bash
mkdir -p .github/workflows
cp .github/ci.yml.example .github/workflows/ci.yml
```
