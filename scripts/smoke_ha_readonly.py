"""Read-only Home Assistant smoke test.

This script only verifies connectivity, authentication, device mapping, and the
ability to read the target light state. It does NOT call any service, execute
any control action, connect to an LLM, or leak secrets.
"""

import os
import sys

os.environ.setdefault("OPENAI_API_KEY", "")

from app.config import get_settings
from app.ha.client import HomeAssistantClient, HomeAssistantError
from app.ha.mapper import DeviceMapper


ROOM = "study"
LIGHT = "main"


def main() -> int:
    settings = get_settings()

    if not settings.HA_BASE_URL:
        print("FAIL: HA_BASE_URL is not configured")
        print("Set HA_BASE_URL in your .env file, e.g. http://192.168.1.10:8123")
        return 1

    if not settings.HA_TOKEN:
        print("FAIL: HA_TOKEN is not configured")
        print("Set HA_TOKEN in your .env file with a Home Assistant long-lived access token")
        return 1

    print(f"HA base url: {settings.HA_BASE_URL}")
    print(f"devices config path: {settings.DEVICES_CONFIG_PATH}")
    print(f"room: {ROOM}")
    print(f"light: {LIGHT}")

    mapper = DeviceMapper()
    try:
        entity_id = mapper.get_light_entity(ROOM, LIGHT)
    except Exception as exc:
        print(f"FAIL: could not resolve light entity: {exc}")
        return 1

    print(f"entity_id: {entity_id}")

    client = HomeAssistantClient()
    try:
        state_data = client.get_state(entity_id)
    except HomeAssistantError as exc:
        print(f"FAIL: could not read state: {exc}")
        return 1
    except Exception as exc:
        print(f"FAIL: unexpected error reading state: {exc}")
        return 1

    state = state_data.get("state", "unknown")
    print(f"current state: {state}")
    print("PASS: read-only HA smoke test succeeded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
