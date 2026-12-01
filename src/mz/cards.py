"""四视角卡片、旧数据投影与单镜包装证据。"""

import json
import os
import re
from pathlib import Path
from statistics import mean
from typing import Annotated, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .config import PROJECT_ROOT

Perspective = Literal["idea", "shoot", "edit", "aigc"]
CardKind = Literal["standard", "on_demand", "topic"]
E04Status = Literal["active", "subtitle_only", "none"]
PERSPECTIVES = ("idea", "shoot", "edit", "aigc")
LENS_LABELS = dict(zip(PERSPECTIVES, ("想法", "拍法", "剪法", "AIGC")))
CARD_REGISTRY = {
    code: {"title_zh": title, "perspective": perspective, "kind": kind}
    for perspective, kind, cards in (
        ("idea", "standard", {"D01": "全片定位与承接", "D02": "核心目的与观众心理"}),
        ("idea", "on_demand", {"D03": "信息取舍与调度巧思"}),
        ("shoot", "standard", {"S01": "景别与光学焦段", "S02": "构图与空间层次", "S03": "布光影调与质感"}),
        ("shoot", "on_demand", {"S04": "机位运镜与起落幅", "S05": "人物表演与微调度"}),
        ("edit", "standard", {"E01": "动势抓取与选材点", "E02": "切点节奏与声画关系"}),
        ("edit", "on_demand", {"E03": "调色风格与影调衔接", "E04": "视觉包装与动势反推"}),
        ("idea", "topic", {"X01": "动态专题卡"}),
    )
    for code, title in cards.items()
}
BLOCK_CARDS = dict(zip(
    (f"B{i:02}" for i in range(1, 11)),
    ("媒介风格", "主体身份", "服装材质", "眼神微表情", "构图光学", "布光氛围", "空间道具",
     "动作力学", "机位运镜", "声音与剪辑"),
))
SKILL_DEFAULTS = {
    "mz-direction-analysis": "按结构段落判断当前镜的作用。只用现有蓝图和可重看的本镜证据，意图标为推断。",
    "mz-cinematography-analysis": "用可见事实说明景别、物距感和用光。静图不出 S04，区分构图与运镜。",
    "mz-edit-analysis": "用切点和相邻镜判断动势、节奏、调色变化。音轨标记只证明有轨，拟音须有证据。",
    "mz-packaging-motion": "E04 须同时有独立包装层、时间区间和本镜证据。实景字、普通对白字幕和水印不出卡。",
    "mz-aigc-reconstruction": "用可见的生成原语交代要保留和可替换的部分，复杂图文另做后期。",
}
SUBTITLE_NOTE = "伴随底部对白字幕（非复杂包装）"
NO_PACKAGING_NOTE = "无复杂包装"


class CardModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)


PositiveFloat = Annotated[float, Field(gt=0)]
Time = Annotated[float, Field(ge=0)]
Frame = Annotated[int, Field(ge=0)]
Proportion = Annotated[float, Field(ge=0, le=1)]


class E04Canvas(CardModel):
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    aspect_ratio: str = ""
    fps: PositiveFloat | None = None
    fps_num: int | None = Field(default=None, gt=0)
    fps_den: int = Field(default=1, gt=0)
    duration_sec: PositiveFloat | None = None
    duration_frames: int | None = Field(default=None, gt=0, validation_alias=AliasChoices("duration_frames", "total_frames"))


class E04Rect(CardModel):
    x: Proportion
    y: Proportion
    w: Annotated[float, Field(gt=0, le=1)]
    h: Annotated[float, Field(gt=0, le=1)]

    @model_validator(mode="after")
    def within_canvas(self):
        if self.x + self.w > 1 + 1e-9 or self.y + self.h > 1 + 1e-9:
            raise ValueError("矩形超出画布")
        return self


class E04Layout(CardModel):
    action_safe: E04Rect | None = None
    title_safe: E04Rect | None = None
    platform_exclusion_boxes: list[E04Rect] = Field(default_factory=list)
    subject_exclusion_boxes: list[E04Rect] = Field(default_factory=list)
    intentional_overlap_pairs: list[tuple[str, str]] = Field(default_factory=list)


class E04Interval(CardModel):
    start_frame: Frame
    end_frame: Frame

    @model_validator(mode="after")
    def ordered(self):
        if self.start_frame >= self.end_frame:
            raise ValueError("图层帧区间的结束须晚于开始")
        return self


class E04Phase(CardModel):
    kind: Literal["enter", "hold", "exit", "transition"]
    range: E04Interval
    sync_evidence_id: str | None = None


class E04Style(CardModel):
    font_asset_id: str | None = None
    font_size_px: int | None = Field(default=None, gt=0)
    font_weight: str | int | None = None
    alignment: Literal["left", "center", "right"] | None = None
    line_height: PositiveFloat | None = None
    color_hex: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")


class E04Ease(CardModel):
    kind: Literal["linear", "bezier", "spring", "engine_preset"]
    x1: Proportion | None = None
    y1: float | None = None
    x2: Proportion | None = None
    y2: float | None = None
    mass: PositiveFloat | None = None
    damping: Time | None = None
    stiffness: PositiveFloat | None = None
    overshoot_clamping: bool | None = None
    engine: Literal["hyperframes", "remotion"] | None = None
    name: str | None = None

    @model_validator(mode="after")
    def has_parameters(self):
        required = {
            "linear": (), "bezier": ("x1", "y1", "x2", "y2"),
            "spring": ("mass", "damping", "stiffness"), "engine_preset": ("engine", "name"),
        }
        if any(getattr(self, field) is None for field in required[self.kind]):
            raise ValueError("缺少缓动参数")
        return self


