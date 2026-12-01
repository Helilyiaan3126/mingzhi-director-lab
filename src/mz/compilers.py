import math
import re
from copy import deepcopy
from typing import Literal

from .llm_router import BLOCK_GUIDE, MagpieRouter, RouterError
from .ontology_seed import seed_entries

H3_STYLE_ROUTES = (
    ("h3-physics-director", ("气动", "强风", "穿云", "高速追拍", "飞行", "aerodynamic")),
    ("h3-combat-director", ("武侠", "交手", "拆招", "格斗", "combat", "sakuga")),
    ("h3-cinematic-drama-director", ("真人", "文戏", "微表情", "对白", "dialogue", "live action")),
    ("h3-oriental-poetics-director", ("国风", "东方", "廊柱", "古琴", "水墨", "eastern")),
    ("h3-jpcg-aesthetic-director", ("日系", "半写实cg", "青春", "奇幻觉醒", "japanese", "3d cg")),
    ("h3-asset-image-director", ("静态资产", "三视图", "定妆", "character sheet")),
)
BASELINES = {"local_cobijada": (1344, 768), "cloud_u32": (1920, 1088)}
HEADINGS = ("场景与首帧", "机位与环境力场", "时间轴", "画风与音频")
SLOT_PLAN = (
    ("identity", "锁脸", "独立胸上或近景，清晰发缘，人脸占图约 25%–55%。"),
    ("silhouette", "体型与衣装", "单独全身图或从三视图无损拆出的独立裁切，给清楚的服装轮廓。"),
    ("texture", "高频衣纹或道具", "无损近摄切片，对齐角色的材质与受光。"),
    ("environment", "空间与开场", "优先独立空景。像素级首帧模式可另用人景共光的起势剧照。"),
)
SLOW = re.compile(r"慢动作|升格|慢镜头|slow[\s_‑–-]*mo(?:tion)?\b|over[\s-]*crank\w*\b", re.I)
ENDPOINTS = re.compile(
    r"首尾帧|首帧|起始帧|尾帧|结束帧|first\s*(?:and\s*last\s*)?frame|last\s*frame|"
    r"start[_\s-]*frame|end[_\s-]*frame|first[_\s-]*frame|last[_\s-]*frame|fl2va", re.I,
)
IMAGE_TAG = re.compile(r"@(?:image|图)\s*(\d+)|<Picture\s+(\d+)>", re.I)
ENTITY_NEGATION = re.compile(
    r"(?:不要|不得出现|禁止出现|避免出现|没有|无|不出现|去掉|移除)\s*([^，。；\n、！？]+)"
    r"|\b(?:no|without|avoid)\s+([^,.!\n]+)", re.I,
)
PERMITTED_NEGATION = re.compile(
    r"^(?:配乐|背景音乐|音乐|对白|台词|声音|氛围铺底|字幕|降速|停顿|折返|原路折返|低频慢漂|"
    r"music\b|bgm\b|dialogue\b|subtitles?\b|slow(?:ing)?\b|paus\w*\b|revers\w*\b)", re.I,
)


class CompileError(ValueError):
    def __init__(self, message, issues=None):
        super().__init__(message)
        self.issues = issues or []


def clean_prompt(text):
    text = re.split(r"(?:negative\s*prompt|负面提示词|负向提示词)\s*[:：]", text, maxsplit=1, flags=re.I)[0]
    text = re.sub(r"<(?:lora|lyco|embedding):[^>]+>", "", text, flags=re.I)
    text = re.sub(r"\(([^():]+):[+-]?\d+(?:\.\d+)?\)", r"\1", text)
    text = re.sub(r"\bBREAK\b", "", text)
    text = re.sub(r"(?m)^\s*Steps:\s*\d+[^\n]*$", "", text, flags=re.I)
    text = re.sub(r"\b(?:Steps|CFG(?: scale)?|Seed|Size|Sampler)\s*:\s*[^,\n]+,?\s*", "", text, flags=re.I)
    text = re.sub(r"(?<!\S)--no\b[^\n]*", "", text, flags=re.I)
    text = re.sub(
        r"(?<!\S)--(?:ar|aspect|v|version|niji|s|stylize|p|profile|sref|cref|oref|ow|sw|cw|q|quality|"
        r"seed|chaos|c|weird|w|iw)\b(?:[ \t]+(?!-)[^\s，。；,;]+)?", "", text, flags=re.I,
    )
    text = re.sub(r"(?<!\S)--(?:hd|raw|style\s+raw|tile|repeat|draft|fast|relax|turbo)\b", "", text, flags=re.I)
    return re.sub(r"[ \t]+", " ", text).strip(" ,，;；\n")


def _match_alias(text, alias):
    if re.search(r"[\u3400-\u9fff]", alias):
        return alias.casefold() in text.casefold()
    return bool(re.search(r"(?<![\w-])" + re.escape(alias) + r"(?![\w-])", text, re.I))


