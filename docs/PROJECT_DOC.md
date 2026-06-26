# Home AI Voice Hub 项目工程文档

> 由上传的 PDF 转换为 Markdown，便于 OpenCode / Kimi / 代码编辑器读取。

# 1. 项目概述

## 1.1 项目名称

Home AI Voice Hub
家庭 AI 语音中枢系统

## 1.2 项目定位

本项目旨在构建一套可真实控制家庭智能设备的 AI 语音中枢系统。

系统以 Home Assistant 作为智能家居设备控制与状态管理中心，以树莓派作为 AI 中枢服务器，通过手机、树莓派本机麦克风或后续独立语音卫星作为语音入口，实现自然语言控制家庭设备、查询家庭状态、执行场景自动化和语音播报反馈。

本项目不是传统固定指令式语音助手，而是将用户语音指令转换为自然语言文本，由 AI 中枢调用大语言模型进行意图理解，再由中枢安全地调用 Home Assistant 执行真实设备控制，并将执行结果反馈给大语言模型生成自然语言回复，最后由语音节点播报。

## 1.3 当前基础状态

当前已有基础条件：

- Home Assistant 已部署完成；
- Home Assistant 当前运行在飞牛系统中的 Docker 环境；
- Home Assistant 已经可以正常控制现实中的智能家居设备；
- AI 中枢计划部署在树莓派上；
- 语音节点暂未最终确定；
- 初期计划优先使用手机作为临时语音入口；
- 如果手机入口体验不足，则先使用树莓派外接耳机、麦克风、扬声器进行本地闭环测试；
- 后续再根据稳定性和体验选择正式语音卫星硬件。

## 1.4 项目目标

本项目的核心目标是实现：

用户通过自然语音唤醒或语音输入，对家庭中枢发出自然语言指令。系统能够理解指令含义，判断是否需要控制设备、查询状态、执行自动化或仅进行问答，并在真实执行后通过语音返回结果。

典型使用场景：

- “打开书房灯。”
- “我准备睡觉了。”
- “帮我看看家里现在有什么异常。”
- “客厅如果没人就把灯关掉。”
- “我现在要写代码，把书房调成舒服一点。”
- “空调别太冷，调到舒服的温度。”

- “看看 NAS 现在有没有异常。”
- “离家模式打开。”

## 1.5 非目标范围

本项目初期不追求以下内容：

- 不直接魔改小爱同学；
- 不在第一阶段追求全屋远场语音覆盖；
- 不让大模型直接拥有 Home Assistant 管理员权限；
- 不让大模型直接执行任意 Home Assistant 服务；
- 不让大模型直接控制高风险设备；
- 不在树莓派上本地运行大型语言模型；
- 不在初期追求完全离线语音识别和语音合成；
- 不把系统做成开放公网裸奔服务；
- 不把项目一次性做成“全能管家”，先跑通核心闭环。

# 2. 总体架构

## 2.1 架构原则

系统整体采用“语音节点轻量化，中枢集中处理，设备统一由 Home Assistant 执行”的架构。

核心原则：

1. 语音节点只负责听和说，不负责复杂判断；
2. AI 中枢负责语音转文字、调用大模型、权限判断、执行调度和结果返回；
3. Home Assistant 负责设备接入、设备状态和实际控制；
4. 大语言模型只负责理解用户意图和生成结构化工具调用；
5. 大语言模型不能直接访问智能家居设备；
6. 所有真实设备控制必须经过 AI 中枢的权限检查；
7. 所有动作需要记录日志，方便排错和审计；
8. 高风险动作必须二次确认或默认禁止。

## 2.2 总体拓扑

用户语音
↓
语音节点手机 / 树莓派麦克风 / 后续语音卫星
↓
AI 中枢树莓派
↓
大语言模型OpenAI / 其他云端模型 / 后续本地模型
↓
AI 中枢权限判断与工具执行
↓

Home Assistant
飞牛 Docker 环境
↓
真实设备灯光 / 空调 / 插座 / 窗帘 / 传感器 / NAS / 红外设备
↓
执行结果回传
↓
大语言模型生成回复
↓
TTS 语音合成
↓
来源语音节点播报

## 2.3 逻辑分层

系统分为五层：

第一层：语音入口层

负责接收用户语音并播放系统回复。

初期入口：

- 手机；
- 树莓派外接麦克风；
- 树莓派外接扬声器或耳机。

后续入口：

