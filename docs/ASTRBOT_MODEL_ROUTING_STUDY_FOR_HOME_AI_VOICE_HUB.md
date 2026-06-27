# AstrBot 多模型 Provider / Router 设计分析与 Home AI Voice Hub 借鉴方案

> **许可证声明（必读）**  
> AstrBot 使用 **AGPL-3.0** 许可证。本文档仅用于分析 AstrBot 的设计思想，**不默认允许将 AstrBot 源码直接复制到 `home-ai-voice-hub` 项目中**。如果你或你的项目希望直接使用 AstrBot 的原始源码片段，必须同时承担 AGPL-3.0 所要求的“衍生作品同样开源”等法律义务。  
> **默认做法**：阅读本文档，理解设计思路，然后在 `home-ai-voice-hub` 中编写原创的轻量实现代码。

---

## 1. 本文目标

本文档是写给 `home-ai-voice-hub` 项目实现线程的工程参考，不是 AstrBot 的修改记录，也不是 `home-ai-voice-hub` 的代码实现。

目标读者：没有读过 AstrBot 源码、但需要在 `home-ai-voice-hub` 中实现“多模型配置 / Provider 抽象 / Model Router / STT / TTS / 图片理解 / fallback”的开发者。

阅读本文后，实现线程应当能够：

1. 明白 AstrBot 是如何组织模型配置和 Provider 抽象的；
2. 知道哪些设计思想可以复刻，哪些代码不要照搬；
3. 设计一套适合树莓派 + Home Assistant 场景的轻量模型路由架构；
4. 按阶段在 `home-ai-voice-hub` 中落地原创代码。

---

## 2. 结论摘要

### 2.1 AstrBot 值得借鉴的设计

1. **配置与实例分离**：`provider_sources`（通用源配置）+ `provider`（具体启用实例）的合并思路，能减少重复配置。
2. **按能力类型抽象 Provider**：`ProviderType` 区分 `CHAT_COMPLETION`、`SPEECH_TO_TEXT`、`TEXT_TO_SPEECH`、`EMBEDDING`、`RERANK`，同类能力共用基类。
3. **装饰器注册表**：`register_provider_adapter` 将类型字符串映射到类，配合 `provider_cls_map` 实现动态加载。
4. **按 ID 选择 + fallback 到首个可用**：通过 `inst_map` 按 `provider_id` 查找，未配置时回到对应类型的第一个实例。
5. **会话级 Provider 切换**：`umo`（会话标识）隔离用户偏好，配合持久化存储保存当前选用模型。
6. **预处理 / 后装饰流水线**：STT 在 `preprocess_stage` 把语音转成文本，TTS 在 `result_decorate` 把文本转成语音。
7. **独立 image caption Provider**：当主 LLM 不支持图片时，先用一个 vision-capable 的 Chat Provider 生成图片描述，再送入主模型。
8. **环境变量引用 API Key**：`key: ["$OPENAI_API_KEY"]` 形式，启动时由 ProviderManager 解析。
9. **Provider 健康测试接口**：每个 Provider 都有 `test()` 方法，`/provider` 命令用它做可达性检查。

### 2.2 不建议照搬的内容

- AstrBot 完整的机器人平台、消息平台适配器（QQ/Telegram/Discord/飞书等）。
- 插件市场、Star 系统、人格（persona）系统、WebChat、群聊上下文（LTM）等。
- 重量级的 dashboard 配置系统、多人会话隔离、平台表情预回复、转发消息折叠等。
- 原始源码实现，尤其是长且平台耦合的 `openai_source.py` 中的兼容处理。
- AGPL 代码直接复制进 `home-ai-voice-hub`。

### 2.3 对 Home AI Voice Hub 最推荐的轻量实现路径

1. 新增一份 `config/ai_models.yaml`，统一声明主模型、快速模型、本地 fallback、STT、TTS、vision caption 与路由策略。
2. 在 `app/ai/providers/base.py` 中定义原创的 `BaseProvider`、能力枚举、元数据；在 `app/ai/providers/` 下分别实现 `ChatProvider`、`STTProvider`、`TTSProvider`、`VisionProvider`（可复用 ChatProvider）。
3. 在 `app/ai/registry.py` 中实现注册表；在 `app/ai/router.py` 中实现按 `task_type` / 输入模态 / 健康状态的轻量路由。
4. 在 `app/ai/pipeline.py` 中编排：音频 → STT → 文本意图 → LLM(tool calls) → ToolExecutor/Policy → 回复文本 → TTS。
5. 模型只负责“理解/生成/转写/合成”，**绝不直接执行 Home Assistant 服务**；执行交给已有的 `app/core/executor.py` + `app/ha/client.py`。

---

## 3. AstrBot 相关文件阅读清单

