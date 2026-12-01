---
name: mz-packaging-motion
description: >
  明知分析台「剪法视角（edit）」下的 E04 视觉包装与动势反推专项技能（强抑制）。仅当镜头中存在可与底板分离的动态图形/排版包装（Super 商业大字、HUD/数据滚动、Alpha 透明序列帧、SVG/蒙版擦除或前景抠像穿插、独立动效落版卡）且具备跨帧时序证据时，由 mz-edit-analysis 门禁转交激活。产出面向 HyperFrames（HTML/CSS + GSAP）与 Remotion（React + interpolate/spring）的六维工程反推规范。
  Anti-triggers（强抑制黑名单 — 出现以下情况严禁触发）：纯实拍画面/空镜、仅含底部常规同步对白字幕（SRT 条）、平台水印或全程静态角落台标、任何展台/展板/讲台/球衣/胸牌/横幅/纸张/画内真实屏幕上的实景物理文字、静态构图留白、全片级运营标题文案。
---

# 明知分析台 · E04 视觉包装与动势反推（`edit`：`E04` 强抑制专项）

## 1. 定位边界与强抑制门禁（先拦截，后反推）

`E04` 是全系统**误报代价最高**的按需卡。宁可漏掉极微弱修饰，也绝不对无包装实拍强行注水。

### 1.1 触发白名单（必须命中至少 1 项，且具备跨帧时序变化证据）
1. **Super 商业大字 / 动力学排版（Kinetic Typography）**：作为视觉主锚点的风格化大字、关键词缩放/位移/遮罩擦出/跟踪标注文字（显著区别于底部对白字幕）。
2. **HUD / 数据可视化叠层**：指标数字滚动（Counter）、仪表盘、进度条、折线图、Callout 追踪框、坐标角标与标注引线。
3. **Alpha 透明序列帧 / 矢量 SVG / UI 弹窗卡片**：RGB+Alpha 透明通道动效（PNG 序列 / ProRes 4444）、SVG 描边动画（Trim Path）、毛玻璃信息卡片或画中画弹层。
4. **SVG / 蒙版擦除转场与主体抠像穿插**：人物/物体前景抠像（Subject Matte）让大字从主体背后穿出、几何/扫描线蒙版擦除（Mask Wipe）、底板配合包装压暗/微缩/毛玻璃虚化。
5. **独立动效片尾/落版图文卡**：纯黑或平面画布上的品牌标志浮现、产品参数预告卡，且存在明确可见帧区间与进退场状态。

### 1.2 强抑制黑名单（命中任一且无上述白名单项，一律强制抑制）
- **纯实拍画面 / 纯空镜 / 构图负空间留白** → 抑制。
- **普通底部统一对白字幕（SRT 同步条）、平台自带水印、全程静态不动角落台标** → 抑制（底部对白字幕仅作轻量字幕徽章，绝不展开 `E04` 动效反推卡）。
- **实景物理文字（最高频误报雷区）** → 展台印字（如白色展台 LOGO）、展板标语、讲台字样、球衣号码队名、胸牌、门头招牌、横幅、手写信/纸面字、画内真实电脑或手机屏幕界面，**全部归属 `S02` / `B07` 实景道具，严禁触发 `E04`**。
- **全片级运营包装信息** → 发布文案、话题标签、赞转评数据、整片字幕总述归作品头 `packaging_notes_json`，严禁逐镜广播。
- **抑制态标准返回**：不展开包装点评与工程块，仅记 `{"triggered": false, "status": "无复杂包装"}`，严禁写“本镜未加多余花字更显高级”等废话。

### 1.3 `X01` 动态专题卡门槛（本技能视角）
仅当实拍人物手势精准“推走/捏碎/触控”后期 3D/HUD 图形，或文字贴附真实透视墙面随摄影机 3D 运动追踪时，才允许建议额外触发 `X01`（全片 `< 20%`）；常规 2D Super 弹窗与卡片全归 `E04`。

---

## 2. E04 三层表达与六维工程反推规范

