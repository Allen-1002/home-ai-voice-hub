import json
from typing import Any, Optional

import httpx

from app.config import Settings, get_settings
from app.core.errors import AppError


class HomeAssistantError(AppError):
    """Base exception for Home Assistant client errors."""


class HomeAssistantAuthError(HomeAssistantError):
    """Raised when authentication against Home Assistant fails."""


class HomeAssistantNotFoundError(HomeAssistantError):
    """Raised when a requested entity or endpoint is not found."""


class HomeAssistantTimeoutError(HomeAssistantError):
    """Raised when a request to Home Assistant times out."""


class HomeAssistantClient:
    def __init__(
        self,
        settings: Optional[Settings] = None,
        client: Optional[httpx.Client] = None,
    ):
        self._settings = settings or get_settings()
        self._client = client

    def _get_client(self) -> httpx.Client:
        if self._client is not None:
            return self._client
        return httpx.Client(timeout=self._settings.HA_TIMEOUT)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._settings.HA_TOKEN}",
            "Content-Type": "application/json",
        }

    def _require_config(self) -> None:
        if not self._settings.HA_BASE_URL:
            raise HomeAssistantError("HA_BASE_URL is not configured")
        if not self._settings.HA_TOKEN:
            raise HomeAssistantError("HA_TOKEN is not configured")

    def _handle_error(self, exc: Exception) -> None:
        if isinstance(exc, HomeAssistantError):
            raise
        if isinstance(exc, httpx.TimeoutException):
            raise HomeAssistantTimeoutError("Request to Home Assistant timed out") from exc
        raise HomeAssistantError(f"Home Assistant request failed: {exc}") from exc

    def get_state(self, entity_id: str) -> dict[str, Any]:
        self._require_config()
        url = f"{self._settings.HA_BASE_URL}/api/states/{entity_id}"
        client = self._get_client()
        try:
            response = client.get(url, headers=self._headers())
        except Exception as exc:
            self._handle_error(exc)
            raise
        return self._parse_response(response)

    def call_service(self, domain: str, service: str, payload: dict[str, Any]) -> dict[str, Any]:
        self._require_config()
        url = f"{self._settings.HA_BASE_URL}/api/services/{domain}/{service}"
        client = self._get_client()
        try:
            response = client.post(url, headers=self._headers(), json=payload)
        except Exception as exc:
            self._handle_error(exc)
            raise
        return self._parse_response(response)

    def _parse_response(self, response: httpx.Response) -> dict[str, Any]:
        if response.status_code == 401 or response.status_code == 403:
            raise HomeAssistantAuthError("Home Assistant authentication failed")
        if response.status_code == 404:
            raise HomeAssistantNotFoundError("Requested entity or endpoint not found")
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise HomeAssistantError(f"Home Assistant returned error {response.status_code}") from exc
        try:
            return response.json()
        except Exception as exc:
            raise HomeAssistantError("Invalid JSON response from Home Assistant") from exc