| 文件路径 | 作用 | 是否建议深度参考 | 是否建议直接复制源码 | 在 Home AI Voice Hub 中对应的新文件或模块 |
|---|---|---|---|---|
| `astrbot/core/config/default.py` | 默认配置：`provider_sources`、`provider`、`provider_settings`、`provider_stt_settings`、`provider_tts_settings`、`fallback_chat_models`、`default_image_caption_provider_id`、`reachability_check` 等字段定义。 | 是 | 否 | `config/ai_models.yaml`、`app/ai/config.py` |
| `docs/zh/dev/astrbot-config.md` | 配置字段中文说明，帮助理解 `default_provider_id`、`provider_id`、`image_caption_provider_id` 等语义。 | 是 | 否 | 无（设计参考） |
| `astrbot/core/provider/entities.py` | `ProviderType`、`ProviderMeta`、`ProviderRequest`、`LLMResponse`、`ToolCallsResult`、`RerankResult`、`TokenUsage`。 | 是 | 否 | `app/ai/providers/base.py` |
| `astrbot/core/provider/provider.py` | 抽象基类：`AbstractProvider`、`Provider`（Chat）、`STTProvider`、`TTSProvider`、`EmbeddingProvider`、`RerankProvider`，定义了各能力的方法接口与 `test()`。 | 是 | 否 | `app/ai/providers/base.py`、`app/ai/providers/chat.py`、`app/ai/providers/stt.py`、`app/ai/providers/tts.py` |
| `astrbot/core/provider/register.py` | `register_provider_adapter` 装饰器、`provider_registry`、`provider_cls_map`、默认配置模板补齐逻辑。 | 是 | 否 | `app/ai/registry.py` |
| `astrbot/core/provider/manager.py` | `ProviderManager`：启动加载、合并 `provider_source`、解析环境变量 key、按类型实例化、`inst_map`、默认选择、`set_provider` / `get_using_provider`、reload。 | 是 | 否 | `app/ai/registry.py`、`app/ai/router.py` |
| `astrbot/core/provider/sources/openai_source.py` | OpenAI/Azure 兼容 Chat Provider，处理多 key 轮询、重试、工具调用、流式、图片/音频内容块、错误降级等。 | 是（仅看思路） | 否 | `app/ai/providers/openai_compatible.py` |
| `astrbot/core/provider/sources/whisper_selfhosted_source.py` | 本地 Whisper STT Provider，展示 `initialize()` 加载模型、`get_text(audio_url)` 接口。 | 是 | 否 | `app/ai/providers/stt.py`、`app/ai/providers/whisper_local.py`（可选） |
| `astrbot/core/provider/sources/edge_tts_source.py` | Edge TTS Provider，展示 `get_audio(text)` 返回本地音频路径。 | 是 | 否 | `app/ai/providers/tts.py`、`app/ai/providers/edge_tts.py`（可选） |
| `astrbot/core/provider/sources/openai_embedding_source.py` | OpenAI Embedding Provider，展示独立能力 Provider 的结构。 | 简要参考 | 否 | 暂不实现（未来需要时再建 `app/ai/providers/embedding.py`） |
| `astrbot/core/provider/sources/ollama_embedding_source.py` | Ollama Embedding Provider，展示本地模型服务的 HTTP 调用方式。 | 简要参考 | 否 | 未来本地模型 Provider 可参考 |
| `astrbot/core/provider/sources/request_retry.py` | 基于 `tenacity` 的请求重试封装。 | 是（思路） | 否 | 可使用标准 `tenacity` 或自研轻量重试 |
| `astrbot/core/provider/modalities.py` | 根据 Provider 配置的 `modalities` 清理上下文，移除不支持的 image/audio/tool 内容块。 | 是 | 否 | 在 Router / Provider 中实现轻量版能力声明 |
| `astrbot/core/astr_main_agent.py` | image caption 逻辑：当主模型不支持图片时，调用 `default_image_caption_provider_id` 生成描述并注入 prompt。 | 是（仅思路） | 否 | `app/ai/pipeline.py` 中的 vision 分支 |
| `astrbot/core/pipeline/preprocess_stage/stage.py` | 流水线预处理：语音消息 `Record` → STT Provider → `Plain` 文本。 | 是 | 否 | `app/ai/pipeline.py` |
| `astrbot/core/pipeline/result_decorate/stage.py` | 结果后处理：LLM 文本 → TTS Provider → `Record` 音频，支持 `trigger_probability`、`dual_output`。 | 是 | 否 | `app/ai/pipeline.py` |
| `astrbot/builtin_stars/builtin_commands/commands/provider.py` | `/provider` 命令：列出 LLM/STT/TTS、做 `test()` 可达性检查、按索引切换 Provider。 | 是 | 否 | 可选内部 API / CLI 查看模型状态 |
| `astrbot/core/star/context.py` | 暴露给外部的 `get_using_provider`、`get_using_tts_provider`、`get_using_stt_provider`、`get_provider_by_id`、`get_all_*_providers`。 | 是 | 否 | `app/ai/router.py` 的公开接口 |

---

## 4. AstrBot 配置结构分析

AstrBot 的模型相关配置主要分布在 `DEFAULT_CONFIG` 的四个顶级键中：

- `provider_sources`
- `provider`
- `provider_settings`
- `provider_stt_settings`
- `provider_tts_settings`
- `provider_ltm_settings`

### 4.1 `provider_sources`

类型：`list[dict]`，用于声明“可复用的模型服务源”。

常见字段：

- `id`：source 唯一标识。
- `type`：适配器类型字符串，例如 `openai_chat_completion`。
- `provider_type`：能力类型，例如 `chat_completion`、`speech_to_text`、`text_to_speech`。
- `provider`：内部品牌标识，例如 `openai`、`ollama`。
- `api_base`、`key`、`timeout`、`proxy`、`custom_headers`、`model`。

作用：当多个具体模型实例共享同一个服务商时，把公共配置（如 `api_base`、`proxy`）抽到 source 里，实例再通过 `provider_source_id` 引用并覆盖。

### 4.2 `provider`

类型：`list[dict]`，真正启用的模型实例列表。

关键字段：

- `id`：实例 ID，用于路由和命令切换。
- `type`：适配器类型，决定加载哪个 Provider 类。
- `provider_type`：能力类型。
- `provider_source_id`：可选，引用 `provider_sources` 中的 source。
- `enable`：是否启用。
- `model`：当前实例使用的模型名。
- `key`：API Key 列表，支持环境变量写法 `$ENV_NAME` 或 `${ENV_NAME}`。
- `api_base`、`timeout`、`proxy`、`custom_headers`、`custom_extra_body`。
- `modalities`：能力列表，例如 `["text", "image", "tool_use"]`，用于上下文清理。

### 4.3 `provider_settings`

LLM（Chat Completion）通用配置：

- `enable`：是否启用 LLM。
- `default_provider_id`：默认 Chat Provider ID。
- `fallback_chat_models`：候选 fallback 模型列表（当前版本主要作为配置占位，实际自动 fallback 多依赖“首个可用实例”）。
- `request_max_retries`：请求重试次数。
- `default_image_caption_provider_id`：默认图片转述 Provider ID。
- `image_caption_prompt`：图片转述提示词模板。
- `provider_pool`：当前未实际使用，仅配置占位。
- `reachability_check`：是否启用 `/provider` 命令中的可达性测试。
- `tool_call_timeout`：工具调用超时。
- `streaming_response`：是否启用流式响应。
- `llm_safety_mode`、`safety_mode_strategy`：安全模式相关。

### 4.4 `provider_stt_settings`

- `enable`：是否启用 STT。
- `provider_id`：默认 STT Provider ID。

### 4.5 `provider_tts_settings`

- `enable`：是否启用 TTS。
- `provider_id`：默认 TTS Provider ID。
- `dual_output`：是否同时输出文本和语音。
- `use_file_service`：是否通过 HTTP 外链返回语音。
- `trigger_probability`：TTS 触发概率（0~1）。

