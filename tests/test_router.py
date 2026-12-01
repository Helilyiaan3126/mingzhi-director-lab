import base64
import io
import json

import httpx
import pytest
from PIL import Image

from mz.config import MODEL_FALLBACKS, MODEL_TIERS
from mz.llm_router import MagpieRouter, RouterError, extract_json


def reply(content="", reasoning=""):
    return httpx.Response(200, json={"choices": [{"message": {
        "content": content, "reasoning_content": reasoning,
    }}]})


@pytest.mark.parametrize(("answer", "expected"), [
    ('{"ok": true}', {"ok": True}),
    ('```json\n{"词": 2}\n```', {"词": 2}),
    ('<think>{草稿}</think>\n这里是结果 {"文本": "{括号}"}', {"文本": "{括号}"}),
])
def test_json_extraction(answer, expected):
    assert extract_json(answer) == expected


@pytest.mark.parametrize("answer", ['{"x": NaN}', '{"x": 1e999}', '{"x": 1, "x": 2}', '[{"x": 1}]', '{"x": {"a": 1}'])
def test_rejects_nonstandard_or_incomplete_json(answer):
    with pytest.raises(ValueError):
        extract_json(answer)


def test_valid_reasoning_fence_when_content_empty():
    router = MagpieRouter(transport=httpx.MockTransport(lambda request: reply(reasoning='```json\n{"result": 1}\n```')))
    assert router.complete_json("test") == {"result": 1}


def test_invalid_primary_repairs_once_on_text_model():
    models = []

    def respond(request):
        payload = json.loads(request.content)
        models.append(payload["model"])
        assert request.url.path == "/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer local"
        assert payload["max_tokens"] == 6144
        if len(models) == 1:
            return reply('{"ok": true')
        assert "待修复响应" in payload["messages"][1]["content"]
        return reply('{"ok": true}')

    router = MagpieRouter(transport=httpx.MockTransport(respond))
    assert router.complete_json("任务", tier="pro_vision") == {"ok": True}
    assert models == [MODEL_TIERS["pro_vision"], MODEL_TIERS["text"]]


def test_router_fallbacks_follow_pro_order_without_second_repair():
    models = []

    def respond(request):
        model = json.loads(request.content)["model"]
        models.append(model)
        if model == MODEL_FALLBACKS[-1]:
            return reply('{"ok": 1}')
        if model == MODEL_FALLBACKS[0]:
            return httpx.Response(503)
        return reply("bad answer")

    router = MagpieRouter(transport=httpx.MockTransport(respond))
    assert router.complete_json("任务", tier="pro_vision") == {"ok": 1}
    assert models == [MODEL_TIERS["pro_vision"], MODEL_TIERS["text"], *MODEL_FALLBACKS]


def test_vision_resizes_preserving_ratio_and_enforces_ten_blocks(tmp_path, blocks):
    photo = tmp_path / "large.png"
    Image.new("RGB", (2560, 1440), "orange").save(photo)

    def respond(request):
        payload = json.loads(request.content)
        assert payload["model"] == MODEL_TIERS["batch_vision"]
        text, visual = payload["messages"][1]["content"]
        assert "B10_audio_edit_logic" in text["text"]
        image = Image.open(io.BytesIO(base64.b64decode(visual["image_url"]["url"].split(",")[1])))
        assert image.size == (1280, 720)
        return reply(json.dumps(blocks, ensure_ascii=False))

    router = MagpieRouter(transport=httpx.MockTransport(respond))
    actual = router.analyze_unit({
        "unit_type": "still", "start_sec": 0, "end_sec": 0, "physics_json": {}, "transcript_json": {},
    }, photo)
    blocks["B10_audio_edit_logic"]["sound_sources"] = []
    assert actual == blocks
    assert len(actual) == 10
    assert "distance" not in actual["B05_composition_optics"]


def test_invalid_schema_all_routes_report_failure():
    router = MagpieRouter(transport=httpx.MockTransport(lambda request: reply('{"ok": false}')))

    def validate(payload):
        if not payload["ok"]:
            raise ValueError("invalid")
        return payload

    with pytest.raises(RouterError, match="JSON 或结构校验失败"):
        router.complete_json("测试", validate=validate)


def test_blueprint_text_route_preserves_existing_manual_keys(still_file):
    def respond(request):
        body = json.loads(request.content)
        assert body["model"] == MODEL_TIERS["text"]
        prompt = body["messages"][1]["content"]
        assert "人工角色" in prompt and "留声转写" in prompt
        return reply(json.dumps({
            "track_role": "机器角色", "hook_3s": "视觉钩子", "structure_axis": [{"phase": "启幕", "shots": "#1"}],
        }, ensure_ascii=False))

    router = MagpieRouter(transport=httpx.MockTransport(respond))
    result = router.analyze_work_blueprint([{"ordinal": 1, "transcript_json": {"text": "留声转写"}}],
                                           work_title="访谈", existing_blueprint={"track_role": "人工角色", "custom": 1})
    assert result["track_role"] == "人工角色" and result["custom"] == 1
    assert result["hook_3s"] == "视觉钩子"
    assert result["analysis_v1"]["track_role"] == "机器角色"


