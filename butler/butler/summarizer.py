"""Summarize a finished conversation with a text model, for cross-day memory."""

from __future__ import annotations

import logging

import httpx

from butler.prompts import SUMMARY_PROMPT

log = logging.getLogger("butler.summary")


async def summarize(
    transcript: list[tuple[str, str]],
    api_key: str,
    base_url: str,
    model: str,
    transport: httpx.AsyncBaseTransport | None = None,
) -> str | None:
    if len(transcript) < 2 or not api_key:
        return None
    text = "\n".join(f"{'用户' if r == 'user' else '管家'}：{t}" for r, t in transcript[-200:])
    try:
        async with httpx.AsyncClient(timeout=30, transport=transport) as client:
            resp = await client.post(
                f"{base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": SUMMARY_PROMPT},
                        {"role": "user", "content": text},
                    ],
                },
            )
            resp.raise_for_status()
            summary = resp.json()["choices"][0]["message"]["content"].strip()
    except Exception as exc:
        log.warning("summary failed: %s", exc)
        return None
    if not summary or summary == "无":
        return None
    return summary