class GuardrailLinter:
    def __init__(self, terms=None):
        self.terms = tuple(seed_entries()) + tuple(terms or ())

    def lint(self, text, *, target, baseline="local_cobijada", term_names=(), duration=8):
        issues, matched = [], {}
        for entry in self.terms:
            group, canonical = entry["mutex_group"], entry["canonical"]
            aliases = entry.get("aliases", entry.get("aliases_json", []))
            if group and any(_match_alias(text, alias) or alias.casefold() in term_names
                             for alias in [canonical, *aliases]):
                matched.setdefault(group, set()).add(canonical)
        for group, choices in matched.items():
            if len(choices) > 1:
                issues.append({"code": group, "severity": "error", "message": "互斥词：" + " / ".join(sorted(choices))})
        if target == "minimax_h3":
            if baseline == "local_cobijada" and SLOW.search(text):
                issues.append({"code": "cobijada_speed", "severity": "error", "message": "本机 Cobijada 禁用慢动作与升格词。"})
            entities = [value.strip() for match in ENTITY_NEGATION.finditer(text)
                        if (value := next(part for part in match.groups() if part is not None))
                        and not PERMITTED_NEGATION.match(value)]
            if entities:
                issues.append({"code": "visual_negation", "severity": "warning", "message": "改成可见的正向描述：" + " / ".join(entities)})
            count = len(re.sub(r"\s+", "", text))
            if not 900 <= count <= 1300:
                issues.append({"code": "h3_length", "severity": "warning",
                               "message": f"当前 {count} 字。常规单镜建议 900–1300 字" +
                                          ("，约 5 秒静戏可用 500–800 字。" if duration <= 5.3 else "。")})
        elif target == "seedance_25" and ENDPOINTS.search(text):
            issues.append({"code": "seedance_endpoint", "severity": "error", "message": "Seedance 2.5 使用多图分工参考模式。"})
        return issues


def _block_key(key):
    if key in BLOCK_GUIDE:
        return key
    for name in BLOCK_GUIDE:
        if name[:3] == key:
            return name
    raise CompileError(f"未知积木：{key}")


def remix_lego_blocks(base_blocks, locks=(), overrides=None):
    base = {_block_key(key): deepcopy(block) for key, block in base_blocks.items()}
    locked = {_block_key(key) for key in locks if not isinstance(locks, dict) or locks[key]}
    for raw_key, override in (overrides or {}).items():
        key = _block_key(raw_key)
        if key in locked:
            continue
        if not isinstance(override, dict):
            raise CompileError(f"{key} 的替换内容必须是字段对象")
        original = base.get(key, {})
        if "prompt_zh" in override or "prompt_en" in override:
            original = {**original, "terms": []}
        base[key] = {**original, **deepcopy(override)}
    return {key: base[key] for key in BLOCK_GUIDE if key in base}


def _block(blocks, short):
    return blocks.get(_block_key(short), {})


def _line(blocks, *keys, language="zh"):
    parts = [clean_prompt(_block(blocks, key).get(f"prompt_{language}", "") or
                          (_block(blocks, key).get("summary_zh", "") if language == "zh" else ""))
             for key in keys]
    separator = "。" if language == "zh" else ". "
    return separator.join(part.rstrip("。.;；") for part in parts if part)


def _references(options, max_slots=4):
    refs = options.get("references", [])
    if not isinstance(refs, list) or len(refs) > max_slots:
        raise CompileError(f"references 应为数组，最多 {max_slots} 张")
    result = []
    for index, ref in enumerate(refs, 1):
        if not isinstance(ref, dict) or not isinstance(ref.get("role"), str) or not ref["role"].strip():
            raise CompileError("每个参考槽必须填写 role")
        if ref.get("label") is not None and not isinstance(ref["label"], str):
            raise CompileError("参考槽 label 必须为字符串")
        result.append({"slot": index, **{key: ref[key] for key in ("role", "label", "unit_id", "frame_index") if key in ref}})
    return result


def _duration(unit, options):
    value = options.get("duration_sec", (unit or {}).get("end_sec", 0) - (unit or {}).get("start_sec", 0) or 8)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise CompileError("duration_sec 必须为有限正数")
    return value


def h3_frame_grid(seconds):
    frames = 17 * max(0, math.floor((seconds * 24 - 5) / 17 + .5)) + 5
    return {"fps": 24, "frames": frames, "duration_sec": frames / 24, "requested_sec": seconds}


def _as_sentence(text):
    if not text:
        return ""
    return text if text.endswith(("。", "！", "？", ".", "!", "?")) else text + "。"