- 独立语音卫星；
- ESP32-S3 语音节点；
- Home Assistant Voice 设备；
- 旧 Android 手机常驻节点；
- 其他麦克风阵列设备。

第二层：AI 中枢层

运行在树莓派上，负责整个系统的核心调度。

主要职责：

- 接收语音节点上传的音频或文本；
- 调用 STT 服务将语音转为文字；
- 维护会话上下文；
- 判断请求来源；
- 调用大语言模型；
- 接收模型返回的结构化工具调用；
- 做权限判断；
- 调用 Home Assistant API；
- 查询执行后状态；

- 把执行结果回传给模型；
- 调用 TTS 服务生成语音；
- 将语音或文本返回给来源节点；
- 记录日志。

第三层：大语言模型层

负责自然语言理解和回复生成。

主要职责：

- 理解用户自然语言；
- 判断用户真实意图；
- 将自然语言转换成结构化工具调用；
- 根据执行结果生成自然语言回复；
- 对无法执行或不安全的请求给出解释。

大语言模型不直接控制设备，只能向 AI 中枢请求调用工具。

第四层：Home Assistant 控制层

运行在飞牛 Docker 中，是当前智能家居控制核心。

主要职责：

- 管理设备实体；
- 维护设备状态；
- 执行服务调用；
- 管理场景；
- 管理自动化；
- 暴露 API 给 AI 中枢调用。

第五层：真实设备层

包括所有已接入 Home Assistant 的现实设备。

可能包括：

- 灯光；
- 插座；
- 空调；
- 窗帘；
- 人体传感器；
- 门窗传感器；
- 温湿度传感器；
- 红外网关；
- NAS 状态；
- 网络设备状态；
- 其他智能家居设备。

# 3. 核心工作流程

## 3.1 基础语音控制流程

用户说：“打开书房灯”
↓
语音节点录音
↓
音频发送给 AI 中枢
↓
AI 中枢 STT 转文字
↓
得到文本：“打开书房灯”
↓
AI 中枢将文本、来源房间、可用设备状态发送给大模型
↓
大模型返回工具调用：
turn_on_light(room="study")
↓
AI 中枢进行权限检查
↓
AI 中枢调用 Home Assistant light.turn_on
↓
AI 中枢查询书房灯状态
↓
确认书房灯已打开
↓
执行结果回传给大模型
↓
大模型生成回复：“书房灯已打开”
↓
AI 中枢 TTS 合成语音
↓
来源语音节点播报

## 3.2 复杂场景控制流程

用户指令：

我准备睡觉了，客厅没人就关灯，卧室留个小夜灯，空调别太冷。

系统处理：

STT 转文字
↓
大模型识别为睡眠场景
↓
模型请求工具调用：

activate_sleep_mode(check_living_room_presence=true,bedroom_night_light=true,ac_comfort=true)
↓
AI 中枢检查权限
↓
查询客厅人体传感器
↓
如果客厅无人，关闭客厅灯
↓
打开卧室小夜灯
↓
空调设定为舒适温度
↓
读取门窗、灯光、空调状态
↓
回传执行结果
↓
大模型生成最终回复
↓
语音播报

最终播报示例：

已进入睡眠模式。客厅无人，灯已关闭；卧室小夜灯已打开；空调已调整到舒适温度。

## 3.3 查询类流程

用户指令：

家里现在有什么异常？

系统处理：

识别为状态查询
↓
AI 中枢调用 get_home_status
↓
查询 Home Assistant 中的关键实体
↓
整理门窗、温湿度、设备在线状态、NAS 状态
↓
返回给大模型
↓
大模型总结自然语言回复

↓
语音播报

## 3.4 高风险动作流程

用户指令：

打开门锁。

系统处理：

识别为高风险动作
↓
AI 中枢检查权限策略
↓
动作被标记为高风险
↓
不直接执行
↓
请求用户二次确认或直接拒绝

回复示例：

打开门锁属于高风险操作，需要你进行二次确认。当前不会直接执行。

# 4. 模块设计

## 4.1 AI Gateway 主服务

AI Gateway 是运行在树莓派上的核心服务。

建议技术栈：

- Python 3.11+；
- FastAPI；
- Uvicorn；
- httpx；
- pydantic；
- SQLite；
- systemd 或 Docker Compose 部署。

主要功能：

- 提供 HTTP API；
- 接收文字请求；

- 接收音频请求；
- 管理会话；
- 调用 STT；
- 调用 LLM；
- 解析工具调用；
- 执行 Home Assistant 控制；
- 调用 TTS；
- 返回文本或音频响应；
- 写入操作日志。