@pytest.mark.parametrize(("code", "perspective", "kind", "observation"), [
    ("S04", "shoot", "on_demand", "镜头缓慢推进"),
    ("E02", "edit", "standard", "靴底落地加重了拟音"),
])
def test_deep_still_repairs_disallowed_camera_or_audio_claim(still_file, code, perspective, kind, observation):
    models = []

    def respond(request):
        body = json.loads(request.content)
        models.append(body["model"])
        if len(models) == 1:
            prompt = body["messages"][1]["content"][0]["text"]
            assert all(marker in prompt for marker in ("导演规则摘要哨兵", "前镜哨兵", "后镜哨兵", "全片哨兵"))
            card = {"type_id": code, "perspective": perspective, "kind": kind, "observation_zh": observation}
        else:
            assert "待修复响应" in body["messages"][1]["content"]
            card = {"type_id": "D02", "perspective": "idea", "kind": "standard",
                    "observation_zh": "一束光突出主体", "evidence_refs": ["frame:1"]}
        return reply(json.dumps({"cards": [card], "overviews": {"idea": "结构摘要"}}, ensure_ascii=False))

    router = MagpieRouter(transport=httpx.MockTransport(respond))
    result = router.analyze_four_lens(
        {"id": 1, "unit_type": "still", "start_sec": 0, "end_sec": 0, "physics_json": {}}, still_file,
        work_blueprint={"summary_zh": "全片哨兵"}, prev_digest={"summary_zh": "前镜哨兵"},
        next_digest={"summary_zh": "后镜哨兵"}, skill_digests={"idea": "导演规则摘要哨兵"},
    )
    assert models == [MODEL_TIERS["batch_vision"], MODEL_TIERS["text"]]
    assert result["source"] == "deep_v1"
    assert [card["type_id"] for card in result["cards"]] == ["D02"]


def test_deep_packaging_requires_temporal_frame_evidence(still_file):
    counts = []

    def respond(request):
        body = json.loads(request.content)
        counts.append(body["model"])
        evidence = ["frame:1", "frame:2"] if len(counts) > 1 else ["physics"]
        value = {"e04_status": "active", "cards": [{
            "type_id": "E04", "perspective": "edit", "kind": "on_demand", "observation_zh": "图形在画面中部浮现",
            "evidence_refs": evidence, "payload": {
                "canvas": {"width": 150, "height": 100, "fps": 24, "duration_frames": 24},
                "layers": [{"id": "label", "role": "graphic", "visible_range": {"start_frame": 3, "end_frame": 20}}],
            },
        }]}
        return reply(json.dumps(value, ensure_ascii=False))

    router = MagpieRouter(transport=httpx.MockTransport(respond))
    unit = {"id": 1, "unit_type": "shot", "start_sec": 1, "end_sec": 2, "physics_json": {"has_audio": False},
            "contact_sheet_path": str(still_file),
            "keyframes_json": [{"index": 1, "time_sec": 1.1}, {"index": 2, "time_sec": 1.5}]}
    report = router.analyze_four_lens(unit, still_file, work_blueprint={"hook_3s": "开场图形"})
    assert counts == [MODEL_TIERS["pro_vision"], MODEL_TIERS["text"]]
    assert report["e04_status"] == "active"
    assert "Sequence(from=3, durationInFrames=17)" in report["cards"][0]["payload"]["remotion_prompt"]


def test_repair_receives_validation_error_and_blueprint_evidence_is_allowed(still_file):
    prompts = []

    def respond(request):
        payload = json.loads(request.content)
        content = payload["messages"][1]["content"]
        prompts.append((payload["model"], content[0]["text"] if isinstance(content, list) else content))
        if len(prompts) == 1:
            return reply(json.dumps({"cards": [{"type_id": "D01", "perspective": "idea", "kind": "standard",
                                                "unexpected_field": 1}]}, ensure_ascii=False))
        return reply(json.dumps({"cards": [{"type_id": "D01", "perspective": "idea", "kind": "standard",
                                            "observation_zh": "承接全片主线", "evidence_refs": ["work_blueprint"]}],
                                 "overviews": {"idea": "全片主线梳理"}}, ensure_ascii=False))

    router = MagpieRouter(transport=httpx.MockTransport(respond))
    report = router.analyze_four_lens(
        {"id": 1, "unit_type": "still", "start_sec": 0, "end_sec": 0, "physics_json": {}}, still_file,
        work_blueprint={"summary_zh": "全片主线"},
    )
    assert len(prompts) == 2
    assert prompts[1][0] == MODEL_TIERS["text"]
    assert '"work_blueprint"' in prompts[0][1]
    assert "校验错误：" in prompts[1][1] and "unexpected_field" in prompts[1][1]
    assert report["cards"][0]["evidence_refs"] == ["work_blueprint"]