class E04Keyframe(CardModel):
    frame: Frame
    value: float


class E04Track(CardModel):
    property: Literal["x_px", "y_px", "scale", "rotation_deg", "opacity", "mask_progress", "blur_px",
                      "glyph_reveal", "counter_value"]
    value_unit: Literal["px", "deg", "ratio", "glyph", "number"]
    keyframes: list[E04Keyframe] = Field(min_length=2, max_length=16)
    segment_eases: list[E04Ease] = Field(min_length=1, max_length=15)

    @model_validator(mode="after")
    def ordered(self):
        frames = [key.frame for key in self.keyframes]
        if frames != sorted(set(frames)) or len(self.segment_eases) != len(frames) - 1:
            raise ValueError("关键帧须严格递增且每段有一个缓动")
        units = {"x_px": "px", "y_px": "px", "blur_px": "px", "rotation_deg": "deg", "scale": "ratio",
                 "opacity": "ratio", "mask_progress": "ratio", "glyph_reveal": "glyph", "counter_value": "number"}
        if self.value_unit != units[self.property]:
            raise ValueError("关键帧属性与单位不匹配")
        if self.property in {"opacity", "mask_progress"} and any(not 0 <= key.value <= 1 for key in self.keyframes):
            raise ValueError("透明度及遮罩进度须在 0 至 1 内")
        return self


class E04Layer(CardModel):
    id: str = Field(min_length=1, validation_alias=AliasChoices("id", "layer", "label", "name"))
    role: str = ""
    z_index: int = 0
    track_id: str | int | None = None
    track_index: Frame | None = None
    parent_id: str | None = None
    asset_id: str | None = None
    display_text: Annotated[str, StringConstraints(strip_whitespace=False)] | None = Field(
        default=None, validation_alias=AliasChoices("copy", "text", "display_text"), serialization_alias="copy",
    )
    copy_structure: str = ""
    description: str = ""
    treatment: str = ""
    geometry: str = ""
    style: E04Style | None = None
    baseline_bbox: E04Rect | None = None
    visible_range: E04Interval | None = None
    src_start_ms: Time | None = None
    src_end_ms: Time | None = None
    phases: list[E04Phase] = Field(default_factory=list, max_length=8)
    tracks: list[E04Track] = Field(default_factory=list, max_length=8)
    evidence_ids: list[str] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def source_range(self):
        if (self.src_start_ms is None) != (self.src_end_ms is None):
            raise ValueError("源片区间须同时包含起止毫秒数")
        if self.src_start_ms is not None and self.src_end_ms <= self.src_start_ms:
            raise ValueError("源片区间的结束须晚于开始")
        return self


class E04TimelineStep(CardModel):
    phase: str = ""
    time_range_sec: tuple[Time, Time] | None = None
    frames: tuple[Frame, Frame] | None = None
    start_sec: Time | None = None
    end_sec: Time | None = None
    action: str = Field(default="", validation_alias=AliasChoices("action", "summary_zh", "description"))
    layer_id: str | None = None
    easing_hyperframes: str = ""
    easing_remotion: str = ""
    stagger_ms: Time | None = None
    evidence_ids: list[str] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def ordered(self):
        if (self.start_sec is None) != (self.end_sec is None):
            raise ValueError("动势步骤须同时填写起止秒数")
        for interval in (self.time_range_sec, self.frames, (self.start_sec, self.end_sec)):
            if interval and interval[0] is not None and interval[1] <= interval[0]:
                raise ValueError("动势步骤须有正时长")
        return self


class E04AudioCue(CardModel):
    at_sec: Time | None = None
    at_ms: Time | None = None
    start_ms: Time | None = None
    end_ms: Time | None = None
    cue: str = Field(default="", validation_alias=AliasChoices("cue", "text", "description"))
    evidence_id: str | None = None

    @model_validator(mode="after")
    def ordered(self):
        start = self.start_ms if self.start_ms is not None else self.at_ms
        if self.end_ms is not None and (start is None or self.end_ms <= start):
            raise ValueError("声音同步区间须包含递增的起止毫秒数")
        return self


class E04Measurement(CardModel):
    target: str
    property: str
    value_range: tuple[float, float]
    unit: str
    evidence_ids: list[str] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def ordered(self):
        if self.value_range[0] > self.value_range[1]:
            raise ValueError("测量区间须按数值升序")
        return self


class E04Check(CardModel):
    phase: Literal["entry", "hold", "transition", "exit"]
    frame: Frame
    target: str
    assertion: Literal["visible", "within_safe", "no_unintended_overlap", "readable", "matches_anchor", "moves", "absent"]


class E04AdapterNotes(CardModel):
    hyperframes: str = ""
    remotion: str = ""