## 4.2 Voice Receiver 模块

负责接收语音节点上传的音频。

职责：

- 接收音频文件；
- 接收音频流；
- 记录来源设备；
- 记录来源房间；
- 生成会话 ID；
- 将音频交给 STT 模块。

初期可以先不做实时流式，使用录音文件上传方式。

接口示例：

POST /api/voice
Content-Type: multipart/form-data

请求字段：

audio: 音频文件
satellite_id: 来源节点 ID
room: 来源房间

## 4.3 Text Command 模块

用于第一阶段测试，不经过语音，直接输入文字控制。

接口示例：

POST /api/command
Content-Type: application/json

请求示例：

{
"text": "打开书房灯",
"source": "web",
"satellite_id": "test_phone",
"room": "study"
}

返回示例：

{
"ok": true,
"reply": "书房灯已打开。",
"actions": [
{
"tool": "turn_on_light",
"target": "light.study",
"result": "success"
}
]
}

## 4.4 STT 模块

STT，即 Speech to Text，负责语音转文字。

初期建议使用云端 STT，优先保证中文识别率和开发速度。

后续可替换为本地方案。

模块接口：

def transcribe_audio(audio_path: str) -> str:
...

输出示例：

打开书房灯

设计要求：

- 支持中文；
- 支持短语音；
- 支持基础错误处理；
- 保存原始识别文本；
- 识别失败时返回明确错误；
- 后续支持多 STT Provider 切换。

## 4.5 LLM Router 模块

负责调用大语言模型。

职责：

- 构建系统提示词；
- 传入用户文本；
- 传入当前房间；
- 传入可用设备列表；
- 传入家庭状态摘要；
- 向模型暴露可用工具；
- 接收模型工具调用；
- 接收模型自然语言回复；
- 限制模型能力边界。

大模型不直接执行动作，只返回工具调用请求。

工具调用示例：

{
"name": "turn_on_light",
"arguments": {
"room": "study"
}
}

## 4.6 Tool Executor 模块

负责执行模型请求的工具调用。

职责：

- 接收工具名称和参数；
- 检查工具是否在白名单中；
- 检查参数是否合法；
- 调用对应执行函数；
- 返回执行结果。

允许的工具示例：

get_home_statusget_room_statusturn_on_lightturn_off_lightset_light_brightnessset_ac_temperatureactivate_scenerun_script

query_nas_statusquery_security_status

禁止直接开放的工具：

call_any_homeassistant_serviceexecute_shellmodify_homeassistant_configunlock_doordelete_filereboot_routershutdown_nas

## 4.7 Policy Engine 权限模块

负责判断动作是否允许执行。

动作分级：

低风险动作

可以直接执行。

示例：

- 开灯；
- 关灯；
- 查询温度；
- 查询门窗状态；
- 查询 NAS 状态；
- 执行普通灯光场景。

中风险动作

需要确认或增加限制。

示例：

- 关闭所有灯；
- 关闭某些插座；
- 空调设定到极端温度；
- 重启非关键设备；
- 启动大功率电器。

高风险动作

默认禁止或必须强认证。

示例：

- 打开门锁；
- 关闭摄像头；
- 关闭安防；
- 删除 NAS 文件；
- 重启路由器；
- 执行 Shell 命令；
- 修改 Home Assistant 配置；
- 暴露内网服务到公网。

权限判断维度：

- 来源设备；
- 来源房间；
- 用户身份；
- 当前时间；
- 当前是否在家；
- 动作风险等级；
- 设备类型；
- 是否远程请求；
- 是否需要二次确认。

## 4.8 Home Assistant Client 模块

负责与 Home Assistant 通信。

建议支持：

- REST API；
- WebSocket API；
- 服务调用；
- 状态查询；
- 场景调用；
- 脚本调用。

配置项：

HA_BASE_URL=http://homeassistant.local:8123
HA_TOKEN=your_long_lived_access_token
HA_TIMEOUT=5

服务调用示例：

POST /api/services/light/turn_on
Authorization: Bearer <token>
Content-Type: application/json

请求体示例：

{
"entity_id": "light.study"
}

状态查询示例：

GET /api/states/light.study
Authorization: Bearer <token>

## 4.9 State Checker 状态校验模块

负责执行后确认设备真实状态。

执行逻辑：

调用 Home Assistant 服务
↓
等待短暂时间
↓
查询目标实体状态
↓
判断状态是否符合预期
↓
返回成功、失败或状态未知

