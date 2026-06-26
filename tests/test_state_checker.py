from typing import Union

import pytest

from app.ha.client import HomeAssistantClient, HomeAssistantError
from app.ha.state_checker import StateChecker


class FakeHomeAssistantClient:
    def __init__(self, state: Union[str, Exception]):
        self._state = state

    def get_state(self, entity_id: str):
        if isinstance(self._state, Exception):
            raise self._state
        return {"entity_id": entity_id, "state": self._state}


def test_check_light_on_confirmed():
    checker = StateChecker(FakeHomeAssistantClient("on"))
    result = checker.check_light_on("light.study_main", delay_seconds=0)
    assert result.ok is True
    assert result.status == "confirmed"
    assert result.actual_state == "on"


def test_check_light_off_confirmed():
    checker = StateChecker(FakeHomeAssistantClient("off"))
    result = checker.check_light_off("light.study_main", delay_seconds=0)
    assert result.ok is True
    assert result.status == "confirmed"
    assert result.actual_state == "off"


def test_check_light_on_not_confirmed():
    checker = StateChecker(FakeHomeAssistantClient("off"))
    result = checker.check_light_on("light.study_main", delay_seconds=0)
    assert result.ok is False
    assert result.status == "not_confirmed"
    assert result.actual_state == "off"


def test_check_state_unknown_on_ha_error():
    checker = StateChecker(FakeHomeAssistantClient(HomeAssistantError("HA offline")))
    result = checker.check_light_on("light.study_main", delay_seconds=0)
    assert result.ok is False
    assert result.status == "unknown"
    assert result.actual_state is None
    assert "HA offline" in result.message


def test_check_entity_state_with_expected():
    checker = StateChecker(FakeHomeAssistantClient("on"))
    result = checker.check_entity_state("light.study_main", "on", delay_seconds=0)
    assert result.ok is True
    assert result.status == "confirmed"