### 4.6 `provider_ltm_settings`

群聊长期记忆相关，包含：

- `image_caption`：是否在群聊中自动图片描述。
- `image_caption_provider_id`：可覆盖默认的图片描述 Provider。

**对 Home AI Voice Hub 的启示**：

- 把“通用源”和“具体实例”分开是一个好设计，但对于单家庭场景，可以简化成一份 `ai_models.yaml`，用 `providers` 列表即可。
- 为不同能力（chat / stt / tts / vision）分别配置 `default_*_provider_id`，并在运行时按任务类型选择。
- `fallback_chat_models` 的思想很重要：为每个任务类型准备一个首选列表 + fallback 列表，而不是只依赖一个默认 ID。
- `key` 支持环境变量，有利于避免把密钥写进仓库。

---

## 5. AstrBot Provider 抽象分析

AstrBot 没有把所有模型塞到一个类里，而是按“能力类型”分层抽象。

### 5.1 `ProviderType`（能力枚举）

```text
CHAT_COMPLETION      → 文本对话 / 工具调用 / 图片理解
SPEECH_TO_TEXT       → 语音转文本
TEXT_TO_SPEECH       → 文本转语音
EMBEDDING            → 文本向量
RERANK               → 重排序
```

每个 Provider 类在注册时声明自己的 `ProviderType`。

### 5.2 `ProviderMeta` / `ProviderMetaData`

- `id`：用户配置的实例 ID。
- `model`：当前选用的模型名。
- `type`：适配器类型名，例如 `openai_chat_completion`。
- `provider_type`：能力类型。
- `desc`：适配器描述。
- `cls_type`：实际类引用。
- `default_config_tmpl`：默认配置模板，WebUI 创建新 Provider 时使用。

### 5.3 `ProviderRequest`

一个 dataclass，承载一次模型请求所需的所有输入：

- `prompt`：用户当前文本。
- `image_urls` / `audio_urls`：多媒体输入路径或 URL。
- `contexts`：OpenAI 格式的历史消息列表。
- `system_prompt`：系统提示词。
- `func_tool`：可用的函数工具集合。
- `tool_calls_result`：上一轮工具调用结果，用于回传。
- `model`：可临时指定模型名，覆盖 Provider 默认模型。

AstrBot 在 `ProviderRequest.assemble_context()` 里把 prompt + image_urls + audio_urls 组装成 OpenAI 多模态消息块。

### 5.4 `Provider`（Chat Provider）

核心方法：

- `text_chat(...)`：非流式对话，返回 `LLMResponse`。
- `text_chat_stream(...)`：流式对话，返回 `AsyncGenerator[LLMResponse, None]`。
- `get_models()`：获取服务端模型列表。
- `get_current_key()` / `set_key()` / `get_keys()`：多 Key 管理。
- `test()`：可达性测试，默认发送一条简单对话验证服务可用。

### 5.5 `STTProvider`

核心方法：

- `get_text(audio_url: str) -> str`：把音频文件路径/URL 转写为文本。
- `test()`：使用样本音频文件测试。

### 5.6 `TTSProvider`

核心方法：

- `get_audio(text: str) -> str`：把文本合成为音频文件路径。
- `support_stream()`：是否支持流式 TTS，默认 `False`。
- `get_audio_stream(...)`：流式实现，默认把文本累积后一次性调用 `get_audio`。
- `test()`：合成一句“hi”并检查文件非空。

### 5.7 `EmbeddingProvider`

核心方法：

- `get_embedding(text)` / `get_embeddings(texts)` / `get_dim()`。
- 还提供了一个批量并发处理辅助方法 `get_embeddings_batch()`。

### 5.8 `RerankProvider`

核心方法：

- `rerank(query, documents, top_n) -> list[RerankResult]`。

### 5.9 `LLMResponse`

Chat Provider 返回的统一结构，包含：

- `role`：`assistant`、`tool`、`err`。
- `completion_text`：文本内容。
- `result_chain`：消息组件链（AstrBot 平台相关，可忽略）。
- `tools_call_args` / `tools_call_name` / `tools_call_ids`：工具调用信息。
- `reasoning_content`：推理内容。
- `raw_completion`：原始响应对象。
- `usage`：`TokenUsage`。

**对 Home AI Voice Hub 的启示**：

- 用枚举区分能力类型，避免把所有任务塞进同一个类。
- 用统一的请求对象（类似 `ProviderRequest`）把文本、图片、音频、工具上下文一起打包。
- 用统一响应对象（类似 `LLMResponse`）把文本、工具调用、token 消耗统一返回。
- Chat Provider 必须同时支持 tool calling 和多模态输入，因为你后续需要图片理解和设备控制工具。

---

## 6. AstrBot Provider 注册与加载机制

### 6.1 `register_provider_adapter` 装饰器

AstrBot 通过装饰器把 Provider 类注册到全局注册表：

```python
@register_provider_adapter("openai_chat_completion", "OpenAI API Chat Completion 提供商适配器")
class ProviderOpenAIOfficial(Provider): ...
```

装饰器内部：

- 检查 `provider_type_name` 是否冲突。
- 补齐默认配置模板中的 `type`、`enable`、`id`。
- 构造 `ProviderMetaData`，存入 `provider_registry` 列表和 `provider_cls_map` 字典。

### 6.2 `provider_cls_map`

键是适配器类型字符串（如 `openai_chat_completion`），值是 `ProviderMetaData`，其中包含 `cls_type`。当 `ProviderManager` 加载配置时，根据 `provider_config["type"]` 从 `provider_cls_map` 找到对应类并实例化。

### 6.3 `dynamic_import_provider`

`ProviderManager.dynamic_import_provider(type)` 是一个硬编码的 `match-case` 映射表，把类型字符串 `import` 到具体模块。这样只有真正用到的 Provider 才会被导入，避免启动时加载全部依赖。

### 6.4 `load_provider` 流程

1. 调用 `get_merged_provider_config(provider_config)` 合并 `provider_source_id` 对应的 source。
2. 对 chat completion 类型调用 `_resolve_env_key_list()` 解析 `key` 中的环境变量。
3. 如果 `enable` 为 `False` 则跳过。
4. 调用 `dynamic_import_provider()` 导入模块。
5. 从 `provider_cls_map` 取出 `ProviderMetaData`。
6. 根据 `provider_type` 实例化到对应列表：`provider_insts`、`stt_provider_insts`、`tts_provider_insts`、`embedding_provider_insts`、`rerank_provider_insts`。
7. 把实例写入 `inst_map[provider_id]`。
8. 如果实例实现了 `initialize()`，则异步初始化。

