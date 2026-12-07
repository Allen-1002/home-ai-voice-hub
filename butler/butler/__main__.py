"""Entry point.

    python -m butler          start the gateway
    python -m butler check    check OpenAI / Home Assistant configuration and list devices
    python -m butler voices   record a sample of every voice into voice_samples/
"""

from __future__ import annotations

import asyncio
import logging
import sys

from butler.config import load_settings


def check() -> int:
    from butler.ha import HAError, HomeAssistant
    from butler.policy import Policy

    settings = load_settings()
    ok = True
    print(f"OpenAI key: {'已配置' if settings.openai_api_key else '缺失'}  模型: {settings.realtime_model}")
    ok &= bool(settings.openai_api_key)
    if not (settings.ha_url and settings.ha_token):
        print("Home Assistant: 未配置 HA_URL / HA_TOKEN")
        return 1

    async def run() -> bool:
        policy = Policy(settings.policy_config)
        ha = HomeAssistant(settings.ha_url, settings.ha_token, settings.ha_config, is_visible=policy.is_visible)
        try:
            print(f"Home Assistant: {await ha.ping()}  ({settings.ha_url})")
            devices = await ha.devices(refresh=True)
            print(f"管家可见设备 {len(devices)} 个：")
            print(ha.prompt_device_list(devices))
            return True
        except HAError as exc:
            print(f"Home Assistant 连接失败：{exc}")
            return False
        finally:
            await ha.close()

    ok &= asyncio.run(run())
    return 0 if ok else 1


def serve() -> None:
    import uvicorn

    from butler.server import create_app

    settings = load_settings()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    print(f"管家网关已启动：http://{settings.host}:{settings.port}  （用 Chrome 或 Safari 打开）")
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level="warning")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "check":
        sys.exit(check())
    if len(sys.argv) > 1 and sys.argv[1] == "voices":
        from butler.voices import main as voices_main

        voices_main()
        sys.exit(0)
    serve()
