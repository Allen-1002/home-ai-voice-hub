"""Safety policy for device control.

Three outcomes: allow, confirm (the butler must ask the user first), deny.
Device visibility is filtered separately in ha.py; this module judges actions.
"""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field
from typing import Any

# Which actions each domain may perform, and which parameters each action accepts.
ALLOWED_ACTIONS: dict[str, dict[str, list[str]]] = {
    "light": {
        "turn_on": ["brightness_pct", "color_temp_kelvin", "rgb_color"],
        "turn_off": [],
        "toggle": [],
    },
    "switch": {"turn_on": [], "turn_off": [], "toggle": []},
    "input_boolean": {"turn_on": [], "turn_off": [], "toggle": []},
    "fan": {"turn_on": ["percentage"], "turn_off": [], "toggle": [], "set_percentage": ["percentage"]},
    "climate": {
        "turn_on": [],
        "turn_off": [],
        "set_temperature": ["temperature"],
        "set_hvac_mode": ["hvac_mode"],
    },
    "cover": {
        "open_cover": [],
        "close_cover": [],
        "stop_cover": [],
        "set_cover_position": ["position"],
    },
    "media_player": {
        "turn_on": [],
        "turn_off": [],
        "media_play": [],
        "media_pause": [],
        "media_stop": [],
        "media_next_track": [],
        "media_previous_track": [],
        "volume_set": ["volume_level"],
    },
    "scene": {"turn_on": []},
    "script": {"turn_on": []},
    "humidifier": {"turn_on": [], "turn_off": [], "set_humidity": ["humidity"]},
    "vacuum": {"start": [], "stop": [], "pause": [], "return_to_base": []},
}

READ_ONLY_DOMAINS = {"sensor", "binary_sensor"}


@dataclass
class Decision:
    outcome: str  # "allow" | "confirm" | "deny"
    reason: str = ""


@dataclass
class PendingAction:
    entity_id: str
    action: str
    params: dict[str, Any]
    summary: str
    created: float = field(default_factory=time.monotonic)


class Policy:
    CONFIRM_TTL_S = 120

    def __init__(self, config: dict[str, Any]):
        self.blocked_domains = set(config.get("blocked_domains", []))
        self.blocked_entities = set(config.get("blocked_entities", []))
        self.confirm_domains = set(config.get("confirm_domains", []))
        self.confirm_entities = set(config.get("confirm_entities", []))
        self.confirm_scenes = set(config.get("confirm_scenes", []))
        climate = config.get("climate", {}) or {}
        self.min_temp = float(climate.get("min_temp", 18))
        self.max_temp = float(climate.get("max_temp", 28))
        self._pending: dict[str, PendingAction] = {}

    def is_visible(self, entity_id: str) -> bool:
        domain = entity_id.split(".", 1)[0]
        return domain not in self.blocked_domains and entity_id not in self.blocked_entities

    def evaluate(self, entity_id: str, action: str, params: dict[str, Any]) -> Decision:
        domain = entity_id.split(".", 1)[0]
        if not self.is_visible(entity_id):
            return Decision("deny", "这个设备不允许由管家控制")
        if domain in READ_ONLY_DOMAINS:
            return Decision("deny", "这是传感器，只能查询不能控制")
        actions = ALLOWED_ACTIONS.get(domain)
        if actions is None:
            return Decision("deny", f"不支持控制 {domain} 类设备")
        if action not in actions:
            return Decision("deny", f"{domain} 设备不支持动作 {action}，可用：{', '.join(actions)}")

        if domain == "climate" and action == "set_temperature":
            temp = params.get("temperature")
            try:
                temp = float(temp)
            except (TypeError, ValueError):
                return Decision("deny", "缺少有效的温度参数")
            if temp < 10 or temp > 35:
                return Decision("deny", "温度超出安全范围")
            if temp < self.min_temp or temp > self.max_temp:
                return Decision("confirm", f"温度 {temp:g} 度超出常用范围 {self.min_temp:g}-{self.max_temp:g} 度")

        if entity_id in self.confirm_entities or domain in self.confirm_domains:
            return Decision("confirm", "这个设备需要确认后才能操作")
        if domain == "scene" and entity_id in self.confirm_scenes:
            return Decision("confirm", "这个场景需要确认后才能执行")
        return Decision("allow")

    @staticmethod
    def filter_params(domain: str, action: str, params: dict[str, Any]) -> dict[str, Any]:
        allowed = ALLOWED_ACTIONS.get(domain, {}).get(action, [])
        return {k: v for k, v in params.items() if k in allowed and v is not None}

    # --- confirmation bookkeeping -------------------------------------------------

    def create_pending(self, entity_id: str, action: str, params: dict[str, Any], summary: str) -> str:
        self._expire()
        confirmation_id = secrets.token_hex(3)
        self._pending[confirmation_id] = PendingAction(entity_id, action, params, summary)
        return confirmation_id

    def pop_pending(self, confirmation_id: str) -> PendingAction | None:
        self._expire()
        return self._pending.pop(confirmation_id, None)

    def _expire(self) -> None:
        now = time.monotonic()
        for key in [k for k, p in self._pending.items() if now - p.created > self.CONFIRM_TTL_S]:
            del self._pending[key]
