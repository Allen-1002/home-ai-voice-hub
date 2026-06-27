"""Single light Home Assistant timing diagnostics.

This script directly talks to the Home Assistant REST API for the single
configured study/main light. It does NOT go through LLM, /api/command, or
ToolExecutor. It is dry-run by default; only --execute will call HA services.

Use this to understand why a service call returned an error even though the
device state eventually changed.
"""

import argparse
import json
import os
import sys
import time
from dataclasses import asdict, dataclass, field
from typing import Optional

os.environ.setdefault("OPENAI_API_KEY", "")

from app.config import get_settings
from app.ha.client import HomeAssistantClient, HomeAssistantError
from app.ha.mapper import DeviceMapper


ROOM = "study"
LIGHT = "main"


@dataclass
class DiagnosisResult:
    entity_id: str
    requested_action: str
    expected_state: str
    before_state: str
    before_timestamp: float
    service_call_status: str = "not_called"
    service_call_message: str = ""
    after_state: Optional[str] = None
    after_timestamp: Optional[float] = None
    confirmed: bool = False
    elapsed_seconds: Optional[float] = None
    poll_count: int = 0
    conclusion: str = "unknown"


def resolve_entity_id() -> str:
    mapper = DeviceMapper()
    return mapper.get_light_entity(ROOM, LIGHT)


def mask_token(token: str) -> str:
    if not token:
        return "(not set)"
    if len(token) <= 8:
        return "***"
    return token[:4] + "..." + token[-4:]


def call_service(client: HomeAssistantClient, entity_id: str, action: str) -> tuple[str, str]:
    if action == "on":
        domain_service = ("light", "turn_on")
    elif action == "off":
        domain_service = ("light", "turn_off")
    else:
        return "invalid_action", f"Action must be 'on' or 'off', got '{action}'"

    domain, service = domain_service
    try:
        client.call_service(domain, service, {"entity_id": entity_id})
        return "success", "Service call returned 2xx"
    except Exception as exc:
        if "timed out" in str(exc).lower():
            return "timeout", str(exc)
        if "returned error" in str(exc).lower():
            return "http_error", str(exc)
        return "exception", str(exc)


def poll_state(
    client: HomeAssistantClient,
    entity_id: str,
    expected_state: str,
    poll_seconds: int,
    interval: int,
) -> tuple[Optional[str], int, bool, Optional[float]]:
    start = time.time()
    poll_count = 0
    while time.time() - start < poll_seconds:
        poll_count += 1
        try:
            state_data = client.get_state(entity_id)
            current_state = state_data.get("state")
            elapsed = time.time() - start
            if current_state == expected_state:
                return current_state, poll_count, True, elapsed
        except Exception:
            current_state = None
        time.sleep(interval)

    elapsed = time.time() - start
    try:
        final_state_data = client.get_state(entity_id)
        final_state = final_state_data.get("state")
    except Exception:
        final_state = None
    return final_state, poll_count, False, elapsed


def determine_conclusion(
    before_state: str,
    expected_state: str,
    service_call_status: str,
    confirmed: bool,
) -> str:
    if before_state == expected_state:
        return "state_already_satisfied"
    if service_call_status == "success" and confirmed:
        return "service_success_and_state_confirmed"
    if service_call_status == "success" and not confirmed:
        return "service_success_but_state_not_confirmed"
    if service_call_status != "success" and confirmed:
        return "service_error_but_state_eventually_confirmed"
    return "service_error_and_state_not_confirmed"


def main() -> int:
    parser = argparse.ArgumentParser(description="Single light HA timing diagnostics")
    parser.add_argument("--action", choices=["on", "off"], required=True, help="Desired light state")
    parser.add_argument("--execute", action="store_true", help="Actually call HA service")
    parser.add_argument("--poll-seconds", type=int, default=60, help="Max seconds to poll state")
    parser.add_argument("--interval", type=int, default=2, help="Seconds between state polls")
    args = parser.parse_args()

    settings = get_settings()

    # Allow dry-run without real HA credentials, but execute mode requires them.
    if args.execute and (not settings.HA_BASE_URL or not settings.HA_TOKEN):
        print("FAIL: HA_BASE_URL and HA_TOKEN must be configured in .env")
        return 1

    entity_id = resolve_entity_id()
    expected_state = "on" if args.action == "on" else "off"

    client = HomeAssistantClient()

    if args.execute:
        try:
            before_data = client.get_state(entity_id)
            before_state = before_data.get("state", "unknown")
        except Exception as exc:
            print(f"FAIL: could not read initial state: {exc}")
            return 1
    else:
        before_state = "dry_run"

    before_timestamp = time.time()

    result = DiagnosisResult(
        entity_id=entity_id,
        requested_action=args.action,
        expected_state=expected_state,
        before_state=before_state,
        before_timestamp=before_timestamp,
    )

    print(f"entity_id: {entity_id}")
    print(f"requested_action: {args.action}")
    print(f"expected_state: {expected_state}")
    print(f"before_state: {before_state}")
    print(f"execute: {args.execute}")
    print(f"poll_seconds: {args.poll_seconds}")
    print(f"interval: {args.interval}")

    if not args.execute:
        result.service_call_status = "dry_run"
        result.service_call_message = "No HA service called (dry-run)"
        print("DRY-RUN: would call light.turn_" + args.action + f" for {entity_id}")
        print("No state polling performed")
        print("conclusion: dry_run")
        return 0

    if before_state == expected_state:
        print("State already satisfied; skipping service call")
        result.service_call_status = "skipped"
        result.service_call_message = "State already satisfied"
        result.after_state = before_state
        result.after_timestamp = time.time()
        result.confirmed = True
        result.elapsed_seconds = 0.0
        result.poll_count = 0
        result.conclusion = determine_conclusion(
            before_state, expected_state, "skipped", True
        )
    else:
        service_status, service_message = call_service(client, entity_id, args.action)
        result.service_call_status = service_status
        result.service_call_message = service_message
        print(f"service_call_status: {service_status}")
        print(f"service_call_message: {service_message}")

        after_state, poll_count, confirmed, elapsed = poll_state(
            client, entity_id, expected_state, args.poll_seconds, args.interval
        )
        result.after_state = after_state
        result.after_timestamp = time.time()
        result.confirmed = confirmed
        result.elapsed_seconds = elapsed
        result.poll_count = poll_count
        result.conclusion = determine_conclusion(
            before_state, expected_state, service_status, confirmed
        )

    print(f"after_state: {result.after_state}")
    print(f"confirmed: {result.confirmed}")
    print(f"elapsed_seconds: {result.elapsed_seconds:.2f}" if result.elapsed_seconds is not None else "elapsed_seconds: null")
    print(f"poll_count: {result.poll_count}")
    print(f"conclusion: {result.conclusion}")
    print("raw_json:")
    print(json.dumps(asdict(result), ensure_ascii=False, indent=2, default=str))

    return 0


if __name__ == "__main__":
    sys.exit(main())