### 6.5 `get_merged_provider_config`

合并规则：

- `provider_source` 作为基础配置。
- `provider` 实例的配置优先级更高，覆盖 source。
- 最终 `id` 保持为 provider 实例的 `id`。

### 6.6 实例容器

`ProviderManager` 中维护：

- `provider_insts`：Chat Provider 实例列表。
- `stt_provider_insts`：STT Provider 实例列表。
- `tts_provider_insts`：TTS Provider 实例列表。
- `embedding_provider_insts` / `rerank_provider_insts`。
- `inst_map`：按 `provider_id` 索引所有实例。

### 6.7 `get_provider_config_by_id`

按 ID 获取原始配置或合并后配置，用于运行时查看/修改。

**对 Home AI Voice Hub 的启示**：

- 使用装饰器或显式字典把“类型字符串”映射到“实现类”，实现可扩展的 Provider 注册表。
- 启动时按能力类型实例化，并维护 `id -> instance` 映射，方便 Router 查找。
- 环境变量解析应在配置加载阶段完成，避免 Provider 实现里混用 `os.getenv`。
- 对于轻量项目，可以去掉 `provider_sources` 和动态导入的复杂度，直接按 YAML 配置实例化。

---

## 7. AstrBot 模型选择与切换机制

### 7.1 默认模型选择

`ProviderManager.get_using_provider(provider_type, umo)` 的选择逻辑：

1. 如果传了 `umo`（会话 ID），先从会话存储中读取该会话的偏好 Provider ID。
2. 否则读取配置文件中的默认 ID：
   - Chat：`provider_settings.default_provider_id`
   - STT：`provider_stt_settings.provider_id`（需 `enable=True`）
   - TTS：`provider_tts_settings.provider_id`（需 `enable=True`）
3. 如果 ID 找不到或没配置，fallback 到对应类型实例列表的第一个可用实例。
4. 返回对应类型的实例（或 `None`）。

### 7.2 STT / TTS 选择

STT/TTS 有独立的默认配置键和独立实例列表。`preprocess_stage` 和 `result_decorate_stage` 分别调用 `get_using_stt_provider()` / `get_using_tts_provider()` 获取当前实例。

### 7.3 会话级 Provider 切换

`/provider` 命令支持按索引切换 LLM / STT / TTS：

- `/provider 2` → 切换当前会话的 LLM 为第 2 个。
- `/provider tts 1` → 切换当前会话的 TTS。
- `/provider stt 1` → 切换当前会话的 STT。

`ProviderManager.set_provider(provider_id, provider_type, umo)` 会把偏好写入会话存储（`sp.session_put`）或全局存储（`sp.put_async`）。

### 7.4 fallback 行为

- 配置中指定的 ID 不存在时，自动 fallback 到同类型第一个实例。
- `reload()` 时，如果当前默认实例被删除，也会自动选择第一个可用实例。
- `fallback_chat_models` 在配置中存在，但 AstrBot 当前并没有一套“按模型能力自动失败后再遍历 fallback_chat_models”的完整机制；主要还是依赖单 Provider 内部的重试和首个可用实例 fallback。

### 7.5 可达性测试

- 每个 Provider 基类或子类实现 `test()` 方法。
- `reachability_check` 开关默认关闭。
- 当用户执行 `/provider` 命令时，如果开启 `reachability_check`，会并发调用所有 Provider 的 `test()`，在列表中显示 ✅ / ❌。
- 启动时 `ProviderManager.initialize()` **不会**自动执行健康测试。

### 7.6 命令切换模型的流程

1. 用户输入 `/provider tts 2`。
2. 命令处理层从 `context.get_all_tts_providers()` 取出列表，检查索引。
3. 调用 `context.provider_manager.set_provider(id, ProviderType.TEXT_TO_SPEECH, umo=event.unified_msg_origin)`。
4. 把偏好持久化到会话存储。
5. 触发 `_notify_provider_changed` 回调（如果有）。

**对 Home AI Voice Hub 的启示**：

- 你需要的不是“会话内手动切换”，而是“按任务自动路由”。
- 可以借鉴：维护 `id -> instance` 映射、按能力类型分类、默认 ID + fallback 到首个可用。
- 健康测试不要只做命令式，应改为启动时 + 周期性后台检查，并把结果写入 Provider 实例的 `healthy` 标志，供 Router 跳过不可达实例。

---

## 8. 可借鉴设计清单

| 设计 | AstrBot 中的体现 | Home AI Voice Hub 中的落地建议 |
|---|---|---|
| 统一模型配置文件 | `data/cmd_config.json` 中的 `provider*` 配置 | `config/ai_models.yaml` |
| 按 ProviderType 分类 | `ProviderType` 枚举 + 独立基类 | `app/ai/providers/base.py` 中定义 `ProviderType` 与 `BaseProvider` |
| Provider Registry | `register_provider_adapter` + `provider_cls_map` | `app/ai/registry.py` 中定义 `ProviderRegistry` |
| Model Router | `ProviderManager.get_using_provider` + 默认 ID | `app/ai/router.py` 中按 `task_type` 选择 |
| 任务到模型映射 | 默认 LLM / STT / TTS ID | `ai_models.yaml.routing` 中声明 `task_type -> provider_id` |
| fallback 模型列表 | `fallback_chat_models` | `ai_models.yaml.fallback` 中声明备选链 |
| STT/TTS 独立配置 | `provider_stt_settings` / `provider_tts_settings` | `ai_models.yaml.stt_default` / `tts_default` |
| image caption 独立配置 | `default_image_caption_provider_id` | `ai_models.yaml.vision_caption` |
| health check / reachability | `Provider.test()` + `reachability_check` | 启动后台任务周期性调用 `test()`，更新 `healthy` 状态 |
| 环境变量引用 API Key | `key: ["$OPENAI_API_KEY"]` | `api_key: "${OPENAI_API_KEY}"` 在 `app/ai/config.py` 解析 |
| 前端/API 展示 Provider 状态 | `/provider` 命令输出 ✅/❌ | 可选 REST endpoint `/ai/providers/status` |
| 多模态请求对象 | `ProviderRequest` | `app/ai/providers/base.py` 中定义 `ModelRequest` |
| 统一响应对象 | `LLMResponse` | `app/ai/providers/base.py` 中定义 `ModelResponse` |
| 能力声明与上下文清理 | `modalities` + `sanitize_contexts_by_modalities` | Provider 声明 `capabilities`，Router 据此选择 |

