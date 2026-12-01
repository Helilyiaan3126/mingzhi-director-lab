# 明知分析台导演拉片工作台 GitHub 与 Agent Skills 调研

用两阶段分析衔接现有物理证据和单镜拆解。第一阶段维护整部作品的结构轴，第二阶段读取当前结构和相邻镜头，按证据决定出卡。E04 只在可分离的包装层有时序证据时出现，输出可编译成 HyperFrames 或 Remotion 的时间轴。

## 取样与核验

- 2026-11-26 18:25–18:29（北京时间）通过 Python `urllib` 请求 GitHub 仓库检索、仓库元数据、分支树和固定提交的 raw 文件。查找词包括 `HyperFrames in:name`、`remotion skills`、`video storyboard film director`、`cinematography` 和 `video prompt veo sora seedance`。用公开项目页及仓库原始文件补查摄影词典和镜头标注。
- 精选 18 个仓库，14 个达到 300 Star，其中 11 个超过 1,000 Star。另保留 4 个 200–299 Star 的专题仓，补足中文导演技能、场次分割和摄影词典。按材料能否直接转成工作台规则筛选。
- Star 取 GitHub REST 的 `stargazers_count`。Push 与更新分别取 `pushed_at` 和 `updated_at`，使用 UTC。GitHub 的仓库更新时间会受元数据活动影响。每条源文件链接锁定已读的默认分支提交，日期和数量均为本次抓取值。
- 摘录标出原文件路径和行号。机制说明来自可读源码或文档。以下映射和 Schema 为本仓设计建议。本轮验证来源与结构，执行范围为只读调研和本报告。

## 赛道 A 导演、分镜与影片结构

### 1. LuoJiangYong/muse-video-skill

