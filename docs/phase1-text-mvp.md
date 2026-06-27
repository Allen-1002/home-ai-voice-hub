# Phase 1 文字版 AI 中枢 MVP

Phase 1 实现了一个文字输入的 AI 中枢闭环，用于在没有语音链路的情况下测试意图理解、权限判断、设备控制和状态校验。

## 当前能力

- 接收自然语言文字指令。
- 由 LLM Router 解析意图并生成工具调用请求。
- 通过 Policy Engine 判断风险。
- 通过 Safe Tool Executor 调用 Home Assistant 并校验状态。
- 返回适合语音播报的结构化响应。
- 提供网页文字控制面板 `/ui`，展示结构化结果和原始 JSON。

## 当前限制

- 默认使用 `FakeChatProvider`。
- 未实现 STT、TTS、语音节点、手机入口。
- 未实现多节点上下文隔离和持久化存储。
- 高风险动作不会直接执行。

## 切换 fake / OpenAI-compatible Provider

默认使用 `FakeChatProvider`，无需 API key 即可本地测试。

如需接入真实 OpenAI-compatible 模型，在 `.env` 中设置：

```bash
LLM_PROVIDER=openai_compatible
LLM_DEFAULT_PROVIDER_ID=openai_compatible
OPENAI_API_KEY=your_openai_api_key
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-5.5
OPENAI_TIMEOUT=30
```

例如接入 DeepSeek：

```bash
OPENAI_BASE_URL=https://api.deepseek.com
OPENAI_MODEL=deepseek-v4-flash
```

然后重新启动服务。

切换回 fake：

```bash
LLM_PROVIDER=fake
LLM_DEFAULT_PROVIDER_ID=fake
```

真实 provider 仍会经过 Policy Engine、Tool Executor 和 State Checker，不会直接执行 Home Assistant 操作。

## DeepSeek 真实模型冒烟测试

配置好 `.env` 后，运行：

```bash
python3 scripts/smoke_deepseek_provider.py
```

该脚本仅测试：

- 模型能否返回普通回复
- 模型能否返回工具调用
- 模型对高风险指令是否拒绝

不调用 ToolExecutor、不调用 Home Assistant、不执行真实设备控制、不输出完整 API key。

**注意**：`.env` 必须被 `.gitignore` 忽略，严禁提交。真实 API key 不要写入 `.env.example`、文档、测试或源码。公网部署时必须加鉴权，不要裸奔。

## API

### GET /

服务根入口，返回基础信息和面板链接。

```bash
curl http://localhost:8088/
```

响应：

```json
{
  "service": "home-ai-voice-hub",
  "status": "running",
  "docs": "/docs",
  "ui": "/ui"
}
```

### GET /ui

网页文字控制面板，返回纯 HTML/CSS/JS，不依赖任何前端构建工具。

打开浏览器访问：

```bash
http://localhost:8088/ui
```

界面提供指令输入框、房间/来源/卫星 ID 字段、示例按钮，提交后展示结构化结果与原始 JSON。

### GET /health

健康检查接口，不依赖 HA_TOKEN 或 OPENAI_API_KEY。

```bash
curl http://localhost:8088/health
```

响应：

```json
{
  "ok": true,
  "service": "home-ai-voice-hub",
  "env": "development"
}
```

### POST /api/command

```bash
curl http://localhost:8088/health
```

响应：

```json
{
  "ok": true,
  "service": "home-ai-voice-hub",
  "env": "development"
}
```

### POST /api/command

文字指令入口。

请求字段：

- `text`（必填）：用户自然语言指令。
- `source`：请求来源，默认 `web`。
- `satellite_id`：卫星节点 ID，可选。
- `room`：当前房间上下文，可选。

示例请求：

```bash
curl -X POST http://localhost:8088/api/command \
  -H "Content-Type: application/json" \
  -d '{
    "text": "打开书房灯",
    "source": "web",
    "satellite_id": "test_phone",
    "room": "study"
  }'
```

响应：

```json
{
  "ok": true,
  "request_id": "req_abc123",
  "reply": "灯已操作，请确认状态。",
  "actions": [
    {
      "tool": "turn_on_light",
      "target": "light.study_main",
      "status": "confirmed",
      "message": "Light 'main' in 'study' is on"
    }
  ],
  "need_confirm": false,
  "error": null
}
```

## 真实 Home Assistant 单灯联调

本阶段只针对一个低风险灯光实体做冒烟测试，不做全屋联调，不接入 STT/TTS/语音。