---

## 9. 不建议照搬的内容

| 内容 | 原因 |
|---|---|
| AstrBot 完整机器人平台 | 你需要的是家庭语音中枢，不是多平台聊天机器人。 |
| 消息平台适配器（QQ、Telegram、Discord、飞书等） | 与 Home Assistant + 语音入口无关，代码量大且平台耦合。 |
| 插件市场 / Star 系统 | 过度设计，增加安全和维护负担。 |
| 人格 / Persona 系统 | 家庭场景不需要多人格切换。 |
| 群聊 LTM（长期记忆） | 单家庭使用，上下文简单，无需群聊记忆。 |
| 过重的 dashboard 配置系统 | 用 YAML + 可选的简单 Web 配置即可。 |
| 文本转图片（t2i）、转发消息折叠、分段回复 | 语音中枢不需要这些消息平台功能。 |
| `openai_source.py` 中大量平台兼容代码 | 太长太专，应自研轻量 OpenAI 兼容客户端。 |
| AstrBot 原始源码实现 | AGPL 风险，且很多代码与你的场景无关。 |

---

## 10. Home AI Voice Hub 轻量版设计方案

推荐新增如下文件：

```text
config/ai_models.yaml
app/ai/config.py
app/ai/providers/base.py
app/ai/providers/openai_compatible.py
app/ai/providers/ollama.py
app/ai/providers/stt.py
app/ai/providers/tts.py
app/ai/registry.py
app/ai/router.py
app/ai/pipeline.py
tests/test_ai_config.py
tests/test_ai_registry.py
tests/test_ai_router.py
```

### 10.1 各文件职责

- `config/ai_models.yaml`：所有模型服务的唯一配置入口。包含通用源、Provider 实例、默认路由、fallback、健康检查、超时等。
- `app/ai/config.py`：加载 `ai_models.yaml`，解析环境变量，校验 schema，提供 `AIModelsConfig` 对象。
- `app/ai/providers/base.py`：定义能力枚举 `ProviderType`、元数据 `ProviderMeta`、请求/响应数据类 `ModelRequest` / `ModelResponse`、抽象基类 `BaseProvider` / `ChatProvider` / `STTProvider` / `TTSProvider` / `VisionProvider`。
- `app/ai/providers/openai_compatible.py`：基于 `openai`（或 `httpx`）实现的 OpenAI 兼容 Chat Provider，支持 tool calling、图片 URL、重试。
- `app/ai/providers/ollama.py`：本地 Ollama 兼容 Provider，HTTP 调用 `/api/chat`，用于本地 fallback。
- `app/ai/providers/stt.py`：STT 抽象 + 可选的 Whisper/OpenAI Whisper API 实现。
- `app/ai/providers/tts.py`：TTS 抽象 + 可选的 edge-tts/OpenAI TTS 实现。
- `app/ai/registry.py`：Provider 注册表。启动时根据配置实例化所有 Provider，维护 `id -> instance` 映射，按能力分类存储，支持 enable/disable。
- `app/ai/router.py`：Model Router。根据 `task_type`（如 `command_parse`、`chat`、`vision`、`stt`、`tts`、`fallback`）、输入模态、Provider 健康状态选择最合适的 Provider；失败时按 fallback 链切换。
- `app/ai/pipeline.py`：语音/文本入口的完整处理流水线：
  1. 音频输入 → STT → 文本。
  2. 文本 + 可选图片 → Router 选择 Chat Provider。
  3. LLM 生成意图/工具调用。
  4. ToolExecutor / Policy 执行并校验。
  5. StateChecker 确认设备状态。
  6. 生成最终回复文本。
  7. 如需要语音回复 → TTS → 音频输出。

---

## 11. 建议的 ai_models.yaml 示例

下面是一份原创示例，不复制 AstrBot 配置，专为家庭语音中枢场景设计：

```yaml
version: "1.0"

# 通用模型服务源，可被具体实例引用并覆盖
sources:
  openai_cloud:
    provider: openai_compatible
    api_base: "https://api.openai.com/v1"
    timeout: 30
  siliconflow:
    provider: openai_compatible
    api_base: "https://api.siliconflow.cn/v1"
    timeout: 30
  ollama_local:
    provider: ollama
    api_base: "http://localhost:11434"
    timeout: 120

# 具体模型实例
providers:
  # 主大模型：理解复杂自然语言意图
  - id: main_llm
    source_id: openai_cloud
    type: chat
    model: gpt-4o-mini
    api_key: "${OPENAI_API_KEY}"
    enable: true
    capabilities: [text, image, tool_use]

  # 快速辅助模型：简单命令分类 / 关键词提取
  - id: fast_llm
    source_id: siliconflow
    type: chat
    model: Qwen2.5-7B-Instruct
    api_key: "${SILICONFLOW_API_KEY}"
    enable: true
    capabilities: [text, tool_use]

  # 本地备用模型：断网或云端失败时使用
  - id: local_fallback_llm
    source_id: ollama_local
    type: chat
    model: qwen2.5:7b
    enable: true
    capabilities: [text]

  # 图片转述模型
  - id: vision_caption
    source_id: openai_cloud
    type: vision
    model: gpt-4o-mini
    api_key: "${OPENAI_API_KEY}"
    enable: true
    capabilities: [image]

  # 默认 STT
  - id: stt_default
    type: stt
    provider: whisper_api
    model: whisper-1
    api_key: "${OPENAI_API_KEY}"
    api_base: "https://api.openai.com/v1"
    enable: true

  # 默认 TTS
  - id: tts_default
    type: tts
    provider: edge_tts
    voice: "zh-CN-XiaoxiaoNeural"
    enable: true

# 路由策略：task_type -> provider_id 列表，第一个可用者胜出
routing:
  # 简单意图分类走快速模型
  intent_classify:
    providers: [fast_llm, main_llm]
  # 正式命令解析 / 工具调用走主模型
  command_parse:
    providers: [main_llm, fast_llm, local_fallback_llm]
  # 闲聊 / 复杂问答走主模型
  chat:
    providers: [main_llm, fast_llm, local_fallback_llm]
  # 带图片输入走 vision provider
  vision_caption:
    providers: [vision_caption, main_llm]
  # STT / TTS 单独路由
  stt:
    providers: [stt_default]
  tts:
    providers: [tts_default]

# fallback 链：当某个任务类型的首选全部失败时，可整体降级
fallback:
  command_parse:
    providers: [local_fallback_llm]
  chat:
    providers: [local_fallback_llm]

# 健康检查
health_check:
  enable: true
  interval_seconds: 60
  timeout_seconds: 10
  retries: 2

# 通用超时
timeouts:
  chat: 30
  stt: 20
  tts: 20
  vision_caption: 25

# 能力开关
capabilities:
  tool_use: true
  streaming_chat: false
  streaming_tts: false
  voice_reply: true
  dual_output: false
```