def static_asset(blocks, *, unit=None, options=None, router=None):
    design = ("B01", "B02", "B03", "B04", "B05", "B06", "B07")
    zh, en = _line(blocks, *design), _line(blocks, *design, language="en")
    anchors = [
        {"slot": index, "key": key, "role": role, "guidance_zh": guidance}
        for index, (key, role, guidance) in enumerate(SLOT_PLAN, 1)
    ]
    return {
        "prompt_zh": zh, "prompt_en": en,
        "remix_template": {
            "template_zh": "以{主体}为主语，保留身份辨识点。使用{媒介风格}呈现，构图由目标画面决定。" + _as_sentence(_line(blocks, "B05", "B06", "B07")),
            "template_en": "Depict {subject}, retaining identity cues, in {medium_style}. Frame for the target scene. " +
                           _line(blocks, "B05", "B06", "B07", language="en"),
            "subject": {"zh": _line(blocks, "B02", "B03", "B04"), "en": _line(blocks, "B02", "B03", "B04", language="en")},
            "style": {"zh": _line(blocks, "B01"), "en": _line(blocks, "B01", language="en")},
        },
        "reference_slots": anchors,
    }


def _motion_beats(blocks, duration):
    beats = _block(blocks, "B08").get("timeline", [])
    if beats:
        if not all(isinstance(beat, dict) and isinstance(beat.get("start_sec"), (float, int))
                   and isinstance(beat.get("end_sec"), (float, int)) for beat in beats):
            raise CompileError("B08 时间轴必须包含有效秒数")
        source_end = beats[-1]["end_sec"]
        if source_end <= 0:
            raise CompileError("B08 时间轴结束时间必须大于零")
        starts = [beat["start_sec"] for beat in beats]
        ends = [beat["end_sec"] for beat in beats]
        if not all(0 <= left < right and (index == 0 or left >= ends[index - 1])
                   for index, (left, right) in enumerate(zip(starts, ends))):
            raise CompileError("B08 时间轴必须按镜头内秒数递增且不重叠")
        scale = duration / source_end
        return [{
            "start_sec": 0 if index == 0 else starts[index] * scale,
            "end_sec": starts[index + 1] * scale if index + 1 < len(beats) else duration,
            "action": "，".join(clean_prompt(beat[key]) for key in ("weight_shift", "exertion", "response", "follow_through")
                               if beat.get(key)),
        } for index, beat in enumerate(beats)]
    opening = min(.5, duration / 4)
    times = (0, opening, duration * .55, duration * .8, duration)
    actions = (
        "从已发生的姿态开始，眼神或衣料接住开场的第一下动势",
        _line(blocks, "B08", "B04") or "承力点带动重心，视线和躯干先后跟上当前动作",
        "动作抵达接触点，受力变化传到衣料和周围道具",
        "保留动作与环境余势，沿当前方向延续至切出",
    )
    return [{"start_sec": round(start, 3), "end_sec": round(end, 3), "action": action}
            for start, end, action in zip(times, times[1:], actions)]


def _h3_beats(blocks, duration):
    beats = _motion_beats(blocks, duration)
    while len(beats) > 5:
        index = min(range(len(beats) - 1), key=lambda i: beats[i + 1]["end_sec"] - beats[i]["start_sec"])
        left, right = beats[index:index + 2]
        beats[index:index + 2] = [{
            "start_sec": left["start_sec"], "end_sec": right["end_sec"],
            "action": _as_sentence(left["action"]) + right["action"],
        }]
    if len(beats) < 3:
        opening = beats[0]
        split = min(.5, opening["end_sec"] / 2)
        beats[:1] = [
            {"start_sec": 0.0, "end_sec": split, "action": "开镜即接住主体姿态与动作的初始动势"},
            {**opening, "start_sec": split},
        ]
    if len(beats) < 3:
        tail = beats[-1]
        split = tail["start_sec"] + (tail["end_sec"] - tail["start_sec"]) * .8
        beats[-1:] = [
            {**tail, "end_sec": split},
            {"start_sec": split, "end_sec": duration, "action": "沿当前方向保留动作余势"},
        ]
    return [{**beat, "start_sec": round(beat["start_sec"], 3), "end_sec": round(beat["end_sec"], 3)} for beat in beats]


def _h3_visual(text, ref_count):
    def bind(match):
        index = int(match[1] or match[2])
        if not 1 <= index <= ref_count:
            raise CompileError(f"参考图 {index} 尚未绑定")
        return f"<Picture {index}>"

    text = IMAGE_TAG.sub(bind, text)
    return re.sub(r"(?<!\d)\d+(?:\.\d+)?\s*(?:fps|帧/秒)(?![a-z])", "24fps", text, flags=re.I)


def _dialogue_cues(unit, duration):
    if not unit or unit.get("end_sec", 0) <= unit.get("start_sec", 0):
        return []
    start, end = unit["start_sec"], unit["end_sec"]
    cues = []
    for segment in unit.get("transcript_json", {}).get("segments", []):
        if text := segment["text"].strip():
            offset = max(0, min(duration, (segment["start"] - start) * duration / (end - start)))
            cues.append((offset, f"人物以现场声说：“{text}”"))
    return cues