示例：

调用 light.turn_on
等待 0.5 秒查询 light.study如果 state=on，则确认成功否则提示调用成功但状态未变化

这样可以避免“接口调用成功但设备没动”的假完成问题。

## 4.10 TTS 模块

TTS，即 Text to Speech，负责将大模型回复转换为语音。

初期可使用云端 TTS 或系统 TTS。

后续可替换为：

- Home Assistant TTS；
- Piper；
- edge-tts；

- OpenAI TTS；
- 其他本地 TTS。

接口设计：

def synthesize_speech(text: str, voice: str | None = None) -> str:
...

返回：

生成后的音频文件路径

## 4.11 Satellite Sender 模块

负责将回复返回给来源语音节点。

返回形式：

- 文本；
- 音频文件 URL；
- 直接音频流；
- WebSocket 推送；
- MQTT 消息。

初期可以简单返回文本和音频文件路径。

后续可根据语音节点类型适配不同协议。

## 4.12 Audit Logger 日志模块

记录每次请求和执行情况。

建议记录字段：

request_idtimestampsourcesatellite_idroomuser_textstt_textllm_tool_callspolicy_decisionha_actionsha_resultsfinal_reply

errorlatency_ms

日志用途：

- 排查识别错误；
- 排查模型误判；
- 排查设备未执行；
- 追踪高风险动作；
- 优化提示词和工具定义。

# 5. API 设计

## 5.1 文本指令接口

POST /api/command

请求：

{
"text": "打开书房灯",
"source": "web",
"satellite_id": "test_phone",
"room": "study"
}

响应：

{
"ok": true,
"request_id": "req_20260624_001",
"reply": "书房灯已打开。",
"actions": [
{
"tool": "turn_on_light",
"target": "light.study",
"status": "success"
}
],
"need_confirm": false
}

## 5.2 语音指令接口

POST /api/voice

请求：

multipart/form-data
audio=<audio_file>
satellite_id=study_pi
room=study

响应：

{
"ok": true,
"request_id": "req_20260624_002",
"transcript": "打开书房灯",
"reply": "书房灯已打开。",
"audio_url": "/api/audio/reply_req_20260624_002.wav",
"actions": [
{
"tool": "turn_on_light",
"target": "light.study",
"status": "success"
}
]
}

## 5.3 家庭状态查询接口

GET /api/home/status

响应：

{
"ok": true,
"summary": {
"security": "normal",
"temperature": "comfortable",
"lights_on": ["light.study"],
"doors": "closed",
"nas": "normal"
}
}

## 5.4 动作确认接口

POST /api/confirm

请求：

{
"request_id": "req_20260624_003",
"confirm": true
}

响应：

{
"ok": true,
"reply": "已确认，正在执行。",
"actions": []
}

## 5.5 健康检查接口

GET /health

响应：

{
"ok": true,
"service": "home-ai-voice-hub",
"ha": "connected",
"llm": "available",
"stt": "available",
"tts": "available"
}

# 6. 配置设计

## 6.1 环境变量

建议使用 .env 管理配置。

APP_HOST=0.0.0.0
APP_PORT=8088
APP_ENV=development

HA_BASE_URL=http://192.168.x.x:8123
HA_TOKEN=your_home_assistant_token
HA_TIMEOUT=5

LLM_PROVIDER=openai
OPENAI_API_KEY=your_openai_api_key
OPENAI_MODEL=gpt-5.5

STT_PROVIDER=openai
TTS_PROVIDER=openai

DATABASE_URL=sqlite:///data/home_ai_hub.db

LOG_LEVEL=INFO
LOG_DIR=/var/log/home-ai-hub

ALLOW_REMOTE_ACCESS=false
REQUIRE_CONFIRM_FOR_MEDIUM_RISK=true
BLOCK_HIGH_RISK_ACTIONS=true

## 6.2 设备映射配置

建议不要让大模型直接看到所有 Home Assistant 实体 ID，而是维护一份设备映射表。

示例：

rooms:
study:
name: 书房
lights:
main: light.study_main
desk: light.study_desk
sensors:
motion: binary_sensor.study_motion
temperature: sensor.study_temperature

bedroom:
name: 卧室
lights:
main: light.bedroom_main
night: light.bedroom_night
climate:
ac: climate.bedroom_ac

living_room:
name: 客厅
lights:
main: light.living_room_main

sensors:
motion: binary_sensor.living_room_motion

这样用户说“打开书房灯”，模型只需要理解 room=study，真正实体 ID 由中枢映射。