class E04PackagingPayload(CardModel):
    intent_zh: str = ""
    canvas: E04Canvas = Field(default_factory=E04Canvas)
    layer_stack: list[E04Layer] = Field(default_factory=list, max_length=12,
                                       validation_alias=AliasChoices("layer_stack", "layers"))
    motion_timeline: list[E04TimelineStep] = Field(default_factory=list, max_length=24)
    layout_notes: str | list[str] = ""
    safe_area: str | E04Layout | E04Rect | None = None
    layout: E04Layout | None = None
    audio_sync_cues: list[E04AudioCue | str] = Field(default_factory=list, max_length=24)
    hyperframes_notes: str = ""
    remotion_notes: str = ""
    target_adapter_notes: E04AdapterNotes | None = None
    measurements: list[E04Measurement] = Field(default_factory=list, max_length=16)
    unknowns: list[str] = Field(default_factory=list, max_length=10)
    checks: list[E04Check] = Field(default_factory=list, max_length=12)
    hyperframes_prompt: str = ""
    remotion_prompt: str = ""

    @model_validator(mode="after")
    def check_ranges(self):
        layers = {layer.id: layer for layer in self.layer_stack}
        if len(layers) != len(self.layer_stack):
            raise ValueError("图层 ID 须唯一")
        limit = self.canvas.duration_frames
        for layer in self.layer_stack:
            parent, ancestors = layer.parent_id, {layer.id}
            while parent is not None:
                if parent not in layers or parent in ancestors:
                    raise ValueError("父图层引用不存在或形成循环")
                ancestors.add(parent)
                parent = layers[parent].parent_id
            intervals = [phase.range for phase in layer.phases]
            if layer.visible_range is not None:
                intervals.append(layer.visible_range)
                if any(phase.range.start_frame < layer.visible_range.start_frame
                       or phase.range.end_frame > layer.visible_range.end_frame for phase in layer.phases):
                    raise ValueError("图层阶段超出可见区间")
            end = max([0, *(interval.end_frame for interval in intervals),
                       *(track.keyframes[-1].frame for track in layer.tracks)])
            if limit is not None and end > limit:
                raise ValueError("图层时序超出画布时长")
        duration = self.canvas.duration_sec
        for step in self.motion_timeline:
            if step.layer_id is not None and step.layer_id not in layers:
                raise ValueError("动势步骤引用的图层不存在")
            interval = step.time_range_sec or (step.start_sec, step.end_sec)
            if ((limit is not None and step.frames and step.frames[1] > limit)
                    or (duration is not None and interval[1] is not None and interval[1] > duration + .001)):
                raise ValueError("动势步骤超出画布时长")
        for check in self.checks:
            if check.target not in layers or (limit is not None and check.frame >= limit):
                raise ValueError("检查点超出画布或引用了未知图层")
        return self


class AnalysisCard(CardModel):
    id: str = ""
    type_id: str
    perspective: Perspective
    kind: CardKind
    title_zh: str = ""
    observation_zh: str = ""
    inference_zh: str | None = ""
    takeaway_zh: str = ""
    terms: list[str] = Field(default_factory=list, max_length=24)
    evidence_refs: list[str] = Field(default_factory=list, max_length=16,
                                     validation_alias=AliasChoices("evidence_refs", "evidence_ids"))
    payload: E04PackagingPayload | None = None

    @model_validator(mode="after")
    def registered(self):
        meta = CARD_REGISTRY.get(self.type_id)
        if self.type_id in BLOCK_CARDS:
            meta = {"title_zh": BLOCK_CARDS[self.type_id], "kind": "standard", "perspective": "aigc"}
        if meta is None or self.kind != meta["kind"] or (
                self.kind != "topic" and self.perspective != meta["perspective"]):
            raise ValueError("卡片编号、视角或种类与注册表不一致")
        if (self.type_id == "E04") != (self.payload is not None):
            raise ValueError("仅 E04 需要包装字段")
        self.id = self.id or self.type_id
        self.title_zh = self.title_zh or meta["title_zh"]
        return self


class FourLensReport(CardModel):
    schema_version: Literal[1] = 1
    status: Literal["ready", "partial"] = "ready"
    overviews: dict[Perspective, str] = Field(default_factory=dict)
    e04_status: E04Status = "none"
    e04_note: str = ""
    cards: list[AnalysisCard] = Field(default_factory=list, max_length=23)
    model_used: str | None = None
    repaired_by: str | None = None
    analyzed_at: str | None = None

    @model_validator(mode="after")
    def unique_cards(self):
        if len({card.id for card in self.cards}) != len(self.cards) or len(
                {card.type_id for card in self.cards}) != len(self.cards):
            raise ValueError("同一镜头不能重复使用卡片 ID 或类型，X01 至多一张")
        if (self.e04_status == "active") != any(card.type_id == "E04" for card in self.cards):
            raise ValueError("E04 卡片与激活状态必须一致")
        for field in ("model_used", "repaired_by", "analyzed_at"):
            if getattr(self, field) == "":
                setattr(self, field, None)
        return self


def _resolve_skills_dir() -> Path:
    env_dir = os.environ.get("MZ_SKILLS_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser()
    return PROJECT_ROOT / "01_skills"


def load_skill_digests() -> dict[str, str]:
    skills_dir = _resolve_skills_dir()
    digests = {}
    for name, fallback in SKILL_DEFAULTS.items():
        try:
            text = (skills_dir / name / "SKILL.md").read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            text = ""
        match = re.search(r"^##\s+Prompt Rule Digest\s*\n(.*?)(?=^#{1,2}\s|\Z)", text, re.M | re.S)
        digests[name] = (match[1].strip() if match else "") or fallback
    return digests


def object_value(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    return value if isinstance(value, dict) else {}


def _list(value):
    return value if isinstance(value, list) else []


def _text(value):
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (float, int)) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, (list, dict)):
        items = value.values() if isinstance(value, dict) else value
        return _join(*map(_text, items))
    return ""


def _join(*parts):
    return "｜".join(dict.fromkeys(part.strip(" ｜") for part in parts if part and part.strip(" ｜")))


def _first(text):
    return re.split(r"[。；\n]", text, maxsplit=1)[0].strip()


SHOT_RANGE = re.compile(r"#?(\d+)(?:\s*[–—\-~～]\s*#?(\d+))?")
TIME_RANGE = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(?:s|秒)?\s*[–—\-~～至]\s*(\d+(?:\.\d+)?)", re.I)
SUBTITLE_WINDOW = re.compile(TIME_RANGE.pattern + r"\s*(?:s\b|秒)", re.I)


