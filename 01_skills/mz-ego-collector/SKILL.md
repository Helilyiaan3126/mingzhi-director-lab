---
name: mz-ego-collector
description: 用 ego-browser 从抖音、小红书或哔哩哔哩采集拉片参考静帧与视频，整理为明知分析台的收件箱批次，再校验并导入。
---

# 明知分析台参考素材采集

1. 在项目根目录 `<REPO_ROOT>` 工作。先读 `~/.agents/skills/ego-browser/SKILL.md`，运行 `ego-browser skill`。为本次采集选一个批次 ID，例如 `bilibili-window-light-01`，在保存素材前创建 `data/inbox/<batch_id>/`。
2. 每轮把完整脚本写成 UTF-8 `.mjs`。首轮通过 `const task = await taskSpace("明知分析台 · 窗边侧光");` 创建空间，打印 `task.spaceId`。之后用同一 ID 和页面标签继续。PowerShell 下执行脚本的方式如下（将 `<REPO_ROOT>` 替换为本机仓库路径）。

   ```powershell
   ego-browser nodejs -e "await import('file:///<REPO_ROOT>/data/tmp/mz-collect.mjs')"
   ```

3. 在抖音、小红书或哔哩哔哩的网页搜索框输入主题词。用 `page.snapshot()` 找搜索结果和作品详情的可见控件，打开符合本次拉片目标的作品。记下详情页 URL、作者、标题、文案、标签与页面可见的互动数据。
4. **出现二维码登录、滑块、CAPTCHA 或其他反机器人验证时，立即停止页面操作。** 调用 `await task.handOff()`，请用户在可见浏览器窗口亲自完成。交接期间保留页面，等待用户确认后用 `takeOverTaskSpace(spaceId)` 取回同一工作空间并复查页面。严禁绕过登录墙或验证。
5. 静帧将播放器停在需要的位置，通过 `page.screenshot({ path: 绝对路径 })` 写入 `.png`。视频仅使用平台提供且有权使用的下载入口。在点击前注册 `page.waitForEvent("download")`，下载完成后用 `download.saveAs(绝对路径)` 保存到批次目录。没有可用下载入口时，保存允许采集的静帧和详情页链接。为每个文件记录对应作品。
6. 核对已存文件后，在最后一个脚本中收尾。这里的 `7` 替换为本次 `spaceId`。

   ```js
   const task = await taskSpace(7);
   try {
     console.log({ spaceId: task.spaceId, status: "素材已保存" });
   } finally {
     await task.finish({ keep: [] });
   }
   ```

## 生成批次文件

在项目内运行下方 Python 片段。为每个实际文件添一条 `CollectionItem`，填写可见字段。`track` 取 1 或 2，`metrics` 可记录点赞、收藏等平台显示的值。下面假设 `frame-01.png` 已保存到同名批次目录。

```python
from pathlib import Path
from mz.collectors.ego_cu import CollectionItem, CollectionManifest, stage_inbox_batch

batch = CollectionManifest(
    batch_id="bilibili-window-light-01",
    query="窗边侧光 构图",
    platform="bilibili",
    items=[CollectionItem(
        filename="frame-01.png",
        source_url="<作品详情 URL>",
        platform="bilibili",
        author="<作者>",
        title="<作品标题>",
        track=1,
    )],
)
stage_inbox_batch(Path("data/inbox"), batch, copy_files=False)
```

`stage_inbox_batch` 写出 `manifest.json` 和供入库读取的 `metadata.json`。素材在待整理目录时，可传入 `{文件名: 源路径}` 让函数将它们复制进批次。

## 校验并导入

在项目根目录执行以下命令。校验返回 0 后再执行导入。单批操作保留 `--dir`，汇总校验或导入整个收件箱时省略 `--dir`。

```powershell
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
$mzBatchDir = 'data/inbox/bilibili-window-light-01'
& '.\.venv\Scripts\python.exe' -m mz.cli validate-inbox --dir $mzBatchDir
if ($LASTEXITCODE -eq 0) {
    & '.\.venv\Scripts\python.exe' -m mz.cli scan-inbox --dir $mzBatchDir
}
```

查看 JSON 中的任务状态。仅做物理分析时给 `scan-inbox` 加 `--physical-only`。重复扫描会跳过已登记的素材路径。