## 6.3 场景配置

建议优先通过 Home Assistant 脚本和场景封装复杂动作。

示例：

scenes:
sleep_mode:
name: 睡眠模式
ha_entity: scene.sleep_mode
risk: low

coding_mode:
name: 写代码模式
ha_entity: scene.coding_mode
risk: low

leave_home:
name: 离家模式
ha_entity: scene.leave_home
risk: medium

scripts:
check_home_status:
name: 检查家庭状态
ha_entity: script.check_home_status
risk: low

## 6.4 权限策略配置

risk_policy:
low:
execute: true
require_confirm: false

medium:
execute: true
require_confirm: true

high:
execute: false
require_confirm: true

sources:

study_pi:
room: study
allowed_rooms:
- study
allow_global_scene: true

phone_local:
room: unknown
allow_remote_query: true
allow_remote_control: false

phone_vpn:
room: remote
allow_remote_query: true
allow_remote_control: true
require_confirm_for_all_control: true

# 7. 部署设计

## 7.1 当前部署环境

Home Assistant：

运行位置：飞牛系统部署方式：Docker状态：已可正常控制设备

AI 中枢：

运行位置：树莓派部署方式：建议 Docker Compose 或 systemd网络：与飞牛 Home Assistant 在同一局域网

## 7.2 推荐目录结构

home-ai-voice-hub/
├── README.md
├── docs/
│ ├── project-design.md
│ ├── api.md
│ ├── deployment.md
│ └── security.md
├── app/
│ ├── main.py
│ ├── config.py
│ ├── api/

│   │  ├── command.py
│   │  ├── voice.py
│   │  ├── health.py
│   │  └── confirm.py
│   ├── core/
│   │  ├── session.py
│   │  ├── policy.py
│   │  ├── logger.py
│   │  └── errors.py
│   ├── llm/
│   │  ├── router.py
│   │  ├── prompts.py
│   │  └── tools.py
│   ├── ha/
│   │  ├── client.py
│   │  ├── mapper.py
│   │  └── state_checker.py
│   ├── voice/
│   │  ├── stt.py
│   │  ├── tts.py
│   │  └── audio.py
│   └── storage/
│     ├── db.py
│     └── models.py
├── config/
│ ├── devices.yaml
│ ├── scenes.yaml
│ └── policy.yaml
├── data/
│ └── .gitkeep
├── logs/
│ └── .gitkeep
├── tests/
│ ├── test_policy.py
│ ├── test_ha_client.py
│ ├── test_tool_executor.py
│ └── test_command_flow.py
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .env.example
└── .gitignore

## 7.3 Docker Compose 示例

services:
home-ai-hub:
build: .
container_name: home-ai-hub
restart: unless-stopped

ports:
- "8088:8088"
env_file:
- .env
volumes:
- ./config:/app/config:ro
- ./data:/app/data
- ./logs:/app/logs
networks:
- home-ai-net

networks:
home-ai-net:
driver: bridge

## 7.4 systemd 部署方式

如果不使用 Docker，也可以使用 systemd。

服务文件示例：

[Unit]
Description=Home AI Voice Hub
After=network-online.target
Wants=network-online.target

[Service]
WorkingDirectory=/opt/home-ai-voice-hub
ExecStart=/opt/home-ai-voice-hub/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8088
Restart=always
RestartSec=5
EnvironmentFile=/opt/home-ai-voice-hub/.env

[Install]
WantedBy=multi-user.target

# 8. 大模型提示词设计

## 8.1 系统提示词原则

大模型的系统提示词必须强调：

- 你不是直接控制设备的执行者；
- 你只能通过工具调用请求中枢执行动作；
- 不允许编造执行结果；
- 必须等待工具返回后再回复；
- 不允许调用未提供的工具；

- 高风险动作必须说明需要确认；
- 如果用户意图不明确，应选择安全行为；
- 如果设备不存在，应明确说明无法执行；
- 回复应该简短、明确、适合语音播报。

## 8.2 系统提示词草案

你是家庭 AI 语音助手，负责理解用户的自然语言指令，并通过工具调用请求家庭中枢执行操作。

你不能直接控制设备。
你不能假装已经完成未执行的操作。
你只能使用系统提供的工具。
你必须根据工具返回结果生成最终回复。
你不能调用未提供的工具。
你不能执行高风险操作，除非工具系统明确允许并完成确认。
如果用户指令不明确，应优先选择安全解释或询问必要信息。
如果用户要求控制设备，应优先转换为结构化工具调用。
如果用户只是普通问答，不需要调用设备工具。
回复应简洁、自然，适合语音播报。

