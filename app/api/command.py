import uuid
from dataclasses import dataclass, field
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, validator

from app.config import get_settings
from app.core.executor import ToolExecutionResult, ToolExecutor
from app.core.policy import PolicyEngine
from app.ha.client import HomeAssistantClient
from app.ha.mapper import DeviceMapper
from app.ha.state_checker import StateChecker
from app.llm.router import LLMRouter, LLMRouterResult


class CommandRequest(BaseModel):
    text: str = Field(..., min_length=1, description="用户自然语言指令")
    source: str = Field(default="web", description="请求来源")
    satellite_id: Optional[str] = Field(default=None, description="卫星节点 ID")
    room: Optional[str] = Field(default=None, description="当前房间上下文")


class ActionItem(BaseModel):
    tool: str
    target: Optional[str] = None
    status: str
    message: Optional[str] = None


class CommandResponse(BaseModel):
    ok: bool
    request_id: str
    reply: str
    actions: list[ActionItem] = Field(default_factory=list)
    need_confirm: bool = False
    error: Optional[str] = None


router = APIRouter(tags=["command"])


def get_ha_client() -> HomeAssistantClient:
    return HomeAssistantClient()


def get_state_checker(client: HomeAssistantClient = Depends(get_ha_client)) -> StateChecker:
    return StateChecker(client)


def get_tool_executor(
    client: HomeAssistantClient = Depends(get_ha_client),
    state_checker: StateChecker = Depends(get_state_checker),
) -> ToolExecutor:
    settings = get_settings()
    return ToolExecutor(
        policy_engine=PolicyEngine(policy_path=settings.POLICY_CONFIG_PATH),
        mapper=DeviceMapper(),
        ha_client=client,
        state_checker=state_checker,
    )


def get_llm_router() -> LLMRouter:
    return LLMRouter()


class CommandService:
    def __init__(self, llm_router: LLMRouter, tool_executor: ToolExecutor):
        self._llm_router = llm_router
        self._tool_executor = tool_executor

    def process(self, request: CommandRequest) -> CommandResponse:
        request_id = self._generate_request_id()

        try:
            router_result = self._llm_router.route(
                request.text,
                context={
                    "source": request.source,
                    "room": request.room,
                    "satellite_id": request.satellite_id,
                    "request_id": request_id,
                },
            )
        except Exception as exc:
            return CommandResponse(
                ok=False,
                request_id=request_id,
                reply="理解指令时出错",
                error=f"Router error: {exc}",
            )

        if not router_result.ok:
            return CommandResponse(
                ok=False,
                request_id=request_id,
                reply="无法理解该指令，请换一种说法",
                error=router_result.error or "LLM routing failed",
            )

        if router_result.type == "reply":
            return CommandResponse(
                ok=True,
                request_id=request_id,
                reply=router_result.reply or "",
                actions=[],
                need_confirm=False,
            )

        if router_result.type == "tool_call":
            return self._execute_tool_calls(router_result, request, request_id)

        return CommandResponse(
            ok=False,
            request_id=request_id,
            reply="无法处理该类型的响应",
            error=f"Unknown router result type: {router_result.type}",
        )

    def _execute_tool_calls(
        self,
        router_result: LLMRouterResult,
        request: CommandRequest,
        request_id: str,
    ) -> CommandResponse:
        actions: list[ActionItem] = []
        need_confirm = False
        any_success = False
        last_message = ""

        for tool_call in router_result.tool_calls:
            try:
                result = self._tool_executor.execute(
                    tool_call.name,
                    tool_call.arguments,
                    context={
                        "source": request.source,
                        "room": request.room,
                        "satellite_id": request.satellite_id,
                        "request_id": request_id,
                    },
                )
            except Exception as exc:
                actions.append(ActionItem(tool=tool_call.name, status="error", message=str(exc)))
                continue

            action = ActionItem(
                tool=tool_call.name,
                target=result.target,
                status=result.status,
                message=result.message,
            )
            actions.append(action)

            if result.need_confirm:
                need_confirm = True

            if result.ok:
                any_success = True

            last_message = result.message

        if need_confirm:
            return CommandResponse(
                ok=False,
                request_id=request_id,
                reply=self._build_need_confirm_reply(actions),
                actions=actions,
                need_confirm=True,
            )

        if not actions:
            return CommandResponse(
                ok=False,
                request_id=request_id,
                reply="没有可执行的动作",
                error="No tool calls to execute",
            )

        if any_success:
            reply = self._build_success_reply(actions, last_message)
        else:
            reply = self._build_failure_reply(actions)

        return CommandResponse(
            ok=any_success,
            request_id=request_id,
            reply=reply,
            actions=actions,
            need_confirm=False,
            error=None if any_success else "All actions failed or were denied",
        )

    @staticmethod
    def _generate_request_id() -> str:
        return f"req_{uuid.uuid4().hex[:12]}"

    @staticmethod
    def _build_success_reply(actions: list[ActionItem], last_message: str) -> str:
        first = actions[0]
        if first.tool in ("turn_on_light", "turn_off_light"):
            return "灯已操作，请确认状态。" if not last_message else last_message.replace("Light", "灯").replace("is on", "已打开").replace("is off", "已关闭")
        if first.tool == "activate_scene":
            return "场景已激活。"
        if first.tool in ("get_home_status", "get_room_status"):
            return "状态已查询。"
        return "操作完成。"

    @staticmethod
    def _build_failure_reply(actions: list[ActionItem]) -> str:
        statuses = {a.status for a in actions}
        if "denied" in statuses:
            return "该操作不被允许。"
        if "not_found" in statuses:
            return "找不到对应的设备。"
        if "ha_error" in statuses:
            return "设备控制失败，请检查 Home Assistant 状态。"
        return "操作未能完成。"

    @staticmethod
    def _build_need_confirm_reply(actions: list[ActionItem]) -> str:
        for action in actions:
            if action.status == "need_confirm":
                tool_names = {
                    "activate_scene": "场景",
                    "set_ac_temperature": "空调温度",
                }
                name = tool_names.get(action.tool, "该操作")
                return f"{name}需要确认后才能执行。"
        return "该操作需要确认。"


def get_command_service(
    llm_router: LLMRouter = Depends(get_llm_router),
    tool_executor: ToolExecutor = Depends(get_tool_executor),
) -> CommandService:
    return CommandService(llm_router, tool_executor)


@router.post("/api/command", response_model=CommandResponse)
def command_endpoint(
    request: CommandRequest,
    service: CommandService = Depends(get_command_service),
) -> CommandResponse:
    return service.process(request)