def _soundscape(blocks, *, has_dialogue=False):
    audio = _block(blocks, "B10")
    sources = [clean_prompt(source) for source in audio.get("sound_sources", [])]
    sources = list(dict.fromkeys(filter(None, sources)))[:5]
    sources = [source for source in sources if not re.search(r"配乐|背景音乐|氛围铺底|\bbgm\b|\bsoundtrack\b", source, re.I)]
    # 收底只采用资料中列出的实声源，切点分析和自由格式音频指令不进入总谱。
    physical = "仅保留" + "、".join(sources) + "等对应画内动作的实声。" if sources else "仅保留对应画内动作的现场实声。"
    dialogue = "对白按时间轴落点和现场声口呈现。" if has_dialogue else ""
    return physical + dialogue + "无配乐、无背景音乐、无氛围铺底、无字幕。"


def _polish_sections(sections, router):
    def validate(value):
        if set(value) != set(sections) or any(not isinstance(text, str) or not text.strip()
                                             or re.search(r"【|<(?:Picture|Subject|Video|Audio)\s+\d+", text, re.I)
                                             for text in value.values()):
            raise ValueError("润色返回了不完整段落或擅自插入参考绑定")
        return {key: clean_prompt(text) for key, text in value.items()}

    return (router or MagpieRouter()).complete_json(
        "按原键返回 JSON。融合润色以下三段中文可见事实，保留人物、场景与运镜，去除元话语。"
        "不引入参考编号、额外动作、时间轴、字幕、音乐或变化。"
        f"\n{sections}", validate=validate, fallbacks=False,
    )