### 11.1 关键约定

- `type: chat` 的 Provider 也可能具备 `image` 能力；`type: vision` 专门用于图片转述任务。
- `routing` 中的列表表示优先级，Router 会跳过 `enable=false` 或健康检查失败的 Provider。
- `fallback` 用于“整个任务类型全部失败后”的兜底，不是单次请求内部重试；单次请求内部重试由 Provider 自己负责。
- API Key 使用 `${ENV_NAME}` 形式，由 `app/ai/config.py` 在加载时解析。

---

## 12. 轻量 Provider 抽象伪代码

以下伪代码均为原创，仅展示结构，不可直接复制 AstrBot 源码。

### 12.1 BaseProvider

```python
from abc import ABC, abstractmethod
from enum import Enum
from dataclasses import dataclass, field
from typing import Any

class ProviderType(Enum):
    CHAT = "chat"
    STT = "stt"
    TTS = "tts"
    VISION = "vision"
    EMBEDDING = "embedding"

@dataclass
class ProviderMeta:
    id: str
    type: ProviderType
    adapter_type: str
    model: str | None = None
    capabilities: list[str] = field(default_factory=list)
    healthy: bool = True
    last_error: str | None = None

@dataclass
class ModelRequest:
    prompt: str | None = None
    image_urls: list[str] = field(default_factory=list)
    audio_urls: list[str] = field(default_factory=list)
    contexts: list[dict] = field(default_factory=list)
    system_prompt: str = ""
    tools: list[dict] = field(default_factory=list)
    tool_results: list[dict] = field(default_factory=list)
    model: str | None = None

@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict

@dataclass
class ModelResponse:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: dict = field(default_factory=dict)
    error: str | None = None

class BaseProvider(ABC):
    def __init__(self, config: dict):
        self.config = config
        self.meta = ProviderMeta(
            id=config["id"],
            type=ProviderType(config["type"]),
            adapter_type=config.get("adapter_type", config["type"]),
            model=config.get("model"),
            capabilities=config.get("capabilities", ["text"]),
        )

    async def initialize(self) -> None:
        """可选的异步初始化，例如加载本地模型。"""
        pass

    async def terminate(self) -> None:
        """可选的资源释放。"""
        pass

    @abstractmethod
    async def test(self) -> None:
        """健康检查：失败时抛出异常。"""
        raise NotImplementedError

    def supports(self, capability: str) -> bool:
        return capability in self.meta.capabilities
```

### 12.2 ChatProvider

```python
class ChatProvider(BaseProvider):
    async def chat(self, request: ModelRequest) -> ModelResponse:
        """非流式对话，返回文本或工具调用。"""
        raise NotImplementedError

    async def chat_stream(self, request: ModelRequest):
        """流式对话，按需实现；初期可不实现。"""
        raise NotImplementedError

    async def test(self) -> None:
        resp = await self.chat(ModelRequest(prompt="reply 'pong' only"))
        if resp.error:
            raise RuntimeError(resp.error)
```

### 12.3 STTProvider

```python
class STTProvider(BaseProvider):
    async def transcribe(self, audio_path: str) -> str:
        """把本地音频文件路径转写为文本。"""
        raise NotImplementedError

    async def test(self) -> None:
        sample = "tests/data/stt_sample.wav"
        text = await self.transcribe(sample)
        if not text:
            raise RuntimeError("STT test returned empty text")
```

### 12.4 TTSProvider

```python
class TTSProvider(BaseProvider):
    async def synthesize(self, text: str) -> str:
        """把文本合成为音频，返回本地文件路径。"""
        raise NotImplementedError

    async def test(self) -> None:
        path = await self.synthesize("你好")
        if not path or not os.path.exists(path) or os.path.getsize(path) == 0:
            raise RuntimeError("TTS test failed")
```

### 12.5 VisionProvider

```python
class VisionProvider(ChatProvider):
    """图片转述可复用 ChatProvider，但在 Router 中作为独立任务类型处理。"""

    async def caption(self, image_urls: list[str], prompt: str | None = None) -> str:
        request = ModelRequest(
            prompt=prompt or "请用中文描述这张图片。",
            image_urls=image_urls,
        )
        resp = await self.chat(request)
        return resp.text
```

### 12.6 ProviderRegistry

```python
class ProviderRegistry:
    def __init__(self):
        self.adapters: dict[str, type[BaseProvider]] = {}
        self.instances: dict[str, BaseProvider] = {}
        self.by_type: dict[ProviderType, list[BaseProvider]] = {
            t: [] for t in ProviderType
        }

    def register_adapter(self, adapter_type: str, cls: type[BaseProvider]):
        if adapter_type in self.adapters:
            raise ValueError(f"adapter {adapter_type} already registered")
        self.adapters[adapter_type] = cls

    async def load_from_config(self, cfg: AIModelsConfig):
        for prov_cfg in cfg.providers:
            if not prov_cfg.get("enable", True):
                continue
            adapter_type = prov_cfg.get("adapter_type") or prov_cfg["type"]
            cls = self.adapters.get(adapter_type)
            if cls is None:
                raise ValueError(f"unknown adapter type: {adapter_type}")
            inst = cls(prov_cfg)
            await inst.initialize()
            self.instances[inst.meta.id] = inst
            self.by_type[inst.meta.type].append(inst)

    def get(self, provider_id: str) -> BaseProvider | None:
        return self.instances.get(provider_id)

    def list_by_type(self, provider_type: ProviderType) -> list[BaseProvider]:
        return self.by_type.get(provider_type, [])
```

