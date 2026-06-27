from typing import Any, Optional

from app.core.errors import AppError


class ToolValidationError(AppError):
    """Raised when tool arguments are invalid."""


ALLOWED_TOOL_NAMES = {
    "get_home_status",
    "get_room_status",
    "turn_on_light",
    "turn_off_light",
    "set_light_brightness",
    "set_ac_temperature",
    "activate_scene",
}

BLOCKED_TOOL_NAMES = {
    "call_any_homeassistant_service",
    "execute_shell",
    "modify_homeassistant_config",
    "unlock_door",
    "delete_file",
    "reboot_router",
    "shutdown_nas",
}


def _string_param(description: str, enum: Optional[list[str]] = None) -> dict[str, Any]:
    schema: dict[str, Any] = {"type": "string", "description": description}
    if enum is not None:
        schema["enum"] = enum
    return schema


def _integer_param(description: str, min_value: Optional[int] = None, max_value: Optional[int] = None) -> dict[str, Any]:
    schema: dict[str, Any] = {"type": "integer", "description": description}
    if min_value is not None:
        schema["minimum"] = min_value
    if max_value is not None:
        schema["maximum"] = max_value
    return schema


def _number_param(description: str) -> dict[str, Any]:
    return {"type": "number", "description": description}


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_home_status",
            "description": "查询整个家庭的状态摘要",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_room_status",
            "description": "查询指定房间的状态",
            "parameters": {
                "type": "object",
                "properties": {
                    "room": _string_param("房间标识，例如 study、bedroom"),
                },
                "required": ["room"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "turn_on_light",
            "description": "打开指定房间的灯",
            "parameters": {
                "type": "object",
                "properties": {
                    "room": _string_param("房间标识"),
                    "light": _string_param("灯的名称，不填默认为 main"),
                },
                "required": ["room"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "turn_off_light",
            "description": "关闭指定房间的灯",
            "parameters": {
                "type": "object",
                "properties": {
                    "room": _string_param("房间标识"),
                    "light": _string_param("灯的名称，不填默认为 main"),
                },
                "required": ["room"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_light_brightness",
            "description": "设置指定灯的亮度",
            "parameters": {
                "type": "object",
                "properties": {
                    "room": _string_param("房间标识"),
                    "light": _string_param("灯的名称，不填默认为 main"),
                    "brightness": _integer_param("亮度值，范围 1-255", 1, 255),
                },
                "required": ["room", "brightness"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_ac_temperature",
            "description": "设置指定房间的空调温度",
            "parameters": {
                "type": "object",
                "properties": {
                    "room": _string_param("房间标识"),
                    "climate": _string_param("空调设备名称，不填默认为 ac"),
                    "temperature": _number_param("目标温度"),
                },
                "required": ["room", "temperature"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "activate_scene",
            "description": "激活一个预设场景",
            "parameters": {
                "type": "object",
                "properties": {
                    "scene": _string_param("场景标识"),
                },
                "required": ["scene"],
            },
        },
    },
]


def get_tool_definitions() -> list[dict[str, Any]]:
    return TOOL_DEFINITIONS


def is_allowed_tool(name: str) -> bool:
    return name in ALLOWED_TOOL_NAMES


def is_blocked_tool(name: str) -> bool:
    return name in BLOCKED_TOOL_NAMES


def validate_tool_arguments(name: str, arguments: dict[str, Any]) -> None:
    if is_blocked_tool(name):
        raise ToolValidationError(f"Tool '{name}' is blocked")

    if not is_allowed_tool(name):
        raise ToolValidationError(f"Tool '{name}' is not allowed")

    if not isinstance(arguments, dict):
        raise ToolValidationError("Tool arguments must be a dict")

    schema = _get_tool_schema(name)
    if schema is None:
        raise ToolValidationError(f"Schema not found for tool '{name}'")

    required = set(schema.get("required", []))
    missing = required - set(arguments.keys())
    if missing:
        raise ToolValidationError(f"Missing required arguments: {sorted(missing)}")

    if name == "set_light_brightness":
        brightness = arguments.get("brightness")
        if not isinstance(brightness, int) or not (1 <= brightness <= 255):
            raise ToolValidationError("brightness must be an integer between 1 and 255")

    if name == "set_ac_temperature":
        temperature = arguments.get("temperature")
        if not isinstance(temperature, (int, float)):
            raise ToolValidationError("temperature must be a number")


def _get_tool_schema(name: str) -> Optional[dict[str, Any]]:
    for tool in TOOL_DEFINITIONS:
        if tool["function"]["name"] == name:
            return tool["function"]["parameters"]
    return None