def minimax_h3(blocks, *, unit=None, options=None, router=None):
    options = options or {}
    baseline = options.get("baseline", "local_cobijada")
    if not isinstance(baseline, str) or baseline not in BASELINES:
        raise CompileError("未知 H3 基线")
    grid = h3_frame_grid(_duration(unit, options))
    duration = grid["duration_sec"]
    mode = options.get("mode", "Ref2VA" if options.get("references") else "T2VA")
    if mode not in ("T2VA", "Ref2VA", "I2VA", "FL2VA"):
        raise CompileError("未知 H3 参考模式")
    refs = _references(options)
    if (mode == "I2VA" and len(refs) != 1 or mode == "FL2VA" and len(refs) != 2
            or mode == "Ref2VA" and not refs or mode == "T2VA" and refs):
        raise CompileError("参考数量与 H3 模式不匹配")
    aspect = options.get("aspect_ratio", "16:9")
    if aspect not in ("16:9", "9:16"):
        raise CompileError("H3 aspect_ratio 支持 16:9 和 9:16")
    width, height = BASELINES[baseline][::(-1 if aspect == "9:16" else 1)]
    subjects = [f"<Subject {index}> 由 <Picture {ref['slot']}> 锚定身份，按首次入镜顺序保持各自方位与服饰特征。"
                for index, ref in enumerate((item for item in refs if item["role"].lower() in ("identity", "锁脸", "角色身份")), 1)]
    bindings = "；".join(f"<Picture {ref['slot']}> 用于{ref['role']}" for ref in refs)
    if bindings:
        bindings += "。" + "".join(subjects)
    if mode in {"I2VA", "FL2VA"}:
        bindings += "保持首帧姿态、握点、构图和光向。" + ("终点依照第二张参考收束。" if mode == "FL2VA" else "")
    sections = {
        "scene": _line(blocks, "B05", "B02", "B03", "B07") or "开镜即建立主体、机位和空间关系。",
        "camera": _line(blocks, "B09", "B06") or "机位保持开场确定的运动方向，环境变化与主体受力一致。",
        "style": _line(blocks, "B01") or "延续原画面的成像媒介与可见材质。",
    }
    notes = []
    raw_text = "\n".join(sections.values()) + "\n" + _line(blocks, "B08", "B04")
    if baseline == "local_cobijada" and SLOW.search(raw_text + _soundscape(blocks)):
        raise CompileError("本机 Cobijada 禁用慢动作与升格词。",
                           [{"code": "cobijada_speed", "severity": "error", "message": "请改用全速动作重音。"}])
    if options.get("polish_with_llm"):
        try:
            polished = _polish_sections(sections, router)
            polished_text = "\n".join(polished.values())
            issues = GuardrailLinter().lint(polished_text, target="minimax_h3", baseline=baseline)
            if not all(polished.values()) or any(issue["severity"] == "error" for issue in issues):
                raise ValueError("润色稿触发护栏")
            sections = polished
        except (RouterError, ValueError) as exc:
            notes.append(f"润色未采用，已保留确定性稿：{exc}")
    sections = {key: _h3_visual(value, len(refs)) for key, value in sections.items()}
    timer = _h3_beats(blocks, duration)
    dialogue = _dialogue_cues(unit, duration)
    for index, beat in enumerate(timer):
        speech = " ".join(f"{offset:.3f}s {line}" for offset, line in dialogue
                          if beat["start_sec"] <= offset < beat["end_sec"] or
                          index + 1 == len(timer) and offset >= beat["end_sec"])
        beat["action"] = _h3_visual(beat["action"], len(refs))
        if speech:
            beat["dialogue"] = speech
    timeline = "\n".join(
        f"{beat['start_sec']:.3f}–{beat['end_sec']:.3f}s {_as_sentence(beat['action'])}" +
        (" " + beat["dialogue"] if "dialogue" in beat else "") for beat in timer
    )
    timeline += "\n镜头随动作余势全速硬切。"
    opening = (
        f"{aspect}，{duration:.3f}秒单镜，24fps。"
        + ("真实1×全速连贯推进，绝不降速顿停。" if baseline == "local_cobijada"
           else "以真实1×实时流速推进。")
        + bindings + _as_sentence(sections["scene"])
    )
    head = "参考绑定与开场布局" if mode == "Ref2VA" else HEADINGS[0]
    visual_sections = {
        head: opening, HEADINGS[1]: _as_sentence(sections["camera"]),
        HEADINGS[2]: timeline, HEADINGS[3]: _as_sentence(sections["style"]),
    }
    soundscape = _soundscape(blocks, has_dialogue=bool(dialogue))
    full_sections = {**visual_sections, HEADINGS[3]: visual_sections[HEADINGS[3]] + soundscape}

    def format_sections(values):
        return "\n\n".join(f"【{key}】\n{value}" for key, value in values.items())

    routes = sorted(H3_STYLE_ROUTES, key=lambda item: -sum(word in raw_text.lower() for word in item[1]))
    if unit and unit["unit_type"] == "still":
        routes.sort(key=lambda item: item[0] != "h3-asset-image-director")
    elif not any(word in raw_text.lower() for _, words in routes for word in words):
        routes.sort(key=lambda item: item[0] != "h3-cinematic-drama-director")
    result = {
        "prompt_zh": format_sections(full_sections), "sections": full_sections, "baseline": baseline,
        "reference_slots": refs, "timeline": timer, "warnings": notes,
        "render_spec": {**grid, "width": width, "height": height, "ref_image_size": "match"},
        "style_route": routes[0][0], "style_routes": [route for route, _ in routes],
    }
    if options.get("official_schema"):
        description = "[Shot 1]\n" + format_sections(visual_sections)
        schema = {"overall_soundscape": soundscape, "non_diegetic_music": "N/A"}
        if mode == "Ref2VA":
            schema.update(subject_definitions=" ".join(subjects) or bindings, summary="[reference generation] " + opening,
                          retention_analysis=[{"slot": ref["slot"], "retain": ref["role"],
                                               "retention": "partially_preserved"} for ref in refs],
                          detailed_description=description)
        else:
            schema["integrated_multimodal_description"] = description
            if mode in ("I2VA", "FL2VA"):
                schema["reference_instruction"] = (
                    "For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced."
                    + (f" <Picture 2> aligns with the {duration:.2f}-second mark." if mode == "FL2VA" else "")
                )
        result["official_schema"] = schema
    return result


def _seedance_line(blocks, keys, language):
    parts = []
    for key in keys:
        text = _line(blocks, key, language=language)
        if text:
            parts.append(re.split(r"[。！？\n]|(?<=[.!?])\s+", text, maxsplit=1)[0].rstrip(".!?"))
    return ("。" if language == "zh" else ". ").join(parts)


def _blocking_camera(blocks, track, duration):
    instruction = _line(blocks, "B09", "B05")
    origin = [0.0, -5.0, 2.4]
    focus = [0.0, 0.0, 0.5]
    following = re.search(r"跟拍|tracking", instruction, re.I) is not None
    zoom = int(bool(re.search(r"推轨|向前推|dolly.in", instruction, re.I))) - int(
        bool(re.search(r"拉远|后移|dolly.out", instruction, re.I)))
    drift = int(bool(re.search(r"向右横移|往右横移", instruction))) - int(
        bool(re.search(r"向左横移|往左横移", instruction)))
    keyframes = [{"time_sec": 0, "position": origin, "look_at": focus}]
    for cue in track:
        at = cue["end_sec"]
        phase = at / duration
        actor = cue["to_xyz"]
        offset = [actor[0], actor[1], 0] if following else [0.0, 0.0, 0.0]
        xyz = [origin[0] + offset[0] + drift * phase, origin[1] + offset[1] + zoom * phase, origin[2]]
        keyframes.append({"time_sec": at, "position": xyz, "look_at": actor if following else focus})
    return {"instruction": instruction, "keyframes": keyframes}