### 12.7 ModelRouter

```python
class ModelRouter:
    def __init__(self, registry: ProviderRegistry, routing_cfg: dict, fallback_cfg: dict):
        self.registry = registry
        self.routing = routing_cfg
        self.fallback = fallback_cfg

    def _resolve(self, candidates: list[str]) -> BaseProvider | None:
        for pid in candidates:
            prov = self.registry.get(pid)
            if prov and prov.meta.healthy:
                return prov
        return None

    async def route(self, task_type: str, request: ModelRequest | None = None) -> BaseProvider:
        cfg = self.routing.get(task_type)
        if not cfg:
            raise ValueError(f"no routing config for task_type={task_type}")

        prov = self._resolve(cfg["providers"])
        if prov:
            return prov

        # 任务级 fallback
        fb_cfg = self.fallback.get(task_type)
        if fb_cfg:
            prov = self._resolve(fb_cfg["providers"])
            if prov:
                return prov

        # 兜底：同类型第一个健康实例
        ptype = self._task_to_provider_type(task_type)
        candidates = [p for p in self.registry.list_by_type(ptype) if p.meta.healthy]
        if candidates:
            return candidates[0]

        raise RuntimeError(f"no healthy provider available for task_type={task_type}")

    def _task_to_provider_type(self, task_type: str) -> ProviderType:
        mapping = {
            "intent_classify": ProviderType.CHAT,
            "command_parse": ProviderType.CHAT,
            "chat": ProviderType.CHAT,
            "vision_caption": ProviderType.VISION,
            "stt": ProviderType.STT,
            "tts": ProviderType.TTS,
        }
        return mapping.get(task_type, ProviderType.CHAT)
```

---

## 13. 与现有 Home AI Voice Hub 模块的衔接方式

### 13.1 模块职责边界

| 模块 | 职责 | 不做什么 |
|---|---|---|
| `app/ai/router.py` | 根据任务类型选择模型 | 不直接执行 Home Assistant 服务 |
| `app/ai/pipeline.py` | 编排语音/文本 → 模型 → 工具 → 回复 → 语音 | 不做权限判断（交给 Policy） |
| `app/core/policy.py` | 判断工具调用是否被允许、是否需要二次确认 | 不调用模型 |
| `app/core/executor.py` | 在 Policy 通过后执行工具 | 不直接调用 Home Assistant HTTP |
| `app/ha/client.py` | 封装 Home Assistant REST API | 不做策略判断 |
| `app/ha/mapper.py` | 把自然语言实体映射到 HA entity_id | 不执行 |
| `app/ha/state_checker.py` | 工具执行后确认设备状态变化 | 不触发工具 |

### 13.2 推荐调用链

```text
[语音输入] → app/ai/pipeline.py
                ↓
        STT Provider (route task_type=stt)
                ↓
        文本意图 + 可选图片
                ↓
        ModelRouter.route("intent_classify")
                ↓
        快速模型判断：是否设备控制指令
                ↓
        若是 → ModelRouter.route("command_parse")
                ↓
        ChatProvider.chat(tools=home_assistant_tools)
                ↓
        模型返回 tool_calls（仅意图/参数，不执行）
                ↓
        app/core/policy.py 检查白名单/权限/参数
                ↓
        高风险 → 二次确认 / 默认禁止
                ↓
        app/core/executor.py 调用 app/ha/client.py
                ↓
        app/ha/state_checker.py 确认状态变化
                ↓
        生成最终回复文本
                ↓
        若启用语音回复 → TTS Provider (route task_type=tts)
                ↓
        [语音输出]
```

### 13.3 关键安全原则

1. **LLM 不直接执行 Home Assistant**：LLM 只能输出意图、参数或 tool_call 请求。
2. **所有真实设备控制必须经过 `app/core/policy.py`**：白名单、权限策略、参数校验、高风险二次确认。
3. **`app/core/executor.py` 是唯一真正触发 `app/ha/client.py` 的地方**。
4. **模型自动选择不能替代权限系统**：Router 只解决“用哪个模型”，不解决“能不能做”。
5. **本地 fallback 模型只用于低安全敏感任务**（如闲聊），控制类任务在云端失败时应优雅降级为文本提示，而不是绕过 Policy。

---

## 14. 推荐实施阶段

### Phase 2A：配置与 Provider 抽象

目标：定义配置格式和基础抽象，能加载并校验。

新增文件：

- `config/ai_models.yaml`
- `app/ai/config.py`
- `app/ai/providers/base.py`

任务：

1. 设计并实现 `ai_models.yaml` schema（参考第 11 节示例）。
2. 在 `app/ai/config.py` 中用 `pydantic` 或 `dataclass` 加载配置，解析 `${ENV}`。
3. 在 `app/ai/providers/base.py` 中定义 `ProviderType`、`ProviderMeta`、`ModelRequest`、`ModelResponse`、`BaseProvider`。

测试：

- `tests/test_ai_config.py`：测试配置加载、环境变量解析、非法配置报错。

### Phase 2B：Provider Registry

目标：启动时加载模型，按 id 管理，支持 enable/disable 和健康检查。

新增文件：

- `app/ai/registry.py`

任务：

1. 实现 `ProviderRegistry.register_adapter()`。
2. 实现 `load_from_config()`，合并 source、实例化、调用 `initialize()`。
3. 实现 `get()`、`list_by_type()`。
4. 实现后台健康检查任务：周期性调用每个 Provider 的 `test()`，更新 `meta.healthy` 和 `meta.last_error`。

测试：

- `tests/test_ai_registry.py`：测试注册、加载、按类型查找、enable/disable、mock 健康检查状态切换。

### Phase 2C：Model Router

目标：按任务类型选择模型，支持 fallback。

新增文件：

- `app/ai/router.py`

任务：

1. 实现 `ModelRouter.route(task_type, request)`。
2. 根据 `routing` 配置按优先级选择健康 Provider。
3. 实现任务级 fallback 和同类型首个健康实例兜底。
4. 支持按输入模态过滤：例如带图片的任务必须选具备 `image` 能力的 Provider。

测试：

- `tests/test_ai_router.py`：测试不同 task_type 的路由结果、 Provider 不健康时跳过、fallback 链、图片任务必须选 vision-capable。

### Phase 2D：OpenAI-compatible Provider

目标：实现云端 LLM，支持工具调用。

新增文件：

