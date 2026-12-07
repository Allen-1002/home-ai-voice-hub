"""Home Assistant REST client with device discovery (entities + areas)."""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass
from typing import Any

import httpx

# One template call returns every entity with its friendly name and area.
DEVICES_TEMPLATE = (
    "{%- set ns = namespace(items=[]) -%}"
    "{%- for s in states -%}"
    "{%- set ns.items = ns.items + [{'entity_id': s.entity_id, 'name': s.name, "
    "'area': area_name(s.entity_id) or '', 'state': s.state}] -%}"
    "{%- endfor -%}"
    "{{ ns.items | tojson }}"
)

USEFUL_ATTRIBUTES = {
    "brightness", "color_temp_kelvin", "rgb_color", "current_temperature", "temperature",
    "hvac_mode", "hvac_action", "fan_mode", "percentage", "current_position", "volume_level",
    "media_title", "media_artist", "unit_of_measurement", "device_class", "humidity",
    "current_humidity", "battery_level",
}


class HAError(Exception):
    pass


@dataclass
class Device:
    entity_id: str
    name: str
    area: str
    state: str

    @property
    def domain(self) -> str:
        return self.entity_id.split(".", 1)[0]

    def as_dict(self) -> dict[str, str]:
        return {"entity_id": self.entity_id, "name": self.name, "area": self.area, "state": self.state}


class HomeAssistant:
    CACHE_TTL_S = 30

    def __init__(
        self,
        url: str,
        token: str,
        ha_config: dict[str, Any],
        is_visible=lambda entity_id: True,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 10.0,
    ):
        self.url = url.rstrip("/")
        self.include_domains = set(ha_config.get("include_domains", []))
        self.include_entities = set(ha_config.get("include_entities", []))
        self.exclude_entities = set(ha_config.get("exclude_entities", []))
        self.max_prompt_devices = int(ha_config.get("max_prompt_devices", 120))
        self._is_visible = is_visible
        self._client = httpx.AsyncClient(
            base_url=self.url,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            timeout=timeout,
            transport=transport,
        )
        self._cache: list[Device] | None = None
        self._cache_time = 0.0

    async def close(self) -> None:
        await self._client.aclose()

    # --- low level ----------------------------------------------------------------

    async def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        try:
            resp = await self._client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise HAError(f"无法连接 Home Assistant：{exc.__class__.__name__}") from exc
        if resp.status_code == 401:
            raise HAError("Home Assistant 令牌无效（401）")
        if resp.status_code >= 400:
            raise HAError(f"Home Assistant 返回 HTTP {resp.status_code}")
        return resp

    async def ping(self) -> str:
        resp = await self._request("GET", "/api/")
        return resp.json().get("message", "")

    # --- discovery ----------------------------------------------------------------

    def allowed(self, entity_id: str) -> bool:
        if entity_id in self.exclude_entities or not self._is_visible(entity_id):
            return False
        if self.include_entities:
            return entity_id in self.include_entities
        return entity_id.split(".", 1)[0] in self.include_domains

    async def devices(self, refresh: bool = False) -> list[Device]:
        if not refresh and self._cache is not None and time.monotonic() - self._cache_time < self.CACHE_TTL_S:
            return self._cache
        try:
            resp = await self._request("POST", "/api/template", json={"template": DEVICES_TEMPLATE})
            raw = json.loads(resp.text)
        except (HAError, ValueError):
            # Fallback without areas.
            resp = await self._request("GET", "/api/states")
            raw = [
                {
                    "entity_id": s["entity_id"],
                    "name": s.get("attributes", {}).get("friendly_name", s["entity_id"]),
                    "area": "",
                    "state": s.get("state", ""),
                }
                for s in resp.json()
            ]
        devices = [
            Device(d["entity_id"], d.get("name") or d["entity_id"], d.get("area") or "", d.get("state", ""))
            for d in raw
            if self.allowed(d["entity_id"])
        ]
        devices.sort(key=lambda d: (d.area or "~", d.domain, d.name))
        self._cache, self._cache_time = devices, time.monotonic()
        return devices

    async def find_devices(self, area: str | None = None, domain: str | None = None, query: str | None = None) -> list[Device]:
        result = await self.devices(refresh=True)
        if area:
            result = [d for d in result if area in d.area]
        if domain:
            result = [d for d in result if d.domain == domain]
        if query:
            result = [d for d in result if query in d.name or query in d.entity_id]
        return result

    def prompt_device_list(self, devices: list[Device]) -> str:
        controllable = [d for d in devices if d.domain not in ("sensor", "binary_sensor")]
        sensors = [d for d in devices if d.domain in ("sensor", "binary_sensor")]
        chosen = (controllable + sensors)[: self.max_prompt_devices]
        lines = [f"- {d.entity_id} | {d.name} | {d.area or '未分区'} | {d.state}" for d in chosen]
        if len(devices) > len(chosen):
            lines.append(f"（另有 {len(devices) - len(chosen)} 个设备未列出，可用 list_devices 查询）")
        return "\n".join(lines)

    # --- state & control ----------------------------------------------------------

    async def get_state(self, entity_id: str) -> dict[str, Any]:
        if not self.allowed(entity_id):
            raise HAError("该设备不在允许范围内")
        resp = await self._request("GET", f"/api/states/{entity_id}")
        data = resp.json()
        attrs = data.get("attributes", {})
        return {
            "entity_id": entity_id,
            "name": attrs.get("friendly_name", entity_id),
            "state": data.get("state"),
            "attributes": {k: v for k, v in attrs.items() if k in USEFUL_ATTRIBUTES},
        }

    async def call_service(self, domain: str, service: str, data: dict[str, Any]) -> None:
        await self._request("POST", f"/api/services/{domain}/{service}", json=data)

    async def control(self, entity_id: str, action: str, params: dict[str, Any], settle_s: float = 0.6) -> dict[str, Any]:
        domain = entity_id.split(".", 1)[0]
        await self.call_service(domain, action, {"entity_id": entity_id, **params})
        self._cache = None
        if domain in ("scene", "script"):
            return {"entity_id": entity_id, "state": "executed"}
        await asyncio.sleep(settle_s)
        return await self.get_state(entity_id)
