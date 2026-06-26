from dataclasses import dataclass, field
from typing import Any, Optional

from app.core.errors import AppError
from app.core.logger import get_logger
from app.core.policy import PolicyDecision, PolicyEngine
from app.ha.client import HomeAssistantClient, HomeAssistantError
from app.ha.mapper import DeviceMapper, MappingError
from app.ha.state_checker import StateChecker


class ToolExecutionError(AppError):
    """Raised when tool execution fails unexpectedly."""


@dataclass
class ToolExecutionResult:
    ok: bool
    tool: str
    status: str
    message: str
    need_confirm: bool = False
    risk: str = "unknown"
    target: Optional[str] = None
    data: dict[str, Any] = field(default_factory=dict)


class ToolExecutor:
    def __init__(
        self,
        policy_engine: PolicyEngine,
        mapper: DeviceMapper,
        ha_client: HomeAssistantClient,
        state_checker: StateChecker,
    ):
        self._policy = policy_engine
        self._mapper = mapper
        self._ha_client = ha_client
        self._state_checker = state_checker
        self._logger = get_logger(__name__)

    def execute(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        context: Optional[dict[str, Any]] = None,
    ) -> ToolExecutionResult:
        context = context or {}
        source = context.get("source", "unknown")

        try:
            decision = self._policy.evaluate(tool_name, arguments, source=source)
        except Exception as exc:
            self._logger.error("Policy evaluation failed: %s", exc)
            return ToolExecutionResult(
                ok=False,
                tool=tool_name,
                status="error",
                message="Policy evaluation failed",
            )

        if decision.allowed is False and decision.need_confirm is False:
            return ToolExecutionResult(
                ok=False,
                tool=tool_name,
                status="denied",
                message=decision.reason,
                need_confirm=False,
                risk=decision.risk,
            )

        if decision.need_confirm:
            return ToolExecutionResult(
                ok=False,
                tool=tool_name,
                status="need_confirm",
                message=decision.reason,
                need_confirm=True,
                risk=decision.risk,
            )

        handler = getattr(self, f"_handle_{tool_name}", None)
        if handler is None:
            return ToolExecutionResult(
                ok=False,
                tool=tool_name,
                status="not_implemented",
                message=f"Tool '{tool_name}' is not implemented",
                risk=decision.risk,
            )

        try:
            return handler(arguments, context)
        except MappingError as exc:
            self._logger.warning("Mapping failed for %s: %s", tool_name, exc)
            return ToolExecutionResult(
                ok=False,
                tool=tool_name,
                status="not_found",
                message=str(exc),
                risk=decision.risk,
            )
        except HomeAssistantError as exc:
            self._logger.error("Home Assistant call failed for %s: %s", tool_name, exc)
            return ToolExecutionResult(
                ok=False,
                tool=tool_name,
                status="ha_error",
                message="Home Assistant request failed",
                risk=decision.risk,
            )
        except Exception as exc:
            self._logger.exception("Unexpected error executing %s", tool_name)
            return ToolExecutionResult(
                ok=False,
                tool=tool_name,
                status="error",
                message="Unexpected error during execution",
                risk=decision.risk,
            )

    def _require_argument(self, arguments: dict[str, Any], key: str) -> Any:
        if key not in arguments or arguments[key] is None:
            raise ToolExecutionError(f"Missing required argument '{key}'")
        return arguments[key]

    def _handle_get_home_status(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolExecutionResult:
        rooms = self._mapper.list_rooms()
        home_state: dict[str, Any] = {"rooms": {}}
        for room_id in rooms:
            try:
                room_state = self._collect_room_state(room_id)
                home_state["rooms"][room_id] = room_state
            except MappingError as exc:
                home_state["rooms"][room_id] = {"error": str(exc)}

        return ToolExecutionResult(
            ok=True,
            tool="get_home_status",
            status="success",
            message="Home status retrieved",
            data=home_state,
        )

    def _handle_get_room_status(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolExecutionResult:
        room_id = self._require_argument(arguments, "room")
        room_state = self._collect_room_state(room_id)
        return ToolExecutionResult(
            ok=True,
            tool="get_room_status",
            status="success",
            message=f"Room '{room_id}' status retrieved",
            target=room_id,
            data=room_state,
        )

    def _collect_room_state(self, room_id: str) -> dict[str, Any]:
        room_config = self._mapper.get_room(room_id)
        state: dict[str, Any] = {"lights": {}, "sensors": {}, "climate": {}}

        for light_name, entity_id in room_config.get("lights", {}).items():
            state["lights"][light_name] = self._fetch_state_safe(entity_id)

        for sensor_name, entity_id in room_config.get("sensors", {}).items():
            state["sensors"][sensor_name] = self._fetch_state_safe(entity_id)

        for climate_name, entity_id in room_config.get("climate", {}).items():
            state["climate"][climate_name] = self._fetch_state_safe(entity_id)

        return state

    def _fetch_state_safe(self, entity_id: str) -> dict[str, Any]:
        try:
            return {"state": self._ha_client.get_state(entity_id).get("state"), "available": True}
        except Exception as exc:
            return {"state": "unknown", "available": False, "error": str(exc)}

    def _handle_turn_on_light(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolExecutionResult:
        room_id = self._require_argument(arguments, "room")
        light_name = arguments.get("light", "main")
        entity_id = self._mapper.get_light_entity(room_id, light_name)

        self._ha_client.call_service("light", "turn_on", {"entity_id": entity_id})
        check = self._state_checker.check_light_on(entity_id, delay_seconds=0)

        if check.ok:
            return ToolExecutionResult(
                ok=True,
                tool="turn_on_light",
                status="confirmed",
                message=f"Light '{light_name}' in '{room_id}' is on",
                target=entity_id,
            )

        return ToolExecutionResult(
            ok=False,
            tool="turn_on_light",
            status="not_confirmed",
            message=f"Turned on light '{light_name}' in '{room_id}', but state was not confirmed",
            target=entity_id,
        )

    def _handle_turn_off_light(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolExecutionResult:
        room_id = self._require_argument(arguments, "room")
        light_name = arguments.get("light", "main")
        entity_id = self._mapper.get_light_entity(room_id, light_name)

        self._ha_client.call_service("light", "turn_off", {"entity_id": entity_id})
        check = self._state_checker.check_light_off(entity_id, delay_seconds=0)

        if check.ok:
            return ToolExecutionResult(
                ok=True,
                tool="turn_off_light",
                status="confirmed",
                message=f"Light '{light_name}' in '{room_id}' is off",
                target=entity_id,
            )

        return ToolExecutionResult(
            ok=False,
            tool="turn_off_light",
            status="not_confirmed",
            message=f"Turned off light '{light_name}' in '{room_id}', but state was not confirmed",
            target=entity_id,
        )

    def _handle_set_light_brightness(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolExecutionResult:
        room_id = self._require_argument(arguments, "room")
        light_name = arguments.get("light", "main")
        brightness = self._require_argument(arguments, "brightness")

        if not isinstance(brightness, int) or not (1 <= brightness <= 255):
            return ToolExecutionResult(
                ok=False,
                tool="set_light_brightness",
                status="invalid_argument",
                message="Brightness must be an integer between 1 and 255",
            )

        entity_id = self._mapper.get_light_entity(room_id, light_name)
        self._ha_client.call_service(
            "light",
            "turn_on",
            {"entity_id": entity_id, "brightness": brightness},
        )

        check = self._state_checker.check_light_on(entity_id, delay_seconds=0)
        return ToolExecutionResult(
            ok=check.ok,
            tool="set_light_brightness",
            status="confirmed" if check.ok else "not_confirmed",
            message=f"Brightness set for light '{light_name}' in '{room_id}'",
            target=entity_id,
            data={"brightness": brightness},
        )

    def _handle_set_ac_temperature(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolExecutionResult:
        room_id = self._require_argument(arguments, "room")
        climate_name = arguments.get("climate", "ac")
        temperature = self._require_argument(arguments, "temperature")

        if not isinstance(temperature, (int, float)):
            return ToolExecutionResult(
                ok=False,
                tool="set_ac_temperature",
                status="invalid_argument",
                message="Temperature must be a number",
            )

        entity_id = self._mapper.get_climate_entity(room_id, climate_name)
        self._ha_client.call_service(
            "climate",
            "set_temperature",
            {"entity_id": entity_id, "temperature": temperature},
        )

        return ToolExecutionResult(
            ok=True,
            tool="set_ac_temperature",
            status="executed",
            message=f"Temperature set to {temperature} for climate '{climate_name}' in '{room_id}'",
            target=entity_id,
            data={"temperature": temperature},
        )

    def _handle_activate_scene(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolExecutionResult:
        scene_id = self._require_argument(arguments, "scene")
        entity_id = self._mapper.get_scene_entity(scene_id)

        self._ha_client.call_service("scene", "turn_on", {"entity_id": entity_id})
        return ToolExecutionResult(
            ok=True,
            tool="activate_scene",
            status="executed",
            message=f"Scene '{scene_id}' activated",
            target=entity_id,
        )