def _phase_for(blueprint, unit):
    phases = [item for item in _list(blueprint.get("structure_axis")) if isinstance(item, dict)]
    ordinal = unit.get("ordinal", 1)
    best, overlap = ({}, "", ""), 0.0
    for index, phase in enumerate(phases, 1):
        if phase.get("source_id") is not None and _text(phase["source_id"]) != _text(unit.get("source_id")):
            continue
        stage = f"第 {index}/{len(phases)} 幕"
        match = SHOT_RANGE.fullmatch(_text(phase.get("shots")))
        if match:
            start, end = int(match[1]), int(match[2] or match[1])
            if start <= ordinal <= end:
                role = "阶段开篇镜" if ordinal == start else "阶段收尾镜" if ordinal == end else "阶段推进镜"
                return phase, stage, f"幕内第 {ordinal - start + 1}/{end - start + 1} 镜 · {role}"
            continue
        if window := TIME_RANGE.search(_text(phase.get("time_range"))):
            start, end = map(float, window.groups())
            amount = min(end, unit.get("end_sec", 0)) - max(start, unit.get("start_sec", 0))
            if amount > overlap:
                role = ("阶段开篇镜" if unit["start_sec"] <= start else
                        "阶段收尾镜" if unit["end_sec"] >= end else "阶段推进镜")
                best, overlap = (phase, stage, role), amount
    return best


def unit_blocks(unit):
    return {key[:3]: (key, object_value(value)) for key, value in object_value(unit.get("lego_blocks_json")).items()}


def _block_text(block, field="summary_zh"):
    return _text(block.get(field) or (block.get("prompt_zh") if field == "summary_zh" else ""))


PACKAGING_SIGNAL = re.compile(
    r"全息(?:扫描)?\s*UI|\bHUD\b|发光\s*HUD|数据叠层|(?:平面)?图文卡|字幕卡|二维|平面动效|"
    r"片尾(?:落版|图文)|(?:黄色|风格化|醒目)大字|情绪导语|品牌(?:标志|Logo)(?:浮现|淡入)|Super\s*大字|"
    r"透明序列帧|蒙版转场|关键帧动效|(?:纯黑|黑底).{0,20}(?:Logo|标志|落版|图文)|"
    r"Logo\s*落版|说明字幕|动态(?:分屏|图形|包装)", re.I,
)
PHYSICAL_CARRIER = re.compile(r"展台|展板|讲台|球衣|胸牌|手写信|纸|门头|横幅|墙面|屏幕")
LAYER_ACTION = re.compile(r"后期|叠在|叠加|叠化|浮现|浮于|落版|弹出|滑入|覆盖|擦出|遮罩", re.I)
SUBTITLE_TEXT = re.compile(r"对白字幕|口播字幕|双语.{0,6}字幕|底[部缘端].{0,14}(?:字幕|小字)")
NEGATED = re.compile(r"(?:没有|未见|不含|无明显|无复杂|无后期|非后期|不做|未加|无).{0,9}$")
CARRIER_ACTION = re.compile(r"印(?:有|着|刷)?|写(?:有|着)?|配有|贴(?:有|着)?|刻(?:有|着)?|显示|播放|上的|中的|呈现")


def _negated(line, at):
    prefix = line[max(0, at - 16):at]
    return bool(NEGATED.search(re.sub(r"无(?:缝|边|衬线)", "", prefix)))


def overlay_evidence(blocks):
    for code in ("B01", "B05", "B07", "B10"):
        key, block = blocks.get(code, ("", {}))
        for field in ("summary_zh", "plain_why_zh", "composition", "cut_plain_zh"):
            raw = _text(block.get(field))
            for line in re.split(r"[。；！？，;!?\n]|(?:但|而)(?=后期)", raw):
                for hit in PACKAGING_SIGNAL.finditer(line):
                    if _negated(line, hit.start()):
                        continue
                    if hit[0] == "说明字幕" and SUBTITLE_TEXT.search(line):
                        continue
                    near = line[max(0, hit.start() - 18):hit.end() + 10]
                    physical = PHYSICAL_CARRIER.search(near)
                    if physical and (
                        CARRIER_ACTION.search(near) or not LAYER_ACTION.search(near.replace(hit[0], ""))
                    ):
                        continue
                    return hit[0], line.strip(), key
    return None


def _transcript_text(unit):
    transcript = object_value(unit.get("transcript_json"))
    return _text(transcript.get("text")) or " ".join(
        _text(segment.get("text")) for segment in _list(transcript.get("segments")) if isinstance(segment, dict)
    ).strip()


def _packaging(work, unit, blocks):
    explicit = overlay_evidence(blocks)
    if explicit:
        signal, line, evidence = explicit
        return "active", line, (signal, evidence)
    if unit.get("unit_type") != "shot":
        return "none", NO_PACKAGING_NOTE, None
    policy = _text(object_value(work.get("packaging_notes_json")).get("subtitle_packaging"))
    start, end = unit.get("start_sec", 0), unit.get("end_sec", 0)
    for window in SUBTITLE_WINDOW.finditer(policy):
        left, right = map(float, window.groups())
        if min(right, end) - max(left, start) > .1 + 1e-9:
            return "subtitle_only", f"限时字幕包装段（源片 {left:g}–{right:g}s）", None
    _, audio = blocks.get("B10", ("", {}))
    local = _join(*(_text(audio.get(field)) for field in ("summary_zh", "plain_why_zh", "cut_plain_zh")))
    has_subtitles = any(not _negated(local, hit.start()) for hit in SUBTITLE_TEXT.finditer(local))
    if has_subtitles or (re.search(r"全程.{0,24}(?:字幕|小字)", policy) and _transcript_text(unit)):
        return "subtitle_only", SUBTITLE_NOTE, None
    return "none", NO_PACKAGING_NOTE, None


