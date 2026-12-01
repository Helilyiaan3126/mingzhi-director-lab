## 变更摘要

- **关联需求 / Issue**：
- **核心改动**：
  - [ ] 后端引擎（`src/mz/`）
  - [ ] 前端导演工作台（`web/`）
  - [ ] 配套拉片技能清单 / 文档（`skills.lock.json` / `scripts/sync_skills.py` / `00_docs/` / `README*.md`）
  - [ ] 运维脚本与测试（`04_scripts/` / `tests/`）

## 为什么做这个改动

<!-- 说明解决的真实痛点、复现步骤或设计权衡 -->

## 合并前自检清单（必填）

- [ ] 单元测试全部通过：`pytest tests -q`
- [ ] 前端 JS 模块语法与离线契约通过（`tests/test_web.py` 已覆盖）
- [ ] 脱敏与文件卫生扫描零告警：`python scripts/check_hygiene.py --root .`
- [ ] 密钥泄露检测零发现：`gitleaks detect --no-git --source . --redact`
- [ ] 未引入真实片库/媒体素材、本地绝对路径、私有网关密钥或超过 5 MB 的大文件
- [ ] 如涉及接口、CLI、编译器或配置变更，已同步更新 `README.md` 与 `README_EN.md`

## 验证输出（粘贴关键日志）

```text
# 粘贴 pytest 与 check_hygiene.py 摘要结果
```
