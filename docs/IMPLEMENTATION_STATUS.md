# Implementation Status

## Current Phase

Phase 1 / Stage 8: Web Text Command Panel

## Current Snapshot

- FastAPI service running on `0.0.0.0:8088`.
- `/health` and `POST /api/command` are implemented and tested.
- LLM Router, Tool Executor, Policy Engine, HA Client, Device Mapper, and State Checker are wired together through the command flow.
- `FakeChatProvider` remains the default for deterministic local testing.
- `OpenAICompatibleChatProvider` is available behind `LLM_PROVIDER=openai_compatible`.
- Manual DeepSeek smoke test script passes: plain reply, tool call, and risk rejection.
- All exceptions in the command flow are handled and returned as structured responses.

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

## Test Commands

```bash
python3 -m pytest -q
python3 -m compileall app
```

## Latest Test Result

97 passed

## Latest Commit

- Stage 8 commit hash: `3bd57b2`

## Known Constraints

- `LLMProvider` / `FakeLLMProvider` aliases remain in `app/llm/router.py` because `tests/test_llm_router.py` still depends on them. These can be migrated when the project moves to `app/ai/` in a later phase.
- Default provider is `FakeChatProvider`; real OpenAI-compatible provider requires `.env` configuration.
- DeepSeek API key only exists in local `.env`; it is not committed.
- Web text command panel is served at `/ui`. Static assets are mounted at `/static`.
- No external frontend frameworks; pure HTML/CSS/JS.
- UI calls `POST /api/command` and renders both structured summary and raw JSON.
- `STT, TTS, voice satellites, and mobile web entry are not implemented.
- SQLite storage models exist as placeholders but are not used.
- `OpenAICompatibleChatProvider` uses the `openai` SDK; tests mock the client and do not make external requests.

## Next Work Queue

1. Run real Home Assistant integration tests with `LLM_PROVIDER=openai_compatible`.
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

## Handoff Notes

- Phase 1 now supports both fake and OpenAI-compatible providers without changing `/api/command` flow.
- Real execution still routes through Policy Engine, Tool Executor, and State Checker.
- No external secrets are committed.
- `.env` is ignored by git and must not be added.