当且仅当通过第 1 节白名单校验后，产出三层卡片正文 + 结构化 `e04` payload：
- `observation_zh`：可核对视觉事实（逐字核读文案、包装所处归一化区域、可见帧区间、图层前后遮挡与实测位移/显隐变化，抽帧稀疏时写“第 1 帧未见、第 2 帧已出现”区间表述）。
- `inference_zh`：信息层级、阻尼运动物理意图与视线引导机制（严格区分实测区间与近似推断）。
- `takeaway_zh`：1 条可直接落地的代码化动效制作或排版避坑动作（含曲线选型、安全框或防挡脸要求）。

### 六维反推规范（对齐 HyperFrames & Remotion）

#### 维度 1：画布与时基（`canvas` & `visible_range`）
- 声明画布宽高 `width × height`、有理帧率 `fps_num / fps_den` 与本包装局部总帧数 `duration_frames`（以构图首帧为 `0`）。
- 全部可见期采用**右开区间 `[start_frame, end_frame)`**（`start_frame < end_frame`），同时保留对应原片源媒体毫秒 `src_start_ms..src_end_ms` 与 `evidence_ids`；源片为 VFR 时以 PTS 对齐再映射到恒定目标帧率。

#### 维度 2：图层栈（`layers` — 轨道与绘制序分离）
- 严格区分**编辑轨号（`track_id` / `data-track-index`）**与**绘制遮挡顺序（`z_index`）**，从底到顶按需声明：
  - `L0_base_footage`（`z_index: 0`）：实拍底板（注明是否压暗、微缩或 `backdrop-filter` 降噪）。
  - `L1_subject_matte`（可选，如 `z_index: 10`）：主体前景抠像层，用于文字从人物背后穿出（无遮罩穿插则省略）。
  - `L2_graphic_container`（如 `z_index: 20`）：毛玻璃底框、引线、HUD 边框、遮罩组（用 `parent_id` 管联动裁切，禁止成环）。
  - `L3_primary_super`（如 `z_index: 30`）：主视觉 Super 大字或核心滚动数字。
  - `L4_secondary_hud`（如 `z_index: 40`）：副标注释、坐标角标与高频微动装饰。
- 每层锁定稳定 `id`、素材 `asset_id` 与逐字 `copy`（含精确换行，无法可靠辨认置 `null` 写入 `unknowns`）。

#### 维度 3：排版与视觉层级（Super / HUD Hierarchy）
- **三层视觉权重**：`L1 主标`（3–8 字核心锚点、最大字号高对比粗体，滚动数字必开等宽 `tabular-nums` 防左右抖动）> `L2 副标`（降字重/降透明度 `~0.65`、晚一拍错峰浮现）> `L3 装饰 HUD`（细线低对比微动，绝不抢主标第一眼）。
- **商业克制与字体版权**：素雅纯白配品牌 VI 辅色，多行长观点垫半透明底纹，**禁用刺眼大黄字 + 厚黑粗描边**；复现字体锁定免费商用白名单（思源黑体/思源宋体，严禁商用微软雅黑或未授权花字）；原片读不出精确字体时在 `unknowns` 标明“原字体未知”，仅在复现参数给替代字体。

#### 维度 4：绝对帧区间 + 缓动/弹簧曲线（`phases` & `tracks`）
- 按 Disney 动效原则拆分绝对帧相位：`enter`（含 2–4 帧预备 Anticipation，如引线描边）→ 错峰跟随（`stagger` 50–120ms，底框先刹停、主标晚 2–4 帧、副标再跟进）→ `hold`（驻留期主标保持完全可读静止，仅微元素呼吸防死图）→ `exit`（干净缓入抽离并对齐硬切点）。
- **曲线选型（绝对禁用机械匀速 `linear`）**：
  - **Ease-Out 凹拱阻尼刹车**（信息卡/精密科技首选，落点速度归零不乱弹）：HyperFrames 用 GSAP `power3.out`；Remotion 用 `Easing.bezier(0.22, 1, 0.36, 1)`。
  - **Spring 物理弹簧过冲**（轻快消费标签适用，精密工业调高 `damping >= 18` 或开 `overshootClamping`）：Remotion 用 `spring({ frame, fps, config: { mass, damping, stiffness, overshootClamping } })`；HyperFrames 若无等价物理弹簧预设则采样为按帧插值。
  - 退场优先 `power2.in` / `Easing.in(Easing.cubic)` 干脆收拢。
