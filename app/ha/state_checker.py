from dataclasses import dataclass
from typing import Any, Optional

from app.ha.client import (
    HomeAssistantClient,
    HomeAssistantError,
)


@dataclass
class StateCheckResult:
    ok: bool
    entity_id: str
    expected_state: Optional[str]
    actual_state: Optional[str]
    status: str
    message: str


class StateChecker:
    def __init__(self, client: HomeAssistantClient):
        self._client = client

    def check_entity_state(
        self,
        entity_id: str,
        expected_state: str,
        delay_seconds: float = 0.5,
    ) -> StateCheckResult:
        if delay_seconds > 0:
            import time

            time.sleep(delay_seconds)

        try:
            state_data = self._client.get_state(entity_id)
        except HomeAssistantError as exc:
            return StateCheckResult(
                ok=False,
                entity_id=entity_id,
                expected_state=expected_state,
                actual_state=None,
                status="unknown",
                message=f"Unable to verify state: {exc}",
            )

        actual_state = state_data.get("state")
        if actual_state == expected_state:
            return StateCheckResult(
                ok=True,
                entity_id=entity_id,
                expected_state=expected_state,
                actual_state=actual_state,
                status="confirmed",
                message=f"State is {actual_state}",
            )

        return StateCheckResult(
            ok=False,
            entity_id=entity_id,
            expected_state=expected_state,
            actual_state=actual_state,
            status="not_confirmed",
            message=f"Expected {expected_state}, but got {actual_state}",
        )

    def check_light_on(self, entity_id: str, delay_seconds: float = 0.5) -> StateCheckResult:
        return self.check_entity_state(entity_id, "on", delay_seconds=delay_seconds)

    def check_light_off(self, entity_id: str, delay_seconds: float = 0.5) -> StateCheckResult:
        return self.check_entity_state(entity_id, "off", delay_seconds=delay_seconds)
