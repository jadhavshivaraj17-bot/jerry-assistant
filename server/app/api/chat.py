"""Chat with the language model. The API key is not stored."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.services.chat_service import ChatService, ModelConfig
from app.services.identity_service import IdentityService
from app.services.llm_client import OpenAiCompatibleClient, ToolCall
from app.services.relay_service import RelayService

from .deps import Access, get_access, get_identity, get_session

router = APIRouter(prefix="/v1/chat")


class ModelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_url: str
    model: str
    api_key: str


class PrepareIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    channel: str = "user_text"


class ToolCallIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    arguments: dict


class ToolsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    calls: list[ToolCallIn]
    target_device_id: str | None = None
    timezone: str = "UTC"
    channel: str = "user_text"


class FinishIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    tools: list[dict] = []


class ChatIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    channel: str = "user_text"
    target_device_id: str | None = None
    timezone: str = "UTC"
    model: ModelIn | None = None


def get_chat(request: Request, identity: IdentityService = Depends(get_identity)) -> ChatService:
    llm = getattr(request.app.state, "llm", None) or OpenAiCompatibleClient()
    directory = request.app.state.settings.relay_dir or None
    return ChatService(identity, llm=llm, relay=RelayService(identity, relay_dir=directory))


@router.get("")
def history(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    chat: ChatService = Depends(get_chat),
) -> dict:
    return chat.history(session, user_id=access.user.id)


@router.post("/prepare")
def prepare(
    body: PrepareIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    chat: ChatService = Depends(get_chat),
) -> dict:
    return chat.prepare(
        session,
        user_id=access.user.id,
        device=access.device,
        text=body.text,
        channel=body.channel,
        now=utcnow(),
    )


@router.post("/tools")
def tools(
    body: ToolsIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    chat: ChatService = Depends(get_chat),
) -> dict:
    return chat.execute_tools(
        session,
        user_id=access.user.id,
        token=access.token,
        device=access.device,
        calls=[ToolCall(id=item.id, name=item.name, arguments=item.arguments) for item in body.calls],
        now=utcnow(),
        target_device_id=body.target_device_id,
        timezone=body.timezone,
        channel=body.channel,
    )


@router.post("/finish")
def finish(
    body: FinishIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    chat: ChatService = Depends(get_chat),
) -> dict:
    return chat.finish(
        session,
        user_id=access.user.id,
        device=access.device,
        text=body.text,
        now=utcnow(),
        tools=body.tools,
    )


@router.post("")
def reply(
    body: ChatIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    chat: ChatService = Depends(get_chat),
) -> dict:
    model = None
    if body.model is not None:
        model = ModelConfig(base_url=body.model.base_url, model=body.model.model, api_key=body.model.api_key)
    return chat.reply(
        session,
        user_id=access.user.id,
        token=access.token,
        device=access.device,
        text=body.text,
        channel=body.channel,
        now=utcnow(),
        model=model,
        target_device_id=body.target_device_id,
        timezone=body.timezone,
    )
