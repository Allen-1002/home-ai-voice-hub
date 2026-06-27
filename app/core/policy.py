from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Union

import yaml

from app.core.errors import AppError


class PolicyError(AppError):
    """Raised when policy configuration is invalid."""


@dataclass
class PolicyDecision:
    allowed: bool
    need_confirm: bool
    risk: str
    reason: str
    tool: str
    source: str
    action_type: str


QUERY_TOOLS = {"get_home_status", "get_room_status"}


class PolicyEngine:
    def __init__(self, policy_path: Optional[Union[str, Path]] = None):
        base_dir = Path(__file__).resolve().parent.parent.parent
        self.policy_path = Path(policy_path or base_dir / "config" / "policy.yaml")
        self._policy = self._load_policy()

    def _load_policy(self) -> dict[str, Any]:
        with open(self.policy_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}

    def evaluate(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        source: Optional[str] = None,
    ) -> PolicyDecision:
        source = source or "unknown"

        if tool_name in self._policy.get("blocked_tools", []):
            return PolicyDecision(
                allowed=False,
                need_confirm=False,
                risk="blocked",
                reason=f"Tool '{tool_name}' is blocked by policy",
                tool=tool_name,
                source=source,
                action_type="blocked",
            )

        tool_risk = self._resolve_tool_risk(tool_name, arguments)
        if tool_risk is None:
            return PolicyDecision(
                allowed=False,
                need_confirm=False,
                risk="unknown",
                reason=f"Tool '{tool_name}' is not registered in policy",
                tool=tool_name,
                source=source,
                action_type="unknown",
            )

        source_policy = self._policy.get("sources", {}).get(source, {})
        action_type = "query" if tool_name in QUERY_TOOLS else "control"

        if action_type == "control" and not source_policy.get("allow_control", False):
            return PolicyDecision(
                allowed=False,
                need_confirm=False,
                risk=tool_risk,
                reason=f"Source '{source}' is not allowed to execute control actions",
                tool=tool_name,
                source=source,
                action_type=action_type,
            )

        risk_policy = self._policy.get("risk_policy", {}).get(tool_risk, {})
        allowed = bool(risk_policy.get("execute", False))
        need_confirm = bool(risk_policy.get("require_confirm", False))

        if action_type == "control" and source_policy.get("require_confirm_for_control", False):
            need_confirm = True

        if source_policy.get("remote", False) and action_type == "control":
            need_confirm = True

        reason = self._build_reason(allowed, need_confirm, tool_risk, source, action_type)
        return PolicyDecision(
            allowed=allowed,
            need_confirm=need_confirm,
            risk=tool_risk,
            reason=reason,
            tool=tool_name,
            source=source,
            action_type=action_type,
        )

    def _resolve_tool_risk(self, tool_name: str, arguments: dict[str, Any]) -> Optional[str]:
        if tool_name == "set_ac_temperature":
            temperature = self._extract_number(arguments.get("temperature"))
            if temperature is None:
                return None
            if temperature < 16 or temperature > 32:
                return "high"
            if temperature < 18 or temperature > 30:
                return "medium"
            return self._policy.get("tool_risk", {}).get(tool_name, "medium")

        if tool_name == "activate_scene":
            scene_id = arguments.get("scene")
            overrides = self._policy.get("scene_risk_overrides", {})
            if scene_id in overrides:
                return overrides[scene_id]
            return self._policy.get("tool_risk", {}).get(tool_name, "low")

        return self._policy.get("tool_risk", {}).get(tool_name)

    @staticmethod
    def _extract_number(value: Any) -> Optional[float]:
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _build_reason(allowed: bool, need_confirm: bool, risk: str, source: str, action_type: str) -> str:
        if allowed and not need_confirm:
            return f"{action_type} action allowed for source '{source}' with risk '{risk}'"
        if need_confirm:
            return f"{action_type} action with risk '{risk}' requires confirmation for source '{source}'"
        return f"{action_type} action not allowed for source '{source}' with risk '{risk}'"
