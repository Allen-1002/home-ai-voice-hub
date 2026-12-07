"""Tools the realtime model can call, and their execution."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any

from butler.ha import HAError, HomeAssistant
from butler.memory import Memory
from butler.policy import Policy

log = logging.getLogger("butler.tools")

CONTROL_PARAMS = {
    "brightness_pct": {"type": "integer", "minimum": 1, "maximum": 100, "description": "灯的亮度百分比"},
    "color_temp_kelvin": {"type": "integer", "minimum": 2000, "maximum": 6500, "description": "色温，暖光约 2700，白光约 5000"},
    "rgb_color": {"type": "array", "items": {"type": "integer"}, "description": "RGB 颜色，例如 [255,0,0]"},
    "temperature": {"type": "number", "description": "空调目标温度（摄氏度）"},
    "hvac_mode": {"type": "string", "enum": ["off", "cool", "heat", "auto", "dry", "fan_only", "heat_cool"]},
    "position": {"type": "integer", "minimum": 0, "maximum": 100, "description": "窗帘位置，0 关 100 开"},
    "percentage": {"type": "integer", "minimum": 0, "maximum": 100, "description": "风扇风速百分比"},
    "volume_level": {"type": "number", "minimum": 0, "maximum": 1, "description": "音量 0-1"},
    "humidity": {"type": "integer", "minimum": 0, "maximum": 100},
}

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "name": "list_devices",
        "description": "查询家里的设备及当前状态。可以按区域、设备类型或名称关键字过滤。",
        "parameters": {
            "type": "object",
            "properties": {
                "area": {"type": "string", "description": "区域名称，例如 书房"},
                "domain": {"type": "string", "description": "设备类型，例如 light、climate、sensor"},
                "query": {"type": "string", "description": "名称关键字"},
            },
        },
    },
    {
        "type": "function",
        "name": "get_device_state",
        "description": "查询单个设备的详细状态，例如温度、亮度、空调模式。",
        "parameters": {
            "type": "object",
            "properties": {"entity_id": {"type": "string"}},
            "required": ["entity_id"],
        },
    },
    {
        "type": "function",
        "name": "control_device",
        "description": (
            "控制一个设备。action 取值：light/switch/fan/input_boolean 用 turn_on、turn_off、toggle；"
            "climate 用 set_temperature、set_hvac_mode、turn_on、turn_off；cover 用 open_cover、close_cover、"
            "stop_cover、set_cover_position；media_player 用 media_play、media_pause、volume_set 等；"
            "scene/script 用 turn_on。多个设备就多次调用。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "entity_id": {"type": "string"},
                "action": {"type": "string"},
                **CONTROL_PARAMS,
            },
            "required": ["entity_id", "action"],
        },
    },
    {
        "type": "function",
        "name": "confirm_action",
        "description": "用户已经明确口头同意后，执行之前被要求确认的操作。",
        "parameters": {
            "type": "object",
            "properties": {"confirmation_id": {"type": "string"}},
            "required": ["confirmation_id"],
        },
    },
    {
        "type": "function",
        "name": "remember",
        "description": "长期记住关于用户的事实或偏好（例如习惯的空调温度、作息、称呼）。只记稳定、有用的信息。",
        "parameters": {
            "type": "object",
            "properties": {"fact": {"type": "string", "description": "一句简短的中文陈述"}},
            "required": ["fact"],
        },
    },
    {
        "type": "function",
        "name": "forget",
        "description": "删除一条已记住的事实（按编号）。",
        "parameters": {
            "type": "object",
            "properties": {"fact_id": {"type": "integer"}},
            "required": ["fact_id"],
        },
    },
    {
        "type": "function",
        "name": "get_current_time",
        "description": "获取当前日期和时间。",
        "parameters": {"type": "object", "properties": {}},
    },
]


class Toolbox:
    def __init__(self, ha: HomeAssistant | None, policy: Policy, memory: Memory):
        self.ha = ha
        self.policy = policy
        self.memory = memory

    @property
    def definitions(self) -> list[dict[str, Any]]:
        if self.ha is None:
            return [t for t in TOOL_DEFINITIONS if t["name"] in ("remember", "forget", "get_current_time")]
        return TOOL_DEFINITIONS

    async def execute(self, name: str, arguments: str | dict[str, Any]) -> dict[str, Any]:
        if isinstance(arguments, str):
            try:
                args = json.loads(arguments or "{}")
            except json.JSONDecodeError:
                return {"ok": False, "error": "参数不是合法 JSON"}
        else:
            args = dict(arguments)
        handler = getattr(self, f"_tool_{name}", None)
        if handler is None or name not in {t["name"] for t in self.definitions}:
            return {"ok": False, "error": f"未知工具 {name}"}
        try:
            result = await handler(**args)
        except TypeError as exc:
            result = {"ok": False, "error": f"参数错误：{exc}"}
        except HAError as exc:
            result = {"ok": False, "error": str(exc)}
        except Exception as exc:  # never let a tool crash the session
            log.exception("tool %s failed", name)
            result = {"ok": False, "error": f"执行出错：{exc.__class__.__name__}"}
        log.info("tool %s %s -> %s", name, args, result)
        return result

    # --- HA tools -----------------------------------------------------------------

    async def _tool_list_devices(self, area: str | None = None, domain: str | None = None, query: str | None = None):
        devices = await self.ha.find_devices(area=area, domain=domain, query=query)
        return {"ok": True, "devices": [d.as_dict() for d in devices[:80]], "total": len(devices)}

    async def _tool_get_device_state(self, entity_id: str):
        return {"ok": True, **(await self.ha.get_state(entity_id))}

    async def _tool_control_device(self, entity_id: str, action: str, **params):
        if not self.ha.allowed(entity_id):
            return {"ok": False, "error": "找不到这个设备或不允许控制"}
        domain = entity_id.split(".", 1)[0]
        clean = Policy.filter_params(domain, action, params)
        decision = self.policy.evaluate(entity_id, action, clean)
        if decision.outcome == "deny":
            return {"ok": False, "denied": True, "reason": decision.reason}
        if decision.outcome == "confirm":
            summary = f"{entity_id} {action} {clean or ''}".strip()
            cid = self.policy.create_pending(entity_id, action, clean, summary)
            return {
                "ok": False,
                "need_confirmation": True,
                "confirmation_id": cid,
                "reason": decision.reason,
                "instruction": "先用一句话向用户说明要做什么并请用户确认；用户明确同意后再调用 confirm_action。",
            }
        state = await self.ha.control(entity_id, action, clean)
        return {"ok": True, "result": state}

    async def _tool_confirm_action(self, confirmation_id: str):
        pending = self.policy.pop_pending(confirmation_id)
        if pending is None:
            return {"ok": False, "error": "确认已过期或不存在，请重新发起操作"}
        state = await self.ha.control(pending.entity_id, pending.action, pending.params)
        return {"ok": True, "result": state}

    # --- memory & misc ------------------------------------------------------------

    async def _tool_remember(self, fact: str):
        fact_id = self.memory.add_fact(fact)
        return {"ok": True, "fact_id": fact_id}

    async def _tool_forget(self, fact_id: int):
        return {"ok": self.memory.delete_fact(int(fact_id))}

    async def _tool_get_current_time(self):
        now = datetime.now().astimezone()
        weekdays = "一二三四五六日"
        return {"ok": True, "now": now.strftime("%Y-%m-%d %H:%M"), "weekday": f"星期{weekdays[now.weekday()]}"}
