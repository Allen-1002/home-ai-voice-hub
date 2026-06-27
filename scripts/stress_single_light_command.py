"""Stress test for single light command through /api/command.

Repeats a simple off -> on sequence against the configured study/main light.
Default is dry-run; use --execute to perform real control. This script is
intended to catch intermittent HA errors (e.g. HTTP 500, timeout) that may not
appear in a single call.
"""

import argparse
import json
import os
import sys
import time
from dataclasses import asdict, dataclass, field
from typing import Optional

os.environ.setdefault("OPENAI_API_KEY", "")

from fastapi.testclient import TestClient

from app.main import app


ALLOWED_TEXTS = ["关闭书房灯", "打开书房灯"]


@dataclass
class StepResult:
    cycle: int
    text: str
    ok: bool
    status_code: int
    reply: str
    actions: list[dict]
    elapsed_seconds: float
    final_state: Optional[str]
    error: Optional[str] = None


@dataclass
class StressReport:
    cycles: int
    executed: bool
    steps: list[StepResult] = field(default_factory=list)
    stopped_early: bool = False
    stop_reason: Optional[str] = None


def detect_final_state(actions: list[dict]) -> Optional[str]:
    for action in actions:
        status = action.get("status")
        message = action.get("message") or ""
        if status == "confirmed":
            if "is on" in message or "已打开" in message:
                return "on"
            if "is off" in message or "已关闭" in message:
                return "off"
    return None


def run_step(client: TestClient, cycle: int, text: str) -> StepResult:
    start = time.time()
    response = client.post(
        "/api/command",
        json={
            "text": text,
            "source": "web",
            "satellite_id": "test_phone",
            "room": "study",
        },
    )
    elapsed = time.time() - start

    try:
        data = response.json()
    except Exception as exc:
        return StepResult(
            cycle=cycle,
            text=text,
            ok=False,
            status_code=response.status_code,
            reply="",
            actions=[],
            elapsed_seconds=elapsed,
            final_state=None,
            error=f"JSON parse error: {exc}",
        )

    actions = data.get("actions", [])
    return StepResult(
        cycle=cycle,
        text=text,
        ok=response.status_code == 200 and data.get("ok") is True,
        status_code=response.status_code,
        reply=data.get("reply", ""),
        actions=actions,
        elapsed_seconds=elapsed,
        final_state=detect_final_state(actions),
        error=data.get("error"),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Single light command stress test")
    parser.add_argument("--execute", action="store_true", help="Actually execute commands")
    parser.add_argument("--cycles", type=int, default=3, help="Number of off->on cycles")
    args = parser.parse_args()

    report = StressReport(cycles=args.cycles, executed=args.execute)

    print(f"cycles: {args.cycles}")
    print(f"execute: {args.execute}")

    if not args.execute:
        print("DRY-RUN: would perform the following sequence:")
        for i in range(1, args.cycles + 1):
            for text in ALLOWED_TEXTS:
                print(f"  cycle {i}: {text}")
        print("PASS: dry-run completed")
        return 0

    client = TestClient(app)

    for cycle in range(1, args.cycles + 1):
        for text in ALLOWED_TEXTS:
            print(f"Running cycle {cycle}: {text}")
            step = run_step(client, cycle, text)
            report.steps.append(step)
            print(f"  status_code: {step.status_code}")
            print(f"  ok: {step.ok}")
            print(f"  reply: {step.reply}")
            print(f"  final_state: {step.final_state}")
            print(f"  elapsed_seconds: {step.elapsed_seconds:.2f}")
            if step.error:
                print(f"  error: {step.error}")

            if not step.ok:
                report.stopped_early = True
                report.stop_reason = f"Cycle {cycle} '{text}' failed"
                print(f"STOP: {report.stop_reason}")
                break
        if report.stopped_early:
            break

    print("\nraw_json:")
    print(json.dumps(asdict(report), ensure_ascii=False, indent=2, default=str))

    if report.stopped_early:
        print("\nFAIL: stress test stopped early due to a failed step")
        return 1

    print("\nPASS: all stress steps succeeded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