- `app/ai/providers/openai_compatible.py`

任务：

1. 继承 `ChatProvider`。
2. 用 `openai.AsyncOpenAI` 或 `httpx` 发送 `/chat/completions`。
3. 把 `ModelRequest` 转换为 OpenAI 格式消息，处理 `image_urls`、`tools`、`tool_results`。
4. 解析响应，填充 `ModelResponse.text` 和 `ModelResponse.tool_calls`。
5. 使用 `tenacity` 实现请求重试。

测试：

- 用 `respx`/`pytest-httpx`/`responses` mock OpenAI API，测试普通回复、工具调用、图片输入、错误重试。

### Phase 2E：Voice Pipeline

目标：把 STT → LLM → Tool → TTS 串起来。

新增文件：

- `app/ai/pipeline.py`
- `app/ai/providers/stt.py`（+ 可选 Whisper API 实现）
- `app/ai/providers/tts.py`（+ 可选 edge-tts 实现）

任务：

1. 实现 `STTProvider` 和 `TTSProvider` 抽象。
2. 实现一个最小 Whisper API STT 和一个最小 edge-tts TTS。
3. 在 `pipeline.py` 中实现：
   - `process_voice(audio_path)`：STT → command text。
   - `process_text(text, image_urls=None)`：调用 Router → Chat → 返回 tool_calls 或回复。
   - `execute_and_reply(tool_calls)`：交给 Executor/Policy/HA Client，确认状态后生成回复。
   - `speak(text)`：TTS 输出音频路径。
4. 暂时不做复杂流式语音。

测试：

- 用 mock Provider 测试完整 pipeline，确保不破坏现有 `app/ha/client.py`、`app/core/policy.py`、`app/core/executor.py` 的调用约定。

---

## 15. 给实现线程的最终提示词

你可以直接把下面这段文字复制给负责 `home-ai-voice-hub` 实现的线程：

```text
你正在真正的 home-ai-voice-hub 项目目录中工作。

请先阅读根目录下的《ASTRBOT_MODEL_ROUTING_STUDY_FOR_HOME_AI_VOICE_HUB.md》。

任务目标：
在 home-ai-voice-hub 中实现一套轻量版多模型 Provider / Router 架构，
使系统能根据任务类型自动选择主大模型、快速辅助模型、STT、TTS、图片转述模型和本地备用模型。

约束：
1. 不要读取 AstrBot 原仓库。
2. 不要复制 AstrBot 源码。
3. 只能参考本文档中的设计思想，编写原创代码。
4. 不要破坏已有的 app/ha/client.py、app/ha/mapper.py、app/ha/state_checker.py、app/core/policy.py、app/core/executor.py。
5. LLM 只负责理解与生成 tool_calls，绝不能直接执行 Home Assistant 服务；真实执行必须经 policy.py 和 executor.py。

实施顺序：
1. Phase 2A：config/ai_models.yaml + app/ai/config.py + app/ai/providers/base.py，跑通 tests/test_ai_config.py。
2. Phase 2B：app/ai/registry.py，跑通 tests/test_ai_registry.py。
3. Phase 2C：app/ai/router.py，跑通 tests/test_ai_router.py。
4. Phase 2D：app/ai/providers/openai_compatible.py，用 mock HTTP 测试普通回复与 tool calling。
5. Phase 2E：app/ai/providers/stt.py + tts.py + app/ai/pipeline.py，跑通 STT → LLM → 工具 → 回复 → TTS 的集成测试。

代码质量要求：
- 使用 Python 3.11+ 类型注解。
- 使用 async/await。
- 每新增一个模块必须配套单元测试。
- 使用项目已有的 ruff / pytest 命令跑测试，全部通过后再进入下一阶段。
- 保持简洁，不要引入 AstrBot 的插件市场、人格系统、消息平台适配器等无关功能。

完成后输出：
- 新增/修改的文件清单
- 每个阶段对应的测试命令与结果
- 与现有 HA Client / Policy / Executor 的调用约定说明
- 已知限制或待办事项
```

---

## 16. 风险与边界

### 16.1 AGPL 许可证风险

- AstrBot 的源码受 AGPL-3.0 保护。
- 即使只复制少量源码到 `home-ai-voice-hub`，也可能触发 AGPL 的“衍生作品需开源”义务。
- **默认策略**：只借鉴设计思想，编写原创实现。
- 如果确实需要复用 AstrBot 的某个独立工具函数，必须单独评估许可证义务，并在项目文档中明确说明。

### 16.2 树莓派性能边界

- 树莓派不适合本地运行大语言模型。
- 本地 fallback 模型应选用 7B 以下、量化后的模型（如 `qwen2.5:7b` 或 `phi4-mini`），并仅在云端不可用时用于低敏感任务。
- STT/TTS 也优先走云端或局域网服务；本地 Whisper tiny/base 可备选，但延迟和准确率会下降。

### 16.3 云端模型不可用时的 fallback

- Router 应维护 Provider 健康状态，自动跳过不可达实例。
- 主模型失败时，可降级到快速模型或本地模型用于“文本回复”。
- **控制类任务**在云端失败后不应自动由本地模型绕过 Policy 执行；应返回“当前无法控制设备，请稍后重试”。

### 16.4 STT/TTS 失败时如何降级

- STT 失败：返回文本提示“没有听清，请再说一遍”，并可选择播放一段预录提示音。
- TTS 失败：保留文本回复输出，避免阻塞整个交互。

### 16.5 模型自动选择不能替代权限系统

- Router 选出的模型只影响“由谁理解/生成”，不影响“能不能做”。
- 任何设备控制都必须经过 `app/core/policy.py` 的白名单与策略校验。
- 高风险动作（如开锁、关闭安防、大功率电器）必须二次确认或默认禁止。

### 16.6 不要让模型直接控制设备

- LLM 输出 tool_call 后，必须经由 `ToolExecutor` 在 Policy 允许范围内执行。
- 禁止把 Home Assistant 的 `Authorization: Bearer` token 或管理接口直接交给 LLM。

### 16.7 不要一次性做成全能机器人平台

- 当前目标是“家庭 AI 语音中枢”，不是通用聊天机器人。
- 先做好：语音输入 → 意图理解 → 安全执行 → 语音回复。
- 非核心功能（如长记忆、多平台适配、插件市场、图片生成）应留到后续明确需求再扩展。

---

**文档结束**
