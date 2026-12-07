import json
import math
import subprocess
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import httpx
import numpy as np
from PIL import Image, ImageDraw, ImageOps
from scenedetect import ContentDetector, detect

from .config import IMAGE_EXTENSIONS, VIDEO_EXTENSIONS, Settings

MOTION_PEAK = 2.0


def probe_video(path: Path) -> dict:
    output = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        check=True, capture_output=True, timeout=30,
    )
    probe = json.loads(output.stdout)
    video = next((item for item in probe["streams"] if item["codec_type"] == "video"
                  and not item.get("disposition", {}).get("attached_pic")), None)
    if video is None:
        raise ValueError("素材没有视频轨")
    rate = video.get("avg_frame_rate", "0/0")
    fps = float(Fraction(rate)) if rate != "0/0" else float(Fraction(video["r_frame_rate"]))
    duration = next(
        (float(value) for value in (video.get("duration"), probe["format"].get("duration"))
         if value and value != "N/A" and math.isfinite(float(value)) and float(value) > 0), 0,
    )
    if not duration or fps <= 0:
        raise ValueError("无法确定有效时长或帧率")
    width, height = video["width"], video["height"]
    rotation = next((side["rotation"] for side in video.get("side_data_list", [])
                     if side.get("side_data_type") == "Display Matrix" and "rotation" in side), 0)
    if rotation % 180 == 90:
        width, height = height, width
    return {
        "width": width, "height": height, "duration": duration, "fps": fps,
        "has_audio": any(item["codec_type"] == "audio" for item in probe["streams"]),
        "codec": video.get("codec_name"),
    }


def color_metrics(images: list[Image.Image]) -> dict:
    sample = Image.new("RGB", (96, 96 * len(images)))
    for index, image in enumerate(images):
        sample.paste(image.convert("RGB").resize((96, 96), Image.Resampling.BOX), (0, 96 * index))
    quantized = sample.quantize(colors=5, method=Image.Quantize.MEDIANCUT)
    colors = quantized.getpalette()
    counts = np.bincount(np.asarray(quantized).ravel())
    palette = [
        {"hex": "#%02X%02X%02X" % tuple(colors[index * 3:index * 3 + 3]),
         "ratio": round(int(counts[index]) / (sample.width * sample.height), 5)}
        for index in np.argsort(-counts, kind="stable") if counts[index]
    ]
    channels = np.asarray(sample, dtype=np.float32)
    warmth = float((channels[..., 0] - channels[..., 2]).mean() / 255)
    luma = np.asarray(sample.convert("L"), dtype=np.float32)
    p5, p95 = np.percentile(luma, [5, 95])
    span = float(p95 - p5)
    shadows = float((luma <= 76).mean())
    highlights = float((luma >= 179).mean())
    center = (float(np.median(luma)) + float(luma.mean())) / 2
    key = "低" if center < 77 else "高" if center >= 179 else "中"
    length = "短" if span < 77 else "长" if span >= 153 else "中"
    tonal_key = "全反调" if p5 <= 15 and p95 >= 240 and shadows >= .2 and highlights >= .2 else key + length + "调"
    return {
        "palette": palette, "warmth": round(warmth, 4),
        "temperature": "warm" if warmth > 0.035 else "cool" if warmth < -0.035 else "neutral",
        "contrast": round(span / 255, 4),
        "tonal_key": tonal_key,
        "luma_buckets": [round(shadows, 4), round(float(((luma >= 77) & (luma <= 178)).mean()), 4),
                         round(highlights, 4)],
        "highlight_clip_ratio": round(float((luma >= 245).mean()), 4),
    }


def dimensions(width, height) -> dict:
    divisor = math.gcd(width, height)
    return {"width": width, "height": height, "aspect_ratio": f"{width // divisor}:{height // divisor}"}


def analyze_image(path: Path, output: Path) -> dict:
    with Image.open(path) as original:
        image = ImageOps.exif_transpose(original).convert("RGB")
    physics = {**dimensions(*image.size), **color_metrics([image]), "has_audio": False}
    output.mkdir(parents=True, exist_ok=True)
    thumb = output / "thumbnail.jpg"
    image.thumbnail((640, 640), Image.Resampling.LANCZOS)
    image.save(thumb, quality=90)
    return {
        "unit_type": "still", "start_sec": 0, "end_sec": 0, "thumbnail_path": str(thumb),
        "physics_json": physics, "transcript_json": {"status": "skipped", "segments": []},
    }


def _video_frames(path, fps):
    reader = cv2.VideoCapture(str(path))
    if not reader.isOpened():
        reader.release()
        raise ValueError("OpenCV 无法打开该视频")
    try:
        index = 0
        previous = -1.0
        while reader.grab():
            timestamp = reader.get(cv2.CAP_PROP_POS_MSEC) / 1000
            if not math.isfinite(timestamp) or timestamp <= previous:
                timestamp = max(index / fps, previous + 1 / fps)
            yield timestamp, reader
            previous = timestamp
            index += 1
    finally:
        reader.release()