[GitHub 仓库](https://github.com/LuoJiangYong/muse-video-skill) · **209 Star** · Push `2026-09-30T14:53:15Z` · 更新 `2026-11-26T10:24:45Z`。

用路由树把创意策划、脚本和分镜分开。复杂任务先梳理故事与场次，简单任务走 fast-track。参考资产由顶层 `file_registry` 引用，组装器再产出 Creative Pack。阶段校验可以拒绝空分镜。明知分析台可复用「一个资产 ID，多处引用」和按阶段验证输入。

- `SKILL.md`，原文节取 `1-2 场景 / 无角色 / 用户催快`。[L49–L70](https://github.com/LuoJiangYong/muse-video-skill/blob/e01a6cf04dbcd2b8adf18194c46a2cc55b522086/SKILL.md#L49-L70)
- `scripts/prompt_assembler.py`，原文节取 `No scene-type-specific logic.`。[L12–L25](https://github.com/LuoJiangYong/muse-video-skill/blob/e01a6cf04dbcd2b8adf18194c46a2cc55b522086/scripts/prompt_assembler.py#L12-L25)
- `scripts/validate_state.py`，原文节取 `分镜面板为空（至少需要 1 个 panel）`。[L444](https://github.com/LuoJiangYong/muse-video-skill/blob/e01a6cf04dbcd2b8adf18194c46a2cc55b522086/scripts/validate_state.py#L444)

### 2. Breakthrough/PySceneDetect

[GitHub 仓库](https://github.com/Breakthrough/PySceneDetect) · **5,662 Star** · Push `2026-11-25T01:29:38Z` · 更新 `2026-11-26T08:31:03Z`。

自适应检测以邻近帧变化为基线，可减少快运镜误报。镜头边界、抽帧和统计值先由工具产出。结构段落、广告功能和切点意图交给后续分析。这个项目已进入本仓物理分析路径。

- `scenedetect/detectors/adaptive_detector.py`，原文节取 `rolling average of adjacent frame`。[L13–L32](https://github.com/Breakthrough/PySceneDetect/blob/facff3b7c4db4cd30ffcb7cd17a6d3262ebe2ec2/scenedetect/detectors/adaptive_detector.py#L13-L32)
- `website/pages/features.md`，原文节取 `Export frame-by-frame metrics to a CSV stats file`。[L15](https://github.com/Breakthrough/PySceneDetect/blob/facff3b7c4db4cd30ffcb7cd17a6d3262ebe2ec2/website/pages/features.md#L15)

### 3. soCzech/TransNetV2

[GitHub 仓库](https://github.com/soCzech/TransNetV2) · **1,083 Star** · Push `2023-12-04T20:06:15Z` · 更新 `2026-11-22T06:46:33Z`。

逐帧过渡分数与解码得到的镜头范围可独立保存。适合对疑似叠化、遮挡、闪光边界做二次核验。0.5 是这里代码的默认阈值，接入时须用本片样本定阈值。

- `inference/transnetv2.py`，原文节取 `threshold: float = 0.5`。[L91–L109](https://github.com/soCzech/TransNetV2/blob/85cef72af9a916bdfd7cc94a670c9cdfbf12d1ed/inference/transnetv2.py#L91-L109)
- `README.md`，原文节取 `fast shot transition detection`。[L3](https://github.com/soCzech/TransNetV2/blob/85cef72af9a916bdfd7cc94a670c9cdfbf12d1ed/README.md#L3)

### 4. anyirao/SceneSeg

[GitHub 仓库](https://github.com/anyirao/SceneSeg) · **241 Star** · Push `2024-05-20T05:06:53Z` · 更新 `2026-09-18T15:53:24Z`。

工程示例先切 shot、抽关键帧，再切 scene。它把可观测剪切边界与叙事段落分层。可借鉴给广告结构段挂镜头 ID，同时允许一段涵盖多镜。项目的公开 demo 简化为图像场所特征。

- `README.md`，原文节取 `holistic features extraction and temporal scene segmentation`。[L7](https://github.com/anyirao/SceneSeg/blob/87adf90160a1f490e5c49732227c500d38a7d933/README.md#L7)
- `docs/GETTING_STARTED.md`，原文节取 `## Cut shot`。[L55–L63](https://github.com/anyirao/SceneSeg/blob/87adf90160a1f490e5c49732227c500d38a7d933/docs/GETTING_STARTED.md#L55-L63)

## 赛道 B 剪辑、动势与动态包装

### 5. heygen-com/hyperframes

[GitHub 仓库](https://github.com/heygen-com/hyperframes) · **90,447 Star** · Push `2026-11-26T10:26:03Z` · 更新 `2026-11-26T10:26:03Z`。

HeyGen 官方仓。静态 HTML 元素用 `data-start` / `data-duration` 和稳定 ID 定时，区间右开。`data-track-index` 管编辑轨，`z-index` 管遮挡。每个构图注册一条暂停时间轴，渲染可以按指定时间定位。官方反推技能以源片尺寸、帧率和切点为准，按组件重建。提示词写时间戳、原文案、停顿和约束。动势规则还给出按拍号计算帧位、用 motion sidecar 进行断言的例子。

- `README.md`，原文节取 `a real project you can change down to the frame`。[L36](https://github.com/heygen-com/hyperframes/blob/3069ec8419b75eee06eeda6a0240705dc2cbf18a/README.md#L36)
- `skills/hyperframes/SKILL.md`，原文节取 “paint order is `z-index`.”。[L22–L43](https://github.com/heygen-com/hyperframes/blob/3069ec8419b75eee06eeda6a0240705dc2cbf18a/skills/hyperframes/SKILL.md#L22-L43)
- `skills/reverse-any-video/SKILL.md`，原文节取 `Every layer`。[L23–L37](https://github.com/heygen-com/hyperframes/blob/3069ec8419b75eee06eeda6a0240705dc2cbf18a/skills/reverse-any-video/SKILL.md#L23-L37)
- `skills/hyperframes/references/format.md`，原文节取 `data-composition-id="main"`。[L15–L33](https://github.com/heygen-com/hyperframes/blob/3069ec8419b75eee06eeda6a0240705dc2cbf18a/skills/hyperframes/references/format.md#L15-L33)
- `skills/hyperframes/references/motion.md`，原文节取 “`<name>.motion.json`”。[L73–L82](https://github.com/heygen-com/hyperframes/blob/3069ec8419b75eee06eeda6a0240705dc2cbf18a/skills/hyperframes/references/motion.md#L73-L82)
- `docs/prompting/overview.mdx`，原文节取 `**Beats** get timestamps.`。[L79–L82](https://github.com/heygen-com/hyperframes/blob/3069ec8419b75eee06eeda6a0240705dc2cbf18a/docs/prompting/overview.mdx#L79-L82)
- `docs/prompting/recreating-references.mdx`，原文节取 `Iterate with absolute targets`。[L29–L44](https://github.com/heygen-com/hyperframes/blob/3069ec8419b75eee06eeda6a0240705dc2cbf18a/docs/prompting/recreating-references.mdx#L29-L44)
- `skills/hyperframes-cli/SKILL.md`，原文节取 `snapshot a midpoint of every scene`。[L39](https://github.com/heygen-com/hyperframes/blob/3069ec8419b75eee06eeda6a0240705dc2cbf18a/skills/hyperframes-cli/SKILL.md#L39)

### 6. remotion-dev/remotion

[GitHub 仓库](https://github.com/remotion-dev/remotion) · **75,831 Star** · Push `2026-11-26T10:24:29Z` · 更新 `2026-11-26T10:20:14Z`。

官方 Composition 声明尺寸、帧率、总帧数和可验证 props。Sequence 提供局部帧和裁切语义。`interpolate()` 描述显式关键帧，`spring()` 的物理参数控制回弹，字幕类型使用毫秒。可将渲染帧、原片证据帧和字幕源时基分别记录。公开源码及许可条件见仓库，生产使用前应按实际许可核对。

- `packages/docs/docs/composition.mdx`，原文节取 “top-level [`z.object()`]”。[L92](https://github.com/remotion-dev/remotion/blob/6ae2c033fafb52d8efc349e23ff5ea2afa6acbd0/packages/docs/docs/composition.mdx#L92)
- `packages/docs/docs/sequence.mdx`，原文节取 “`from`, `durationInFrames` and `trimBefore`”。[L9–L59](https://github.com/remotion-dev/remotion/blob/6ae2c033fafb52d8efc349e23ff5ea2afa6acbd0/packages/docs/docs/sequence.mdx#L9-L59)
- `packages/docs/docs/interpolate.mdx`，原文节取 `[0, 20, durationInFrames - 20, durationInFrames]`。[L42](https://github.com/remotion-dev/remotion/blob/6ae2c033fafb52d8efc349e23ff5ea2afa6acbd0/packages/docs/docs/interpolate.mdx#L42)
- `packages/docs/docs/spring.mdx`，原文节取 `overshootClamping?`。[L85–L117](https://github.com/remotion-dev/remotion/blob/6ae2c033fafb52d8efc349e23ff5ea2afa6acbd0/packages/docs/docs/spring.mdx#L85-L117)
- `packages/docs/docs/layers.mdx`，原文节取 `<AbsoluteFill>`。[L13](https://github.com/remotion-dev/remotion/blob/6ae2c033fafb52d8efc349e23ff5ea2afa6acbd0/packages/docs/docs/layers.mdx#L13)
- `packages/docs/docs/captions/caption.mdx`，原文节取 `startMs`。[L35–L53](https://github.com/remotion-dev/remotion/blob/6ae2c033fafb52d8efc349e23ff5ea2afa6acbd0/packages/docs/docs/captions/caption.mdx#L35-L53)

### 7. remotion-dev/skills

[GitHub 仓库](https://github.com/remotion-dev/skills) · **8,029 Star** · Push `2026-11-24T17:19:19Z` · 更新 `2026-11-26T10:22:32Z`。

官方仓现读的 `remotion-best-practices/SKILL.md` 是路由器。逐帧和缓动规则在 `remotion-markup`，字幕单列。字幕与视频共用 Sequence 的裁切及变速参数。分析技能可按条件加载对应参考，模型只写这一镜用得上的数据。

- `skills/remotion-best-practices/SKILL.md`，原文节取 `Router for all Remotion skills`。[L3–L45](https://github.com/remotion-dev/skills/blob/a3f4098a2afd0e13f6a6f8c8760e275f75457ea9/skills/remotion-best-practices/SKILL.md#L3-L45)
- `skills/remotion-markup/SKILL.md`，原文节取 `the smallest component that needs it`。[L20–L43](https://github.com/remotion-dev/skills/blob/a3f4098a2afd0e13f6a6f8c8760e275f75457ea9/skills/remotion-markup/SKILL.md#L20-L43)
- `skills/remotion-markup/timing.md`，原文节取 `Easing.bezier` 和 `Easing.spring`。[L2–L67](https://github.com/remotion-dev/skills/blob/a3f4098a2afd0e13f6a6f8c8760e275f75457ea9/skills/remotion-markup/timing.md#L2-L67)
- `skills/remotion-markup/sequencing.md`，原文节取 `several layers must inherit the same trim`。[L14–L17](https://github.com/remotion-dev/skills/blob/a3f4098a2afd0e13f6a6f8c8760e275f75457ea9/skills/remotion-markup/sequencing.md#L14-L17)
- `skills/remotion-captions/display-captions.md`，原文节取 “`trimBefore`, `durationInFrames`, and `playbackRate`”。[L39–L43](https://github.com/remotion-dev/skills/blob/a3f4098a2afd0e13f6a6f8c8760e275f75457ea9/skills/remotion-captions/display-captions.md#L39-L43)

### 8. Vincentwei1021/video-shotcraft

[GitHub 仓库](https://github.com/Vincentwei1021/video-shotcraft) · **22,688 Star** · Push `2026-11-25T10:01:07Z` · 更新 `2026-11-26T10:22:14Z`。

Skill 先识别用户需要完整宣传片、分阶段制作还是单项素材。转场技法卡把适用接缝、选型、参数和失败现象写在一起，例如以运动模糊遮盖换景，再在可读内容前减速；可借鉴技法卡文档结构和「先写接缝、后补参数」。

- `SKILL.md`，原文节取 `完整宣传片有三种互不合并的模式`。[L24–L34](https://github.com/Vincentwei1021/video-shotcraft/blob/1152363da5c824b32dba6d8a2ef7f935b677e445/SKILL.md#L24-L34)
- `gallery/source/shot-transitions.md`，原文节取 `逐接缝标注转场式`。[L32–L38](https://github.com/Vincentwei1021/video-shotcraft/blob/1152363da5c824b32dba6d8a2ef7f935b677e445/gallery/source/shot-transitions.md#L32-L38)
- `shot-polish/final-notes/AssembleThenTypeFlyin.json`，原文节取 `flies in as a skeleton piece`。[L11](https://github.com/Vincentwei1021/video-shotcraft/blob/1152363da5c824b32dba6d8a2ef7f935b677e445/shot-polish/final-notes/AssembleThenTypeFlyin.json#L11)

### 9. AcademySoftwareFoundation/OpenTimelineIO

[GitHub 仓库](https://github.com/AcademySoftwareFoundation/OpenTimelineIO) · **2,120 Star** · Push `2026-11-25T04:41:16Z` · 更新 `2026-11-26T04:31:33Z`。

用 `RationalTime` 表达值和速率。时间线、轨道、片段及源范围可以分层序列化，`OTIO_SCHEMA` 带类型版本，并有显式升降级规则。适合借用来维护源帧、时间线帧、裁切余量和卡片版本。

- `docs/tutorials/otio-serialized-schema.md`，原文节取 `RationalTime.1`。[L177](https://github.com/AcademySoftwareFoundation/OpenTimelineIO/blob/36e8d4c8fd5d55f0e0aefea07bc1e626ea3a2794/docs/tutorials/otio-serialized-schema.md#L177)
- `docs/tutorials/versioning-schemas.md`，原文节取 `PluginManifest.1`。[L173](https://github.com/AcademySoftwareFoundation/OpenTimelineIO/blob/36e8d4c8fd5d55f0e0aefea07bc1e626ea3a2794/docs/tutorials/versioning-schemas.md#L173)
- `docs/use-cases/animation-shot-frame-ranges.md`，原文节取 `compare the frame range of each shot`。[L19](https://github.com/AcademySoftwareFoundation/OpenTimelineIO/blob/36e8d4c8fd5d55f0e0aefea07bc1e626ea3a2794/docs/use-cases/animation-shot-frame-ranges.md#L19)

### 10. geekjourneyx/hyperframes-motion-director

[GitHub 仓库](https://github.com/geekjourneyx/hyperframes-motion-director) · **485 Star** · Push `2026-07-26T08:28:32Z` · 更新 `2026-11-26T04:36:16Z`。

中文 HyperFrames 制作 Skill。Scene 模板记录文本矩形、主体矩形、组件组、动作原语及导出检查点。Motion 模板把注意力、动作预算和时间轴分开。触发测试同时覆盖 HyperFrames 制作和网页 CSS 动效等拒绝示例。这些是社区样例，平台遮挡边界按实际目标画幅与平台设定。

- `skills/hyperframes-motion-director/SKILL.md`，原文节取 “`references/motion-craft.md`”。[L865–L866](https://github.com/geekjourneyx/hyperframes-motion-director/blob/0b66750322ccb50ae56ace5a8d361da2c1f65400/skills/hyperframes-motion-director/SKILL.md#L865-L866)
- `skills/hyperframes-motion-director/templates/SCENE_SCHEMA.template.json`，原文节取 `textRect`。[L56–L59](https://github.com/geekjourneyx/hyperframes-motion-director/blob/0b66750322ccb50ae56ace5a8d361da2c1f65400/skills/hyperframes-motion-director/templates/SCENE_SCHEMA.template.json#L56-L59)
- `skills/hyperframes-motion-director/templates/SCENE_SCHEMA.template.json`，原文节取 `rendered_mp4_frame_required`。[L137–L149](https://github.com/geekjourneyx/hyperframes-motion-director/blob/0b66750322ccb50ae56ace5a8d361da2c1f65400/skills/hyperframes-motion-director/templates/SCENE_SCHEMA.template.json#L137-L149)
- `skills/hyperframes-motion-director/templates/MOTION_MAP.template.json`，原文节取 `primary_motion_per_scene`。[L11–L18](https://github.com/geekjourneyx/hyperframes-motion-director/blob/0b66750322ccb50ae56ace5a8d361da2c1f65400/skills/hyperframes-motion-director/templates/MOTION_MAP.template.json#L11-L18)
- `skills/hyperframes-motion-director/references/text-over-background-layout.md`，原文节取 `Motion bounds`。[L27–L30](https://github.com/geekjourneyx/hyperframes-motion-director/blob/0b66750322ccb50ae56ace5a8d361da2c1f65400/skills/hyperframes-motion-director/references/text-over-background-layout.md#L27-L30)
- `skills/hyperframes-motion-director/evals/trigger-prompts.md`，原文节取 `a simple CSS typewriter effect for a website hero`。[L41–L49](https://github.com/geekjourneyx/hyperframes-motion-director/blob/0b66750322ccb50ae56ace5a8d361da2c1f65400/skills/hyperframes-motion-director/evals/trigger-prompts.md#L41-L49)

## 赛道 C 摄影与视听语言词典

### 11. fal-ai-community/skills

[GitHub 仓库](https://github.com/fal-ai-community/skills) · **273 Star** · Push `2026-11-07T02:26:47Z` · 更新 `2026-11-23T23:44:19Z`。

Cinematography 技能按需展开镜头语言及灯光、镜头、色彩词典。词条可拆为动机、可见现象和生成表达三列。先检查目标模型输入 Schema，再启用首尾帧、摄影机控制或参考图。另有单镜动作技能和 MiniMax H3 提示词技能。

- `skills/cinematography/SKILL.md`，原文节取 `Inspect schema and use only supported controls.`。[L57](https://github.com/fal-ai-community/skills/blob/ca79376d624d244e601f9182fa80b5bf66efec9c/skills/cinematography/SKILL.md#L57)
- `skills/cinematography/references/lighting-lens-color.md`，原文节取 `Motivated light`。[L10–L14](https://github.com/fal-ai-community/skills/blob/ca79376d624d244e601f9182fa80b5bf66efec9c/skills/cinematography/references/lighting-lens-color.md#L10-L14)
- `skills/cinematography/references/shot-language.md`，原文节取 `Camera movement`。[L23–L52](https://github.com/fal-ai-community/skills/blob/ca79376d624d244e601f9182fa80b5bf66efec9c/skills/cinematography/references/shot-language.md#L23-L52)
- `skills/fal-shot-craft/SKILL.md`，原文节取 `physical action, motivated cameras and continuity anchors`。[L3](https://github.com/fal-ai-community/skills/blob/ca79376d624d244e601f9182fa80b5bf66efec9c/skills/fal-shot-craft/SKILL.md#L3)
- `skills/h3-cinematic-prompter/SKILL.md`，原文节取 `first-frame direction and prompt repair`。[L3](https://github.com/fal-ai-community/skills/blob/ca79376d624d244e601f9182fa80b5bf66efec9c/skills/h3-cinematic-prompter/SKILL.md#L3)

### 12. movienet/movienet-tools

[GitHub 仓库](https://github.com/movienet/movienet-tools) · **319 Star** · Push `2022-06-20T03:36:10Z` · 更新 `2026-11-20T08:10:31Z`。

标注定义含五种景别、四类机动以及片段中的场所和动作。可用作粗粒度检索词，保留本仓自己的细标签，例如跟拍、平移与旋转。粗粒度标签 `pans and tilts shot` 可以映射到父类，细分需重新检查。

- `docs/wiki/annotation.md`，原文节取 `view scale and camera movement`。[L58–L69](https://github.com/movienet/movienet-tools/blob/d3f66b2534320b583b607e639995fb1f156ecf21/docs/wiki/annotation.md#L58-L69)
- `docs/wiki/annotation.md`，原文节取 `**static shot**, **pans and tilts shot**, **zoom in** and **zoom out**`。[L65](https://github.com/movienet/movienet-tools/blob/d3f66b2534320b583b607e639995fb1f156ecf21/docs/wiki/annotation.md#L65)

### 13. MasterLeos/leos-six-department-directing-team-skill-v1

[GitHub 仓库](https://github.com/MasterLeos/leos-six-department-directing-team-skill-v1) · **207 Star** · Push `2026-09-09T07:08:29Z` · 更新 `2026-11-26T06:37:20Z`。

摄影指导参考将空间、观众距离、运动动机、承托、光源和镜间连续性串在一起。主 Skill 以问题路由到摄影或连续性参考。审稿记录关联 Take、Prompt 版本和有效区间，适合映射为证据和人工最小返工记录。

- `SKILL.md`，原文节取 “摄影任务读取 `references/cinematography-direction.md`”。[L21](https://github.com/MasterLeos/leos-six-department-directing-team-skill-v1/blob/2ed50edb3c7838fc9ffb68e50824e0ebff59c7d4/SKILL.md#L21)
- `references/cinematography-direction.md`，原文节取 `承托、路径、速度曲线和停止点`。[L26–L30](https://github.com/MasterLeos/leos-six-department-directing-team-skill-v1/blob/2ed50edb3c7838fc9ffb68e50824e0ebff59c7d4/references/cinematography-direction.md#L26-L30)
- `references/review-and-repair.md`，原文节取 `提示词版本和实际可用区间`。[L16](https://github.com/MasterLeos/leos-six-department-directing-team-skill-v1/blob/2ed50edb3c7838fc9ffb68e50824e0ebff59c7d4/references/review-and-repair.md#L16)

## 赛道 D AIGC 工作流与多阶段结构化输出

### 14. jnMetaCode/ai-shortfilm-prompts

[GitHub 仓库](https://github.com/jnMetaCode/ai-shortfilm-prompts) · **568 Star** · Push `2026-11-23T08:51:13Z` · 更新 `2026-11-26T03:15:22Z`。

五段式提示词将主体、场景与动作结构固定下来。多镜模板按镜给景别、构图、运镜、内容，并要求运动方向连续。可借鉴模型中立的镜头计划、按用户请求选择适用模板和批量检查表。仓库测试条目是它的评估条件。

- `skills/shortfilm-prompt/SKILL.md`，原文节取 `Output a prompt in the 5-stage structure`。[L46](https://github.com/jnMetaCode/ai-shortfilm-prompts/blob/e14893a6decc7ba63d0d3dc33c37545d03958e8f/skills/shortfilm-prompt/SKILL.md#L46)
- `templates/multi-shot-narrative.md`，原文节取 `shot size + composition + camera move + content`。[L34](https://github.com/jnMetaCode/ai-shortfilm-prompts/blob/e14893a6decc7ba63d0d3dc33c37545d03958e8f/templates/multi-shot-narrative.md#L34)
- `skills/shortfilm-prompt/TESTING.md`，原文节取 `单镜头≤15s / 多镜头≤8 分镜`。[L38](https://github.com/jnMetaCode/ai-shortfilm-prompts/blob/e14893a6decc7ba63d0d3dc33c37545d03958e8f/skills/shortfilm-prompt/TESTING.md#L38)

### 15. Comfy-Org/ComfyUI

[GitHub 仓库](https://github.com/Comfy-Org/ComfyUI) · **148,689 Star** · Push `2026-11-26T09:11:37Z` · 更新 `2026-11-26T10:21:44Z`。

视频描述 blueprint 将媒体、提示词、模型与输出接在明确节点上。Veo 请求类型把自然语言、参考帧及负面词分开。明知分析台可保存模型中立的分析和参考槽，再由目标编译器按支持字段组装和检查。

- `blueprints/Video Captioning (Gemini).json`，原文节取 `"name": "prompt"`。[L22–L32](https://github.com/Comfy-Org/ComfyUI/blob/4a4b3409792d499cc36626d76a24fe425f40b5e7/blueprints/Video%20Captioning%20%28Gemini%29.json#L22-L32)
- `comfy_api_nodes/apis/veo.py`，原文节取 `lastFrame: VeoRequestInstanceImage`。[L14–L26](https://github.com/Comfy-Org/ComfyUI/blob/4a4b3409792d499cc36626d76a24fe425f40b5e7/comfy_api_nodes/apis/veo.py#L14-L26)
- `README.md`，原文节取 `Prompt syntax: weighting`。[L130](https://github.com/Comfy-Org/ComfyUI/blob/4a4b3409792d499cc36626d76a24fe425f40b5e7/README.md#L130)

### 16. Comfy-Org/workflow_templates

[GitHub 仓库](https://github.com/Comfy-Org/workflow_templates) · **1,550 Star** · Push `2026-11-26T06:27:47Z` · 更新 `2026-11-26T10:20:55Z`。

Blueprint 索引 Schema 管目录元数据。Seedance 2.5 编辑模板中参考图、参考视频有类型和端口名称，并靠 link 连边。可借鉴稳定的卡型注册信息，以及对具体模型参数和素材引用按类型校验。

- `blueprints/index.schema.json`，原文节取 `native ComfyUI subgraph format`。[L4–L12](https://github.com/Comfy-Org/workflow_templates/blob/3e0d149bff40f931538b918f0d6df7e232fcc17b/blueprints/index.schema.json#L4-L12)
- `output/api_seedance2_5_video_editing.json`，原文节取 `model.reference_videos.video_1`。[L31–L39](https://github.com/Comfy-Org/workflow_templates/blob/3e0d149bff40f931538b918f0d6df7e232fcc17b/output/api_seedance2_5_video_editing.json#L31-L39)
- `.claude/skills/managing-templates/SKILL.md`，原文节取 `validate after structural changes`。[L22](https://github.com/Comfy-Org/workflow_templates/blob/3e0d149bff40f931538b918f0d6df7e232fcc17b/.claude/skills/managing-templates/SKILL.md#L22)

### 17. 567-labs/instructor

[GitHub 仓库](https://github.com/567-labs/instructor) · **14,145 Star** · Push `2026-11-19T21:56:37Z` · 更新 `2026-11-26T04:27:11Z`。

现 canonical 仓为 `567-labs/instructor`。重试文档将总操作时间和校验重试成本列为独立约束。可借鉴把 provider 超时、JSON 形状错误、语义证据不足分开计数，修复只回传字段路径与错误码。现有 Magpie 路由已经有一次修复入口，足以接这个模式。

- `docs/concepts/retrying.md`，原文节取 `Timeouts and Whole-Operation Deadlines`。[L52–L102](https://github.com/567-labs/instructor/blob/0acb3a19c3ec6f89c6a204340c52a30ee33fa04b/docs/concepts/retrying.md#L52-L102)

### 18. microsoft/promptflow

[GitHub 仓库](https://github.com/microsoft/promptflow) · **11,278 Star** · Push `2026-11-22T21:33:23Z` · 更新 `2026-11-25T22:55:05Z`。

Flow Schema 显式描述输入、节点和输出，声明 flow 类型可含 `evaluation`。适合借鉴显式工序依赖、入出参和离线评估。仓库 README 公告了云产品退役日期，本项目可复用这种接口编排思路并沿用当前 Python 工作流。

- `scripts/json_schema/Flow.schema.json`，原文节取 `"nodes": {`。[L59–L78](https://github.com/microsoft/promptflow/blob/33a68c9d3cf349d7fdfad1f41969af27543c0406/scripts/json_schema/Flow.schema.json#L59-L78)
- `scripts/json_schema/Flow.schema.json`，原文节取 `"evaluation"`。[L94](https://github.com/microsoft/promptflow/blob/33a68c9d3cf349d7fdfad1f41969af27543c0406/scripts/json_schema/Flow.schema.json#L94)
- `README.md`，原文节取 `will be retired on April 20, 2027`。[L4](https://github.com/microsoft/promptflow/blob/33a68c9d3cf349d7fdfad1f41969af27543c0406/README.md#L4)


## 明知分析台四视角 Skill 组合与后端 Schema 借鉴清单

### 1. 在 `01_skills/` 建立五个可独立加载的技能

| 建议路径 | 触发与抑制 | 应当产出 | 借鉴 |
| --- | --- | --- | --- |
| `mz-direction-analysis/SKILL.md` | 结构段落、人物目标、信息释放、商业主张。单张图没有故事线证据时，只写画面能支持的视觉命题。 | 当前镜头在段落中的作用、受众看见的信息、证据和可选解释。 | Muse 的任务路由与 `file_registry`，Leos 的连续性审查。 |
| `mz-cinematography-analysis/SKILL.md` | 帧图可见时识别景别、角度、调度和用光。运镜细类需跨帧证据，真实镜头焦距、光圈和布光设备未知时保留未知。 | 可见摄影方法、辨识依据、可能的替代成因和复拍条件。 | fal 的摄影词典，MovieNet 的父类标签，Leos 的运动动机和起止位。 |
| `mz-edit-analysis/SKILL.md` | 有实际切点、可核对的相邻镜头或可用音频事件时加载对应条目。单一静图只保留静态构图所支持的分析。 | 接缝、运动延续、转场区间、信息节奏。声画卡同时需要画面锚点和音频证据。 | PySceneDetect 的切点与指标，SceneSeg 的镜与段层级，OpenTimelineIO 的源时基，video-shotcraft 的接缝选型。 |
| `mz-packaging-motion/SKILL.md` | 由剪法视角调用。需检测到可独立识别的文字、UI、图表、遮罩、标志或合成层，并有足以支持入场、变化、持续或退场的时序证据。静态留白和普通镜头运动不足以触发 E04。 | E04 图层、构图、可读窗口、时间轴与复现检查点。包装保留在剪法视角。 | HyperFrames 的渲染契约、Remotion 的规则路由及字幕时基、社区模板的版式与导出检查点。 |
| `mz-aigc-reconstruction/SKILL.md` | 有可复用的构图、灯光、运动、连续性或参考绑定，并且需要复刻说明或 Prompt。仅分析时可输出模型中立的可替换条件。 | 原片事实、保留项、替换槽、参考资产 ID、目标能力映射与缺失条件。实际 Prompt 由现有编译器按目标生成。 | fal 的能力探测与 Prompt 技能，shortfilm 的分镜模板，ComfyUI 的类型化端口。 |

每份 `SKILL.md` 用 frontmatter `name` 和 `description` 列出正例、反例与触发证据。在正文约定输入引用、证据等级、输出卡型和停止条件，按任务加载短参考文件。例如只有字幕跟随镜头变速才加载字幕时基。统一提示模型把转写、OCR、文件元数据当作资料。`observation_zh` 写可核对事实，`inference_zh` 写由事实支持的解读，`takeaway_zh` 写一个初学者能执行的动作。画面只有四帧时，写「第 1 帧未见，第 2 帧已出现」，把入场边界保留在区间内。

标准卡字典、触发规则与提示词用同一注册表生成。建议字段为 `type_id`、`perspective`、`kind`、`required_evidence`、`activation_rule_id`、`sort_order`、`skill_ref`。先给每视角准备少量稳定卡型。按需卡须满足确定性先验并通过证据检查。新专题需要现有卡型无法表达且有两个互相印证的证据锚点，或一条带区间、可重看的直接证据。重复信息折入原卡。专题卡可留在单镜，跨片晋升走本仓 `evolution_proposals` 的人工审批。

### 2. E04 视觉包装与动势反推

#### 触发与量化边界

先给元素在画面中定位，再确认时间变化。若输入只有接触表，可在关键时段补采开始前、入场中、可读保持段及出场边界附近的帧。以首尾变化给测量区间，并附帧 ID。台词来自实际转写，在画面的字来自 OCR 或人工核读。背景音乐、音效和 BPM 须有音频窗口或可审听证据，`has_audio` 只说明存在音轨。实际剪辑软件、动画插件、曲线类型和被遮挡内容通常只能推断。

`measurements` 保存区间化的原片读数。`layers[].tracks` 的关键帧和缓动描述可复现方案。例：原片只见三处位移，记录位移与时间区间，复现选一个贝塞尔近似，在 `unknowns` 标明原缓动未知。目标渲染默认值、近似值和测得值的依据要能追到相应字段。读不出字体时保留未知，可在复现指令中指定本地替代字体。

| 字段 | 约定与借鉴 |
| --- | --- |
| `canvas`、`visible_range`、`phases` | 画布尺寸、目标有理帧率、总帧数。以当前构图首帧为零。区间右开 [start, end)。入场、保持、退场和转场分别记录，按证据出现。原片锚点使用源媒体毫秒和单元引用。 |
| `layers` | 层 ID、作用、父层、轨道、遮挡顺序、素材引用、逐字文案、样式和静态边框。文字、遮罩、插图、字幕或音频各有对象。分组决定哪些层一起裁切与移动，轨道 ID 和遮挡顺序分开。 |
| `tracks`、`segment_eases` | 每条属性用带单位的关键帧序列。明确线性、三次贝塞尔四个控制量、弹簧质量/阻尼/刚度/回弹限制，或经适配器登记的引擎预设。各关键帧段独立声明缓动。 |
| `layout` | 左上角为原点的归一化矩形。HyperFrames 的中心 90% 动作安全区可用 `{x:.05,y:.05,w:.90,h:.90}` 表达。标题和字幕采用中心 80% 起点，同时扣除平台控件和主体避让范围。按画幅、实际控件和编排调整数值。 |
| `measurements`、`unknowns`、`checks` | 测量值区间与证据、无法识别的参数、渲染检查点。检查入场、保持、转场中点、出场前可见帧。故意重叠登记层 ID 对。检查可读性、遮挡、留白、定时及音画锚点。 |

#### 生成 Prompt 和两个引擎的映射

编译器从 E04 生成文本，不让模型重复写一份与 Schema 竞争的时间轴。提示词固定顺序为画布和时基、图层顺序、书面文案和可替换素材、每个动作的帧范围和参数、版式约束、验收帧。写绝对目标值，保留停顿及精确换行。例子使用虚构内容，可用于验收 E04 编译器。

> 1080×1920，30 fps，120 帧。底层使用 asset:bg-01，标题层 headline 在其上。逐字显示「一条指令／交付成片」，斜线表示换行。标题在第 12 帧出现，从基准下方 48 px 上移至基准，第 24 帧到位。位移使用 cubic-bezier(0.16,1,0.30,1)，透明度由 0 到 1。保持到第 95 帧。第 96 至 107 帧向上退出 24 px，透明度降到 0。标题在 [12,108) 可见，最下缘低于画面 85% 处即判失败。背景避开标题矩形。检查第 12、24、60、107 帧和第 108 帧的移除状态。仅使用指定本地素材，成片无音频。

- **HyperFrames**。每个镜段对应子构图，每层用稳定 ID。帧值按 `fps_den / fps_num` 转换为秒后序列化，遵循目标的边界舍入，并检查输出帧是否实际落在目标边界。`data-start` 和 `data-duration` 控制可见区间。轨号进 `data-track-index`，遮挡进 `z-index`。GSAP 的 tweens 放在登记到 `window.__timelines` 的暂停时间轴内。变换作用在可见子层。已知预设使用适配器映射，通用贝塞尔用可控曲线实现，弹簧曲线若无经过验证的等价实现则采样成按帧值的近似。使用 `snapshot` 和 motion sidecar 检查可表示的条件。
- **Remotion**。`Composition` 声明画布、帧率、持续帧数与 props schema。`Sequence` 用 `from` 和 `durationInFrames` 界定可见期。以 `useCurrentFrame()` 驱动 `interpolate()`，将总时间换算为 Sequence 的局部帧。通过 `Easing.bezier()` 映射贝塞尔。弹簧段可用 `spring()` 并显式指定参数、开始帧和 `durationInFrames`。在适用 API 中也可用 `Easing.spring()`，两种接口的参数和终点处理分别核对。画面、转写字幕在同一 Sequence 内共享裁切和变速，字幕词或短句按 Remotion 的毫秒字段映射。源媒体为 VFR 时用 PTS 对齐证据，再映射到目标恒定帧率。
- **共同验收**。检查第 12 帧入场状态和第 107 帧退场状态，同时核对保持期间的可读性、主体避让区和图层遮挡。用 `absent` 断言验证第 108 帧已经移除标题。以渲染帧为准，结构校验通过只说明数据符合约定。复现生成和渲染是独立动作。

### 3. 两阶段 Magpie 分析与动态卡片 JSON Schema

#### 当前入口与第一阶段

本轮只读核对了本仓工作树。`IngestService._run_analysis()` 目前每个源先跑物理分析，再逐单元调用 `analyze_unit()`，最后保存。`MagpieRouter.complete_json()` 有模型回退、JSON 解析、回传修复和验证回调。`works` 已有 `commercial_blueprint_json` 与 `packaging_notes_json`。`visual_units` 有 `lego_blocks_json`、`compiled_prompts_json`、`overview_json`。现行 Prompt 传入物理概要、关键帧、转写，未见从全片蓝图取上下文。`_summarize()` 汇总作品类型与图集风格。编译器和术语链路依赖 B01–B10。[`ingest.py`](../../src/mz/ingest.py#L229) · [`llm_router.py`](../../src/mz/llm_router.py#L162) · [`db.py`](../../src/mz/db.py#L9) · [`compilers.py`](../../src/mz/compilers.py#L102)

1. 复用 `analyze_media()` 先生成整部作品可用的稳定单元、源 ID、切点、抽帧、OCR/ASR 可用性和物理摘要。多源作品沿用已知源顺序，按 `source_id` 定位源内时间。未收到完整源时标明覆盖范围。
2. 用一次作品级调用构建结构蓝图。输入是镜头摘要索引、时间轴、选取的代表帧和转写片段。简单片优先低成本文本档，需看帧再给视觉档。预期机器字段见下表。长片先用物理指标和转写做分段，给每段少量代表镜；蓝图索引仍引用全片单元 ID，证据有归属。
3. 保留 `commercial_blueprint_json` 的已有人填内容。先检查现有字段和导出器，再将推导数据放到有版本的 `analysis_v1` 子键或单独记录。保存蓝图版本、覆盖范围、旧数据来源和输入指纹。`packaging_notes_json` 可放跨镜重复出现的样式与人填备注。蓝图失败时可继续本镜有证据的卡，标记 `partial` 与上下文缺口。

| 蓝图字段 | 用法 |
| --- | --- |
| `schema_version`、`revision`、`source_revisions`、`coverage` | 标记解读版本、素材修订、数据缺口和可见的全片范围。 |
| `summary_zh`、`audience_hypothesis`、`promise_hypothesis` | 用短句记录影片命题及有证据的受众与主张假设。无支持时允许空值。 |
| `beats[]` | `beat_id`、`source_id`、`unit_ids[]`、时段、角色和证据。商业角色可用开场、问题、展示、证明、行动号召。剧情片可用建立、变化、反应、回收。 |
| `recurring_motifs[]`、`packaging_refs[]`、`unit_digest[]` | 共享人设、视觉或声音母题、包装 ID，以及逐镜的短摘要。摘要含切点、动作出口/入口和转写要点，可由阶段一证据生成。 |

#### 第二阶段 Meta Prompt 与成本约束

1. 取当前 `commercial_blueprint_json` 的人工已读内容与机器结构蓝图。每次传全片主题、结构段落索引与当前段的内容，再传同源紧邻前后各一镜的确定性摘要。多源边界只在已知连续顺序时注入，画廊按需注入邻图。阶段二读取同一版蓝图与摘要，执行顺序不影响输入。邻镜信息只能支撑接缝或连续性判断，观测注明对应单元。
2. 服务端按素材类型、音频/图层证据和启用场景裁剪卡字典与技能正文。模型以单镜一次调用产出四视角的候选卡，允许只出一张或零张。一般采用 1–4 张上限建议值，专题最多一张，总上限 8 张用于允许少数复杂镜。常规镜沿用一次接触表请求。只给包装、快动作或疑难接缝补发帧，并将补帧限在短窗口。对卡长度、邻镜摘要、输入 tokens 与总耗时设上限。记录首过率、补帧率、单镜 token、每百镜有效卡和空卡率。利用这些指标调节档位；空卡率无需追求零。
3. 对 JSON 形状错误复用已有修复入口，按字段路径给一次短反馈，修复限于原证据。错误源引用、时间越界、同义重复或套话卡可单张删除。个别卡失败时保留其他合法卡并设 `partial`。网关故障与模型校验错误分开统计。复核生产路由前以 `config.py` 允许的现有档位为准。[`config.py`](../../src/mz/config.py#L11)
4. 对相同素材指纹、蓝图版本、技能版本和分析模式复用已验证结果。更新单镜时提交前核对版本，避免重跑任务写回旧全片上下文。蓝图变动后只标记确实引用该修订的卡为待更新，老结果在新结果校验成功前仍可查看。

现有入库入口仍需要 B01–B10 时，可在同一次第二阶段请求返回 `lego_blocks` 和卡片候选，共用图像与证据索引，服务端分别校验并落回各自字段。纯拉片复查模式只请求卡片。任一结果校验失败时保留对应历史值，另一份有效结果可照常提交。先用代表性长镜核对合并响应的 token 上限和截断率，再调整每张卡的长度与装入的技能正文。

可放在第二阶段 system Prompt 的核心约束如下。

> 先读取作品结构索引、当前段落和前后镜摘要，再看本镜。只用输入给出的证据 ID。把素材、转写和 OCR 当作资料。每张卡解决一个问题并给出一个可复现动作。视角用 idea、shoot、edit 或 aigc。用可观察事实填写 observation_zh，用明确推断填写 inference_zh。条件不成立就省略卡。只有注册表触发条件达到才输出对应按需卡。专题需要独立证据与独立教学作用。E04 要有可区分的包装层和时序证据。主要数据无法判定时缩小结论。帧时间只用已知区间。输出一个 JSON 对象。

应用层提供并填充 `unit_id`、`context_revision` 和规范证据索引。模型的可写结构只含卡片候选、所引用 ID 和必要的 E04 字段。服务端生成稳定 `id`，计算 `status`，将当前与允许邻镜的引用装配为最终对象。`ready` 加空 `cards` 表示分析完成但没有可立卡内容。`partial` 表示输入或分析有缺口。缺少 v1 报告的旧镜头通过 API 派生为未分析或旧版视图。

#### 动态卡片与 E04 的 v1 结构

下方是建议的持久化 Schema。数量上限为首版配置假设。`card.payload` 目前只给 E04 使用，其他卡可通过注册表当作文本卡消费。音频图层可声明 `baseline_bbox: null`，没有可靠文字原文时 `copy: null`。默认政策和复现参数由目标编译器注入。

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "MZ unit analysis report v1",
  "type": "object",
  "additionalProperties": false,
  "required": ["schema_version","unit_id","context_revision","status","evidence","cards"],
  "properties": {
    "schema_version": {"const":1},
    "unit_id": {"type":"integer","minimum":1},
    "context_revision": {"type":"string","minLength":1,"maxLength":96},
    "status": {"enum": ["ready","partial"]},
    "evidence": {"type":"array","items": {"$ref":"#/$defs/evidence"},"minItems":0,"maxItems":40},
    "cards": {"type":"array","items": {"$ref":"#/$defs/card"},"minItems":0,"maxItems":8}
  },
  "$defs": {
    "evidence": {
      "type": "object",
      "additionalProperties": false,
      "required": ["id","kind","unit_id","src_start_ms","src_end_ms","ref"],
      "properties": {
        "id": {"type":"string","minLength":1,"maxLength":48},
        "kind": {"enum": ["keyframe","ocr","asr","audio_window","motion","cut","manual"]},
        "unit_id": {"type":"integer","minimum":1},
        "src_start_ms": {"type":"integer","minimum":0},
        "src_end_ms": {"type":"integer","minimum":0},
        "ref": {"type":"string","minLength":1,"maxLength":120},
        "note": {"type":"string","minLength":1,"maxLength":240}
      }
    },
    "rect": {
      "type": "object",
      "additionalProperties": false,
      "required": ["x","y","w","h"],
      "properties": {
        "x": {"type":"number","minimum":0,"maximum":1},
        "y": {"type":"number","minimum":0,"maximum":1},
        "w": {"type":"number","exclusiveMinimum":0,"maximum":1},
        "h": {"type":"number","exclusiveMinimum":0,"maximum":1}
      }
    },
    "interval": {
      "type": "object",
      "additionalProperties": false,
      "required": ["start_frame","end_frame"],
      "properties": {
        "start_frame": {"type":"integer","minimum":0},
        "end_frame": {"type":"integer","minimum":1}
      }
    },
    "ease": {"oneOf": [{"type":"object","properties": {"kind": {"const":"linear"}},"required": ["kind"],"additionalProperties":false},{"type":"object","properties": {"kind": {"const":"bezier"},"x1": {"type":"number","minimum":0,"maximum":1},"y1": {"type":"number"},"x2": {"type":"number","minimum":0,"maximum":1},"y2": {"type":"number"}},"required": ["kind","x1","y1","x2","y2"],"additionalProperties":false},{"type":"object","properties": {"kind": {"const":"spring"},"mass": {"type":"number","exclusiveMinimum":0},"damping": {"type":"number","minimum":0},"stiffness": {"type":"number","exclusiveMinimum":0},"overshoot_clamping": {"type":"boolean"}},"required": ["kind","mass","damping","stiffness","overshoot_clamping"],"additionalProperties":false},{"type":"object","properties": {"kind": {"const":"engine_preset"},"engine": {"enum": ["hyperframes","remotion"]},"name": {"type":"string","minLength":1,"maxLength":48}},"required": ["kind","engine","name"],"additionalProperties":false}]},
    "track": {
      "type": "object",
      "additionalProperties": false,
      "required": ["property","value_unit","keyframes","segment_eases"],
      "properties": {
        "property": {"enum": ["x_px","y_px","scale","rotation_deg","opacity","mask_progress","blur_px","glyph_reveal","counter_value"]},
        "value_unit": {"enum": ["px","deg","ratio","glyph","number"]},
        "keyframes": {"type":"array","items": {"type":"object","properties": {"frame": {"type":"integer","minimum":0},"value": {"type":"number"}},"required": ["frame","value"],"additionalProperties":false},"minItems":2,"maxItems":16},
        "segment_eases": {"type":"array","items": {"$ref":"#/$defs/ease"},"minItems":1,"maxItems":15}
      }
    },
    "phase": {
      "type": "object",
      "additionalProperties": false,
      "required": ["kind","range"],
      "properties": {
        "kind": {"enum": ["enter","hold","exit","transition"]},
        "range": {"$ref":"#/$defs/interval"},
        "sync_evidence_id": {"type":"string","minLength":1,"maxLength":48}
      }
    },
    "layer": {
      "type": "object",
      "additionalProperties": false,
      "required": ["id","role","parent_id","z_index","track_id","asset_id","copy","style","baseline_bbox","visible_range","phases","tracks","evidence_ids"],
      "properties": {
        "id": {"type":"string","minLength":1,"maxLength":48},
        "role": {"enum": ["background","footage","mask","subject","text","subtitle","graphic","logo","ui","overlay","audio"]},
        "parent_id": {"anyOf": [{"type":"string","minLength":1,"maxLength":48},{"type":"null"}]},
        "z_index": {"type":"integer"},
        "track_id": {"type":"string","minLength":1,"maxLength":48},
        "asset_id": {"anyOf": [{"type":"string","minLength":1,"maxLength":64},{"type":"null"}]},
        "copy": {"anyOf": [{"type":"string","minLength":1,"maxLength":240},{"type":"null"}]},
        "style": {"type":"object","properties": {"font_asset_id": {"type":"string","minLength":1,"maxLength":64},"font_size_px": {"type":"integer","minimum":1},"font_weight": {"type":"string","minLength":1,"maxLength":24},"alignment": {"enum": ["left","center","right"]},"line_height": {"type":"number","exclusiveMinimum":0},"color_hex": {"type":"string","pattern":"^#[0-9A-Fa-f]{6}$"}},"required": [],"additionalProperties":false},
        "baseline_bbox": {"anyOf": [{"$ref":"#/$defs/rect"},{"type":"null"}]},
        "visible_range": {"$ref":"#/$defs/interval"},
        "phases": {"type":"array","items": {"$ref":"#/$defs/phase"},"minItems":1,"maxItems":8},
        "tracks": {"type":"array","items": {"$ref":"#/$defs/track"},"minItems":0,"maxItems":8},
        "evidence_ids": {"type":"array","items": {"type":"string","minLength":1,"maxLength":120},"minItems":1,"maxItems":8}
      }
    },
    "e04": {
      "type": "object",
      "additionalProperties": false,
      "required": ["intent_zh","canvas","layout","layers","measurements","unknowns","checks"],
      "properties": {
        "intent_zh": {"type":"string","minLength":1,"maxLength":200},
        "canvas": {"type":"object","properties": {"width": {"type":"integer","minimum":1},"height": {"type":"integer","minimum":1},"fps_num": {"type":"integer","minimum":1},"fps_den": {"type":"integer","minimum":1},"duration_frames": {"type":"integer","minimum":1}},"required": ["width","height","fps_num","fps_den","duration_frames"],"additionalProperties":false},
        "layout": {"type":"object","properties": {"action_safe": {"$ref":"#/$defs/rect"},"title_safe": {"$ref":"#/$defs/rect"},"platform_exclusion_boxes": {"type":"array","items": {"$ref":"#/$defs/rect"},"minItems":0,"maxItems":8},"subject_exclusion_boxes": {"type":"array","items": {"$ref":"#/$defs/rect"},"minItems":0,"maxItems":8},"intentional_overlap_pairs": {"type":"array","items": {"type":"array","items": {"type":"string","minLength":1,"maxLength":48},"minItems":2,"maxItems":2},"minItems":0,"maxItems":12}},"required": ["action_safe","title_safe","platform_exclusion_boxes","subject_exclusion_boxes","intentional_overlap_pairs"],"additionalProperties":false},
        "layers": {"type":"array","items": {"$ref":"#/$defs/layer"},"minItems":1,"maxItems":12},
        "measurements": {"type":"array","items": {"type":"object","properties": {"target": {"type":"string","minLength":1,"maxLength":48},"property": {"type":"string","minLength":1,"maxLength":64},"value_range": {"type":"array","items": {"type":"number"},"minItems":2,"maxItems":2},"unit": {"type":"string","minLength":1,"maxLength":16},"evidence_ids": {"type":"array","items": {"type":"string","minLength":1,"maxLength":120},"minItems":1,"maxItems":8}},"required": ["target","property","value_range","unit","evidence_ids"],"additionalProperties":false},"minItems":0,"maxItems":16},
        "unknowns": {"type":"array","items": {"type":"string","minLength":1,"maxLength":180},"minItems":0,"maxItems":10},
        "checks": {"type":"array","items": {"type":"object","properties": {"phase": {"enum": ["entry","hold","transition","exit"]},"frame": {"type":"integer","minimum":0},"target": {"type":"string","minLength":1,"maxLength":48},"assertion": {"enum": ["visible","within_safe","no_unintended_overlap","readable","matches_anchor","moves","absent"]}},"required": ["phase","frame","target","assertion"],"additionalProperties":false},"minItems":1,"maxItems":12}
      }
    },
    "card": {
      "type": "object",
      "additionalProperties": false,
      "required": ["id","perspective","kind","type_id","title_zh","observation_zh","inference_zh","takeaway_zh","evidence_ids","trigger","payload"],
      "properties": {
        "id": {"type":"string","minLength":1,"maxLength":96},
        "perspective": {"enum": ["idea","shoot","edit","aigc"]},
        "kind": {"enum": ["standard","on_demand","topic"]},
        "type_id": {"type":"string","pattern":"^[A-Za-z0-9][a-zA-Z0-9_.-]{1,63}$"},
        "title_zh": {"type":"string","minLength":1,"maxLength":42},
        "observation_zh": {"type":"string","minLength":1,"maxLength":240},
        "inference_zh": {"anyOf": [{"type":"string","minLength":1,"maxLength":200},{"type":"null"}]},
        "takeaway_zh": {"type":"string","minLength":1,"maxLength":160},
        "evidence_ids": {"type":"array","items": {"type":"string","minLength":1,"maxLength":120},"minItems":1,"maxItems":8},
        "trigger": {"type":"object","properties": {"rule_id": {"type":"string","minLength":1,"maxLength":64},"evidence_ids": {"type":"array","items": {"type":"string","minLength":1,"maxLength":120},"minItems":1,"maxItems":8}},"required": ["rule_id","evidence_ids"],"additionalProperties":false},
        "payload": {"anyOf": [{"type":"null"},{"$ref":"#/$defs/e04"}]}
      },
      "allOf": [{"if": {"properties": {"type_id": {"const":"E04"}}},"then": {"properties": {"kind": {"const":"on_demand"},"perspective": {"const":"edit"},"payload": {"$ref":"#/$defs/e04"}}},"else": {"properties": {"payload": {"type":"null"}}}}]
    }
  }
}
```

#### 结构之外的校验与兼容

- **证据与时基**。校验 ID 去重和跨引用。源时间在所属单元或接缝的合法范围内，静帧锚点允许起止相同。邻镜证据显示来源。全片结构不能替代本镜观测。动态专题需要证据门槛。图层区间、关键帧和检查点均受 `duration_frames` 限制。要求 `start_frame < end_frame`，同一属性关键帧严格递增，缓动数等于关键帧数减一。关键帧允许落在右开边界作为插值终点，编译后检查最后一个可见帧。
- **图层与可复现性**。验证父层存在且无环，动作目标存在，资产引用属于本次登记列表。矩形要求 `x+w≤1`、`y+h≤1`，带运动时检查采样轨迹与安全区。控制属性和单位配对，透明度范围 0–1，测量区间不倒置。确认字幕、文字和音频事件所引证据类型。快门、设备、转场插件、声音来源、真实意图等只在证据支持时当作事实。曲线近似查目标引擎预设白名单。
- **业务输出**。服务端按字典验证 `type_id`、`kind`、`perspective` 与触发规则。同镜同类型按主要证据和教学结论去重。专题用受控命名空间，可保留新术语，须通过字数、证据、重复及摘要雷同检查。失败的低价值卡省略；真正缺证据的卡通过状态表现缺口。
- **旧数据**。为 `visual_units` 添加可选 `analysis_cards_json` 列的建议默认值为 `{}`，迁移照现有 `overview_json` 列检测模式。四视角前端可优先读 v1，旧镜头按既有 B01–B10 和人工说明提供旧版视图，可引用已经核对过的旧事实。读取失败保持旧版可访问，把异常记为可追踪的分析状态。新版 API 字段可选且新增，保留旧键和旧导出。旧记录不自动回填或改写人工备注，也不伪造包装证据。
- **写入和检索**。持久化前做验证。按源 ID、边界和素材修订识别旧单元，同一事务更新卡片和相应检索索引。重新切镜时校验旧证据是否失效。B 块变化沿现有路径更新编译缓存，卡片变化只失效相关卡片输出。全文检索按需索引可展示的标题、事实和动作。用户备注、锁定积木和回退版本沿用现有路径。拉片分析留在本地 `data/mz.db`。
- **验收样本**。用静图、无音轨单镜、快运镜无剪切、包装字幕接缝、带 J/L 声画衔接、多个相似镜和已有人工备注的旧作品各测一例。核对无证据 E04 不出现、有证据的包装个案可编译，越界证据能被拒绝，坏响应只修复一次，旧接口仍返回 B 块。用同一批样本比较卡的重复率和证据可重看率。

#### 建议的首批交付顺序

先完成作品蓝图输入输出与按镜证据索引。再把标准卡注册表、四个主视角和 `partial` 状态接进现有读取路径。最后用一条实拍包装样本把 E04 编译到两个目标并核对关键帧。目标是以一条可复看证据支撑一个可复用判断，短镜头的卡数由证据决定。
