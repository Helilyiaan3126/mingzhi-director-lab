import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"


def _read_dotenv(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in {"'", '"'}:
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def _env_lookup(name: str, default: str = "", *, dotenv: dict[str, str] | None = None) -> str:
    if name in os.environ:
        return os.environ[name]
    if dotenv and name in dotenv:
        return dotenv[name]
    return default


def _parse_port(value: str, default: int = 8194) -> int:
    text = value.strip()
    if not text:
        return default
    try:
        port = int(text)
    except ValueError as exc:
        raise ValueError("MZ_PORT 须为 1–65535 之间的整数") from exc
    if not 1 <= port <= 65535:
        raise ValueError("MZ_PORT 须为 1–65535 之间的整数")
    return port


def _parse_fallbacks(value: str, default: tuple[str, ...]) -> tuple[str, ...]:
    items = tuple(part.strip() for part in value.split(",") if part.strip())
    return items or default


HOST = os.environ.get("MZ_HOST", "127.0.0.1").strip() or "127.0.0.1"
PORT = _parse_port(os.environ.get("MZ_PORT", ""), 8194)
MAGPIE_BASE_URL = (
    os.environ.get("MZ_LLM_BASE_URL")
    or os.environ.get("MZ_MAGPIE_BASE_URL")
    or "http://127.0.0.1:3425"
).strip()
LLM_API_KEY = os.environ.get("MZ_LLM_API_KEY", "local").strip() or "local"
QWEN3_ASR_URL = os.environ.get("MZ_QWEN3_ASR_URL", "http://127.0.0.1:7867").strip()
MODEL_TIERS = {
    "text": os.environ.get("MZ_MODEL_TEXT", "group/dsv4.1flash").strip() or "group/dsv4.1flash",
    "batch_vision": os.environ.get("MZ_MODEL_BATCH_VISION", "codex/gpt-6.2-sol").strip() or "codex/gpt-6.2-sol",
    "pro_vision": os.environ.get("MZ_MODEL_PRO_VISION", "antigravity/gemini-4-hydrogen").strip() or "antigravity/gemini-4-hydrogen",
}
MODEL_FALLBACKS = _parse_fallbacks(
    os.environ.get("MZ_MODEL_FALLBACKS", ""),
    ("ai-studio/gemini-4-hydrogen", "group/claude-opus", "codex/gpt-6.2-sol"),
)
IMAGE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif"})
VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mts", ".m2ts"})
MEDIA_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS


def positive_concurrency(value):
    try:
        concurrency = int(value)
    except ValueError:
        concurrency = 0
    if concurrency < 1:
        raise ValueError("MZ_LLM_CONCURRENCY / --concurrency 须为正整数")
    return concurrency


def normalize_proxy_environment() -> None:
    """httpx 不认 no_proxy 里的方括号 IPv6 写法，会让模型下载链路报无效端口。"""
    for name in ("no_proxy", "NO_PROXY"):
        value = os.environ.get(name)
        if value and "[::1]" in value:
            os.environ[name] = value.replace("[::1]", "::1")


@dataclass(frozen=True)
class Settings:
    data_dir: Path = DATA_DIR
    magpie_base_url: str = MAGPIE_BASE_URL
    qwen3_asr_url: str = QWEN3_ASR_URL
    whisper_model: str = "small"
    llm_concurrency: int = 8
    host: str = HOST
    port: int = PORT
    llm_api_key: str = LLM_API_KEY

    @classmethod
    def from_env(cls, *, dotenv_path: Path | None = None) -> "Settings":
        dotenv = _read_dotenv(dotenv_path if dotenv_path is not None else PROJECT_ROOT / ".env")
        overrides = {}
        if data_dir := _env_lookup("MZ_DATA_DIR", dotenv=dotenv).strip():
            overrides["data_dir"] = Path(data_dir).expanduser()
        if base_url := (
            _env_lookup("MZ_LLM_BASE_URL", dotenv=dotenv).strip()
            or _env_lookup("MZ_MAGPIE_BASE_URL", dotenv=dotenv).strip()
        ):
            overrides["magpie_base_url"] = base_url
        if api_key := _env_lookup("MZ_LLM_API_KEY", dotenv=dotenv).strip():
            overrides["llm_api_key"] = api_key
        if asr_url := _env_lookup("MZ_QWEN3_ASR_URL", dotenv=dotenv).strip():
            overrides["qwen3_asr_url"] = asr_url
        if model := _env_lookup("MZ_WHISPER_MODEL", dotenv=dotenv).strip():
            overrides["whisper_model"] = model
        if host := _env_lookup("MZ_HOST", dotenv=dotenv).strip():
            overrides["host"] = host
        if port := _env_lookup("MZ_PORT", dotenv=dotenv).strip():
            overrides["port"] = _parse_port(port)
        concurrency = os.environ.get("MZ_LLM_CONCURRENCY")
        if concurrency is None and "MZ_LLM_CONCURRENCY" in dotenv:
            concurrency = dotenv["MZ_LLM_CONCURRENCY"]
        if concurrency is not None:
            overrides["llm_concurrency"] = positive_concurrency(concurrency)
        return cls(**overrides)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "mz.db"

    def prepare(self) -> None:
        normalize_proxy_environment()
        for name in ("media", "frames", "inbox", "exports", "models", "tmp"):
            (self.data_dir / name).mkdir(parents=True, exist_ok=True)


