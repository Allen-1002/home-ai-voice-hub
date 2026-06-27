"""Command chain diagnostics.

This script walks through the same path as `/api/command` but prints every
intermediate step to help identify where behavior diverges from direct HA REST
calls. It supports both the deterministic fake provider and the configured
provider (e.g. DeepSeek).

Allowed texts:
- 打开书房灯
- 关闭书房灯

Default is dry-run; use --execute to actually control the light.
"""

import argparse
import json
import os
import sys
import time
from typing import Any

os.environ.setdefault("OPENAI_API_KEY", "")

from app.config import get_settings
from app.core.executor import ToolExecutor
from app.core.policy import PolicyEngine
from app.ha.client import HomeAssistantClient
from app.ha.mapper import DeviceMapper
from app.ha.state_checker import StateChecker
from app.llm.providers import create_default_registry
from app.llm.router import LLMRouter


ALLOWED_COMMANDS = {"打开书房灯", "关闭书房灯"}
ROOM = "study"
LIGHT = "main"


def mask_key(key: str) -> str:
    if not key:
        return "(not set)"
    if len(key) <= 8:
        return "***"
    return key[:4] + "..." + key[-4:]


def create_router(provider: str) -> LLMRouter:
    if provider == "fake":
        registry = create_default_registry()
        registry.set_default("fake")
        return LLMRouter(registry=registry, default_provider_id="fake")

    settings = get_settings()
    registry = create_default_registry()
    target = settings.LLM_DEFAULT_PROVIDER_ID or "fake"
    if registry.get(target) is not None:
        registry.set_default(target)
    return LLMRouter(registry=registry, default_provider_id=target)


def main() -> int:
    parser = argparse.ArgumentParser(description="Command chain diagnostics")
    parser.add_argument("--text", required=True, help="Command text")
    parser.add_argument("--execute", action="store_true", help="Actually execute the command")
    parser.add_argument(
        "--provider",
        choices=["fake", "configured"],
        default="fake",
        help="Which LLM provider to use",
    )
    args = parser.parse_args()

    if args.text not in ALLOWED_COMMANDS:
        print(f"FAIL: text must be one of {sorted(ALLOWED_COMMANDS)}")
        return 1

    print(f"text: {args.text}")
    print(f"provider: {args.provider}")
    print(f"execute: {args.execute}")

    settings = get_settings()
    print(f"devices_config_path: {settings.DEVICES_CONFIG_PATH}")
    print(f"ha_base_url: {settings.HA_BASE_URL}")

    # Step 1: Device mapping
    mapper = DeviceMapper()
    entity_id = mapper.get_light_entity(ROOM, LIGHT)
    print(f"mapper entity_id: {entity_id}")

    # Step 2: Read before state
    ha_client = HomeAssistantClient()
    before_state = None
    if settings.HA_BASE_URL and settings.HA_TOKEN:
        try:
            before_state = ha_client.get_state(entity_id).get("state")
        except Exception as exc:
            before_state = f"error: {exc}"
    else:
        before_state = "(HA not configured)"
    print(f"before_state: {before_state}")

    if not args.execute:
        print("DRY-RUN: would route through LLM and executor")
        return 0

    # Step 3: LLM routing
    router = create_router(args.provider)
    router_result = router.route(
        args.text,
        context={"source": "web", "room": ROOM, "satellite_id": "test_phone"},
    )
    print(f"router ok: {router_result.ok}")
    print(f"router type: {router_result.type}")
    print(f"router reply: {router_result.reply}")
    print(f"router error: {router_result.error}")
    if router_result.tool_calls:
        for tc in router_result.tool_calls:
            print(f"router tool_call: {tc.name} args={tc.arguments}")

    if not router_result.ok or router_result.type != "tool_call":
        print("FAIL: router did not produce a tool call")
        return 1

    # Step 4: Build executor and run tool
    policy = PolicyEngine(policy_path=settings.POLICY_CONFIG_PATH)
    state_checker = StateChecker(ha_client)
    executor = ToolExecutor(
        policy_engine=policy,
        mapper=mapper,
        ha_client=ha_client,
        state_checker=state_checker,
    )

    tool_call = router_result.tool_calls[0]
    print(f"executor input tool: {tool_call.name}")
    print(f"executor input args: {tool_call.arguments}")

    exec_result = executor.execute(
        tool_call.name,
        tool_call.arguments,
        context={"source": "web", "room": ROOM, "satellite_id": "test_phone"},
    )

    print(f"executor ok: {exec_result.ok}")
    print(f"executor status: {exec_result.status}")
    print(f"executor message: {exec_result.message}")
    print(f"executor target: {exec_result.target}")
    print(f"executor need_confirm: {exec_result.need_confirm}")
    print(f"executor risk: {exec_result.risk}")

    # Step 5: Read after state
    after_state = None
    if settings.HA_BASE_URL and settings.HA_TOKEN:
        try:
            after_state = ha_client.get_state(entity_id).get("state")
        except Exception as exc:
            after_state = f"error: {exc}"
    else:
        after_state = "(HA not configured)"
    print(f"after_state: {after_state}")

    # Step 6: Call /api/command for comparison
    from fastapi.testclient import TestClient
    from app.main import app

    test_client = TestClient(app)
    response = test_client.post(
        "/api/command",
        json={
            "text": args.text,
            "source": "web",
            "satellite_id": "test_phone",
            "room": ROOM,
        },
    )
    print(f"/api/command status: {response.status_code}")
    print("/api/command response:")
    print(json.dumps(response.json(), ensure_ascii=False, indent=2))

    return 0


if __name__ == "__main__":
    sys.exit(main())
