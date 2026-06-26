"""Single light command smoke test through the real /api/command flow.

This script is intended for manual LAN integration testing with exactly one
low-risk light entity. It defaults to dry-run mode and only executes a real
control action when --execute is passed.

Allowed texts:
- 打开书房灯
- 关闭书房灯

Any other text is rejected. The script never prints HA_TOKEN or the full
DeepSeek API key.
"""

import argparse
import json
import os
import sys

os.environ.setdefault("OPENAI_API_KEY", "")

from fastapi.testclient import TestClient

from app.main import app


ALLOWED_COMMANDS = {"打开书房灯", "关闭书房灯"}


def mask_key(key: str) -> str:
    if not key:
        return "(not set)"
    if len(key) <= 8:
        return "***"
    return key[:4] + "..." + key[-4:]


def main() -> int:
    parser = argparse.ArgumentParser(description="Single light HA command smoke test")
    parser.add_argument("--text", required=True, help="Command text (only 打开书房灯 or 关闭书房灯)")
    parser.add_argument("--execute", action="store_true", help="Actually execute the command")
    args = parser.parse_args()

    if args.text not in ALLOWED_COMMANDS:
        print(f"FAIL: text must be one of {sorted(ALLOWED_COMMANDS)}")
        return 1

    payload = {
        "text": args.text,
        "source": "web",
        "satellite_id": "test_phone",
        "room": "study",
    }

    print(f"request text: {args.text}")
    print(f"execute: {args.execute}")

    if not args.execute:
        print("DRY-RUN: would send payload:")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        print("PASS: dry-run completed (no action taken)")
        return 0

    client = TestClient(app)
    response = client.post("/api/command", json=payload)

    try:
        data = response.json()
    except Exception as exc:
        print(f"FAIL: could not parse response: {exc}")
        print(f"status: {response.status_code}")
        print(f"body: {response.text[:500]}")
        return 1

    print(f"status code: {response.status_code}")
    print(f"ok: {data.get('ok')}")
    print(f"request_id: {data.get('request_id')}")
    print(f"reply: {data.get('reply')}")
    print(f"need_confirm: {data.get('need_confirm')}")
    print(f"actions: {json.dumps(data.get('actions', []), ensure_ascii=False)}")
    print("raw json:")
    print(json.dumps(data, ensure_ascii=False, indent=2))

    if response.status_code != 200:
        print("FAIL: non-200 response")
        return 1

    if data.get("need_confirm"):
        print("WARN: action requires confirmation; no automatic confirmation performed")
        return 0

    if not data.get("ok"):
        print("FAIL: command did not succeed")
        return 1

    print("PASS: single light command executed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
