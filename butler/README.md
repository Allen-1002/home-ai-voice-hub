# 书房管家（Butler）

一个能聊天、记得你、能用自然语言控制 Home Assistant 的语音管家。

现在是 **Mac 原型**：用 Mac 的麦克风和扬声器，在浏览器里和管家实时语音对话。以后把同一个网关搬到 NAS 上，再接 ESP32-S3 做书房的常驻语音终端。

```
浏览器（麦克风 / 扬声器，自带回声消除）
      │  WebSocket：PCM16 24kHz 音频 + JSON 事件
      ▼
管家网关（本目录，Python）
  ├─ 实时会话：桥接 OpenAI Realtime（gpt-realtime-2.1），语音进、语音出、可打断
  ├─ 工具：查设备 / 控设备 / 确认 / 记忆 / 时间
  ├─ 安全策略：拉黑门锁等设备、窗帘和离家模式先口头确认、空调温度范围
  └─ 记忆：SQLite 保存偏好、对话记录和每次对话的摘要
      │  REST + 长期访问令牌
      ▼
Home Assistant
```

## 在 Mac 上运行

**最简单的方式：** 在访达里双击 `启动管家.command`。第一次会打开 `config.env` 让你填 key，填好保存后回到终端窗口按回车，它会自动安装依赖、检查连接、启动管家并打开浏览器。下面是手动步骤。

### 1. 准备

- Python 3.11 或更新（`python3 --version` 查看；没有就 `brew install python@3.12`）
- OpenAI API key（需要能访问 OpenAI 的网络）
- Home Assistant 长期访问令牌：HA 左下角点头像 → **安全** → **长期访问令牌** → 创建
- 建议在 HA 里给设备分好**区域**（设置 → 区域），比如把书房的灯和空调放进“书房”，管家会按区域理解“把灯关了”

### 2. 安装

```bash
git clone https://github.com/Allen-1002/home-ai-voice-hub.git
cd home-ai-voice-hub/butler
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
cp config.example.yaml config.yaml
```

编辑 `.env`，至少填写 `OPENAI_API_KEY`、`HA_URL`（例如 `http://192.168.1.10:8123`）、`HA_TOKEN`。

### 3. 检查连接

```bash
python -m butler check
```

会显示 HA 是否连通，以及管家能看到哪些设备。看到不想让它碰的设备，就写进 `config.yaml` 的 `exclude_entities`。

### 4. 启动

```bash
python -m butler
```

用 **Chrome 或 Safari** 打开 <http://127.0.0.1:8765>，点中间的圆球，允许麦克风，直接说话就行。

- 随时可以打断它
- 下面的输入框可以打字
- “管家记住的事”里能看到它记住的偏好和最近对话摘要
- 90 秒没人说话会自动休眠（`.env` 里的 `IDLE_TIMEOUT_S`），省钱

可以这样试：

- “你好，现在几点了？”
- “把书房灯打开，调到 40%”
- “有点热” → 它会去调空调
- “记住，我写代码的时候喜欢暖光”
- “打开离家模式” → 需要你口头确认（先在 `config.yaml` 的 `confirm_scenes` 里加上这个场景）

## 常见问题

**外放时它被自己的声音打断。** 浏览器自带回声消除，大多数情况够用。还不行就勾选页面上的“管家说话时关闭麦克风”，或者戴耳机。

**费用。** 实时语音按音频 token 计费，比文字模型贵得多。想省钱可以把 `.env` 里的 `REALTIME_MODEL` 换成 mini 版本，或者把休眠时间调短。

**数据存在哪。** 只存在本机的 `data/butler.db`。`.env`、`config.yaml`、`data/` 都已被 git 忽略。

**能让手机或别的电脑访问吗。** 默认只监听本机（`HOST=127.0.0.1`）。浏览器只在 `localhost` 或 HTTPS 下允许使用麦克风，所以从别的设备访问需要配 HTTPS，后面接 ESP32 时再处理。

## 安全规则（config.yaml）

| 配置 | 作用 |
|---|---|
| `ha.include_domains` | 管家能看到哪些类型的设备 |
| `ha.include_entities` | 非空时只允许列出的设备 |
| `ha.exclude_entities` | 永远隐藏的设备 |
| `policy.blocked_domains` | 直接拒绝的类型，默认门锁、安防、摄像头 |
| `policy.confirm_domains` / `confirm_entities` / `confirm_scenes` | 执行前必须口头确认 |
| `policy.climate` | 空调温度超出范围需要确认 |

每类设备允许的动作写死在 `butler/policy.py` 的 `ALLOWED_ACTIONS` 里，模型没法调用任意 HA 服务。

## 开发

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

代码结构：

| 文件 | 作用 |
|---|---|
| `butler/realtime.py` | 一次语音会话：客户端 ↔ OpenAI Realtime，工具调用、打断、断线重连 |
| `butler/tools.py` | 给模型用的工具定义和执行 |
| `butler/policy.py` | 安全策略和确认流程 |
| `butler/ha.py` | HA REST 客户端，设备和区域发现 |
| `butler/memory.py` / `summarizer.py` | 长期记忆和对话摘要 |
| `butler/prompts.py` | 管家人设和提示词 |
| `butler/server.py` | FastAPI 网关，`/ws` 语音接口 |
| `butler/web/` | 浏览器客户端 |

## 后续计划

1. 接 ESP32-S3（刷小智固件，网关实现小智的 WebSocket 协议），实现语音唤醒
2. 加通义 Qwen-Audio Realtime 作为备用模型
3. HA 事件触发的主动提醒
4. 网关部署到 NAS 的 Docker
