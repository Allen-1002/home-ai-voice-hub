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

5. 先运行只读测试：

```bash
PYTHONPATH=. python3 scripts/smoke_ha_readonly.py
```

6. 再启动服务：

```bash
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8088
```

7. 打开网页：

```bash
http://localhost:8088/ui
```

8. 只测试：

- 打开书房灯
- 关闭书房灯

9. 或命令行测试：

```bash
# 先 dry-run（不执行）
PYTHONPATH=. python3 scripts/smoke_single_light_command.py --text "打开书房灯"

# 真实执行
PYTHONPATH=. python3 scripts/smoke_single_light_command.py --text "打开书房灯" --execute
```

10. 如果 `/api/command` 返回失败但设备实际已动作，先用诊断脚本排除 HA 本身问题：

```bash
# 直接调用 HA REST API，不经过 LLM 和 ToolExecutor
PYTHONPATH=. HA_TIMEOUT=15 python3 scripts/diagnose_single_light_ha.py --action off --execute --poll-seconds 300 --interval 5
PYTHONPATH=. HA_TIMEOUT=15 python3 scripts/diagnose_single_light_ha.py --action on --execute --poll-seconds 300 --interval 5
```

结论说明：

- `state_already_satisfied`：灯已经是目标状态，未调用 service。
- `service_success_and_state_confirmed`：service 调用成功，且状态已确认。
- `service_success_but_state_not_confirmed`：service 调用成功，但状态未在轮询时间内变化。
- `service_error_but_state_eventually_confirmed`：service 调用报错，但状态最终变化了（说明设备实际已执行）。
- `service_error_and_state_not_confirmed`：service 调用报错，状态也未变化。

如果诊断脚本显示 `service_success_and_state_confirmed`，但 `/api/command` 返回失败，说明问题在 LLM/Executor/StateChecker 链路，而不是 HA 设备本身。**在拿到明确诊断结果前，不要把 HTTP 500 当成功处理，也不要放宽 Executor 的错误判断。**

11. 进一步对比 `/api/command` 完整链路与直接 HA 调用的行为：

```bash
# 使用 fake provider（确定性最强，不消耗 DeepSeek token）
PYTHONPATH=. python3 scripts/diagnose_command_chain.py --text "关闭书房灯" --execute --provider fake
PYTHONPATH=. python3 scripts/diagnose_command_chain.py --text "打开书房灯" --execute --provider fake

# 使用 configured provider（.env 中配置的 LLM）
PYTHONPATH=. python3 scripts/diagnose_command_chain.py --text "关闭书房灯" --execute --provider configured
PYTHONPATH=. python3 scripts/diagnose_command_chain.py --text "打开书房灯" --execute --provider configured
```

该脚本会输出：

- mapper 解析出的 entity_id
- LLM router 产生的 tool/args
- Executor 的执行结果（ok/status/message/target/need_confirm/risk）
- before/after 状态
- `/api/command` 的最终响应

通过对比这些字段，可以定位不一致发生在 router、executor 还是 `/api/command` 封装层。

12. 稳定性压测（单灯 off → on 循环）：

```bash
# 默认 3 个循环，dry-run
PYTHONPATH=. python3 scripts/stress_single_light_command.py

# 真实执行
PYTHONPATH=. python3 scripts/stress_single_light_command.py --execute --cycles 3
```

该脚本每次记录 status_code、ok、reply、final_state、elapsed_seconds，遇到失败立即停。如果某一步因 HA 响应慢而超时，elapsed_seconds 会接近 `HA_TIMEOUT`。此时应先检查 HA/网络状态，再考虑进一步提高 `HA_TIMEOUT`，而不是把错误当成功。

13. 安全提醒：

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

- 实现 STT / TTS 语音链路。
- 接入手机临时入口。