**真实 HA 控制已验证**：在 Home Assistant 宿主机稳定的情况下，通过 `/ui` 或 `/api/command` 发送“打开书房灯 / 关闭书房灯”，可以成功控制书房主灯，并返回 `confirmed` 状态。此前偶发的 `turn_off` 超时 / HTTP 500 来自 Docker 宿主机不稳定，不是应用代码链路问题。

### 常规使用流程

1. 创建本地 `.env`：

```bash
cp .env.example .env
```

2. 设置 HA 和 LLM：

```bash
HA_BASE_URL=http://你的HA地址:8123
HA_TOKEN=你的HA长期访问令牌
HA_TIMEOUT=15

DEVICES_CONFIG_PATH=config/devices.local.yaml
SCENES_CONFIG_PATH=config/scenes.yaml
POLICY_CONFIG_PATH=config/policy.yaml

LLM_PROVIDER=openai_compatible
LLM_DEFAULT_PROVIDER_ID=openai_compatible
OPENAI_BASE_URL=https://api.deepseek.com
OPENAI_MODEL=deepseek-v4-flash
OPENAI_API_KEY=your_api_key_here
```

3. 创建本地私有设备映射：

```bash
cp config/devices.local.example.yaml config/devices.local.yaml
```

4. 编辑 `config/devices.local.yaml`，把 `light.replace_with_your_real_study_light` 替换成真实书房灯 entity_id。

5. 启动服务：

```bash
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8088
```

6. 打开网页控制面板：

```bash
http://localhost:8088/ui
```

7. 输入指令并发送：

- 打开书房灯
- 关闭书房灯

8. 查看返回的 `reply`、`actions` 和 `raw JSON`：

- `ok: true` 且 `actions[0].status == "confirmed"` 表示执行成功。
- `need_confirm: true` 时不要自动确认。
- `ok: false` 时检查 HA/网络状态，不要当作成功。

### 部署前检查清单

在把服务交给日常使用前，确认以下事项：

- [ ] Home Assistant 宿主机正常运行（CPU/内存/磁盘无异常）。
- [ ] Home Assistant Docker/服务已启动且可访问。
- [ ] 目标灯在 HA 中可手动控制。
- [ ] 本服务 `python3 -m uvicorn app.main:app` 已启动。
- [ ] `curl http://localhost:8088/health` 返回 `{"ok": true}`。
- [ ] 浏览器打开 `http://localhost:8088/ui` 能看到控制面板。
- [ ] `.env` 已正确配置，且**未提交到 git**。
- [ ] `config/devices.local.yaml` 已配置真实 entity_id，且**未提交到 git**。
- [ ] 没有真实 token、API key、家庭设备完整清单被意外加入 git。

如果以上任一项失败，先修复再使用，不要扩大测试范围。

### 排障工具（非日常流程）

如果 `/api/command` 返回失败但怀疑设备实际已动作，可使用以下脚本定位问题。它们默认 dry-run，需要 `--execute` 才会真实调用 HA。

```bash
# 只读状态检查
PYTHONPATH=. python3 scripts/smoke_ha_readonly.py

# 直接调用 HA REST API，不经过 LLM / ToolExecutor
PYTHONPATH=. HA_TIMEOUT=15 python3 scripts/diagnose_single_light_ha.py --action off --execute --poll-seconds 300 --interval 5
PYTHONPATH=. HA_TIMEOUT=15 python3 scripts/diagnose_single_light_ha.py --action on --execute --poll-seconds 300 --interval 5

# 逐步拆解 /api/command 链路
PYTHONPATH=. python3 scripts/diagnose_command_chain.py --text "关闭书房灯" --execute --provider fake
PYTHONPATH=. python3 scripts/diagnose_command_chain.py --text "打开书房灯" --execute --provider configured

# 多次循环压测
PYTHONPATH=. python3 scripts/stress_single_light_command.py --execute --cycles 3
```

### 安全提醒

- 不要公网裸奔。
- 远程访问走 VPN。
- 不要测试门锁、插座、NAS、路由器、安防。
- 如果状态未确认，不要当作成功。
- 如果设备响应较慢，可适当提高 `HA_TIMEOUT`，建议从 15 秒开始。

## 本地运行

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8088
```

## 测试

```bash
python3 -m pytest -q
python3 -m compileall app
```

## 下一步

- 先稳定 Home Assistant 宿主机/网络环境。
- 然后实现 STT / TTS 语音链路。
- 接入手机临时入口。