def _compile_e04(card, unit):
    from .compilers import compile_packaging_prompt

    payload = card["payload"]
    for engine in ("hyperframes", "remotion"):
        payload[f"{engine}_prompt"] = compile_packaging_prompt(payload, engine=engine, unit=unit)["prompt_zh"]


def _duration(unit):
    physics = object_value(unit.get("physics_json"))
    return physics.get("shot_duration") or unit.get("end_sec", 0) - unit.get("start_sec", 0)


def _rhythm(unit, siblings, rhythm):
    duration = _duration(unit)
    if unit.get("unit_type") != "shot" or duration <= 0:
        return ""
    spans = [span for row in siblings if row.get("unit_type") == "shot" and (span := _duration(row)) > 0]
    average = rhythm.get("mean_shot_sec") or (mean(spans) if spans else 0)
    median = rhythm.get("median_shot_sec")
    band = ("极短闪切" if duration < 1 else "高频快切" if duration < 3 else
            "中稳叙事镜" if duration <= 6 else "喘息/压迫长镜")
    return _join(f"{duration:.2f}s · {band}",
                 f"全片均镜 {average:.2f}s 的 {duration / average:.2f}×" if isinstance(average, (float, int)) and average > 0 else "",
                 f"全片镜长中位数 {median:.2f}s" if isinstance(median, (int, float)) and median > 0 else "")


def neighbor_units(unit, siblings):
    ordinal = unit.get("ordinal", 1)
    by_offset = {row.get("ordinal", 1) - ordinal: row for row in siblings
                 if row.get("source_id") == unit.get("source_id") and row.get("unit_type") == unit.get("unit_type")}
    return by_offset.get(-1), by_offset.get(1)


TEMPERATURE = {"warm": "暖", "cool": "冷", "neutral": "中性"}


def _color_changes(unit, siblings):
    physics = object_value(unit.get("physics_json"))
    messages = []
    for neighbor, before in zip(neighbor_units(unit, siblings), (True, False)):
        if neighbor is None:
            continue
        other = object_value(neighbor.get("physics_json"))
        first, second = (other, physics) if before else (physics, other)
        label = f"与{'上一' if before else '下一'}镜 #{neighbor.get('ordinal', '')}"
        a, b = (item.get("temperature") for item in (first, second))
        x, y = (item.get("contrast") for item in (first, second))
        if a in TEMPERATURE and b in TEMPERATURE and a != b:
            messages.append(f"{label}色温切换：{TEMPERATURE[a]}→{TEMPERATURE[b]}")
        if isinstance(x, (int, float)) and isinstance(y, (int, float)) and abs(x - y) > .25:
            messages.append(f"{label}反差跳变 {y - x:+.2f}")
    return messages


