import base64
import html
import json
import mimetypes
import re
from datetime import datetime
from io import BytesIO
from math import ceil, sqrt
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image, ImageDraw, ImageFont, ImageOps, features

from .cards import build_four_lens_view
from .compilers import CompileError, compile_prompt
from .config import PROJECT_ROOT
from .evolution import list_patterns

_SHEET_BG = "#121315"
_SHEET_PANEL = "#191B1F"
_SHEET_INK = "#F0F2F5"
_SHEET_MUTED = "#A9B0B9"
_SHEET_CYAN = "#18D1FF"
_SHEET_YELLOW = "#FFD800"


def _sheet_font(size):
    for name in ("msyh.ttc", "simhei.ttf", "simsun.ttc"):
        try:
            return ImageFont.truetype(str(Path("C:/Windows/Fonts") / name), size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _sheet_text(draw, xy, value, font, width, fill=_SHEET_INK):
    value = " ".join(str(value).split())
    if draw.textlength(value, font=font) > width:
        while value and draw.textlength(value + "…", font=font) > width:
            value = value[:-1]
        value += "…"
    draw.text(xy, value, font=font, fill=fill, anchor="lt")


def _load_sheet_image(path):
    if path:
        try:
            with Image.open(path) as source:
                return ImageOps.exif_transpose(source).convert("RGB")
        except (OSError, ValueError):
            pass
    return None


def _unit_image(unit):
    image = _load_sheet_image(unit.get("thumbnail_path"))
    if image is None:
        frames = unit.get("keyframes_json") or []
        if frames:
            image = _load_sheet_image(frames[0].get("path"))
    return image


def _sheet_tile(sheet, box, image):
    x, y, width, height = box
    ImageDraw.Draw(sheet).rectangle((x, y, x + width - 1, y + height - 1), fill="#0B0C0E")
    if image is not None:
        image = ImageOps.contain(image, (width, height), Image.Resampling.LANCZOS)
        sheet.paste(image, (x + (width - image.width) // 2, y + (height - image.height) // 2))


def _timeline_summary(units):
    durations = {}
    resolutions = {}
    for unit in units:
        physics = unit.get("physics_json") or {}
        width, height = physics.get("width"), physics.get("height")
        if width and height:
            resolutions.setdefault((width, height), None)
        if str(unit.get("unit_type", "")).lower() == "shot":
            source = unit.get("source_id")
            durations[source] = max(durations.get(source, 0), unit.get("end_sec") or 0, physics.get("duration") or 0)
    return sum(durations.values()), list(resolutions)


def _sheet_time(seconds):
    minutes, seconds = divmod(int(seconds or 0), 60)
    return f"{minutes:02d}:{seconds:02d}"


def build_video_storyboard_sheet(work, units, output_path=None, *, max_width=2160, quality=86):
    """Build a chronological contact sheet using thumbnails and first keyframes."""
    units = sorted(units, key=lambda unit: (unit.get("source_id", 0), unit.get("start_sec") or 0, unit.get("ordinal", 0)))
    duration, resolutions = _timeline_summary(units)
    width, height = resolutions[0] if resolutions else (16, 9)
    portrait = height > width
    max_columns = max(1, min(9, (max_width - 20) // 230))
    preferred = max(6 if portrait else 4, ceil(sqrt(len(units) * (2 if portrait else 1))))
    columns = max(1, min(len(units), max_columns, preferred))
    margin, gap, header = 20, 10, 150
    sheet_width = min(max_width, max(680, margin * 2 + columns * 300 + (columns - 1) * gap))
    cell_width = max(1, min(340, (sheet_width - margin * 2 - (columns - 1) * gap) // columns))
    tile_height = max(1, round(cell_width * (1.5 if portrait else .5625)))
    cell_height = tile_height + 49
    rows = max(1, ceil(len(units) / columns))
    sheet = Image.new("RGB", (sheet_width, header + rows * (cell_height + gap) + margin), _SHEET_BG)
    draw = ImageDraw.Draw(sheet)
    small, medium, title = (_sheet_font(size) for size in (16, 20, 34))
    draw.rectangle((0, 0, sheet_width, 4), fill=_SHEET_CYAN)
    _sheet_text(draw, (margin, 19), "MZ // 明知分析台 · 整片视频缩略图", medium, sheet_width - 2 * margin, _SHEET_CYAN)
    _sheet_text(draw, (margin, 48), work["title"], title, sheet_width - 2 * margin)
    resolution = " / ".join(f"{w}×{h}" for w, h in resolutions)
    count_label = "镜" if all(str(unit.get("unit_type", "")).lower() == "shot" for unit in units) and units else "单元"
    subtitle = " · ".join(filter(None, (f"赛道 {work['track']}", f"{duration:.1f}s", resolution, f"{len(units)} {count_label}")))
    _sheet_text(draw, (margin, 95), subtitle, small, sheet_width - 2 * margin, _SHEET_MUTED)
    reports = [unit.get("analysis_cards_json") or {} for unit in units]
    models = dict.fromkeys(str(model) for model in [
        (work.get("commercial_blueprint_json") or {}).get("model_used"),
        *(report.get("model_used") for report in reports), *(unit.get("lego_model_used") for unit in units),
    ] if model)
    if models:
        _sheet_text(draw, (margin, 120), "模型 · " + " / ".join(models), small, sheet_width - 2 * margin, _SHEET_MUTED)
    if not units:
        _sheet_text(draw, (margin, header), "暂无视觉单元", medium, sheet_width - 2 * margin, _SHEET_MUTED)
    for index, (unit, report) in enumerate(zip(units, reports), 1):
        row, col = divmod(index - 1, columns)
        x, y = margin + col * (cell_width + gap), header + row * (cell_height + gap)
        draw.rectangle((x, y, x + cell_width - 1, y + cell_height - 1), fill=_SHEET_PANEL)
        _sheet_tile(sheet, (x, y, cell_width, tile_height), _unit_image(unit))
        start, end = unit.get("start_sec") or 0, unit.get("end_sec") or 0
        timing = f"#{index:02d}  {_sheet_time(start)}–{_sheet_time(end)} ({end - start:.1f}s)"
        _sheet_text(draw, (x + 9, y + tile_height + 7), timing, small, cell_width - 18)
        physics = unit.get("physics_json") or {}
        marks = [
            ("深度", _SHEET_CYAN, report.get("source") == "deep_v1"),
            ("动势", _SHEET_YELLOW, (physics.get("motion_energy_peak") or 0) >= 2.0),
            ("E04", "#6FDCAC", report.get("e04_status") == "active"),
        ]
        marker_x = x + 9
        for label, color, enabled in marks:
            if enabled:
                draw.text((marker_x, y + tile_height + 30), label, font=small, fill=color, anchor="lt")
                marker_x += ceil(draw.textlength(label, font=small)) + 10
    if output_path is not None:
        sheet.save(output_path, format="JPEG", quality=quality, optimize=True)
    return sheet


def build_phase_overview_sheet(work_entries, output_path, *, max_width=2160, quality=88):
    """Write a compact poster with an evenly sampled strip per work."""
    entries = list(work_entries)
    width, margin, gap, header = max_width, 20, 8, 100
    tile_width = max(1, (width - 2 * margin - 7 * gap) // 8)
    tile_height = max(1, round(tile_width * .5625))
    card_height = 91 + tile_height
    sheet = Image.new("RGB", (width, header + max(1, len(entries)) * (card_height + gap) + margin), _SHEET_BG)
    draw = ImageDraw.Draw(sheet)
    title, medium, small = (_sheet_font(size) for size in (34, 23, 17))
    draw.rectangle((0, 0, width, 4), fill=_SHEET_CYAN)
    _sheet_text(draw, (margin, 22), "MZ // 明知分析台 · 作品总览", title, width - 2 * margin, _SHEET_CYAN)
    _sheet_text(draw, (margin, 66), f"{len(entries)} 部作品 · {sum(len(units) for _, units in entries)} 个视觉单元",
                small, width - 2 * margin, _SHEET_MUTED)
    for index, (work, units) in enumerate(entries):
        y = header + index * (card_height + gap)
        draw.rectangle((margin, y, width - margin, y + card_height), fill=_SHEET_PANEL)
        _sheet_text(draw, (margin + 12, y + 10), work["title"], medium, width - 2 * margin - 24)
        duration, _ = _timeline_summary(units)
        kind = {"video": "视频", "gallery": "图集", "still": "静图", "pending": "待分析"}.get(work["kind"], work["kind"])
        _sheet_text(draw, (margin + 12, y + 40), f"赛道 {work['track']} · {kind} · {len(units)} 单元 · {duration:.1f}s",
                    small, width - 2 * margin - 24, _SHEET_MUTED)
        hook = (work.get("commercial_blueprint_json") or {}).get("hook_3s")
        if hook:
            _sheet_text(draw, (margin + 12, y + 62), f"钩子 · {hook}", small, width - 2 * margin - 24, _SHEET_CYAN)
        count = min(8, len(units))
        for col in range(count):
            position = round(col * (len(units) - 1) / max(1, count - 1))
            _sheet_tile(sheet, (margin + col * (tile_width + gap), y + 88, tile_width, tile_height),
                        _unit_image(units[position]))
    sheet.save(output_path, format="JPEG", quality=quality, optimize=True)
    return sheet


_MODULE_ORDER = ("unit-summary", "ui", "unit-edits", "stage", "inspector", "cards-wall", "lexicon", "operations", "app")
_MODULE_IMPORT = re.compile(r"^[ \t]*import\s*{([^}]+)}\s*from\s*['\"]\./([^'\"]+)['\"][ \t]*;?", re.M)
_MODULE_DECL = re.compile(r"^([ \t]*)export\s+((?:async\s+)?(?:const|let|var|function|class)\s+)([\w$]+)", re.M)
_MODULE_LIST = re.compile(r"^[ \t]*export\s*{([^}]+)}[ \t]*;?", re.M)


def bundle_es_modules(modules: list[tuple[str, str]]) -> str:
    """Translate the workbench's named modules into dependency-ordered factories."""
    factories = ['(() => {\n"use strict";\nconst modules = Object.create(null);']
    installed = set()
    for name, source in modules:
        name = Path(name).name
        exports = {}

        def import_names(match):
            names, dependency = match.groups()
            if dependency not in installed:
                raise ValueError(f"{name} 的依赖尚未打包：{dependency}")
            bindings = re.sub(r"\s+as\s+", ": ", names.strip())
            return f"const {{ {bindings} }} = modules[{json.dumps(dependency)}];"

        def export_declaration(match):
            indent, declaration, local = match.groups()
            exports[local] = local
            return indent + declaration + local

        def export_names(match):
            for item in filter(None, (item.strip() for item in match[1].split(","))):
                local, *alias = re.split(r"\s+as\s+", item)
                exports[alias[0] if alias else local] = local
            return ""

        source = _MODULE_IMPORT.sub(import_names, source)
        source = _MODULE_DECL.sub(export_declaration, source)
        source = _MODULE_LIST.sub(export_names, source)
        bindings = ", ".join(f"{json.dumps(public)}: {local}" for public, local in exports.items())
        factories.append(f"modules[{json.dumps(name)}] = (() => {{\n{source}\nreturn {{ {bindings} }};\n}})();")
        installed.add(name)
    return "\n".join([*factories, "})();"])


def _data_uri(data, mime):
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"


def _share_html(payload):
    web = PROJECT_ROOT / "web"
    index = (web / "index.html").read_text(encoding="utf-8")
    css = "\n".join((web / "styles" / name).read_text(encoding="utf-8") for name in ("tokens.css", "app.css"))
    css = re.sub(r'@font-face\s*{[^{}]*(?:Saira\.ttf|latin-ext)[^{}]*}\s*', "", css)
    css = re.sub(r'url\("/(assets/[^"]+)"\)', lambda match: f'url("{_data_uri((web / match[1]).read_bytes(), media_type(web / match[1]))}")', css)
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    data = re.sub(r"<(?!\\/)", lambda _: "\\u003c", data)
    script = bundle_es_modules([(name + ".js", (web / "js" / (name + ".js")).read_text(encoding="utf-8"))
                                for name in _MODULE_ORDER])
    theme = re.search(r"<script>(.*?)</script>", index, flags=re.S)
    if theme:
        script = theme[1] + "\n;\n" + script
        index = index.replace(theme[0], "", 1)
    index = index.replace('<link rel="stylesheet" href="/styles/tokens.css">', f"<style>\n{css}\n</style>")
    index = index.replace('<link rel="stylesheet" href="/styles/app.css">', "")
    index = index.replace('<script type="module" src="/js/app.js"></script>', "")
    return index.replace("</body>", f'<script id="mz-bundle-data" type="application/json">{data}</script>\n<script>\n{script}\n</script>\n</body>')


def export_share_bundle(db, export_dir, *, work_ids=None, max_thumb_edge=560, max_keyframe_edge=400,
                        image_format="WEBP", image_quality=72):
    """Export the workbench, visual evidence and JPEG posters without source videos."""
    image_format = image_format.upper()
    if image_format not in {"WEBP", "JPEG"}:
        raise ValueError("分享图片格式须为 WEBP 或 JPEG")
    if image_format == "WEBP" and not features.check("webp"):
        image_format = "JPEG"
    export_dir = Path(export_dir)
    ids = None if work_ids is None else tuple(dict.fromkeys(work_ids))
    where = "" if ids is None else " WHERE id IN (" + ",".join("?" for _ in ids) + ")"
    works = db.query(f"SELECT * FROM works{where} ORDER BY id DESC", ids or ())
    if ids and len(works) != len(ids):
        missing = sorted(set(ids) - {work["id"] for work in works})
        raise ValueError(f"作品不存在：{', '.join(map(str, missing))}")
    entries = [(work, db.query("SELECT * FROM visual_units WHERE work_id=? ORDER BY source_id,ordinal", (work["id"],)))
               for work in works]
    sources = {work["id"]: db.query("SELECT * FROM work_sources WHERE work_id=? ORDER BY id", (work["id"],))
               for work in works}
    terms = {term.casefold() for _, units in entries for unit in units for term in unit["terms_json"]}
    ontology = [term for term in db.query("SELECT * FROM ontology_terms ORDER BY status,seen_count DESC,id")
                if term["status"] == "canonical" or (term["status"] == "candidate" and term["canonical"].casefold() in terms)]
    compile_ontology = [term for term in ontology if term["status"] == "canonical" and term.get("mutex_group")]
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:8]
    assets, files, public_units, public_works, storyboards = {}, {}, [], [], []
    export_dir.mkdir(parents=True, exist_ok=True)

    def add_asset(path, edge):
        if not path:
            return None
        path = Path(path).resolve()
        if path not in files:
            image = _load_sheet_image(path)
            key = None
            if image is not None:
                if edge:
                    image.thumbnail((edge, edge), Image.Resampling.LANCZOS)
                with BytesIO() as buffer:
                    image.save(buffer, format=image_format, quality=image_quality)
                    key = f"a{len(assets)}"
                    assets[key] = _data_uri(buffer.getvalue(), f"image/{image_format.lower()}")
            files[path] = f"asset://{key}" if key is not None else None
        return files[path]

    # Allocate thumbnails first so a file shared with a keyframe keeps its sharper rendition.
    for _, units in entries:
        for unit in units:
            add_asset(unit.get("thumbnail_path"), max_thumb_edge)

    for work, units in entries:
        work_id = work["id"]
        output = export_dir / f"share-{stamp}-work-{work_id}-storyboard.jpg"
        build_video_storyboard_sheet(work, units, output)
        storyboards.append({"work_id": work_id, "title": work["title"], "path": str(output),
                            "bytes": output.stat().st_size, "unit_count": len(units)})
        public_works.append({**work, "unit_count": len(units), "storyboard_url": add_asset(output, 8192),
                             "sources": [{**{k: v for k, v in source.items() if k != "path"}, "media_url": ""}
                                         for source in sources[work_id]]})
        for unit in units:
            frames = [{**{k: v for k, v in frame.items() if k != "path"},
                       "url": add_asset(frame.get("path"), max_keyframe_edge)} for frame in unit["keyframes_json"]]
            thumb = add_asset(unit.get("thumbnail_path"), max_thumb_edge) or next(
                (frame["url"] for frame in frames if frame["url"]), None)
            compiled = dict(unit.get("compiled_prompts_json") or {})
            if unit.get("lego_blocks_json"):
                for compiler_name in ("static_asset", "minimax_h3", "seedance_25"):
                    if compiler_name in compiled:
                        continue
                    try:
                        compiled[compiler_name] = compile_prompt(
                            compiler_name, unit["lego_blocks_json"], unit=unit, ontology=compile_ontology,
                        )
                    except CompileError:
                        pass
            public_units.append({
                **{k: v for k, v in unit.items() if k not in {"thumbnail_path", "contact_sheet_path"}},
                "compiled_prompts_json": compiled,
                "starred": bool(unit["starred"]), "media_mode": "thumbnail_only", "media_url": "",
                "thumbnail_url": thumb, "keyframes_json": frames,
                "contact_sheet_url": f"canvas://unit-{unit['id']}" if any(frame["url"] for frame in frames) else thumb,
                "four_lens_view": build_four_lens_view(work, unit, units),
            })
    overview = export_dir / f"share-{stamp}-overview.jpg"
    build_phase_overview_sheet(entries, overview)
    output = export_dir / f"share-{stamp}-workbench.html"
    output.write_text(_share_html({"id": stamp, "works": public_works, "units": public_units, "assets": assets,
                                   "ontology": ontology, "patterns": list_patterns(db)}), encoding="utf-8")
    return {"html_path": str(output), "html_bytes": output.stat().st_size, "overview_path": str(overview),
            "overview_bytes": overview.stat().st_size, "storyboards": storyboards,
            "work_count": len(works), "unit_count": len(public_units)}

MEDIA_TYPES = {".m4v": "video/mp4", ".mkv": "video/x-matroska", ".webm": "video/webm", ".mov": "video/quicktime",
               ".woff2": "font/woff2", ".svg": "image/svg+xml"}

_BLOCK_META = (
    ("B01_medium_style", "B01", "媒介与风格"),
    ("B02_subject_identity", "B02", "主体与骨相"),
    ("B03_wardrobe_material", "B03", "服装与材质"),
    ("B04_gaze_microexpr", "B04", "视线与微表情"),
    ("B05_composition_optics", "B05", "构图与光学"),
    ("B06_lighting_atmosphere", "B06", "光线与氛围"),
    ("B07_space_props", "B07", "空间与道具"),
    ("B08_action_kinetics", "B08", "动作与受力"),
    ("B09_camera_motion", "B09", "运镜与焦点"),
    ("B10_audio_edit_logic", "B10", "声音与剪辑"),
)

_EXPORT_CSS = """
:root{color-scheme:dark;--bg:#121315;--panel:#191B1F;--raised:#22252A;--chip:#2B2F36;--ink:#F0F2F5;--muted:#A9B0B9;--quiet:#7C8592;--line:#2D3138;--strong:#454C56;--cyan:#18D1FF;--yellow:#FFD800;--on-yellow:#141518;--ok:#6FDCAC;--ok-bg:#183C31;--warn:#FF7751;--mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;--sans:"Microsoft YaHei UI","PingFang SC","Noto Sans CJK SC",system-ui,sans-serif}
:root[data-theme="endfield"]{color-scheme:light;--bg:#F4F4F2;--panel:#FFFFFF;--raised:#EBEBE7;--chip:#E4E4E0;--ink:#161616;--muted:#555A60;--quiet:#6E737A;--line:#D9D9D6;--strong:#92958E;--cyan:#0075A9;--yellow:#FFFA00;--on-yellow:#161616;--ok:#15593F;--ok-bg:#D9EEE1;--warn:#B8352E}
*{box-sizing:border-box}
html{background:var(--bg);color:var(--ink);scroll-behavior:smooth}
body{margin:0;font:400 14px/1.65 var(--sans);font-variant-numeric:tabular-nums;background:var(--bg);color:var(--ink)}
h1,h2,h3,h4,p,dl{margin:0}
h1,h2,h3{line-height:1.3}
a{color:var(--cyan);text-decoration:none}
a:hover{text-decoration:underline}
.topbar{position:sticky;top:0;z-index:20;background:var(--panel);border-bottom:1px solid var(--line)}
.topbar::before{content:"";display:block;height:2px;background:linear-gradient(90deg,var(--cyan) 0 48%,var(--yellow) 48% 74%,var(--quiet) 74%)}
.topbar-inner{max-width:1360px;margin:0 auto;padding:12px 20px;display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:12px;min-width:0}
.brand-mark{font:800 1.35rem/1 var(--mono);letter-spacing:-.04em;color:var(--ink);white-space:nowrap}
.brand-mark span{color:var(--cyan)}
.brand-title h1{font-size:1.12rem;font-weight:800;overflow-wrap:anywhere}
.brand-sub{font-size:.8rem;color:var(--muted)}
.actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.btn{cursor:pointer;border:1px solid var(--strong);background:var(--raised);color:var(--ink);padding:6px 12px;font:600 .82rem/1.4 var(--sans)}
.btn:hover{border-color:var(--cyan)}
.btn.signal{background:var(--yellow);color:var(--on-yellow);border-color:var(--yellow);font-weight:800;clip-path:polygon(0 0,100% 0,100% calc(100% - 7px),calc(100% - 7px) 100%,0 100%)}
.wrap{max-width:1360px;margin:0 auto;padding:18px 20px 56px;display:grid;gap:18px}
.panel{background:var(--panel);border:1px solid var(--line);padding:16px}
.panel-head{display:flex;align-items:center;justify-content:space-between;gap:10px;padding-bottom:10px;margin-bottom:14px;border-bottom:1px solid var(--line);flex-wrap:wrap}
.eyebrow{font:700 .72rem/1.2 var(--mono);letter-spacing:.12em;color:var(--quiet);text-transform:uppercase}
.panel-head h2{font-size:1.05rem;font-weight:800;display:flex;align-items:center;gap:8px}
.badge{display:inline-flex;align-items:center;padding:2px 8px;font:700 .76rem/1.5 var(--mono);background:var(--chip);color:var(--ink);border:1px solid var(--line);white-space:nowrap}
.badge.cyan{border-color:var(--cyan);color:var(--cyan)}
.badge.yellow{background:var(--yellow);color:var(--on-yellow);border-color:var(--yellow)}
.badge.ok{background:var(--ok-bg);color:var(--ok);border-color:var(--ok)}
.kv-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin-bottom:12px}
.kv-card{background:var(--raised);border:1px solid var(--line);padding:10px 12px}
.kv-card .k{font:700 .75rem/1.3 var(--sans);color:var(--muted);margin-bottom:4px}
.kv-card .v{font-size:.9rem;overflow-wrap:anywhere}
.stat-row{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px}
.stat-pill{background:var(--raised);border:1px solid var(--line);border-left:2px solid var(--cyan);padding:6px 10px;font-size:.82rem}
.stat-pill b{font-family:var(--mono);font-size:.95rem;margin-left:4px}
table{width:100%;border-collapse:collapse;font-size:.86rem;background:var(--raised);border:1px solid var(--line)}
th,td{padding:8px 10px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:700;background:var(--chip);white-space:nowrap}
.manual-box{margin-top:12px;padding:11px 13px;background:var(--raised);border-left:3px solid var(--yellow);font-size:.9rem}
.source-grid{display:grid;grid-template-columns:minmax(0,420px) minmax(0,1fr);gap:16px;align-items:start}
.media-frame{background:#0B0C0E;border:1px solid var(--line);padding:8px;display:flex;justify-content:center;align-items:center}
.media-frame video,.media-frame img{display:block;max-width:100%;max-height:66vh;width:auto;height:auto}
.shot-nav{display:flex;flex-wrap:wrap;gap:5px;margin-top:10px;max-height:170px;overflow:auto;padding:2px 0}
.shot-chip{padding:3px 8px;background:var(--raised);border:1px solid var(--line);color:var(--ink);font:600 .78rem/1.4 var(--mono)}
.shot-chip:hover{border-color:var(--cyan);color:var(--cyan);text-decoration:none}
.unit-card{background:var(--panel);border:1px solid var(--line);padding:16px;display:grid;gap:14px}
.unit-head{display:flex;align-items:center;justify-content:space-between;gap:10px;padding-bottom:10px;border-bottom:1px solid var(--line);flex-wrap:wrap}
.unit-head h3{font-size:1.04rem;font-weight:800}
.unit-top{display:grid;grid-template-columns:minmax(0,360px) minmax(0,1fr);gap:14px;align-items:start}
.thumb-box{background:#0B0C0E;border:1px solid var(--line);padding:6px}
.thumb-box img{display:block;width:100%;max-height:360px;object-fit:contain}
.palette{display:flex;gap:4px;margin-top:6px;flex-wrap:wrap}
.swatch{display:inline-flex;align-items:center;gap:5px;padding:3px 6px;background:var(--raised);border:1px solid var(--line);font:600 .74rem/1.2 var(--mono)}
.swatch i{display:inline-block;width:12px;height:12px;border:1px solid #ffffff30}
.blocks-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(290px,1fr));gap:10px}
.block-card{background:var(--raised);border:1px solid var(--line);padding:10px 12px;display:grid;gap:6px;align-content:start}
.block-card-head{display:flex;align-items:center;gap:6px;padding-bottom:6px;border-bottom:1px solid var(--line);font-weight:700;font-size:.88rem}
.block-id{color:var(--cyan);font-family:var(--mono)}
.block-why{border-left:2px solid var(--strong);padding-left:8px;color:var(--muted);font-size:.84rem}
.block-prompt{font:400 .8rem/1.5 var(--mono);background:var(--panel);border:1px solid var(--line);padding:6px 8px;white-space:pre-wrap;overflow-wrap:anywhere}
.terms{display:flex;flex-wrap:wrap;gap:4px;margin-top:2px}
.term{font-size:.76rem;padding:1px 6px;background:var(--chip);border:1px solid var(--line);color:var(--ink)}
.compile-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:10px}
.compile-card{background:var(--raised);border:1px solid var(--line);border-top:2px solid var(--cyan);padding:10px 12px;display:grid;gap:8px;align-content:start}
.compile-card pre,.raw-details pre{margin:0;white-space:pre-wrap;overflow-wrap:anywhere;font:400 .8rem/1.5 var(--mono);background:var(--panel);border:1px solid var(--line);padding:8px}
.transcript-box{background:var(--raised);border:1px solid var(--line);padding:10px 12px;font-size:.86rem}
.transcript-list{margin:6px 0 0;padding-left:18px;display:grid;gap:4px}
.transcript-list time{font-family:var(--mono);color:var(--cyan);margin-right:8px;font-size:.8rem}
details{background:var(--raised);border:1px solid var(--line);padding:7px 10px}
details+details{margin-top:6px}
summary{cursor:pointer;font-weight:700;font-size:.84rem;color:var(--muted)}
details[open] summary{color:var(--ink);margin-bottom:8px}
@media (max-width:860px){.source-grid,.unit-top{grid-template-columns:minmax(0,1fr)}.topbar-inner,.wrap{padding-inline:12px}}
@media print{:root{color-scheme:light;--bg:#fff;--panel:#fff;--raised:#f7f7f7;--chip:#efefef;--ink:#111;--muted:#444;--line:#ccc}.topbar .actions{display:none}}
""".strip()

_EXPORT_JS = """
const toggle = document.getElementById('theme-toggle');
if (toggle) toggle.onclick = () => {
  const root = document.documentElement;
  root.dataset.theme = root.dataset.theme === 'endfield' ? 'rhodes' : 'endfield';
};
const expandBtn = document.getElementById('toggle-details');
if (expandBtn) expandBtn.onclick = () => {
  const nodes = [...document.querySelectorAll('details')];
  const openAll = nodes.some(d => !d.open);
  nodes.forEach(d => { d.open = openAll; });
  expandBtn.textContent = openAll ? '收起全部原始 JSON' : '展开全部原始 JSON';
};
""".strip()


def media_type(path):
    return MEDIA_TYPES.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"


def _esc(value):
    return html.escape("" if value is None else str(value))


def _details_json(label, data):
    pretty = html.escape(json.dumps(data, ensure_ascii=False, indent=2))
    return f'<details class="raw-details"><summary>{_esc(label)}</summary><pre>{pretty}</pre></details>'


def _render_kv_cards(items):
    cards = "".join(
        f'<div class="kv-card"><div class="k">{_esc(k)}</div><div class="v">{_esc(v)}</div></div>'
        for k, v in items if v not in (None, "", [], {})
    )
    return f'<div class="kv-grid">{cards}</div>' if cards else ""


def _render_blueprint_section(blueprint):
    """Render Track 2 commercial blueprint as scannable structure cards plus raw JSON fallback."""
    if not isinstance(blueprint, dict) or not blueprint:
        return ""
    parts = [_render_kv_cards([
        ("赛道定位", blueprint.get("track_role")),
        ("目标受众", blueprint.get("target_audience")),
        ("前 3 秒钩子", blueprint.get("hook_3s")),
    ])]
    rhythm = blueprint.get("rhythm_profile")
    if isinstance(rhythm, dict) and rhythm:
        pills = [
            ("总时长", f"{rhythm['duration_sec']}s" if "duration_sec" in rhythm else None),
            ("镜头数", rhythm.get("shot_count")),
            ("平均镜长", f"{rhythm['mean_shot_sec']}s" if "mean_shot_sec" in rhythm else None),
            ("中位镜长", f"{rhythm['median_shot_sec']}s" if "median_shot_sec" in rhythm else None),
            ("<1s / 1–3s / 3–6s / >6s", (
                f"{rhythm.get('sub_1s_shots', 0)} / {rhythm.get('shots_1_to_3s', 0)} / "
                f"{rhythm.get('shots_3_to_6s', 0)} / {rhythm.get('shots_gt_6s', 0)}"
            ) if "sub_1s_shots" in rhythm else None),
        ]
        pill_html = "".join(f'<span class="stat-pill">{_esc(k)}<b>{_esc(v)}</b></span>' for k, v in pills if v is not None)
        if pill_html:
            parts.append(f'<div class="stat-row">{pill_html}</div>')
    axis = blueprint.get("structure_axis")
    if isinstance(axis, list) and axis:
        rows = "".join(
            "<tr>"
            f"<td><b>{_esc(row.get('phase'))}</b></td>"
            f"<td><code>{_esc(row.get('time_range'))}</code><br><span style='color:var(--muted)'>{_esc(row.get('shots'))}</span></td>"
            f"<td>{_esc(row.get('purpose_plain_zh'))}</td>"
            f"<td>{_esc(row.get('edit_logic_zh'))}</td>"
            "</tr>"
            for row in axis if isinstance(row, dict)
        )
        parts.append(f"<table><thead><tr><th>阶段</th><th>区间与镜号</th><th>商业作用（大白话）</th><th>剪辑逻辑</th></tr></thead><tbody>{rows}</tbody></table>")
    if blueprint.get("audio_edit_manual_zh"):
        parts.append(f'<div class="manual-box"><b>视听剪辑实操说明：</b>{_esc(blueprint["audio_edit_manual_zh"])}</div>')
    known = {"track_role", "target_audience", "hook_3s", "rhythm_profile", "structure_axis", "audio_edit_manual_zh"}
    extra = [(k, v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)) for k, v in blueprint.items() if k not in known]
    if extra:
        parts.append(_render_kv_cards(extra))
    parts.append(_details_json("商业蓝图", blueprint))
    return f'<section class="panel"><div class="panel-head"><h2><span class="eyebrow">// BLUEPRINT</span>商业蓝图</h2></div>{"".join(parts)}</section>'


def _render_packaging_section(packaging):
    """Render Track 2 packaging notes and platform metrics cleanly."""
    if not isinstance(packaging, dict) or not packaging:
        return ""
    parts = []
    metrics = packaging.get("platform_metrics")
    if isinstance(metrics, dict) and metrics:
        metric_labels = {
            "digg": "点赞", "comment": "评论", "share": "转发", "collect": "收藏",
            "comment_to_digg_pct": "评论/赞 %", "share_to_digg_pct": "转发/赞 %", "collect_to_digg_pct": "收藏/赞 %",
        }
        pills = "".join(
            f'<span class="stat-pill">{_esc(metric_labels.get(k, k))}<b>{_esc(v)}</b></span>'
            for k, v in metrics.items()
        )
        parts.append(f'<div class="stat-row">{pills}</div>')
    parts.append(_render_kv_cards([
        ("标题与钩子文案", packaging.get("caption_and_hook")),
        ("画幅与载体", packaging.get("aspect_and_carrier")),
        ("字幕与屏幕包装", packaging.get("subtitle_packaging")),
        ("爆款/流量复盘结论", packaging.get("viral_driver_zh")),
    ]))
    known = {"platform_metrics", "caption_and_hook", "aspect_and_carrier", "subtitle_packaging", "viral_driver_zh"}
    extra = [(k, v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)) for k, v in packaging.items() if k not in known]
    if extra:
        parts.append(_render_kv_cards(extra))
    parts.append(_details_json("包装笔记", packaging))
    return f'<section class="panel"><div class="panel-head"><h2><span class="eyebrow">// PACKAGING</span>包装笔记</h2></div>{"".join(parts)}</section>'


def _render_work_extra(label, data):
    if not data:
        return ""
    summary = _render_kv_cards([
        (k, v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
        for k, v in data.items()
    ]) if isinstance(data, dict) else ""
    return f'<section class="panel"><div class="panel-head"><h2>{_esc(label)}</h2></div>{summary}{_details_json(label, data)}</section>'


def _render_blocks(blocks):
    if not isinstance(blocks, dict) or not blocks:
        return ""
    cards = []
    seen = set()
    for key, code, title in _BLOCK_META:
        block = blocks.get(key)
        if not block:
            continue
        seen.add(key)
        cards.append(_render_single_block(code, title, block))
    for key, block in blocks.items():
        if key not in seen and block:
            cards.append(_render_single_block(key, key, block))
    return f'<div class="blocks-grid">{"".join(cards)}</div>'


def _render_single_block(code, title, block):
    if not isinstance(block, dict):
        return f'<div class="block-card"><div class="block-card-head"><span class="block-id">{_esc(code)}</span><span>{_esc(title)}</span></div><p>{_esc(block)}</p></div>'
    terms = "".join(f'<span class="term">{_esc(t)}</span>' for t in (block.get("terms") or []))
    return (
        '<div class="block-card">'
        f'<div class="block-card-head"><span class="block-id">{_esc(code)}</span><span>{_esc(title)}</span></div>'
        f'<div>{_esc(block.get("summary_zh") or "—")}</div>'
        + (f'<div class="block-why">{_esc(block["plain_why_zh"])}</div>' if block.get("plain_why_zh") else "")
        + (f'<div class="block-prompt">{_esc(block["prompt_zh"])}</div>' if block.get("prompt_zh") else "")
        + (f'<div class="block-prompt">{_esc(block["prompt_en"])}</div>' if block.get("prompt_en") else "")
        + (f'<div class="terms">{terms}</div>' if terms else "")
        + "</div>"
    )


def _render_transcript(transcript):
    if not isinstance(transcript, dict) or not transcript:
        return ""
    status = {"ok": "已转写", "complete": "已转写", "silent": "无对白", "unavailable": "转写不可用", "skipped": "已跳过"}.get(
        transcript.get("status"), transcript.get("status") or "未知"
    )
    meta = " / ".join(str(x) for x in (status, transcript.get("engine"), transcript.get("language")) if x)
    segments = transcript.get("segments") or []
    if segments:
        items = "".join(
            f'<li><time>{float(seg.get("start", 0)):.2f}–{float(seg.get("end", 0)):.2f}s</time>{_esc(seg.get("text"))}</li>'
            for seg in segments if isinstance(seg, dict)
        )
        body = f'<ol class="transcript-list">{items}</ol>'
    else:
        body = f'<p style="margin-top:4px;color:var(--muted)">{_esc(transcript.get("text") or "无语音对白片段")}</p>'
    return f'<div class="transcript-box"><b>语音转写</b> <span class="badge">{_esc(meta)}</span>{body}</div>'


def _render_compiled(compiled):
    if not isinstance(compiled, dict) or not compiled:
        return ""
    cards = []
    labels = {"minimax_h3": "MiniMax H3 四块硬骨", "seedance_25": "Seedance 2.5 多图叙事", "static_asset": "通用静态 + 4 槽"}
    for target, data in compiled.items():
        if not isinstance(data, dict):
            continue
        spec = data.get("render_spec") or {}
        spec_parts = [
            data.get("style_route"),
            f"{spec['width']}×{spec['height']} / {spec['frames']}f ({spec.get('fps', 24)}fps)" if "width" in spec else None,
        ]
        meta = " · ".join(str(x) for x in spec_parts if x)
        prompt = data.get("prompt_zh") or data.get("prompt_en") or ""
        en_extra = f'<pre>{_esc(data["prompt_en"])}</pre>' if data.get("prompt_zh") and data.get("prompt_en") else ""
        cards.append(
            '<div class="compile-card">'
            f'<div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap"><b>{_esc(labels.get(target, target))}</b>'
            + (f'<span class="badge cyan">{_esc(meta)}</span>' if meta else "")
            + "</div>"
            + (f'<pre>{_esc(prompt)}</pre>' if prompt else "")
            + en_extra
            + "</div>"
        )
    return f'<div class="compile-grid">{"".join(cards)}</div>' if cards else ""


def _render_physics_badges(physics, unit):
    if not isinstance(physics, dict) or not physics:
        return ""
    temp = {"warm": "偏暖", "neutral": "中性", "cool": "偏冷"}.get(physics.get("temperature"), physics.get("temperature"))
    pills = [
        f"{physics['width']}×{physics['height']}" if physics.get("width") else None,
        physics.get("aspect_ratio"),
        temp,
        f"对比 {physics['contrast']*100:.0f}%" if isinstance(physics.get("contrast"), (int, float)) else None,
        f"光流均 {physics['motion_energy_mean']:.2f}" if isinstance(physics.get("motion_energy_mean"), (int, float)) else None,
        f"峰 {physics['motion_energy_peak']:.2f}" if isinstance(physics.get("motion_energy_peak"), (int, float)) else None,
    ]
    badge_html = "".join(f'<span class="badge">{_esc(p)}</span>' for p in pills if p)
    if unit.get("starred"):
        badge_html = '<span class="badge yellow">★ 已星标</span>' + badge_html
    if unit.get("repro_score") is not None:
        badge_html += f'<span class="badge ok">复刻 {unit["repro_score"]:g}/5</span>'
    return badge_html


def _render_palette(physics):
    palette = physics.get("palette") if isinstance(physics, dict) else None
    if not isinstance(palette, list) or not palette:
        return ""
    chips = "".join(
        f'<span class="swatch"><i style="background:{_esc(c.get("hex"))}"></i>{_esc(c.get("hex"))} '
        f'{float(c.get("ratio", 0))*100:.0f}%</span>'
        for c in palette if isinstance(c, dict) and c.get("hex")
    )
    return f'<div class="palette">{chips}</div>' if chips else ""


def _embedding(handle, path, prefix, suffix):
    handle.write(prefix + f"data:{media_type(path)};base64,")
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(3 * 65536), b""):
            handle.write(base64.b64encode(chunk).decode("ascii"))
    handle.write(suffix)


def export_work_html(work, sources, units, export_dir):
    target = export_dir / f"work-{work['id']}-{uuid4().hex}.html"
    title = html.escape(work["title"])
    by_source = {source["id"]: source for source in sources}
    unit_count = len(units)
    with target.open("x", encoding="utf-8") as out:
        out.write(
            f'<!doctype html><html lang="zh-CN" data-theme="rhodes"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>'
            f'<style>{_EXPORT_CSS}</style></head><body>'
            '<header class="topbar"><div class="topbar-inner">'
            '<div class="brand"><b class="brand-mark">MZ<span>//</span></b>'
            f'<div class="brand-title"><h1>{title}</h1>'
            f'<div class="brand-sub">赛道 {work.get("track", 1)} · 共 {unit_count} 个视觉单元 · 离线单文件报告</div></div></div>'
            '<div class="actions"><button type="button" class="btn" id="toggle-details">展开全部原始 JSON</button>'
            '<button type="button" class="btn signal" id="theme-toggle">RHODES / ENDFIELD</button></div>'
            '</div></header><main class="wrap">'
        )
        out.write(_render_blueprint_section(work.get("commercial_blueprint_json")))
        out.write(_render_packaging_section(work.get("packaging_notes_json")))
        out.write(_render_work_extra("图集风格手册", work.get("style_bible_json")))
        out.write(_render_work_extra("业务元数据", work.get("metadata_json")))
        for source_id, source in by_source.items():
            source_units = [unit for unit in units if unit["source_id"] == source_id]
            out.write(
                f'<section class="panel"><div class="panel-head">'
                f'<h2><span class="eyebrow">// SOURCE</span>{html.escape(source["original_name"])}</h2>'
                f'<span class="badge cyan">{len(source_units)} 个单元</span></div><div class="source-grid">'
            )
            path = Path(source["path"])
            if path.is_file():
                if any(unit["unit_type"] == "shot" for unit in source_units):
                    _embedding(out, path, '<div class="media-frame"><video controls preload="metadata" src="', '"></video></div>')
                else:
                    _embedding(out, path, '<div class="media-frame"><img alt="原图" src="', '"></div>')
            else:
                out.write('<div class="kv-card"><div class="k">源文件状态</div><div class="v">当前路径不可读取，已保留分析记录</div></div>')
            nav = "".join(
                f'<a class="shot-chip" href="#unit-{u["id"]}">'
                + (f'#{u["ordinal"]:02} · {u["start_sec"]:.2f}s' if u["unit_type"] == "shot" else f'静图 #{u["ordinal"]:02}')
                + "</a>"
                for u in source_units
            )
            out.write(f'<div><div class="eyebrow">镜头快速跳转（点击定位）</div><div class="shot-nav">{nav}</div></div></div></section>')
            for unit in source_units:
                heading = (
                    f"镜头 {unit['ordinal']} · {unit['start_sec']:.3f}–{unit['end_sec']:.3f}s"
                    f"（{unit['end_sec'] - unit['start_sec']:.2f}s）"
                    if unit["unit_type"] == "shot" else "静图分析"
                )
                physics = unit.get("physics_json") or {}
                out.write(
                    f'<article class="unit-card" id="unit-{unit["id"]}">'
                    f'<div class="unit-head"><h3>{_esc(heading)}</h3>'
                    f'<div class="actions">{_render_physics_badges(physics, unit)}</div></div>'
                    '<div class="unit-top">'
                )
                contact = unit["contact_sheet_path"] or unit["thumbnail_path"]
                if contact and Path(contact).is_file():
                    _embedding(out, Path(contact), '<div class="thumb-box"><img alt="关键帧或缩略图" src="', '">', )
                    out.write(_render_palette(physics) + "</div>")
                else:
                    out.write(f'<div>{_render_palette(physics)}</div>')
                summary_col = []
                if unit["user_notes"]:
                    summary_col.append(f'<div class="manual-box"><b>导演手记：</b>{html.escape(unit["user_notes"])}</div>')
                if unit["repro_score"] is not None:
                    summary_col.append(f'<p>复刻评分 {unit["repro_score"]:g}/5。{html.escape(unit["repro_note"])}</p>')
                summary_col.append(_render_transcript(unit.get("transcript_json")))
                if unit.get("terms_json"):
                    chips = "".join(f'<span class="term">{_esc(t)}</span>' for t in unit["terms_json"])
                    summary_col.append(f'<div><div class="eyebrow" style="margin:6px 0 4px">全镜命中术语</div><div class="terms">{chips}</div></div>')
                out.write(f'<div style="display:grid;gap:8px">{"".join(summary_col)}</div></div>')
                out.write(_render_blocks(unit.get("lego_blocks_json")))
                out.write(_render_compiled(unit.get("compiled_prompts_json")))
                raw_block = "".join(
                    _details_json(label, unit[key])
                    for label, key in (
                        ("拆解积木", "lego_blocks_json"), ("四视角精拆", "analysis_cards_json"),
                        ("物理分析", "physics_json"), ("转写", "transcript_json"),
                        ("编译稿", "compiled_prompts_json"), ("术语", "terms_json"),
                    )
                    if unit[key]
                )
                if raw_block:
                    out.write(f"<div>{raw_block}</div>")
                out.write("</article>")
        out.write(f"</main><script>{_EXPORT_JS}</script></body></html>")
    return target


def export_aigc_pack(unit, source, export_dir, ontology=()):
    target = export_dir / f"unit-{unit['id']}-{uuid4().hex}.zip"
    compiled = dict(unit["compiled_prompts_json"])
    issues = {}
    if unit["lego_blocks_json"]:
        for name in ("static_asset", "minimax_h3", "seedance_25"):
            if name in compiled:
                continue
            try:
                compiled[name] = compile_prompt(name, unit["lego_blocks_json"], unit=unit, ontology=ontology)
            except CompileError as exc:
                issues[name] = {"message": str(exc), "lint": exc.issues}
    frame_entries = []
    with ZipFile(target, "x", compression=ZIP_DEFLATED) as archive:
        if unit["unit_type"] == "still" and Path(source["path"]).is_file():
            path = Path(source["path"])
            archive.write(path, "references/source" + path.suffix.lower())
        if unit["contact_sheet_path"] and Path(unit["contact_sheet_path"]).is_file():
            archive.write(unit["contact_sheet_path"], "references/contact_sheet.jpg")
        for frame in unit["keyframes_json"]:
            path = Path(frame["path"])
            if path.is_file():
                filename = f"references/frame_{frame['index']:02}.jpg"
                archive.write(path, filename)
                frame_entries.append({**frame, "path": filename})
        manifest = {
            "unit_id": unit["id"], "kind": unit["unit_type"], "source_name": source["original_name"],
            "start_sec": unit["start_sec"], "end_sec": unit["end_sec"], "keyframes": frame_entries,
            "physics": unit["physics_json"], "transcript": unit["transcript_json"],
            "lego_model_used": unit.get("lego_model_used", ""),
            "lego_blocks": unit["lego_blocks_json"],
            "analysis_cards": unit.get("analysis_cards_json", {}),
            "compiled_prompts": compiled, "compile_issues": issues, "source_metadata": source["metadata_json"],
        }
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        for name, result in compiled.items():
            for language in ("zh", "en"):
                if result.get(f"prompt_{language}"):
                    archive.writestr(f"prompts/{name}.{language}.txt", result[f"prompt_{language}"])
            if result.get("blocking_script"):
                archive.writestr(f"prompts/{name}.blocking.json",
                                 json.dumps(result["blocking_script"], ensure_ascii=False, indent=2))
    return target