## 8.3 工具定义示例

[
{
"name": "get_room_status",
"description": "查询指定房间的灯光、温度、人体传感器等状态",
"parameters": {
"type": "object",
"properties": {
"room": {
"type": "string",
"description": "房间 ID，例如 study、bedroom、living_room"
}
},
"required": ["room"]
}
},
{
"name": "turn_on_light",
"description": "打开指定房间或指定设备的灯",
"parameters": {
"type": "object",
"properties": {
"room": {
"type": "string"
},
"light": {
"type": "string"
}
},

"required": ["room"]
}
},
{
"name": "activate_scene",
"description": "执行预定义家庭场景",
"parameters": {
"type": "object",
"properties": {
"scene": {
"type": "string",
"enum": ["sleep_mode", "coding_mode", "movie_mode", "leave_home"]
}
},
"required": ["scene"]
}
}
]

# 9. 安全设计

## 9.1 安全目标

本系统会控制现实设备，因此安全设计必须优先于便利性。

安全目标：

- 防止大模型误操作；
- 防止外部网络直接访问控制接口；
- 防止 Token 泄露；
- 防止高风险动作被语音误触发；
- 防止设备状态被错误播报；
- 防止日志泄露隐私；
- 防止任意命令执行；
- 防止 Home Assistant 管理权限暴露给模型。

## 9.2 网络安全

建议：

- AI 中枢默认只监听局域网；
- 不直接开放公网；
- 远程访问优先使用 VPN；
- 如果必须公网访问，必须加 HTTPS、鉴权、限流；
- Home Assistant Token 不写入代码；
- .env 不提交 Git；
- API 请求需要内部 Token；
- 手机远程入口单独限制权限。

## 9.3 模型权限安全

禁止模型直接访问：

- Home Assistant 长期访问令牌；
- 任意服务调用接口；
- Shell；
- 文件系统；
- 路由器管理接口；
- NAS 删除或重启接口。

模型只能调用中枢提供的白名单工具。

## 9.4 语音误触发防护

对以下动作必须谨慎：

- 门锁；
- 摄像头；
- 插座；
- 电热设备；
- 空调极端温度；
- NAS 重启；
- 路由器重启；
- 离家模式；
- 安防模式切换。

建议策略：

- 低风险动作直接执行；
- 中风险动作语音确认；
- 高风险动作禁止语音直接执行；
- 远程请求默认提升风险等级；
- 未知来源请求只允许查询。

## 9.5 日志安全

日志中可能包含：

- 用户原始语音转写；
- 家庭设备状态；
- 房间信息；
- API 调用结果；
- 错误信息。

要求：

- 不记录 API Key；
- 不记录完整 HA Token；
- 日志文件设置权限；
- 日志保留时间可配置；
- 支持手动清理；

- 关键操作单独审计。

# 10. 测试计划

## 10.1 第一阶段测试：文字闭环

目标：

确认 AI 中枢可以通过文字输入控制 HA。

测试项：

输入：“打开书房灯”
预期：调用 HA 打开书房灯，并返回成功。

输入：“关闭书房灯”
预期：调用 HA 关闭书房灯，并返回成功。

输入：“家里现在状态怎么样”
预期：查询 HA 状态并总结回复。

输入：“打开门锁”
预期：不直接执行，提示高风险动作需要确认或禁止。

## 10.2 第二阶段测试：语音闭环

目标：

确认树莓派本机麦克风和扬声器可以完成语音输入与播报。

测试项：

麦克风录音是否正常；
中文 STT 识别是否准确；
识别结果是否传入 AI 中枢；
设备控制是否成功；
执行后状态是否确认；
TTS 是否能播报中文；
回复是否来自正确来源节点。

## 10.3 第三阶段测试：手机入口

目标：

确认手机可以作为临时语音入口。

测试项：

手机能否录音；
手机能否发送文本或音频到树莓派；
树莓派能否返回文字结果；
手机能否播报回复；
局域网访问是否稳定；
锁屏场景是否可用；
远程访问是否受限。

## 10.4 第四阶段测试：多节点

目标：

确认多个语音节点同时存在时，中枢能区分来源。

测试项：

书房节点说“开灯”时，只打开书房灯；
卧室节点说“开灯”时，只打开卧室灯；
客厅节点说“有点暗”时，只调整客厅灯；
未知节点不能执行高风险动作；
同一时间多个请求不会互相污染上下文。

