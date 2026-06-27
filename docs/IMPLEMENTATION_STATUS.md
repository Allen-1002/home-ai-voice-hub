# Implementation Status

## Current Phase

Phase 1 / Stage 9 Closed: Real Home Assistant Text Control Verified

## Current Snapshot

- FastAPI service running on `0.0.0.0:8088`.
- `/health` and `POST /api/command` are implemented and tested.
- LLM Router, Tool Executor, Policy Engine, HA Client, Device Mapper, and State Checker are wired together through the command flow.
- `FakeChatProvider` remains the default for deterministic local testing.
- `OpenAICompatibleChatProvider` is available behind `LLM_PROVIDER=openai_compatible`.
- Manual DeepSeek smoke test script passes: plain reply, tool call, and risk rejection.
- All exceptions in the command flow are handled and returned as structured responses.
- Real Home Assistant control has been verified end-to-end for a single study light via both `/api/command` and `/ui`.
- Previous `turn_off_light` timeouts/HTTP 500 were traced to an unstable Docker host, not the code path.

## Completed Work

- FastAPI app skeleton (`app/main.py`)
- Configuration loading with `pydantic-settings` (`app/config.py`)
- `/health` endpoint (`app/api/health.py`)
- `/api/command` endpoint and `CommandService` (`app/api/command.py`)
- Basic error classes (`app/core/errors.py`)
- `.env.example` with placeholder values
- `.gitignore` excluding secrets, caches, data, and logs
- `requirements.txt` with minimal dependencies
- `Dockerfile` and `docker-compose.yml` for containerized deployment
- Home Assistant REST Client (`app/ha/client.py`)
- Device Mapper (`app/ha/mapper.py`)
- Scene/script mapping (`config/scenes.yaml`)
- Device mapping (`config/devices.yaml`)
- State Checker (`app/ha/state_checker.py`)
- Policy Engine (`app/core/policy.py`)
- Policy configuration (`config/policy.yaml`)
- Safe Tool Executor (`app/core/executor.py`)
- Basic logger helper (`app/core/logger.py`)
- Assistant system prompt (`app/llm/prompts.py`)
- LLM-visible tool definitions (`app/llm/tools.py`)
- Chat Provider abstraction (`app/llm/providers.py`)
- ProviderRegistry with provider_id routing and fallback
- LLM Router and tool call validation (`app/llm/router.py`)
- OpenAI-compatible Chat Provider (`app/llm/providers.py`)
- DeepSeek manual smoke test script (`scripts/smoke_deepseek_provider.py`)
- Phase 1 usage documentation (`docs/phase1-text-mvp.md`)
- Design reference document tracked (`docs/ASTRBOT_MODEL_ROUTING_STUDY_FOR_HOME_AI_VOICE_HUB.md`)
- Web text command panel (`app/api/web.py`, `static/index.html`, `static/app.js`, `static/styles.css`)
- Local private config path settings (`DEVICES_CONFIG_PATH`, `SCENES_CONFIG_PATH`, `POLICY_CONFIG_PATH`)
- Read-only HA smoke script (`scripts/smoke_ha_readonly.py`)
- Single light command smoke script (`scripts/smoke_single_light_command.py`)
- `config/devices.local.example.yaml` placeholder
- Single light HA timing diagnostics (`scripts/diagnose_single_light_ha.py`)
- Command chain diagnostics (`scripts/diagnose_command_chain.py`)
- Single light command stress test (`scripts/stress_single_light_command.py`)

## Test Commands

```bash
python3 -m pytest -q
python3 -m compileall app
```

## Latest Test Result

124 passed

## Latest Commit

- Stage 9 closed commit hash: to be added after commit

## Known Constraints