def motion_curves(path, fps, cuts):
    curves = [[] for _ in cuts]
    shot = 0
    previous, last_time = None, -1.0
    for time, reader in _video_frames(path, fps):
        while shot + 1 < len(cuts) and time + 1e-5 >= cuts[shot][1]:
            shot += 1
            previous = None
        if previous is not None and time - last_time < 0.095:
            continue
        ok, frame = reader.retrieve()
        if not ok:
            continue
        scale = min(1, 192 / max(frame.shape[:2]))
        size = (max(2, round(frame.shape[1] * scale)), max(2, round(frame.shape[0] * scale)))
        gray = cv2.cvtColor(cv2.resize(frame, size, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        if previous is not None:
            flow = cv2.calcOpticalFlowFarneback(previous, gray, None, .5, 3, 15, 3, 5, 1.2, 0)
            energy = np.linalg.norm(flow, axis=2).mean() * (0.1 / (time - last_time))
            curves[shot].append({"time_sec": round(time, 4), "energy": round(float(energy), 5)})
        previous, last_time = gray, time
    return curves


def sample_times(start, end, fps, curve):
    span = end - start
    last = max(start, end - 1 / fps)
    peak = max((point["energy"] for point in curve), default=0)
    if span <= 3.00001 and peak < MOTION_PEAK:
        return [start, (start + last) / 2, last]
    count = max(5, min(8, math.ceil(span / 2) + 3 + int(peak >= MOTION_PEAK)))
    coverage = list(np.linspace(start, last, count - 1))
    for point in sorted(curve, key=lambda value: value["energy"], reverse=True):
        moment = min(last, max(start, point["time_sec"]))
        if min(abs(moment - value) for value in coverage) > max(1 / fps, span / (count * 4)):
            return sorted([*coverage, moment])
    return list(np.linspace(start, last, count))


def _extract_frames(path, fps, cuts, targets):
    shot, frames = 0, []

    def complete_shot():
        if not frames:
            raise ValueError(f"镜头 {shot + 1} 没有可解码帧")
        return frames + [frames[-1]] * (len(targets[shot]) - len(frames))

    for seconds, reader in _video_frames(path, fps):
        while shot + 1 < len(cuts) and seconds + 1e-5 >= cuts[shot][1]:
            yield complete_shot()
            shot, frames = shot + 1, []
        times = targets[shot]
        if len(frames) == len(times) or times[len(frames)] > seconds + 0.5 / fps:
            continue
        ok, frame = reader.retrieve()
        if not ok:
            continue
        image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        image.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
        while len(frames) < len(times) and times[len(frames)] <= seconds + 0.5 / fps:
            frames.append((seconds, image))
        if shot + 1 == len(cuts) and len(frames) == len(times):
            break
    if shot + 1 != len(cuts):
        raise ValueError("视频解码提前结束")
    yield complete_shot()


def _save_panels(frames, output):
    output.mkdir(parents=True, exist_ok=True)
    cell_w, cell_h = 320, 212
    columns = min(len(frames), 4)
    sheet = Image.new("RGB", (cell_w * columns, cell_h * math.ceil(len(frames) / columns)), "#171b21")
    draw = ImageDraw.Draw(sheet)
    keyframes = []
    for index, (seconds, image) in enumerate(frames, 1):
        filename = output / f"frame_{index:02}.jpg"
        image.save(filename, quality=91)
        x, y = (index - 1) % columns * cell_w, (index - 1) // columns * cell_h
        preview = ImageOps.contain(image, (cell_w - 8, cell_h - 25))
        sheet.paste(preview, (x + (cell_w - preview.width) // 2, y + (cell_h - 22 - preview.height) // 2))
        draw.text((x + 9, y + cell_h - 17), f"#{index:02}   {seconds:.3f}s", fill="white")
        keyframes.append({"index": index, "time_sec": round(seconds, 4), "path": str(filename)})
    contact = output / "contact_sheet.jpg"
    sheet.save(contact, quality=92)
    return keyframes, str(contact)


def _sharpness(image):
    return round(float(cv2.Laplacian(np.asarray(image.convert("L")), cv2.CV_64F).var()), 2)


def _whisper(path, settings):
    from faster_whisper import WhisperModel

    model = WhisperModel(
        settings.whisper_model, device="cpu", compute_type="int8",
        download_root=str(settings.data_dir / "models"),
    )
    segments, _ = model.transcribe(str(path), word_timestamps=True, vad_filter=True)
    return [{
        "start": segment.start, "end": segment.end, "text": segment.text.strip(),
        "words": [{"start": word.start, "end": word.end, "text": word.word.strip()}
                  for word in segment.words or []],
    } for segment in segments]


def _qwen3(path, settings):
    # 部署的 Gradio single_handler 会在外部项目落盘。仅接入提供转写 API 的服务。
    endpoint = "/v1/audio/transcriptions"
    with httpx.Client(base_url=settings.qwen3_asr_url, timeout=httpx.Timeout(180, connect=2), trust_env=False) as client:
        response = client.get("/openapi.json", timeout=3)
        response.raise_for_status()
        if "post" not in response.json().get("paths", {}).get(endpoint, {}):
            raise ValueError("当前 Qwen3 服务没有独立转写 API，Gradio 转写会写入外部项目")
        with TemporaryDirectory(dir=settings.data_dir / "tmp") as temp:
            audio = Path(temp) / "audio.wav"
            subprocess.run(
                ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000", str(audio)],
                check=True, capture_output=True, timeout=180,
            )
            with audio.open("rb") as file:
                result = client.post(endpoint, files={"file": (audio.name, file, "audio/wav")},
                                     data={"model": "qwen3-asr", "response_format": "verbose_json"})
        result.raise_for_status()
        payload = result.json()
        segments = payload.get("segments", [])
        if not isinstance(segments, list) or (not segments and payload.get("text")):
            raise ValueError("Qwen3 未返回可切片的时间轴")
        words = payload.get("words", [])
        return [{
            "start": float(segment["start"]), "end": float(segment["end"]), "text": segment["text"],
            "words": [
                {"start": float(word["start"]), "end": float(word["end"]),
                 "text": word.get("text", word.get("word", ""))}
                for word in segment.get("words", words)
                if float(segment["start"]) <= (float(word["start"]) + float(word["end"])) / 2 <= float(segment["end"])
            ],
        } for segment in segments]


def transcribe_audio(path, settings, engine, has_audio):
    if not has_audio or engine == "none":
        return {"status": "skipped", "segments": [], "warnings": []}
    warnings = []
    attempts = [("faster-whisper", _whisper)]
    if engine == "qwen3":
        attempts.insert(0, ("qwen3", _qwen3))
    for name, transcribe in attempts:
        try:
            return {"status": "complete", "engine": name, "segments": transcribe(path, settings),
                    "warnings": warnings}
        except Exception as exc:
            warnings.append(f"{name} 转写失败：{exc}")
    return {"status": "unavailable", "segments": [], "warnings": warnings}


def _shot_transcript(transcript, start, end):
    segments = []
    for segment in transcript["segments"]:
        if segment["end"] <= start or segment["start"] >= end:
            continue
        words = [word for word in segment["words"] if start <= (word["start"] + word["end"]) / 2 < end]
        if segment["words"] and not words:
            continue
        if words and len(words) < len(segment["words"]):
            text = " ".join(word["text"] for word in words)
        else:
            text = segment["text"]
        segments.append({
            "start": max(start, segment["start"]), "end": min(end, segment["end"]), "text": text, "words": words,
        })
    return {**transcript, "segments": segments, "text": " ".join(item["text"] for item in segments)}


def analyze_video(path: Path, output: Path, settings: Settings, asr_engine="whisper") -> list[dict]:
    metadata = probe_video(path)
    duration, fps = metadata["duration"], metadata["fps"]
    scenes = detect(str(path), ContentDetector(min_scene_len=max(2, round(fps * .35))))
    boundaries = [0.0, *sorted({end.seconds for _, end in scenes[:-1] if 0 < end.seconds < duration}), duration]
    cuts = list(zip(boundaries, boundaries[1:]))
    curves = motion_curves(path, fps, cuts)
    targets = [sample_times(start, end, fps, curve) for (start, end), curve in zip(cuts, curves)]
    all_frames = _extract_frames(path, fps, cuts, targets)
    transcript = transcribe_audio(path, settings, asr_engine, metadata["has_audio"])
    results = []
    for index, ((start, end), curve, frames) in enumerate(zip(cuts, curves, all_frames), 1):
        keyframes, contact = _save_panels(frames, output / f"shot_{index:04}")
        energies = [point["energy"] for point in curve]
        results.append({
            "unit_type": "shot", "start_sec": start, "end_sec": end,
            "keyframes_json": keyframes, "thumbnail_path": keyframes[len(keyframes) // 2]["path"],
            "contact_sheet_path": contact,
            "physics_json": {
                **metadata, **dimensions(metadata["width"], metadata["height"]),
                **color_metrics([image for _, image in frames]), "shot_duration": end - start,
                "motion_energy_mean": round(sum(energies) / len(energies), 5) if energies else 0,
                "motion_energy_peak": max(energies, default=0), "motion_curve": curve,
                "start_sharpness": _sharpness(frames[0][1]), "end_sharpness": _sharpness(frames[-1][1]),
            },
            "transcript_json": _shot_transcript(transcript, start, end),
        })
    return results


def analyze_media(path: Path, output: Path, settings: Settings, asr_engine="whisper") -> list[dict]:
    suffix = path.suffix.lower()
    if suffix in IMAGE_EXTENSIONS:
        return [analyze_image(path, output)]
    if suffix in VIDEO_EXTENSIONS:
        return analyze_video(path, output, settings, asr_engine)
    raise ValueError(f"不支持的媒体类型：{suffix}")