## 10.5 故障测试

测试项：

Home Assistant 不在线；
大模型 API 不可用；
STT 失败；
TTS 失败；
设备实体不存在；
设备调用成功但状态未变化；
网络延迟过高；
语音识别错误；
模型返回非法工具；
模型请求高风险动作。

# 11. 迭代计划

## 11.1 Phase 0：准备阶段

目标：

确认 Home Assistant 设备和场景基础可用。

任务：

- 整理 Home Assistant 实体；
- 给常用设备命名；
- 建立房间映射；
- 建立基础场景；
- 创建 HA Long-Lived Access Token；
- 确认树莓派与飞牛网络互通。

完成标准：

树莓派可以通过 API 查询 HA 状态；
树莓派可以通过 API 控制至少一个灯；
HA 中已有基础场景。

## 11.2 Phase 1：文字版 AI 中枢

目标：

先不接语音，通过文字输入实现 AI 控制设备。

任务：

- 搭建 FastAPI 服务；
- 实现 /api/command ；
- 接入大语言模型；
- 定义工具调用；
- 实现 Home Assistant Client；
- 实现基础权限判断；
- 实现执行后状态校验；
- 实现日志记录。

完成标准：

输入自然语言文字后，系统可以理解并控制 HA；
执行后能返回真实状态；
高风险动作不会直接执行。

## 11.3 Phase 2：树莓派本机语音测试

目标：

使用树莓派接麦克风和扬声器跑通语音闭环。

任务：

- 接入麦克风；
- 实现录音；
- 接入 STT；
- 接入 TTS；
- 实现 /api/voice ；
- 支持音频回复；
- 测试中文识别；
- 测试播报效果。

完成标准：

用户对树莓派说话后，系统可以识别、执行、播报。

## 11.4 Phase 3：手机临时入口

目标：

用手机作为随身语音入口。

任务：

- 实现手机网页入口；
- 支持录音上传；
- 支持文字输入；
- 支持返回播报；
- 局域网访问测试；
- VPN 远程访问测试；
- iPhone 可接入 Siri 快捷指令；
- Android 可尝试 Assist 或网页 PWA。

完成标准：

手机无需进入 HA 软件，也能将语音或文字发给树莓派中枢。

## 11.5 Phase 4：正式语音卫星选型

目标：

选择稳定语音节点替代小爱同学。

候选方案：

- Home Assistant Voice 设备；
- ESP32-S3 语音节点；
- 旧 Android 手机常驻；
- 树莓派 Zero / 普通树莓派语音节点；
- USB 麦克风阵列 + 小音箱。

评估维度：

唤醒稳定性；
中文识别前端效果；
远场拾音能力；
扬声器音质；
延迟；
供电稳定性；
部署难度；
长期维护成本；
多房间扩展能力。

## 11.6 Phase 5：多房间部署

目标：

实现多个语音卫星协同工作。

任务：

- 每个节点分配 satellite_id；
- 每个节点绑定 room；
- 中枢根据来源补充上下文；
- 支持“当前房间”默认控制；
- 支持跨房间指令；
- 支持全屋场景；
- 增加节点在线状态监控。

完成标准：

多个房间都能自然语音控制，并且不会控制错房间。

# 12. 风险与限制

## 12.1 技术风险

语音识别错误

风险：

用户说“关灯”，系统识别成其他内容。

应对：

- 低风险动作允许直接执行；
- 中高风险动作必须确认；

- 日志保留 STT 文本；
- 后续优化唤醒词和麦克风。

模型误判

风险：

大模型理解错用户意图。

应对：

- 工具调用白名单；
- 权限引擎；
- 高风险动作禁止；
- 执行前参数校验；
- 执行后状态确认。

设备状态不一致

风险：

Home Assistant 调用成功，但现实设备没响应。

应对：

- 执行后查询状态；
- 返回“调用成功但状态未变化”；
- 对关键设备做重试；
- 不虚假播报完成。

树莓派性能有限

风险：

树莓派同时运行 STT、TTS、中枢服务时延迟较高。

应对：

- 初期使用云端 STT/TTS；
- 树莓派只做网关；
- 大模型使用云端；
- 本地模型放到后续再评估。

## 12.2 体验风险

手机入口不够自然

风险：

如果每次还要打开网页或 App，体验接近失败。

应对：

- iPhone 使用 Siri 快捷指令；
- Android 尝试默认助手或唤醒词；
- 后续使用独立语音卫星。

