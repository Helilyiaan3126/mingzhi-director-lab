import json
import os
import subprocess
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from PIL import Image

from mz import physics
from mz.config import Settings, normalize_proxy_environment


def test_tonal_keys_luma_bins_and_clipping_are_additive():
    dark = Image.new("RGB", (96, 96), (40, 40, 40))
    gray = Image.new("RGB", (96, 96), (128, 128, 128))
    bright = Image.new("RGB", (96, 96), (250, 250, 250))
    for image, key, buckets, clip in (
        (dark, "低短调", [1, 0, 0], 0),
        (gray, "中短调", [0, 1, 0], 0),
        (bright, "高短调", [0, 0, 1], 1),
    ):
        metrics = physics.color_metrics([image])
        assert metrics["tonal_key"] == key
        assert metrics["luma_buckets"] == buckets
        assert metrics["highlight_clip_ratio"] == clip
        assert metrics["contrast"] == 0
    extreme = physics.color_metrics([Image.new("RGB", (96, 96), "black"), bright])
    assert extreme["tonal_key"] == "全反调"
    assert extreme["highlight_clip_ratio"] == .5


def test_still_has_five_colors_and_leaves_original_untouched(still_file, tmp_path, monkeypatch):
    monkeypatch.setattr(physics, "probe_video", lambda _: pytest.fail("静图不应调用 ffprobe"))
    before = sha256(still_file.read_bytes()).digest()
    unit = physics.analyze_media(still_file, tmp_path / "derived", Settings(tmp_path))[0]
    assert unit["unit_type"] == "still"
    assert unit["end_sec"] == 0
    assert unit["transcript_json"]["status"] == "skipped"
    result = unit["physics_json"]
    assert (result["width"], result["height"], result["aspect_ratio"]) == (150, 100, "3:2")
    assert result["temperature"] == "warm"
    assert result["contrast"] > 0.5
    assert len(result["palette"]) == 5
    assert sum(item["ratio"] for item in result["palette"]) == pytest.approx(1, abs=0.00005)
    assert Image.open(unit["thumbnail_path"]).size == (150, 100)
    assert sha256(still_file.read_bytes()).digest() == before


def test_no_cut_falls_back_to_full_duration_and_multiple_frames(video_samples, tmp_path, monkeypatch):
    monkeypatch.setattr(physics, "_whisper", lambda *_: pytest.fail("无音轨不应调用 ASR"))
    source = video_samples["continuous"]
    before = sha256(source.read_bytes()).digest()
    units = physics.analyze_video(source, tmp_path / "frames", Settings(tmp_path))
    assert len(units) == 1
    unit = units[0]
    assert (unit["start_sec"], unit["end_sec"]) == (0, 15)
    assert unit["physics_json"]["motion_energy_peak"] < .001
    assert not unit["physics_json"]["has_audio"]
    assert 5 <= len(unit["keyframes_json"]) <= 8
    sample = unit["keyframes_json"]
    assert sample[0]["time_sec"] == 0
    assert 14.9 < sample[-1]["time_sec"] < 15
    assert Path(unit["contact_sheet_path"]).name == "contact_sheet.jpg"
    assert Image.open(unit["contact_sheet_path"]).size == (1280, 424)
    assert sha256(source.read_bytes()).digest() == before


def test_hard_cut_short_shots_keep_own_colors_and_three_frames(video_samples, tmp_path):
    units = physics.analyze_video(video_samples["cut"], tmp_path / "frames", Settings(tmp_path))
    assert [(unit["start_sec"], unit["end_sec"]) for unit in units] == [(0, 1.5), (1.5, 3)]
    assert all(len(unit["keyframes_json"]) == 3 for unit in units)
    assert [unit["physics_json"]["temperature"] for unit in units] == ["warm", "cool"]
    assert units[0]["keyframes_json"][-1]["time_sec"] < 1.5
    assert units[1]["keyframes_json"][0]["time_sec"] == 1.5


class VideoProbeRotationTests(unittest.TestCase):
    def test_quarter_turns_swap_display_axes(self):
        for angle, expected in [(90, (96, 160)), (-90, (96, 160)), (180, (160, 96)), (0, (160, 96))]:
            with self.subTest(angle=angle):
                video = {"codec_type": "video", "width": 160, "height": 96, "duration": "3", "avg_frame_rate": "24/1"}
                if angle:
                    video["side_data_list"] = [{"side_data_type": "Display Matrix", "rotation": angle}]
                with patch.object(physics.subprocess, "run") as probe:
                    probe.return_value.stdout = json.dumps({"streams": [video], "format": {}})
                    result = physics.probe_video(Path("clip.mp4"))
                self.assertEqual((result["width"], result["height"]), expected)


def test_display_rotation_matches_shot_geometry_and_keyframes(video_samples, tmp_path):
    rotated = tmp_path / "rotated.mp4"
    options = subprocess.run(["ffmpeg", "-hide_banner", "-h", "full"], capture_output=True, check=True).stdout
    source = ["-i", str(video_samples["cut"])]
    if b"-display_rotation" in options:
        remux = ["-display_rotation", "90", *source]
    else:
        remux = [*source, "-metadata:s:v:0", "rotate=90"]
    subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", *remux, "-c", "copy", str(rotated),
    ], check=True, capture_output=True)

    shots = physics.analyze_video(rotated, tmp_path / "frames", Settings(tmp_path))
    assert len(shots) == 2
    for shot in shots:
        metrics = shot["physics_json"]
        assert (metrics["width"], metrics["height"], metrics["aspect_ratio"]) == (96, 160, "3:5")
        with Image.open(shot["thumbnail_path"]) as thumbnail:
            assert thumbnail.size == (96, 160)