def seedance_25(blocks, *, unit=None, options=None, router=None):
    options = options or {}
    mode = options.get("mode", "multi_reference")
    if mode != "multi_reference" or any(ENDPOINTS.search(key) for key in options):
        raise CompileError("Seedance 2.5 仅支持多图参考模式")
    refs = _references(options, max_slots=9)
    if any(ENDPOINTS.search(" ".join(str(ref.get(key, "")) for key in ("role", "label"))) for ref in refs):
        raise CompileError("Seedance 2.5 参考槽须按身份、衣装或空间等职责绑定")
    seconds = _duration(unit, options)
    # 提取可执行的方块运动方向。资料未提供方向时保持占位，动作说明仍随时间输出。
    track = []
    position = [0.0, 0.0, 0.5]
    for beat in _motion_beats(blocks, seconds):
        action = beat["action"]
        destination = [
            position[0] + .25 * (bool(re.search(r"向右|往右|to the right", action, re.I))
                                 - bool(re.search(r"向左|往左|to the left", action, re.I))),
            position[1] + .25 * (bool(re.search(r"向前|往前|forward", action, re.I))
                                 - bool(re.search(r"向后|往后|backward", action, re.I))),
            position[2],
        ]
        track.append({**beat, "actor": "subject_box", "from_xyz": position, "to_xyz": destination})
        position = destination
    keys = ("B02", "B03", "B01", "B05", "B06", "B07", "B08", "B09")
    zh = _as_sentence(_seedance_line(blocks, keys, "zh"))
    en = _seedance_line(blocks, keys, "en")
    if refs:
        zh = "；".join(f"@图{ref['slot']} 绑定{ref['role']}" for ref in refs) + "。" + zh
        en = "Bind " + ", ".join(f"@image{ref['slot']} ({ref.get('label', ref['role'])})" for ref in refs) + ". " + en
    return {
        "prompt_zh": zh, "prompt_en": en, "mode": "multi_reference",
        "reference_slots": refs or [{"slot": i, "role": name, "optional": True}
                                   for i, name in enumerate(("角色身份", "衣装材质", "空间光色"), 1)],
        "blocking_script": {
            "duration_sec": seconds, "axes": {"x": "画面右", "y": "场景前方", "z": "上"},
            "shapes": [{"id": "subject_box", "geometry": "box", "size": [0.45, 0.35, 1.0]},
                       {"id": "ground", "geometry": "box", "size": [8.0, 8.0, 0.01]}],
            "camera": _blocking_camera(blocks, track, seconds), "cues": track,
        },
    }