远场拾音差

风险：

树莓派普通麦克风无法替代小爱同学。

应对：

- 初期只验证功能；
- 后续购买麦克风阵列或专用语音设备；
- 不在第一阶段纠结远场体验。

播报啰嗦

风险：

大模型回复太长，不适合语音。

应对：

- 系统提示词要求简洁；
- 控制类回复限制长度；
- 查询类回复先总结异常，不朗读全部状态。

# 13. 推荐初期最小可行版本

## 13.1 MVP 目标

实现最小闭环：

手机或网页输入文字
↓
树莓派 AI 中枢
↓
大模型理解
↓
调用 Home Assistant
↓
真实设备执行
↓
返回结果

## 13.2 MVP 功能

必须实现：

- /api/command 文字指令接口；
- 大模型工具调用；
- Home Assistant 状态查询；
- Home Assistant 服务调用；
- 设备映射；
- 基础权限判断；
- 执行后状态校验；
- 日志记录。

暂不实现：

- 唤醒词；
- 多语音卫星；
- 实时语音流；
- 本地大模型；
- 完全离线 STT/TTS；
- 复杂网页 UI。

## 13.3 MVP 测试设备

建议先选最简单的设备：

书房灯：light.study卧室灯：light.bedroom客厅灯：light.living_room
温度传感器：sensor.temperature人体传感器：binary_sensor.motion

先不要拿门锁、插座、NAS 重启这种高风险设备测试。刚开始就给系统接炸弹按钮，是工程界传统自杀艺术。

# 14. 后续扩展方向

## 14.1 接入多模型

可支持：

- OpenAI；
- Claude；
- Gemini；
- 智谱；
- DeepSeek；
- 本地 Ollama。

中枢设计为 Provider 可切换。

## 14.2 本地化语音识别

后续可测试：

- faster-whisper；
- whisper.cpp；
- sherpa-onnx；
- Home Assistant 本地语音管线。

## 14.3 本地化 TTS

后续可测试：

- Piper；
- edge-tts；
- 系统 TTS；
- Home Assistant TTS。

## 14.4 多模态输入

后续可加入：

- 摄像头画面分析；
- 门口画面问答；
- 设备面板截图识别；
- NAS 状态截图分析。

此类能力必须单独做隐私和权限控制。

## 14.5 自动化建议

系统后续可以根据用户习惯提出自动化建议：

你最近连续三天晚上 11 点后都打开睡眠模式，是否要创建定时提醒？

但自动化创建必须人工确认，不能让模型自己偷偷加规则。

# 15. 项目验收标准

## 15.1 基础验收

项目初版完成需满足：

- Home Assistant API 可正常调用；
- 树莓派 AI 中枢稳定运行；
- 文字指令可控制真实设备；
- 执行后可确认设备状态；
- 错误时能返回明确原因；
- 高风险动作不会直接执行；

- 日志可追踪完整流程。

## 15.2 语音验收

语音阶段完成需满足：

- 麦克风可录音；
- 中文 STT 可用；
- 指令可正确进入 AI 中枢；
- TTS 可正常播报；
- 播报来自正确语音节点；
- 常用命令延迟可接受；
- 误识别不会导致危险动作。

## 15.3 多节点验收

多语音卫星阶段完成需满足：

- 每个节点有唯一 ID；
- 每个节点绑定房间；
- 当前房间语义正确；
- 跨房间控制可用；
- 节点离线可检测；
- 多节点请求不会串话；
- 日志可区分来源。

# 16. 总结Home AI Voice Hub 的核心价值不是简单替代小爱同学，而是构建一个真正可控、可扩展、可审计的家庭 AI 语音中枢。

本项目采用 Home Assistant 作为设备控制基础，树莓派作为 AI 中枢，语音节点作为入口，大语言模型作为自然语言理解层。系统通过白名单工具调用、权限策略、执行后状态校验和日志审计，避免大模型直接控制现实设备带来的风险。

初期应优先完成文字控制闭环，再加入树莓派本机语音测试，随后使用手机作为临时入口，最后根据实际体验选择正式语音卫星硬件。

最终目标是实现：

用户自然说话
↓
系统准确理解
↓
安全执行设备控制
↓
真实确认结果

↓
自然语音反馈

这套系统的关键不是让 AI “看起来聪明”，而是让它在现实世界里可靠、可控、不乱来。毕竟控制灯泡和写作文不一样，作文写烂了最多丢人，设备控错了是真的会出事。
