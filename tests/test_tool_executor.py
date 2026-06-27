from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.core.executor import ToolExecutionResult, ToolExecutor
from app.core.policy import PolicyEngine
from app.ha.client import HomeAssistantClient
from app.ha.mapper import DeviceMapper
from app.ha.state_checker import StateCheckResult, StateChecker


@pytest.fixture
def executor(tmp_path):
    devices = tmp_path / "devices.yaml"
    devices.write_text(
        """
rooms:
  study:
    name: 书房
    lights:
      main: light.study_main
      desk: light.study_desk
  bedroom:
    name: 卧室
    lights:
      main: light.bedroom_main
    climate:
      ac: climate.bedroom_ac
""",
        encoding="utf-8",
    )
    scenes = tmp_path / "scenes.yaml"
    scenes.write_text(
        """
scenes:
  coding_mode:
    name: 写代码模式
    ha_entity: scene.coding_mode
    risk: low
  leave_home:
    name: 离家模式
    ha_entity: scene.leave_home
    risk: medium
""",
        encoding="utf-8",
    )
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
""",
        encoding="utf-8",
    )

    mapper = DeviceMapper(devices_path=devices, scenes_path=scenes)
    policy_engine = PolicyEngine(policy_path=policy)
    ha_client = MagicMock(spec=HomeAssistantClient)
    state_checker = MagicMock(spec=StateChecker)
    return ToolExecutor(policy_engine, mapper, ha_client, state_checker)


def test_turn_on_light_success(executor):
    executor._ha_client.call_service.return_value = {}
    executor._state_checker.check_light_on.return_value = StateCheckResult(
        ok=True,
        entity_id="light.study_main",
        expected_state="on",
        actual_state="on",
        status="confirmed",
        message="State is on",
    )

    result = executor.execute("turn_on_light", {"room": "study", "light": "main"}, context={"source": "web"})

    assert result.ok is True
    assert result.status == "confirmed"
    assert result.tool == "turn_on_light"
    executor._ha_client.call_service.assert_called_once_with("light", "turn_on", {"entity_id": "light.study_main"})
    executor._state_checker.check_light_on.assert_called_once_with("light.study_main", delay_seconds=0)


def test_turn_off_light_success(executor):
    executor._ha_client.call_service.return_value = {}
    executor._state_checker.check_light_off.return_value = StateCheckResult(
        ok=True,
        entity_id="light.study_main",
        expected_state="off",
        actual_state="off",
        status="confirmed",
        message="State is off",
    )

    result = executor.execute("turn_off_light", {"room": "study", "light": "main"}, context={"source": "web"})

    assert result.ok is True
    assert result.status == "confirmed"
    executor._ha_client.call_service.assert_called_once_with("light", "turn_off", {"entity_id": "light.study_main"})


def test_unknown_source_turn_on_denied(executor):
    executor._ha_client.call_service.return_value = {}

    result = executor.execute("turn_on_light", {"room": "study"}, context={"source": "unknown"})

    assert result.ok is False
    assert result.status == "denied"
    executor._ha_client.call_service.assert_not_called()


def test_blocked_tool_unlock_door_denied(executor):
    result = executor.execute("unlock_door", {"room": "entrance"}, context={"source": "web"})

    assert result.ok is False
    assert result.status == "denied"
    executor._ha_client.call_service.assert_not_called()


def test_missing_room_argument_fails(executor):
    result = executor.execute("turn_on_light", {"light": "main"}, context={"source": "web"})

    assert result.ok is False
    assert result.status == "error"
    executor._ha_client.call_service.assert_not_called()


def test_unknown_room_fails(executor):
    result = executor.execute("turn_on_light", {"room": "mars", "light": "main"}, context={"source": "web"})

    assert result.ok is False
    assert result.status == "not_found"
    executor._ha_client.call_service.assert_not_called()


def test_turn_on_light_not_confirmed(executor):
    executor._ha_client.call_service.return_value = {}
    executor._state_checker.check_light_on.return_value = StateCheckResult(
        ok=False,
        entity_id="light.study_main",
        expected_state="on",
        actual_state="off",
        status="not_confirmed",
        message="Expected on, but got off",
    )

    result = executor.execute("turn_on_light", {"room": "study", "light": "main"}, context={"source": "web"})

    assert result.ok is False
    assert result.status == "not_confirmed"
    assert "not confirmed" in result.message


def test_set_light_brightness_zero_invalid(executor):
    result = executor.execute(
        "set_light_brightness",
        {"room": "study", "light": "main", "brightness": 0},
        context={"source": "web"},
    )

    assert result.ok is False
    assert result.status == "invalid_argument"
    executor._ha_client.call_service.assert_not_called()


def test_activate_scene_coding_mode(executor):
    executor._ha_client.call_service.return_value = {}

    result = executor.execute("activate_scene", {"scene": "coding_mode"}, context={"source": "web"})

    assert result.ok is True
    assert result.status == "executed"
    executor._ha_client.call_service.assert_called_once_with("scene", "turn_on", {"entity_id": "scene.coding_mode"})


def test_activate_scene_leave_home_need_confirm(executor):
    result = executor.execute("activate_scene", {"scene": "leave_home"}, context={"source": "web"})

    assert result.ok is False
    assert result.status == "need_confirm"
    executor._ha_client.call_service.assert_not_called()


def test_get_room_status_partial_failure(executor):
    def side_effect(entity_id: str):
        if entity_id == "binary_sensor.study_motion":
            raise Exception("HA offline")
        return {"state": "on"}

    executor._ha_client.get_state.side_effect = side_effect

    result = executor.execute("get_room_status", {"room": "study"}, context={"source": "web"})

    assert result.ok is True
    assert result.status == "success"
    assert result.data["lights"]["main"]["state"] == "on"


def test_get_room_status_single_device_unknown(executor):
    executor._ha_client.get_state.side_effect = Exception("timeout")

    result = executor.execute("get_room_status", {"room": "study"}, context={"source": "web"})

    assert result.ok is True
    assert result.data["lights"]["main"]["state"] == "unknown"
    assert result.data["lights"]["main"]["available"] is False