def compile_packaging_prompt(payload: dict, *, engine: Literal["hyperframes", "remotion"] = "hyperframes",
                             unit: dict | None = None) -> dict:
    from .cards import E04PackagingPayload

    if engine not in ("hyperframes", "remotion"):
        raise CompileError("包装编译目标须为 hyperframes 或 remotion")
    try:
        spec = E04PackagingPayload.model_validate(payload)
    except ValueError as exc:
        raise CompileError(f"包装规格无效：{exc}") from exc
    if not spec.layer_stack:
        raise CompileError("包装规格至少需要一个图层")
    unit = unit or {}
    physics = unit.get("physics_json") or {}
    canvas = spec.canvas
    fps = canvas.fps or (canvas.fps_num / canvas.fps_den if canvas.fps_num else physics.get("fps") or 30)
    aspect = canvas.aspect_ratio or physics.get("aspect_ratio") or "16:9"
    defaults = {"9:16": (1080, 1920), "1:1": (1080, 1080), "4:3": (1440, 1080)}
    default_width, default_height = defaults.get(aspect, (1920, 1080))
    width = canvas.width or physics.get("width") or default_width
    height = canvas.height or physics.get("height") or default_height
    source_duration = unit.get("end_sec", 0) - unit.get("start_sec", 0)

    def step_interval(step):
        if step.frames:
            return step.frames
        times = step.time_range_sec or (step.start_sec, step.end_sec)
        if times[0] is None:
            return None
        start, end = (round(value * fps) for value in times)
        return start, max(start + 1, end)

    specified_frames = [interval[1] for step in spec.motion_timeline if (interval := step_interval(step))]
    for layer in spec.layer_stack:
        if layer.visible_range is not None:
            specified_frames.append(layer.visible_range.end_frame)
        specified_frames.extend(phase.range.end_frame for phase in layer.phases)
        specified_frames.extend(track.keyframes[-1].frame for track in layer.tracks)
    specified_frames.extend(check.frame + 1 for check in spec.checks)
    total = canvas.duration_frames or (
        max(1, round(canvas.duration_sec * fps)) if canvas.duration_sec else
        max(1, round(source_duration * fps), *specified_frames)
    )
    if any(end > total for end in specified_frames):
        raise CompileError("包装时间轴超出目标画布时长")
    hyperframes = engine == "hyperframes"
    label = "HyperFrames" if hyperframes else "Remotion"
    lines = [
        f"使用 {label} 复现本镜后期包装。{spec.intent_zh}",
        f"画布 {width}×{height}，{fps:g} fps，{total} 帧（{total / fps:.3f}s），第 0 帧为本段零点。",
    ]
    if hyperframes:
        lines.append(
            '按镜段建立 data-composition-id。以 HTML/CSS 分层，使用 gsap.timeline({ paused: true })，'
            '登记至 window.__timelines。可见区间用 data-start / data-duration（秒），'
            '轨道用 data-track-index，遮挡顺序由 z-index 表达。默认缓出可用 power3.out。'
        )
    else:
        lines.append(
            "以 Composition 声明 width、height、fps、durationInFrames 及 props。"
            "每层以 Sequence(from, durationInFrames) 界定可见期。"
            "用 useCurrentFrame() 得到局部帧，以 interpolate() 计算绝对值并向两端 clamp。"
            "贝塞尔可用 Easing.bezier(0.22, 1, 0.36, 1) 近似。弹簧以 spring() 映射 "
            "mass、damping、stiffness、overshootClamping 和 durationInFrames，逐段核对终点。"
        )

    checkpoints = {}
    tracks = {}

    def check(frame, assertion):
        if 0 <= frame < total:
            checkpoints.setdefault(frame, [])
            if assertion not in checkpoints[frame]:
                checkpoints[frame].append(assertion)

    for index, layer in enumerate(sorted(spec.layer_stack, key=lambda item: item.z_index)):
        start, end = (layer.visible_range.start_frame, layer.visible_range.end_frame) if layer.visible_range else (0, total)
        track_number = layer.track_index
        if track_number is None:
            track_number = tracks.setdefault(layer.track_id, index) if layer.track_id is not None else index
        timeline = (
            f'data-start="{start / fps:.6f}" data-duration="{(end - start) / fps:.6f}" data-track-index="{track_number}"'
            if hyperframes else f"Sequence(from={start}, durationInFrames={end - start})"
        )
        details = [layer.role, layer.description, layer.treatment, layer.geometry, layer.copy_structure]
        if layer.display_text is not None:
            details.append(f"逐字文案「{layer.display_text}」")
        if layer.asset_id:
            details.append(f"素材引用 {layer.asset_id}")
        if layer.parent_id:
            details.append(f"父层 {layer.parent_id}")
        if layer.src_start_ms is not None:
            details.append(f"源片证据 {layer.src_start_ms:g}–{layer.src_end_ms:g}ms")
        if layer.style:
            details.append(f"排版 {layer.style.model_dump(exclude_none=True)}")
        if layer.baseline_bbox:
            details.append(f"左上原点归一化包围盒 {layer.baseline_bbox.model_dump()}")
        lines.append(f"图层 {layer.id}（z-index: {layer.z_index}）{timeline}。" + "｜".join(filter(None, details)))
        check(start, f"确认 {layer.id} 入场与锚点")
        check((start + end - 1) // 2, f"确认 {layer.id} 驻留期间可读与无遮挡")
        check(end - 1, f"确认 {layer.id} 最后可见帧")
        check(end, f"确认 {layer.id} 已离场")
        for phase in layer.phases:
            first, last = phase.range.start_frame, phase.range.end_frame
            sync = f"，对齐证据 {phase.sync_evidence_id}" if phase.sync_evidence_id else ""
            lines.append(f"  {phase.kind} 阶段 [{first}, {last}) 帧{sync}。")
            check((first + last - 1) // 2, f"核验 {layer.id} 的 {phase.kind} 状态")
        for track in layer.tracks:
            keys = [f"第 {key.frame} 帧={key.value:g}" for key in track.keyframes]
            eases = [ease.model_dump(exclude_none=True) for ease in track.segment_eases]
            lines.append(f"  {track.property}（{track.value_unit}）{' → '.join(keys)}。逐段缓动 {eases}。")
            if hyperframes and any(ease.kind == "spring" for ease in track.segment_eases):
                lines.append("  弹簧以逐帧采样近似，核对过冲幅度和落位帧。")
    for step in spec.motion_timeline:
        interval = step_interval(step)
        easing = step.easing_hyperframes if hyperframes else step.easing_remotion
        timing = f" [{interval[0]}, {interval[1]}) 帧" if interval else ""
        target = f" @{step.layer_id}" if step.layer_id else ""
        stagger = f" 错峰 {step.stagger_ms:g}ms" if step.stagger_ms is not None else ""
        lines.append(f"动势 {step.phase}{target}{timing}。{step.action}" + (f" 缓动 {easing}。" if easing else "") + stagger)
        if interval:
            check(interval[0], f"核验 {step.phase or '动势'} 开始")
            check((sum(interval) - 1) // 2, f"核验 {step.phase or '动势'} 中点")
            check(interval[1] - 1, f"核验 {step.phase or '动势'} 末帧")
    safe_area = spec.layout or spec.safe_area
    if hasattr(safe_area, "model_dump"):
        safe_area = safe_area.model_dump(exclude_none=True)
    lines.append("排版安全区以动作中心 90%、标题中心 80% 为默认起点，按画幅扣除平台控件和主体（尤其人脸）避让区。")
    if safe_area:
        lines.append(f"本段安全区及允许重叠关系 {safe_area}。")
    if spec.layout_notes:
        lines.append("排版补充 " + ("｜".join(spec.layout_notes) if isinstance(spec.layout_notes, list) else spec.layout_notes))
    if spec.audio_sync_cues:
        lines.append("字幕和画面使用相同裁切与变速。保留毫秒字幕同步时间，按目标帧率换算，源素材为 VFR 时先按 PTS 对齐。")
        for cue in spec.audio_sync_cues:
            if isinstance(cue, str):
                lines.append(f"同步锚点 {cue}")
                continue
            start_ms = cue.start_ms if cue.start_ms is not None else cue.at_ms
            if start_ms is None and cue.at_sec is not None:
                start_ms = cue.at_sec * 1000
            timing = f"{start_ms:g}ms" if start_ms is not None else "时间待核"
            if cue.end_ms is not None:
                timing += f" 至 {cue.end_ms:g}ms"
            lines.append(f"同步锚点 {timing} {cue.cue}" + (f"（{cue.evidence_id}）" if cue.evidence_id else ""))
    else:
        lines.append("字幕若有，以源片实际文本和毫秒锚点同步。无音频锚点时保持源音轨，不凭空增加声效。")
    for measurement in spec.measurements:
        lines.append(f"原片测量 {measurement.target} {measurement.property} {measurement.value_range} {measurement.unit}"
                     f"（{', '.join(measurement.evidence_ids)}）。")
    if spec.unknowns:
        lines.append("待从源片确认 " + "｜".join(spec.unknowns))
    notes = spec.hyperframes_notes if hyperframes else spec.remotion_notes
    if spec.target_adapter_notes:
        notes = notes or getattr(spec.target_adapter_notes, engine)
    if notes:
        lines.append(f"目标适配 {notes}")
    for item in spec.checks:
        check(item.frame, f"{item.phase} · {item.target} · {item.assertion}")
    rows = [{"frame": frame, "time_sec": round(frame / fps, 6), "checks": checks}
            for frame, checks in sorted(checkpoints.items())]
    lines.append("验收检查帧 " + "；".join(f"第 {row['frame']} 帧 {'、'.join(row['checks'])}" for row in rows))
    if hyperframes:
        lines.append("以 snapshot 核对检查帧和文字安全区，按 motion sidecar 核对位置、遮挡与进出场边界。")
    return {"engine": engine, "prompt_zh": "\n".join(lines), "checkpoints": rows}


COMPILERS = {
    "static_asset": static_asset, "minimax_h3": minimax_h3, "seedance_25": seedance_25,
}


def register_compiler(name, compiler):
    if not name or name in COMPILERS or not callable(compiler):
        raise ValueError("编译器名称必须唯一且处理器可调用")
    COMPILERS[name] = compiler


def compile_prompt(target, blocks, *, unit=None, options=None, router=None, ontology=()):
    if target not in COMPILERS:
        raise CompileError(f"未知编译器：{target}")
    options = options or {}
    result = COMPILERS[target](blocks, unit=unit, options=options, router=router)
    used = ("B01", "B02", "B03", "B04", "B05", "B06", "B07") if target == "static_asset" else BLOCK_GUIDE
    terms = {term.casefold() for key in used for term in _block(blocks, key).get("terms", [])}
    text = "\n".join(result.get(field, "") for field in ("prompt_zh", "prompt_en"))
    safety_text = text
    if target == "seedance_25":
        script = result["blocking_script"]
        safety_text += "\n" + "\n".join([script["camera"]["instruction"], *(cue["action"] for cue in script["cues"])])
    elif target == "minimax_h3":
        if options.get("baseline", "local_cobijada") == "local_cobijada" and SLOW.search(text):
            raise CompileError("本机 Cobijada 禁用慢动作与升格词。",
                               [{"code": "cobijada_speed", "severity": "error", "message": "请改用全速动作重音。"}])
        # 台词按原话输出，视觉实体警告只检查画面指令。
        safety_text = re.sub(r"人物以现场声说：“[^”]*”", "", safety_text)
    result["lint"] = GuardrailLinter(ontology).lint(
        safety_text, target=target, baseline=options.get("baseline", "local_cobijada"), term_names=terms,
        duration=result.get("render_spec", {}).get("duration_sec", 8),
    )
    if any(issue["severity"] == "error" for issue in result["lint"]):
        raise CompileError("提示词触发编译护栏", result["lint"])
    return {"target": target, **result}