def test_provenance_captures_primary_fallback_repair_and_group_resolution(still_file, blocks):
    from datetime import datetime

    calls = []

    def respond_fallback(request):
        payload = json.loads(request.content)
        model = payload["model"]
        calls.append(model)
        if model == MODEL_TIERS["pro_vision"]:
            return httpx.Response(503)
        return httpx.Response(200, json={
            "model": "gemini-4-argon",
            "choices": [{"message": {
                "content": json.dumps({
                    "model_used": "fake-spoofed-model",
                    "repaired_by": "fake-repair",
                    "cards": [{"type_id": "D01", "perspective": "idea", "kind": "standard",
                               "observation_zh": "建立场景锚点", "evidence_refs": ["physics"]}],
                    "overviews": {"idea": "开场建立锚点"},
                }, ensure_ascii=False),
            }}],
        })

    router = MagpieRouter(transport=httpx.MockTransport(respond_fallback))
    unit = {"id": 1, "unit_type": "shot", "start_sec": 0, "end_sec": 2, "physics_json": {},
            "contact_sheet_path": str(still_file), "keyframes_json": [{"index": 1, "time_sec": 0.5}]}
    report = router.analyze_four_lens(unit, still_file)
    assert calls == [MODEL_TIERS["pro_vision"], MODEL_FALLBACKS[0]]
    assert report["model_used"] == f"{MODEL_FALLBACKS[0]} -> gemini-4-argon"
    assert "repaired_by" not in report
    assert report["analyzed_at"].endswith("Z")
    datetime.fromisoformat(report["analyzed_at"])

    repair_calls = []

    def respond_repair(request):
        payload = json.loads(request.content)
        model = payload["model"]
        repair_calls.append(model)
        if len(repair_calls) == 1:
            return httpx.Response(200, json={
                "model": "gpt-6.2-sol",
                "choices": [{"message": {"content": '{"cards": [{"type_id": "D01", "bad": 1}'}}],
            })
        return httpx.Response(200, json={
            "model": "deepseek-v4.1-flash",
            "choices": [{"message": {
                "content": json.dumps({
                    "cards": [{"type_id": "D01", "perspective": "idea", "kind": "standard",
                               "observation_zh": "修复后卡片", "evidence_refs": ["frame:1"]}],
                    "overviews": {"idea": "修复后概况"},
                }, ensure_ascii=False),
            }}],
        })

    repair_router = MagpieRouter(transport=httpx.MockTransport(respond_repair))
    still_unit = {"id": 2, "unit_type": "still", "start_sec": 0, "end_sec": 0, "physics_json": {}, "transcript_json": {}}
    repaired = repair_router.analyze_four_lens(still_unit, still_file)
    assert repair_calls == [MODEL_TIERS["batch_vision"], MODEL_TIERS["text"]]
    assert repaired["model_used"] == MODEL_TIERS["batch_vision"]
    assert repaired["repaired_by"] == f"{MODEL_TIERS['text']} -> deepseek-v4.1-flash"
    assert repaired["analyzed_at"].endswith("Z")

    def respond_blocks_and_work(request):
        payload = json.loads(request.content)
        prompt = payload["messages"][1]["content"]
        text = prompt[0]["text"] if isinstance(prompt, list) else prompt
        if "按以下十块拆解画面" in text:
            return httpx.Response(200, json={
                "model": "gpt-6.2-sol",
                "choices": [{"message": {"content": json.dumps(blocks, ensure_ascii=False)}}],
            })
        if "阶段一：依据全片镜头索引" in text:
            return httpx.Response(200, json={
                "model": "dsv4.1flash",
                "choices": [{"message": {"content": json.dumps({
                    "track_role": "机器角色", "hook_3s": "前三秒定场",
                    "structure_axis": [{"phase": "开场", "shots": "#1"}],
                }, ensure_ascii=False)}}],
            })
        return httpx.Response(200, json={
            "model": "dsv4.1flash",
            "choices": [{"message": {"content": json.dumps({
                "summary_zh": "统一柔光", "palette": [], "lighting": ["柔光"],
                "optics": ["35mm"], "consistency_rules": ["保持色调"], "variation": ["换背景"],
            }, ensure_ascii=False)}}],
        })

    meta_router = MagpieRouter(transport=httpx.MockTransport(respond_blocks_and_work))
    unit_out, unit_meta = meta_router.analyze_unit_with_meta(still_unit, still_file)
    assert len(unit_out) == 10 and "model_used" not in unit_out
    assert unit_meta["model_used"] == MODEL_TIERS["batch_vision"]
    assert len(meta_router.analyze_unit(still_unit, still_file)) == 10

    bp = meta_router.analyze_work_blueprint(
        [{"ordinal": 1, "transcript_json": {"text": ""}}],
        work_title="测试片", existing_blueprint={"track_role": "人工角色"},
    )
    assert bp["track_role"] == "人工角色"
    assert bp["model_used"] == MODEL_TIERS["text"]
    assert bp["analysis_v1"]["model_used"] == MODEL_TIERS["text"]
    assert bp["analyzed_at"].endswith("Z")

    sb = meta_router.style_bible([{**still_unit, "physics_json": {}, "lego_blocks_json": blocks}])
    assert sb["model_used"] == MODEL_TIERS["text"]
    assert sb["analyzed_at"].endswith("Z")

