from pathlib import Path

import pytest

from app.core.policy import PolicyEngine


@pytest.fixture
def engine(tmp_path):
    policy = tmp_path / "policy.yaml"
    policy.write_text(
        """
risk_policy:
  low:
    execute: true
    require_confirm: false
  medium:
    execute: false
    require_confirm: true
  high:
    execute: false
    require_confirm: true

sources:
  web:
    allow_query: true
    allow_control: true
    remote: false
    require_confirm_for_control: false
  test_phone:
    allow_query: true
    allow_control: true
    remote: false
    require_confirm_for_control: false
  phone_vpn:
    allow_query: true
    allow_control: true
    remote: true
    require_confirm_for_control: true
  unknown:
    allow_query: true
    allow_control: false
    remote: true
    require_confirm_for_control: true

tool_risk:
  get_home_status: low
  get_room_status: low
  turn_on_light: low
  turn_off_light: low
  set_light_brightness: low
  set_ac_temperature: medium
  activate_scene: low

scene_risk_overrides:
  leave_home: medium

blocked_tools:
  - unlock_door
  - execute_shell
  - delete_file
""",
        encoding="utf-8",
    )
    return PolicyEngine(policy_path=policy)


def test_low_risk_turn_on_light_local_allowed(engine):
    decision = engine.evaluate("turn_on_light", {"room": "study"}, source="web")
    assert decision.allowed is True
    assert decision.need_confirm is False
    assert decision.risk == "low"


def test_get_home_status_unknown_source_allowed(engine):
    decision = engine.evaluate("get_home_status", {}, source="unknown")
    assert decision.allowed is True
    assert decision.need_confirm is False
    assert decision.action_type == "query"


def test_control_unknown_source_denied(engine):
    decision = engine.evaluate("turn_on_light", {"room": "study"}, source="unknown")
    assert decision.allowed is False
    assert decision.need_confirm is False


def test_blocked_tool_denied(engine):
    decision = engine.evaluate("unlock_door", {"room": "entrance"}, source="web")
    assert decision.allowed is False
    assert decision.need_confirm is False
    assert decision.risk == "blocked"


def test_unregistered_tool_denied(engine):
    decision = engine.evaluate("call_some_api", {}, source="web")
    assert decision.allowed is False
    assert decision.risk == "unknown"


def test_activate_leave_home_needs_confirm(engine):
    decision = engine.evaluate("activate_scene", {"scene": "leave_home"}, source="web")
    assert decision.allowed is False
    assert decision.need_confirm is True
    assert decision.risk == "medium"


def test_set_ac_temperature_normal(engine):
    decision = engine.evaluate("set_ac_temperature", {"room": "bedroom", "temperature": 26}, source="web")
    assert decision.risk == "medium"
    assert decision.need_confirm is True


def test_set_ac_temperature_extreme_rejected(engine):
    decision = engine.evaluate("set_ac_temperature", {"room": "bedroom", "temperature": 15}, source="web")
    assert decision.allowed is False
    assert decision.risk == "high"


def test_phone_vpn_control_needs_confirm(engine):
    decision = engine.evaluate("turn_on_light", {"room": "study"}, source="phone_vpn")
    assert decision.allowed is True
    assert decision.need_confirm is True


def test_medium_risk_default_need_confirm(engine):
    decision = engine.evaluate("set_ac_temperature", {"room": "bedroom", "temperature": 24}, source="web")
    assert decision.allowed is False
    assert decision.need_confirm is True
    assert decision.risk == "medium"