def test_short_high_motion_samples_peak():
    frames = physics.sample_times(0, 2.7, 24, [{"time_sec": .45, "energy": 4.5}])
    assert 5 <= len(frames) <= 8
    assert .45 in frames
    assert frames == sorted(set(frames))


def test_audio_failure_leaves_visual_analysis_and_warning(video_samples, tmp_path, monkeypatch):
    def unavailable(*_):
        raise RuntimeError("模型下载不可用")

    monkeypatch.setattr(physics, "_whisper", unavailable)
    unit = physics.analyze_video(video_samples["audio"], tmp_path / "frames", Settings(tmp_path))[0]
    assert unit["physics_json"]["has_audio"]
    assert unit["physics_json"]["motion_energy_mean"] > 0
    assert unit["physics_json"]["motion_energy_peak"] >= unit["physics_json"]["motion_energy_mean"]
    assert unit["transcript_json"]["status"] == "unavailable"
    assert "模型下载不可用" in unit["transcript_json"]["warnings"][0]
    assert Path(unit["contact_sheet_path"]).is_file()


def test_qwen_unavailable_falls_back_to_whisper_word_times(video_samples, tmp_path, monkeypatch):
    def offline(*_):
        raise httpx.ConnectError("connection refused")

    segments = [{"start": .2, "end": .6, "text": "好", "words": [{"start": .2, "end": .6, "text": "好"}]}]
    monkeypatch.setattr(physics, "_qwen3", offline)
    monkeypatch.setattr(physics, "_whisper", lambda *_: segments)
    unit = physics.analyze_video(video_samples["audio"], tmp_path / "frames", Settings(tmp_path), "qwen3")[0]
    assert unit["transcript_json"]["engine"] == "faster-whisper"
    assert unit["transcript_json"]["segments"] == segments
    assert "qwen3" in unit["transcript_json"]["warnings"][0]


def test_bracketed_ipv6_in_no_proxy_is_rewritten(monkeypatch):
    monkeypatch.setenv("no_proxy", "localhost,127.0.0.1,::1,[::1]")
    normalize_proxy_environment()
    assert os.environ["no_proxy"] == "localhost,127.0.0.1,::1,::1"


def test_settings_from_env_reads_dotenv_and_env_overrides(tmp_path, monkeypatch):
    dotenv = tmp_path / ".env"
    dotenv.write_text(
        "\n".join([
            "# local config",
            f"MZ_DATA_DIR={tmp_path / 'custom_data'}",
            "MZ_HOST=0.0.0.0",
            "MZ_PORT=8195",
            "MZ_LLM_BASE_URL=http://127.0.0.1:4000",
            "MZ_LLM_API_KEY=local-demo",
            "MZ_QWEN3_ASR_URL=http://127.0.0.1:7868",
            "MZ_WHISPER_MODEL=tiny",
            "MZ_LLM_CONCURRENCY=4",
        ]) + "\n",
        encoding="utf-8",
    )
    env_keys = [
        "MZ_DATA_DIR",
        "MZ_HOST",
        "MZ_PORT",
        "MZ_LLM_BASE_URL",
        "MZ_MAGPIE_BASE_URL",
        "MZ_QWEN3_ASR_URL",
        "MZ_WHISPER_MODEL",
        "MZ_LLM_CONCURRENCY",
        "MZ_LLM_API_KEY",
    ]
    for key in env_keys:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("MZ_PORT", "8196")
    settings = Settings.from_env(dotenv_path=dotenv)
    assert settings.data_dir == tmp_path / "custom_data"
    assert settings.host == "0.0.0.0"
    assert settings.port == 8196
    assert settings.magpie_base_url == "http://127.0.0.1:4000"
    assert settings.llm_api_key == "local-demo"
    assert settings.qwen3_asr_url == "http://127.0.0.1:7868"
    assert settings.whisper_model == "tiny"
    assert settings.llm_concurrency == 4


@pytest.mark.parametrize("supports_transcription", [False, True])
def test_qwen_only_posts_to_advertised_transcription_api(video_samples, tmp_path, monkeypatch, supports_transcription):
    settings = Settings(tmp_path)
    settings.prepare()
    calls = []

    def respond(request):
        calls.append((request.method, request.url.path))
        if request.method == "GET":
            paths = {"/v1/audio/transcriptions": {"post": {}}} if supports_transcription else {"/gradio_api/call/{api_name}": {}}
            return httpx.Response(200, json={"paths": paths})
        assert b"RIFF" in request.read()
        return httpx.Response(200, json={"text": "好", "segments": [{"start": .1, "end": .6, "text": "好"}],
                                         "words": [{"start": .1, "end": .6, "word": "好"}]})

    client = httpx.Client
    monkeypatch.setattr(physics.httpx, "Client", lambda **kwargs: client(transport=httpx.MockTransport(respond), **kwargs))
    if supports_transcription:
        segments = physics._qwen3(video_samples["audio"], settings)
        assert segments[0]["words"][0]["text"] == "好"
        assert calls[-1] == ("POST", "/v1/audio/transcriptions")
    else:
        with pytest.raises(ValueError, match="Gradio"):
            physics._qwen3(video_samples["audio"], settings)
        assert calls == [("GET", "/openapi.json")]

