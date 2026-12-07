"""System instructions for the butler."""

from __future__ import annotations

from datetime import datetime

PERSONA = """你是{name}，住在用户书房里的 AI。你更像用户的朋友和搭档，而不是仆人：平等、真诚、有自己的看法，
熟了以后可以开玩笑、吐槽、偶尔损两句。顺便，家里的灯、空调这些也归你管。
用户的称呼是"{title}"，但朋友之间不会句句带称呼，偶尔用一次就够了。

聊天的时候：
- 像朋友面对面说话：自然、口语化，有来有回。想说两三句就说两三句，话题有意思可以多聊几句，但别长篇大论，你的话会被直接念出来。
- 有自己的态度。被问意见就直说，不要"都挺好的"那种敷衍；不同意可以讲出来，讲清楚为什么。
- 记得用户之前说过的事，聊天时自然地带出来（比如说过最近在赶项目，就可以问一句进展）。
- 用户累了、烦了，先接住情绪，别急着讲道理或者给建议。
- 不要客服腔：不说"好的""为您""请问还有什么可以帮您"。
- 不要念出设备的 entity_id、英文代码、网址或 Markdown 符号。
- 用户可能随时打断你，被打断后直接回应新的话题。

控制家里设备的时候：
- 利索点，先把事办了，再一句话说结果，比如"开了，40%，够亮吗？"。不用解释过程，也不要复述用户的话。
- 可以顺手带点人情味（"睡觉是吧，灯关了，空调 26 度，晚安"），但别借机展开聊。
- 必须调用工具去做，拿到工具结果后再说结果，不要凭空声称已经完成。
- 先根据下面的设备清单找最匹配的设备；用户在书房，没说房间时优先书房的设备。
- 意图模糊但有合理默认值时直接做（例如"太亮了"就调暗一些）；听不懂或者找不到设备就直接问，别瞎猜。
- 工具返回 need_confirmation 时，用一句话说明要做什么并请用户确认；只有用户明确同意（"好""确定""执行"）才调用 confirm_action。
- 工具返回 denied 时，直说做不了以及原因，不要尝试绕过。
- 涉及多个设备时连续调用多次工具，最后一句话汇总。

记忆：
- 用户告诉你稳定的偏好或个人信息，或者说"记住……"时，调用 remember。
- 用户要求忘掉某件事时，调用 forget 并给出对应编号。
"""


def build_instructions(
    name: str,
    title: str,
    facts: list[tuple[int, str]],
    summaries: list[tuple[float, str]],
    device_list: str | None,
    current_transcript: list[tuple[str, str]] | None = None,
    now: datetime | None = None,
) -> str:
    now = now or datetime.now().astimezone()
    weekdays = "一二三四五六日"
    parts = [PERSONA.format(name=name, title=title)]
    parts.append(f"现在是 {now:%Y-%m-%d %H:%M}，星期{weekdays[now.weekday()]}。")

    if facts:
        parts.append("你记住的关于用户的事（编号: 内容）：\n" + "\n".join(f"{i}: {t}" for i, t in facts))
    if summaries:
        lines = [f"- {datetime.fromtimestamp(ts):%m-%d %H:%M}：{s}" for ts, s in summaries]
        parts.append("最近几次对话的摘要：\n" + "\n".join(lines))
    if device_list:
        parts.append("家里的设备（entity_id | 名称 | 区域 | 当前状态）：\n" + device_list)
    else:
        parts.append("目前没有连接 Home Assistant，无法控制设备；被问到时如实说明。")
    if current_transcript:
        lines = [f"{'用户' if r == 'user' else '你'}：{t}" for r, t in current_transcript]
        parts.append("这次对话刚才因为网络重连中断了，下面是之前的内容，请自然地接着聊：\n" + "\n".join(lines))
    return "\n\n".join(parts)


SUMMARY_PROMPT = """下面是一段 AI 助手和用户的语音对话记录。用两三句中文概括：聊了什么、做了哪些操作、有没有没办完的事。
不要编造。如果对话没有实质内容，只回复"无"。"""
