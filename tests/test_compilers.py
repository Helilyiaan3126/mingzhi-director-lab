import pytest

from mz.compilers import CompileError, GuardrailLinter, clean_prompt, compile_prompt, h3_frame_grid, remix_lego_blocks


@pytest.mark.parametrize(("code", "text"), [
    ("skin_finish", "柔光哑光、水光肌"),
    ("grain_denoise", "subtle film grain, clean noise reduction"),
    ("dof_focus", "浅景深但全程全清晰"),
    ("light_hardness", "hard lighting and soft lighting"),
    ("camera_motion_state", "固定机位，手持呼吸感"),
    ("motion_speed", "1× 真实全速，慢动作"),
    ("key_tone", "高调影调，低调影调"),
    ("lens_perspective", "广角空间拉伸，长焦空间压缩"),
])
def test_all_mutex_groups_are_blocking(code, text, blocks):
    blocks["B01_medium_style"]["prompt_zh"] = text
    with pytest.raises(CompileError) as error:
        compile_prompt("static_asset", blocks)
    assert code in {item["code"] for item in error.value.issues}




def test_packaging_compiler_uses_target_timing_and_preserves_explicit_check_frames():
    from mz.compilers import COMPILERS, compile_packaging_prompt

    payload = {
        "canvas": {"width": 1080, "height": 1920, "fps_num": 30000, "fps_den": 1001, "duration_frames": 120},
        "layers": [
            {"id": "headline", "role": "text", "z_index": 20, "track_id": "graphics",
             "copy": "一条指令\n交付成片", "visible_range": {"start_frame": 12, "end_frame": 108},
             "tracks": [{"property": "opacity", "value_unit": "ratio",
                         "keyframes": [{"frame": 12, "value": 0}, {"frame": 24, "value": 1}],
                         "segment_eases": [{"kind": "bezier", "x1": .22, "y1": 1, "x2": .36, "y2": 1}]}]},
            {"id": "base", "role": "footage", "z_index": 0, "asset_id": "shot-4"},
        ],
        "checks": [{"frame": 108, "phase": "exit", "target": "headline", "assertion": "absent"}],
        "audio_sync_cues": [{"start_ms": 401, "end_ms": 1112, "cue": "口播字幕"}],
    }
    hyperframes = compile_packaging_prompt(payload)
    prompt = hyperframes["prompt_zh"]
    assert "data-start=\"0.400400\"" in prompt
    assert "data-duration=\"3.203200\"" in prompt
    assert prompt.index("图层 base") < prompt.index("图层 headline")
    assert "一条指令\n交付成片" in prompt
    assert "window.__timelines" in prompt and "power3.out" in prompt
    assert any(row["frame"] == 108 and any("absent" in check for check in row["checks"])
               for row in hyperframes["checkpoints"])
    remotion = compile_packaging_prompt(payload, engine="remotion")
    prompt = remotion["prompt_zh"]
    assert "Sequence(from=12, durationInFrames=96)" in prompt
    assert "useCurrentFrame()" in prompt and "spring()" in prompt and "401ms 至 1112ms" in prompt
    assert remotion["checkpoints"] == hyperframes["checkpoints"]
    assert tuple(COMPILERS) == ("static_asset", "minimax_h3", "seedance_25")
    payload["layers"][0]["tracks"][0]["keyframes"][1]["value"] = float("nan")
    with pytest.raises(CompileError):
        compile_packaging_prompt(payload)


def test_mj_sd_cleanup():
    prompt = "靛色 (fine linen:1.25) <lora:custom:0.7> BREAK --ar 16:9 --v 7 --raw --p m123 --no captions"
    assert clean_prompt(prompt) == "靛色 fine linen"
    assert clean_prompt("织纹\nNegative prompt: bad\nSteps: 30, CFG scale: 7") == "织纹"


def test_remix_keeps_locked_fields_and_does_not_mutate_source(blocks):
    replaced = remix_lego_blocks(blocks, {"B02": True, "B01": False}, {
        "B02_subject_identity": {"prompt_zh": "被锁定"},
        "B01": {"prompt_zh": "东方水墨", "prompt_en": "Eastern ink wash"},
    })
    assert replaced["B02_subject_identity"] == blocks["B02_subject_identity"]
    assert replaced["B01_medium_style"]["prompt_zh"] == "东方水墨"
    assert replaced["B01_medium_style"]["terms"] == []
    assert blocks["B01_medium_style"]["terms"] == ["电影静帧"]


def test_static_prompt_and_four_independent_reference_roles(blocks):
    result = compile_prompt("static_asset", blocks)
    assert "靛色粗麻外套" in result["prompt_zh"]
    assert "Indigo linen jacket" in result["prompt_en"]
    assert "{主体}" in result["remix_template"]["template_zh"]
    assert "骨" in result["remix_template"]["subject"]["zh"]
    assert [item["key"] for item in result["reference_slots"]] == ["identity", "silhouette", "texture", "environment"]
    assert result["lint"] == []


@pytest.mark.parametrize(("duration", "frames"), [(5, 124), (6, 141), (8, 192)])
def test_h3_native_grid(duration, frames):
    grid = h3_frame_grid(duration)
    assert grid["frames"] == frames and grid["fps"] == 24
    assert (frames - 5) % 17 == 0