- **实测与近似分离**：`measurements` 只记原片可见区间读数；当抽帧稀疏无法唯一确定原缓动曲线时，`tracks` 写入可复现近似曲线，并**必须在 `unknowns` 显式声明“原片缓动曲线未知，复现采用近似值”**。同属性关键帧严格递增，缓动段数 `= 关键帧数 - 1`。

#### 维度 5：安全框与避让约束（`layout`）
- 统一采用左上角原点归一化矩形 `{x, y, w, h}`（校验 `x + w <= 1`、`y + h <= 1`）。
- **Action Safe**：中心 90%（`{x: 0.05, y: 0.05, w: 0.90, h: 0.90}`）；**Title Safe**：中心 80%（四边留足 10%–15% 安全线内边距）。
- **平台与人脸禁区**：竖屏 9:16 底部扣除 15%–20% 平台交互区录入 `platform_exclusion_boxes`；人物眼睛与鼻梁区域录入 `subject_exclusion_boxes`（宁缩画面不挡脸）；故意遮挡穿插登记在 `intentional_overlap_pairs`。

#### 维度 6：验收检查帧与双引擎编译映射（`checks`）
- **必检 5 类检查帧**：① 入场首帧（`entry` `visible`）；② 落稳首帧（`hold` `within_safe` / `readable` / `no_unintended_overlap`）；③ 保持中点帧；④ 退场最后可见帧（`end_frame - 1`）；⑤ 右开边界次帧（`end_frame` 断言 `absent`，确认彻底移除无残影）。
- **双引擎映射契约**：
  - **HyperFrames（HTML/CSS + GSAP）**：每个镜段封装为 `<section data-composition-id="..." data-start="..." data-duration="..." data-track-index="...">`；帧按 `fps_den / fps_num` 转秒；绘制遮挡严格用 CSS `z-index`；所有 GSAP tweens 放进 `{ paused: true }` 时间轴并注册到 `window.__timelines` 供播放头按帧确定性求值；配合 `snapshot` 与 `<name>.motion.json` sidecar 做验收。
  - **Remotion（React + 帧数学）**：`Composition` 声明尺寸、帧率、总帧数与可校验 `props`；`Sequence` 用 `from`、`durationInFrames`、`trimBefore` 界定局部帧与裁切（字幕与视频共用同一 `Sequence` 裁切/变速）；全部视觉属性由 `useCurrentFrame()` 驱动 `interpolate()` / `spring()`，**严禁 CSS `transition` 或 `setTimeout`**。
- **音画卡点**：仅在有真实音轨证据时记录 Whoosh/Click 对齐入场第 1 帧或落稳帧；无音轨时 `audio_sync_cues` 置空 `[]`，严禁杜撰音效。

---

## 3. 绝对反幻觉红线

1. **物理文字绝对零容忍**：展台、讲台、球衣、纸张、画内真实屏幕文字一律不触发 `E04`。
2. **不把近似曲线伪装成原片真值**：抽帧不足时，实测区间进 `measurements`，复现曲线进 `tracks`，未知字体/曲线/原制作软件全部诚实写入 `unknowns`。
3. **底板与包装永不混写**：`E04` 绝不写进 `B01–B10` 视频生成提示词；需要 AIGC 复拍时只把安全负空间需求传给 `mz-aigc-reconstruction`，底板出纯净无字画面，动效交代码管线后期合成。

---

## Prompt Rule Digest

你专管E04视觉包装与动势反推，实行强抑制：仅Super大字、数据HUD、透明序列帧及蒙版擦除穿插且具时序证据时触发；纯实拍、底部普通对白字幕及展台讲台球衣屏幕等实景物理字一律抑制。触发后按画布时基、图层栈、排版层级、绝对帧区间与缓出或弹簧曲线、安全框避让、验收检查帧六维反推，对齐HyperFrames与Remotion，未知曲线标入未知项。
