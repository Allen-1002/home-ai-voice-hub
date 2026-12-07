"""Settings: environment variables (optionally from .env) plus config.yaml."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

BASE_DIR = Path(__file__).resolve().parent.parent

DEFAULT_YAML: dict[str, Any] = {
    "ha": {
        "include_domains": [
            "light", "switch", "fan", "climate", "cover", "media_player", "scene",
            "script", "humidifier", "vacuum", "input_boolean", "sensor", "binary_sensor",
        ],
        "include_entities": [],
        "exclude_entities": [],
        "max_prompt_devices": 120,
    },
    "policy": {
        "blocked_domains": ["lock", "alarm_control_panel", "camera"],
        "blocked_entities": [],
        "confirm_domains": ["cover"],
        "confirm_entities": [],
        "confirm_scenes": [],
        "climate": {"min_temp": 18, "max_temp": 28},
    },
}


def load_dotenv(path: Path) -> None:
    """Minimal .env loader. Existing environment variables win."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def _merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


@dataclass
class Settings:
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    realtime_model: str = "gpt-realtime-2.1"
    realtime_voice: str = "marin"
    transcribe_model: str = "gpt-transcribe"
    text_model: str = "gpt-5-mini"
    ha_url: str = ""
    ha_token: str = ""
    butler_name: str = "贾维斯"
    user_title: str = "先生"
    host: str = "127.0.0.1"
    port: int = 8765
    idle_timeout_s: int = 90
    data_dir: Path = field(default_factory=lambda: BASE_DIR / "data")
    yaml_config: dict[str, Any] = field(default_factory=lambda: _merge({}, DEFAULT_YAML))

    @property
    def realtime_url(self) -> str:
        base = self.openai_base_url.rstrip("/")
        if base.startswith("https://"):
            base = "wss://" + base[len("https://"):]
        elif base.startswith("http://"):
            base = "ws://" + base[len("http://"):]
        return f"{base}/realtime?model={self.realtime_model}"

    @property
    def ha_config(self) -> dict[str, Any]:
        return self.yaml_config["ha"]

    @property
    def policy_config(self) -> dict[str, Any]:
        return self.yaml_config["policy"]


def load_settings(env_file: Path | None = None, config_file: Path | None = None) -> Settings:
    if env_file is not None:
        load_dotenv(env_file)
    else:
        # config.env is a visible alternative to .env (Finder hides dotfiles).
        load_dotenv(BASE_DIR / "config.env")
        load_dotenv(BASE_DIR / ".env")
    config_path = config_file or Path(os.environ.get("BUTLER_CONFIG", BASE_DIR / "config.yaml"))
    yaml_data: dict[str, Any] = {}
    if Path(config_path).exists():
        yaml_data = yaml.safe_load(Path(config_path).read_text(encoding="utf-8")) or {}

    env = os.environ
    return Settings(
        openai_api_key=env.get("OPENAI_API_KEY", ""),
        openai_base_url=env.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        realtime_model=env.get("REALTIME_MODEL", "gpt-realtime-2.1"),
        realtime_voice=env.get("REALTIME_VOICE", "marin"),
        transcribe_model=env.get("TRANSCRIBE_MODEL", "gpt-transcribe"),
        text_model=env.get("TEXT_MODEL", "gpt-5-mini"),
        ha_url=env.get("HA_URL", "").rstrip("/"),
        ha_token=env.get("HA_TOKEN", ""),
        butler_name=env.get("BUTLER_NAME", "贾维斯"),
        user_title=env.get("USER_TITLE", "先生"),
        host=env.get("HOST", "127.0.0.1"),
        port=int(env.get("PORT", "8765")),
        idle_timeout_s=int(env.get("IDLE_TIMEOUT_S", "90")),
        data_dir=Path(env.get("DATA_DIR", BASE_DIR / "data")),
        yaml_config=_merge(DEFAULT_YAML, yaml_data),
    )