def test_h3_four_sections_soundscape_contiguous_and_strict_schema(blocks):
    blocks["B08_action_kinetics"]["timeline"] = [
        {"start_sec": 0, "end_sec": 2, "weight_shift": "右脚承力", "exertion": "躯干前探",
         "response": "衣摆前摆", "follow_through": "衣摆沿前进方向继续摆动"},
        {"start_sec": 2, "end_sec": 5, "weight_shift": "双脚落稳", "exertion": "手扶窗框",
         "response": "掌根贴上木纹", "follow_through": "袖口仍在摆动"},
    ]
    result = compile_prompt("minimax_h3", blocks, options={
        "duration_sec": 8, "official_schema": True, "references": [{"role": "identity"}, {"role": "空间"}],
    })
    assert list(result["sections"]) == ["参考绑定与开场布局", "机位与环境力场", "时间轴", "画风与音频"]
    assert len(result["style_routes"]) == 6
    assert 3 <= len(result["timeline"]) <= 5
    assert result["timeline"][0]["end_sec"] == result["timeline"][1]["start_sec"]
    assert result["timeline"][-1]["end_sec"] == 8
    assert "靴底触地" in result["prompt_zh"]
    assert "无背景音乐" in result["prompt_zh"]
    assert "用" in result["official_schema"]["detailed_description"]
    assert "<Subject 1>" in result["official_schema"]["subject_definitions"]
    assert result["official_schema"]["non_diegetic_music"] == "N/A"


def test_local_speed_terms_blocked_cloud_accepts_and_warns_for_entity_negation(blocks):
    blocks["B09_camera_motion"]["prompt_zh"] = "落脚瞬间短暂升格0.4秒，不要木桩"
    with pytest.raises(CompileError) as error:
        compile_prompt("minimax_h3", blocks)
    assert error.value.issues[0]["code"] == "cobijada_speed"
    cloud = compile_prompt("minimax_h3", blocks, options={"baseline": "cloud_u32"})
    assert cloud["render_spec"]["width"] == 1920
    assert {item["code"] for item in cloud["lint"]} == {"visual_negation", "h3_length"}
    assert "0.4秒" in cloud["prompt_zh"]


def test_h3_i2va_frame_binding_and_dialogue_use_source_time(blocks):
    blocks["B09_camera_motion"]["prompt_zh"] = "60fps平视，按 @image1 的开场姿态保持视线方向"
    unit = {
        "unit_type": "shot", "start_sec": 5, "end_sec": 13,
        "transcript_json": {"segments": [{"start": 7, "end": 8, "text": "窗户开了。"}]},
    }
    result = compile_prompt("minimax_h3", blocks, unit=unit, options={
        "mode": "I2VA", "references": [{"role": "开场构图"}], "official_schema": True,
    })
    assert "60fps" not in result["prompt_zh"]
    assert "<Picture 1>" in result["sections"]["机位与环境力场"]
    assert "2.000s 人物以现场声说：“窗户开了。”" in result["sections"]["时间轴"]
    assert result["prompt_zh"].count("窗户开了。") == 1
    assert "at 0.00 seconds" in result["official_schema"]["reference_instruction"]
    with pytest.raises(CompileError, match="尚未绑定"):
        compile_prompt("minimax_h3", blocks, unit=unit)


def test_h3_length_sweet_spot():
    linter = GuardrailLinter()
    assert linter.lint("可见动作" * 250, target="minimax_h3") == []
    assert linter.lint("可见动作" * 400, target="minimax_h3")[0]["code"] == "h3_length"


def test_h3_optional_polish_applies_when_requested_and_guards_failed_polish(blocks):
    class Polisher:
        def __init__(self, camera):
            self.camera = camera

        def complete_json(self, prompt, *, validate, fallbacks):
            return validate({"scene": "旅人望向山坡", "camera": self.camera, "style": "靛色胶片静帧"})

    deterministic = compile_prompt("minimax_h3", blocks, router=Polisher("更换机位"))
    assert "更换机位" not in deterministic["prompt_zh"]
    polished = compile_prompt("minimax_h3", blocks, options={"polish_with_llm": True}, router=Polisher("小幅向前推轨"))
    assert "小幅向前推轨" in polished["prompt_zh"]
    degraded = compile_prompt("minimax_h3", blocks, options={"polish_with_llm": True}, router=Polisher("慢动作"))
    assert degraded["prompt_zh"] == deterministic["prompt_zh"]
    assert degraded["warnings"]


def test_seedance_multiref_and_geometric_blocking(blocks):
    result = compile_prompt("seedance_25", blocks, options={"references": [
        {"role": "角色", "label": "subject"}, {"role": "场景", "label": "space"},
    ]})
    assert result["mode"] == "multi_reference"
    assert "@图2" in result["prompt_zh"] and "@image2" in result["prompt_en"]
    cues = result["blocking_script"]["cues"]
    assert all(cue["actor"] == "subject_box" for cue in cues)
    assert any(cue["to_xyz"] != cue["from_xyz"] for cue in cues)
    assert cues[0]["start_sec"] == 0 and cues[-1]["end_sec"] == 8
    assert result["blocking_script"]["camera"]["keyframes"][-1]["look_at"] == cues[-1]["to_xyz"]


@pytest.mark.parametrize("options", [{"mode": "first_last_frame"}, {"end_frame": 42}, {"references": [{"role": "首帧"}]}])
def test_seedance_rejects_all_endpoint_controls(options, blocks):
    with pytest.raises(CompileError):
        compile_prompt("seedance_25", blocks, options=options)