def _motion_info(physics, start):
    curve = [point for point in _list(physics.get("motion_curve")) if isinstance(point, dict)
             and isinstance(point.get("energy"), (int, float))]
    if not curve:
        return "", "", bool(physics.get("motion_energy_peak", 0) >= 2)
    peak = max(curve, key=lambda point: point["energy"])
    motion = peak["energy"] >= 2
    edge = max(1, len(curve) // 5)
    windows = [curve[:edge], curve[edge:-edge], curve[-edge:]]
    values = [mean(point["energy"] for point in window) for window in windows if window]
    energy = "起 / 中 / 落幅光流 " + " / ".join(f"{value:.2f}" for value in values) if len(values) == 3 else ""
    point_time = peak.get("time_sec")
    peak_note = f"动势峰值在镜内 {max(0, point_time - start):.2f}s" if motion and isinstance(point_time, (float, int)) else ""
    return energy, peak_note, motion


def _block_cards(unit, blocks):
    still = unit.get("unit_type") == "still"
    return [
        {"id": code, "type_id": code, "perspective": "aigc", "kind": "standard", "title_zh": BLOCK_CARDS[code],
         "observation_zh": _block_text(block), "inference_zh": _block_text(block, "plain_why_zh"),
         "takeaway_zh": _block_text(block, "prompt_zh"), "terms": _list(block.get("terms")),
         "evidence_refs": [key], "payload": None}
        for code, (key, block) in sorted(blocks.items()) if code in BLOCK_CARDS and (not still or code <= "B07")
    ]


def _packaging_card_payload(unit, line, signal, evidence):
    physics = object_value(unit.get("physics_json"))
    duration = _duration(unit)
    return {
        "canvas": {key: physics[key] for key in ("width", "height", "fps", "aspect_ratio") if physics.get(key)}
        | ({"duration_sec": duration} if duration > 0 else {}),
        "intent_zh": f"按源镜对齐{signal}的叠层或全画幅包装。",
        "layer_stack": [
            {"id": "footage", "z_index": 0, "role": "实拍底板或画布", "description": "使用原片确定底板内容"},
            {"id": "graphic", "z_index": 10, "role": signal, "description": line, "evidence_ids": [evidence]},
        ],
        "motion_timeline": [{"phase": "核对可见区间", "action": "逐帧确认入场、保持和退场，只实现能从源镜确认的动作。"}],
        "unknowns": ["旧拆解未记录包装的精确图层边界、逐帧曲线和字形参数。"],
    }


def project_unit_four_lens(work, unit, sibling_units=()) -> dict:
    work = work or {}
    siblings = tuple(sibling_units)
    blueprint = object_value(work.get("commercial_blueprint_json"))
    machine = object_value(blueprint.get("analysis_v1"))
    blueprint = {**machine, **blueprint}
    phase, stage, role = _phase_for(blueprint, unit)
    rhythm = object_value(blueprint.get("rhythm_profile"))
    physics = object_value(unit.get("physics_json"))
    blocks = unit_blocks(unit)
    b = {f"B{i:02}": blocks.get(f"B{i:02}", ("", {}))[1] for i in range(1, 11)}
    medium, subject, wardrobe, gaze, optics, light, space, action, camera, sound = b.values()
    still = unit.get("unit_type") == "still"
    ordinal = unit.get("ordinal", 1)
    cards = []

    def add(code, observation="", inference="", takeaway="", *, sources=(), payload=None):
        keys = [blocks[k][0] for k in sources if k in blocks]
        terms = list(dict.fromkeys(term for k in sources for term in _list(b[k].get("terms")) if isinstance(term, str)))
        cards.append({"id": code, "type_id": code, **CARD_REGISTRY[code], "observation_zh": observation,
                      "inference_zh": inference, "takeaway_zh": takeaway, "terms": terms,
                      "evidence_refs": keys, "payload": payload})

    def ref(text):
        return bool(re.search(rf"#{ordinal}(?!\d)", text))

    hook = _text(blueprint.get("hook_3s"))
    position = _join(_text(blueprint.get("track_role")), _text(blueprint.get("target_audience")),
                     stage, _text(phase.get("phase")), _text(phase.get("time_range")), _text(phase.get("shots")), role)
    if not position:
        work_index = next((index for index, row in enumerate(siblings, 1) if row is unit or (
            unit.get("id") is not None and row.get("id") == unit["id"])), None)
        total = len(siblings) + (work_index is None)
        current = str(work_index or ordinal)
        if work_index is not None or ordinal <= total:
            current += f"/{total}"
        position = f"作品第 {current} {'张参考静图' if still else '镜'}（暂缺全片结构定位）"
    hook_note = f"前 3 秒钩子：{hook}" if hook and not still and (unit.get("start_sec", 0) < 3 or ref(hook)) else ""
    add("D01", position, hook_note, sources=("B01",))
    highlights = [
        *_list(rhythm.get("motion_energy_peaks")), *_list(blueprint.get("motion_energy_peaks")),
        *_list(rhythm.get("longest_shots")), *_list(blueprint.get("longest_shots")),
        object_value(rhythm.get("longest_shot")), object_value(blueprint.get("longest_shot")),
    ]
    accent = next((_text(item.get("note")) for item in highlights if isinstance(item, dict) and _text(item.get("note"))
                   and any(re.fullmatch(rf"#?{ordinal}", _text(item.get(key))) for key in
                           ("ordinal", "shot", "shot_index", "shot_ordinal", "unit_ordinal"))), "")
    purpose = _text(phase.get("purpose_plain_zh")) or _join(
        _block_text(medium, "plain_why_zh"), _block_text(sound, "cut_plain_zh"))
    add("D02", _join(f"本镜重音：{accent}" if accent else "", _block_text(subject)), purpose,
        sources=("B01", "B02", "B10"))
    selection_codes = ("B05", "B07", "B02", "B04")
    intent_pattern = re.compile(r"遮挡|藏(?:脸|住)|隐(?:藏|去)|遮(?:脸|住)|取舍|调度|只给|只露|反差反衬|前景遮|窥视|延迟揭示|背影")
    decisions = {k: _block_text(b[k], "plain_why_zh") for k in selection_codes
                 if intent_pattern.search(_join(_block_text(b[k], "plain_why_zh"), _block_text(b[k])))}
    if any(k in decisions for k in selection_codes[:3]):
        add("D03", _join(_text(optics.get("composition")), _block_text(space), _block_text(subject)),
            _join(*decisions.values()), sources=selection_codes)

    optical = _join(*(_text(optics.get(field)) for field in ("shot_size", "focal_feel", "camera_distance", "camera_angle")))
    size = f"{physics['width']}×{physics['height']}" if physics.get("width") and physics.get("height") else ""
    fps = physics.get("fps")
    add("S01", _join(optical or _block_text(optics), _text(physics.get("aspect_ratio")), size,
                     f"{fps:g} fps" if isinstance(fps, (int, float)) and fps > 0 else ""),
        _block_text(optics, "plain_why_zh"), sources=("B05",))
    add("S02", _join(_text(optics.get("composition")), _block_text(space)), _block_text(space, "plain_why_zh"),
        sources=("B05", "B07"))
    contrast = physics.get("contrast")
    thermal = TEMPERATURE.get(physics.get("temperature"), "")
    tonal = _join(f"{thermal}色调" if thermal else "", _text(physics.get("tonal_key")),
                  f"反差 {contrast:.2f}" if isinstance(contrast, (float, int)) else "")
    palette = " ".join(_text(item.get("hex")) for item in _list(physics.get("palette")) if isinstance(item, dict))
    add("S03", _join(_block_text(light), _block_text(wardrobe), _block_text(medium), tonal, palette),
        _block_text(light, "plain_why_zh"), sources=("B06", "B03", "B01"))
    energy, motion_peak, motion = _motion_info(physics, unit.get("start_sec", 0))
    camera_text = _block_text(camera)
    fixed = re.search(r"始终固定|完全固定|固定机位|固定镜头|无(?:明显)?运镜", camera_text)
    specific_move = re.search(r"跟拍|推轨|推镜|拉镜|摇(?:镜|摄)|横移|侧移|移动|环绕|升降|手持|移焦|变焦|焦点转移|后退|推进", camera_text)
    if not still and ((specific_move and not fixed) or (motion and not fixed)):
        readings = [f"{label}锐度 {physics[key]:.2f}" for label, key in zip(
            ("起幅", "落幅"), ("start_sharpness", "end_sharpness")) if isinstance(physics.get(key), (int, float))]
        add("S04", _join(camera_text, energy, *readings),
            _block_text(camera, "plain_why_zh") or ("光流反映画面运动，机位轨迹仍需看背景参照。" if motion else ""),
            sources=("B09",))
    performance = _join(_block_text(subject), _block_text(gaze), _block_text(action) if not still else "")
    if (re.search(r"人物|角色|访谈|演员|受访|主持|男|女|旅人|主角|眼神|视线|面部|表情|转头|抬手|步伐|坐姿|肢体", performance)
            and not re.search(r"无人(?:物|出镜)|无可见人物|无人物主体", performance)):
        beats = [beat for beat in _list(action.get("timeline")) if isinstance(beat, dict)]
        movement = _join(*(_join(_text(beat.get("weight_shift")), _text(beat.get("response"))) for beat in beats))
        add("S05", _join(performance, movement), _block_text(gaze, "plain_why_zh"),
            sources=("B02", "B04", "B08"))

    pace = _rhythm(unit, siblings, rhythm)
    cut = _block_text(sound, "cut_plain_zh")
    motion_beats = [beat for beat in _list(action.get("timeline")) if isinstance(beat, dict)]
    beats = ""
    if motion_beats:
        beats = _join("起手 " + _join(_text(motion_beats[0].get("weight_shift")), _text(motion_beats[0].get("exertion"))),
                      "收势 " + _join(_text(motion_beats[-1].get("response")), _text(motion_beats[-1].get("follow_through"))))
    add("E01", _join("决定性瞬间", _block_text(gaze), _block_text(subject)) if still else
        _join(beats, _block_text(action), motion_peak), "" if still else cut, sources=("B08", "B10"))
    phase_edit = _text(phase.get("edit_logic_zh"))
    local_edit = _join(*(clause.strip() for clause in re.split(r"[。；;\n]", phase_edit) if ref(clause)))
    has_audio = bool(physics.get("has_audio")) and not still
    dialogue = _transcript_text(unit) if has_audio else ""
    audio = "静图无音轨" if still else f"转写：{dialogue}" if dialogue else "有音轨，暂无对白转写" if has_audio else "无音轨"
    audio_manual = _text(blueprint.get("audio_edit_manual_zh"))
    add("E02", _join("图集承接节奏" if still else pace, audio,
                     _block_text(sound) if has_audio else "", _text(sound.get("sound_sources")) if has_audio else ""),
        _join(local_edit or phase_edit, cut), f"全片节奏总则：{audio_manual}" if audio_manual else "", sources=("B10",))
    transitions = _color_changes(unit, siblings) if not still else []
    style_text = _join(_block_text(medium), _block_text(light))
    grade = re.search(r"调色|胶片|青橙|低饱和|去饱和|冷暖对比|风格化|漂白旁路|高反差|低反差|双色调", style_text)
    if transitions or grade:
        add("E03", _join(*transitions, style_text if grade else "", tonal, palette),
            _block_text(medium, "plain_why_zh") if grade else "", sources=("B01", "B06"))
    packaging_status, packaging_note, evidence = _packaging(work, unit, blocks)
    if evidence:
        signal, key = evidence
        payload = _packaging_card_payload(unit, packaging_note, signal, key)
        add("E04", packaging_note, takeaway="独立分层，按原镜逐帧复核入场、保持与退场。",
            sources=(key[:3],), payload=payload)
        _compile_e04(cards[-1], unit)
    block_cards = _block_cards(unit, blocks)
    cards.extend(block_cards)
    overviews = {
        "idea": _join(position, _first(accent or purpose), _first(hook_note)),
        "shoot": _join(optical, _first(_block_text(light)), _first(camera_text if not still and specific_move else
                                                                 _text(optics.get("composition")) or _block_text(space)), tonal),
        "edit": _join(pace, _first(cut or local_edit or phase_edit), *transitions[:1],
                      packaging_note if packaging_status != "none" else ""),
        "aigc": _join(*(_first(card["observation_zh"]) for card in block_cards if card["type_id"] in {"B01", "B02", "B05", "B08"})),
    }
    return _assemble_view(unit, {
        "schema_version": 1, "source": "projected", "cards": cards, "overviews": overviews,
        "status": "ready" if all(overviews.values()) else "partial",
        "e04_status": packaging_status, "e04_note": packaging_note,
    })


def _assemble_view(unit, view):
    overview = object_value(unit.get("overview_json"))
    manual = object_value(overview.get("overviews"))
    overviews = {lens: view["overviews"].get(lens, "") for lens in PERSPECTIVES}
    mode = overview.get("mode")
    old_lens = "shoot" if mode == "live_action" else mode or "aigc"
    if old_lens not in manual and old_lens in overviews and overview.get("summary_zh"):
        overviews[old_lens] = _text(overview["summary_zh"])
    overviews.update({lens: manual[lens] for lens in PERSPECTIVES if isinstance(manual.get(lens), str) and manual[lens].strip()})
    sections = [(LENS_LABELS[key], value) for key, value in overviews.items()]
    compiled = object_value(unit.get("compiled_prompts_json"))
    prompts = ("static_asset", "minimax_h3", "seedance_25") if unit.get("unit_type") == "still" else (
        "minimax_h3", "seedance_25", "static_asset")
    blocks = unit_blocks(unit)
    for language, label in (("zh", "中文提示词"), ("en", "English Prompt")):
        field = f"prompt_{language}"
        prompt = _text(overview.get(f"full_{field}")) or next(
            (_text(object_value(compiled.get(engine)).get(field)) for engine in prompts
             if object_value(compiled.get(engine)).get(field)), "")
        fallback = "。".join(_block_text(block, field) for code, (_, block) in sorted(blocks.items())
                           if (unit.get("unit_type") != "still" or code <= "B07") and _block_text(block, field))
        sections.append((label, prompt or fallback))
    for card in view["cards"]:
        if card["type_id"] == "E04":
            sections.extend((label, card["payload"].get(f"{engine}_prompt")) for engine, label in
                            (("hyperframes", "HyperFrames 包装反推"), ("remotion", "Remotion 包装反推")))
    bundle = "\n\n".join(f"【{label}】\n{value}" for label, value in sections if value)
    return {**view, "overviews": overviews, "bundle_zh": _text(overview.get("bundle_zh")) or bundle}


def validate_deep_report(value, unit, *, source=None, evidence_ids=None, packaging_refs=None):
    """校验模型或手动提交的报告，为读取与持久化提供同一份规范结构。"""
    data = dict(value)
    declared_source = data.pop("source", source)
    if declared_source != "deep_v1":
        raise ValueError("分析卡来源须为 deep_v1")
    report = FourLensReport.model_validate(data)
    still = unit.get("unit_type") == "still"
    has_audio = not still and bool(object_value(unit.get("physics_json")).get("has_audio"))
    for card in report.cards:
        if still and card.type_id in {"S04", "B08", "B09", "B10"}:
            raise ValueError("静图不能包含视频运镜或声画卡")
        if evidence_ids is not None and not set(card.evidence_refs).issubset(evidence_ids):
            raise ValueError("卡片引用了未提供的镜头证据")
        if card.type_id == "X01" and not card.evidence_refs:
            raise ValueError("专题卡需要可复看的证据")
        audio_claim = _join(card.observation_zh, card.inference_zh or "", card.takeaway_zh, *card.terms)
        for clause in re.split(r"[。；，！、\n]", audio_claim):
            sound = re.search(r"拟音|Foley|Whoosh|脚步声|摩擦声|环境声|音效|声桥|J-cut|L-cut|BGM", clause, re.I)
            if not has_audio and sound and not _negated(clause, sound.start()):
                raise ValueError("无音轨时不能断言拟音或其他声画事件")
        payload = card.payload
        if payload is None:
            continue
        overlay = [layer for layer in payload.layer_stack
                   if (not re.search(
                       r"^(?:background|footage|audio|subtitle|subject)$|底板|普通字幕|对白字幕|实景|水印|^实拍$",
                       layer.role, re.I) and (layer.role or re.search(
                           r"title|super|hud|graphic|logo|overlay|mask|包装|大字|图文", layer.id, re.I)))]
        timed_steps = [step for step in payload.motion_timeline if step.action and
                       (step.frames or step.time_range_sec or step.start_sec is not None)]
        timed = timed_steps or any(layer.visible_range or layer.phases or layer.tracks for layer in overlay)
        refs = set(card.evidence_refs) | {ref for layer in overlay for ref in layer.evidence_ids} | {
            ref for step in timed_steps for ref in step.evidence_ids}
        if not overlay or not timed or not refs:
            raise ValueError("E04 须有独立包装层、时序和本镜证据")
        start, end = unit.get("start_sec", 0), unit.get("end_sec", 0)
        if end > start:
            for layer in payload.layer_stack:
                if layer.src_start_ms is not None and not (
                        start * 1000 - 1 <= layer.src_start_ms < layer.src_end_ms <= end * 1000 + 1):
                    raise ValueError("包装层证据超出本镜的源片时间")
        if evidence_ids is not None:
            if not refs.issubset(evidence_ids) or not refs.intersection(packaging_refs or ()):
                raise ValueError("E04 须引用本镜的包装文字记录或跨帧证据")
        if not has_audio and payload.audio_sync_cues:
            raise ValueError("无音轨时不能提供包装声效同步")
    result = report.model_dump(mode="json", by_alias=True, exclude_none=True)
    result["source"] = declared_source
    if not result["e04_note"]:
        result["e04_note"] = {"none": NO_PACKAGING_NOTE, "subtitle_only": SUBTITLE_NOTE, "active": ""}[report.e04_status]
    for card in result["cards"]:
        if card["type_id"] == "E04":
            _compile_e04(card, unit)
            result["e04_note"] = result["e04_note"] or card["observation_zh"] or card["title_zh"]
    return result


def build_four_lens_view(work, unit, sibling_units=()):
    stored = object_value(unit.get("analysis_cards_json"))
    if stored.get("source") == "deep_v1" and stored.get("cards"):
        try:
            report = validate_deep_report(stored, unit)
        except ValueError:
            return project_unit_four_lens(work, unit, sibling_units)
        for card in report["cards"]:
            card.setdefault("payload", None)
        present = {card["type_id"] for card in report["cards"]}
        report["cards"].extend(card for card in _block_cards(unit, unit_blocks(unit)) if card["type_id"] not in present)
        for lens in PERSPECTIVES:
            if lens not in report["overviews"]:
                report["overviews"][lens] = _join(*(_first(card["observation_zh"]) for card in report["cards"]
                                                     if card["perspective"] == lens))
        return _assemble_view(unit, report)
    return project_unit_four_lens(work, unit, sibling_units)