- `LLMProvider` / `FakeLLMProvider` aliases remain in `app/llm/router.py` because `tests/test_llm_router.py` still depends on them. These can be migrated when the project moves to `app/ai/` in a later phase.
- Default provider is `FakeChatProvider`; real OpenAI-compatible provider requires `.env` configuration.
- DeepSeek API key only exists in local `.env`; it is not committed.
- Web text command panel is served at `/ui`. Static assets are mounted at `/static`.
- No external frontend frameworks; pure HTML/CSS/JS.
- UI calls `POST /api/command` and renders both structured summary and raw JSON.
- `config/*.local.yaml` files are ignored by git and hold private device mappings.
- STT, TTS, voice satellites, and mobile web entry are not implemented.
- SQLite storage models exist as placeholders but are not used.
- `OpenAICompatibleChatProvider` uses the `openai` SDK; tests mock the client and do not make external requests.

## Next Work Queue

1. Stabilize deployment environment (ensure Home Assistant host is reliable; consider HA_TIMEOUT tuning or a single retry with back-off if transient timeouts persist).
2. Implement STT / TTS pipeline and `/api/voice`.
3. Build a temporary mobile web entry.
4. Evaluate whether to migrate provider abstractions to `app/ai/` after voice and multi-model requirements are clearer.

## Recent Change Log

- Added `OpenAICompatibleChatProvider` and wired it into `ProviderRegistry` via `LLM_PROVIDER` config.
- Added `LLM_DEFAULT_PROVIDER_ID`, `OPENAI_BASE_URL`, `OPENAI_TIMEOUT`, `OPENAI_COMPATIBLE_PROVIDER_ID` configuration options.
- Added `tests/test_openai_compatible_provider.py` and extended `tests/test_llm_router.py` for OpenAI-compatible routing.
- Added `scripts/smoke_deepseek_provider.py` for manual real-model verification.
- Verified DeepSeek `deepseek-v4-flash` returns plain replies, tool calls, and rejects high-risk requests.
- Updated `docs/phase1-text-mvp.md` with provider switch instructions and DeepSeek smoke script usage.
- Added web text command panel (`/ui`) and static asset serving (`/static`).
- Added `DEVICES_CONFIG_PATH`, `SCENES_CONFIG_PATH`, `POLICY_CONFIG_PATH` settings and wired them into `DeviceMapper` and `PolicyEngine`.
- Added `config/devices.local.example.yaml` and updated `.gitignore` to ignore `config/*.local.yaml`.
- Added `scripts/smoke_ha_readonly.py` for read-only HA connectivity and state checks.
- Added `scripts/smoke_single_light_command.py` for dry-run / execute single light control smoke tests.
- Added `scripts/diagnose_single_light_ha.py` for direct HA REST API timing diagnostics (bypasses LLM / ToolExecutor).
- Documented how to interpret diagnosis conclusions and emphasized not treating HTTP 500 as success before root cause is clear.
- Verified direct HA service calls for both `turn_on` and `turn_off` succeed and state confirms within milliseconds when `HA_TIMEOUT=15`.
- Stage 9 closed: real Home Assistant text control verified for a single study light through both `/api/command` and `/ui`.
- Confirmed previous `turn_off_light` timeouts/HTTP 500 were caused by an unstable Docker host, not the application code path.
- Diagnostic scripts (`scripts/smoke_ha_readonly.py`, `scripts/diagnose_single_light_ha.py`, `scripts/diagnose_command_chain.py`, `scripts/stress_single_light_command.py`) are kept as troubleshooting tools, not part of the regular user flow.
- Updated `.env.example` to recommend `HA_TIMEOUT=15` for real HA integration.
- Added `scripts/stress_single_light_command.py` for repeated off→on cycles through `/api/command`.
- Documented stress test usage and emphasized reporting failures honestly rather than treating timeouts/HTTP 500 as success.
- No core logic changed; success criteria remain strict.
- Verified `turn_on_light` works end-to-end through DeepSeek LLM → Policy → Executor → HA for the single study light.
- Noted `turn_off_light` returns HTTP 500 from HA for the target Yeelight device; failure is reported without leaking secrets.

## Handoff Notes

- Phase 1 now supports both fake and OpenAI-compatible providers without changing `/api/command` flow.
- Real execution still routes through Policy Engine, Tool Executor, and State Checker.
- No external secrets are committed.
- `.env` is ignored by git and must not be added.
