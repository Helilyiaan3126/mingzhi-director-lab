import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from mz.llm_router import BLOCK_GUIDE, LegoBlocks


def sample_blocks():
    blocks = {
        key: {"summary_zh": description, "plain_why_zh": "观众能看清动作的变化。",
              "prompt_zh": "", "prompt_en": "", "terms": [], "swappable_slot": description}
        for key, description in BLOCK_GUIDE.items()
    }
    design = [
        ("电影静帧，轻微胶片颗粒", "Cinematic film still with subtle film grain", ["电影静帧"]),
        ("短发旅人，清楚眉骨和下颌", "Short-haired traveler with a pronounced brow and jaw", ["骨相锚点"]),
        ("靛色粗麻外套", "Indigo linen jacket", ["粗麻哑光"]),
        ("先望向窗外，再转头", "Glance through the window, then turn", ["视线先行"]),
        ("中景，35mm视感，平视，框中框", "Eye-level medium shot with a 35mm lens feel, framed by a window", ["中景"]),
        ("侧窗漫射柔光", "Soft lighting from a side window", ["柔光"]),
        ("木窗与远处山坡", "Wooden window and a hillside in the distance", []),
        ("重心右移，右脚往前迈", "Shift right and step forward", ["重心转移"]),
        ("单向横移跟拍", "Track laterally in one direction", ["横移"]),
        ("靴底落地时切出", "Cut as the boot lands", ["硬切"]),
    ]
    for block, (zh, en, terms) in zip(blocks.values(), design):
        block.update(prompt_zh=zh, prompt_en=en, terms=terms)
    blocks["B05_composition_optics"].update(
        shot_size="中景", focal_feel="35mm", camera_angle="平视", composition="框中框",
    )
    blocks["B08_action_kinetics"]["timeline"] = []
    blocks["B10_audio_edit_logic"].update(sound_sources=["靴底触地", "粗麻外套摩擦"], cut_plain_zh="脚刚落地，观众已经读懂往哪走。")
    return LegoBlocks.model_validate(blocks).model_dump()


class MockRouter:
    def __init__(self):
        self.calls = []
        self.stills = []

    def analyze_unit(self, unit, source, *, tier=None):
        self.calls.append((unit["unit_type"], Path(source), tier))
        result = sample_blocks()
        if unit["unit_type"] == "still" or not unit["physics_json"]["has_audio"]:
            result["B10_audio_edit_logic"]["sound_sources"] = []
        return result

    def style_bible(self, stills):
        self.stills = [unit["id"] for unit in stills]
        return {"summary_zh": "柔和侧光与靛色衣装", "palette": [], "lighting": ["窗光"], "optics": [],
                "consistency_rules": ["保留衣装色"], "variation": ["更换场景"]}


@pytest.fixture
def router():
    return MockRouter()


@pytest.fixture
def blocks():
    return sample_blocks()


@pytest.fixture
def still_file(tmp_path):
    path = tmp_path / "女主 定妆.png"
    image = Image.new("RGB", (150, 100))
    draw = ImageDraw.Draw(image)
    for index, color in enumerate(("#d12520", "#ef8630", "#b74019", "#260804", "#ffdc9a")):
        draw.rectangle((index * 30, 0, index * 30 + 29, 99), fill=color)
    image.save(path)
    return path


@pytest.fixture(scope="session")
def video_samples(tmp_path_factory):
    root = tmp_path_factory.mktemp("小样片")
    continuous = root / "一镜到底 15s.mp4"
    cut = root / "双色硬切.mp4"
    audio = root / "测试音轨.mp4"
    ffmpeg = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-threads", "1"]
    out = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    commands = [
        ["-f", "lavfi", "-i", "color=c=navy:s=160x96:r=24:d=15", *out, str(continuous)],
        ["-f", "lavfi", "-i", "color=c=red:s=160x96:r=24:d=1.5",
         "-f", "lavfi", "-i", "color=c=blue:s=160x96:r=24:d=1.5",
         "-filter_complex", "[0:v][1:v]concat=v=1:a=0:n=2[out]", "-map", "[out]", *out, str(cut)],
        ["-f", "lavfi", "-i", "testsrc2=s=160x96:r=24:d=2",
         "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=16000:duration=2",
         *out, "-c:a", "aac", "-shortest", str(audio)],
    ]
    for command in commands:
        subprocess.run([*ffmpeg, *command], check=True, capture_output=True, timeout=40)
    return {"continuous": continuous, "cut": cut, "audio": audio}

