import json

import httpx
import pytest

from butler.ha import HomeAssistant
from butler.memory import Memory
from butler.policy import Policy

POLICY = {
    "blocked_domains": ["lock"],
    "blocked_entities": [],
    "confirm_domains": ["cover"],
    "confirm_entities": [],
    "confirm_scenes": ["scene.leave_home"],
    "climate": {"min_temp": 18, "max_temp": 28},
}
HA_CFG = {
    "include_domains": ["light", "climate", "cover", "scene", "sensor", "lock"],
    "include_entities": [],
    "exclude_entities": ["light.hidden"],
    "max_prompt_devices": 50,
}
DEVICES = [
    {"entity_id": "light.study_main", "name": "书房主灯", "area": "书房", "state": "off"},
    {"entity_id": "light.hidden", "name": "隐藏灯", "area": "书房", "state": "off"},
    {"entity_id": "climate.study_ac", "name": "书房空调", "area": "书房", "state": "cool"},
    {"entity_id": "cover.study_curtain", "name": "书房窗帘", "area": "书房", "state": "open"},
    {"entity_id": "scene.leave_home", "name": "离家模式", "area": "", "state": "unknown"},
    {"entity_id": "lock.front_door", "name": "大门锁", "area": "玄关", "state": "locked"},
    {"entity_id": "sensor.study_temp", "name": "书房温度", "area": "书房", "state": "24.5"},
    {"entity_id": "switch.nas", "name": "NAS 电源", "area": "", "state": "on"},
]


class FakeHA:
    """Records service calls and answers state reads."""

    def __init__(self):
        self.calls = []
        self.states = {d["entity_id"]: d["state"] for d in DEVICES}

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/":
            return httpx.Response(200, json={"message": "API running."})
        if path == "/api/template":
            return httpx.Response(200, text=json.dumps(DEVICES, ensure_ascii=False))
        if path.startswith("/api/states/"):
            eid = path.rsplit("/", 1)[1]
            return httpx.Response(200, json={"entity_id": eid, "state": self.states.get(eid), "attributes": {"friendly_name": eid, "brightness": 100, "secret": "x"}})
        if path.startswith("/api/services/"):
            _, _, _, domain, service = path.split("/")
            body = json.loads(request.content)
            self.calls.append((domain, service, body))
            if service == "turn_on":
                self.states[body["entity_id"]] = "on"
            if service == "turn_off":
                self.states[body["entity_id"]] = "off"
            return httpx.Response(200, json=[])
        return httpx.Response(404)


@pytest.fixture
def policy():
    return Policy(POLICY)


@pytest.fixture
def fake_ha():
    return FakeHA()


@pytest.fixture
def ha(fake_ha, policy):
    client = HomeAssistant("http://ha.local:8123", "token", HA_CFG, is_visible=policy.is_visible,
                           transport=httpx.MockTransport(fake_ha.handler))
    return client


@pytest.fixture
def memory():
    return Memory(":memory:")


@pytest.fixture(autouse=True)
def no_network_summary(monkeypatch):
    async def fake_summary(*args, **kwargs):
        return None
    monkeypatch.setattr("butler.realtime.summarize", fake_summary)
