"""What JERRY has learned about this person. Another household member cannot read it."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.services.identity_service import IdentityService
from app.services.memory_service import MemoryService

from .deps import Access, get_access, get_identity, get_session

router = APIRouter(prefix="/v1/memory")


class EditIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str
    kind: str = "note"


class PauseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    paused: bool


class ForgetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmation: str


class SourceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str
    enabled: bool = False


def get_memory(identity: IdentityService = Depends(get_identity)) -> MemoryService:
    return MemoryService(identity)


@router.get("")
def listing(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    memory: MemoryService = Depends(get_memory),
) -> dict:
    return memory.list_memories(session, user_id=access.user.id, now=utcnow())


@router.get("/settings")
def settings(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    memory: MemoryService = Depends(get_memory),
) -> dict:
    return memory.settings(session, user_id=access.user.id)


@router.get("/ask")
def ask(
    q: str = "",
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    memory: MemoryService = Depends(get_memory),
) -> dict:
    speech = memory.answer_about_me(session, user_id=access.user.id, query=q, now=utcnow())
    return {"speech": speech, "acted": False}


@router.put("/{memory_id}")
def edit(
    memory_id: str,
    body: EditIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    memory: MemoryService = Depends(get_memory),
) -> dict:
    return memory.edit(session, user_id=access.user.id, memory_id=memory_id, content=body.content, kind=body.kind, now=utcnow())


@router.delete("/{memory_id}")
def delete(
    memory_id: str,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    memory: MemoryService = Depends(get_memory),
) -> dict:
    return memory.delete(session, user_id=access.user.id, memory_id=memory_id)


@router.post("/pause")
def pause(
    body: PauseIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    memory: MemoryService = Depends(get_memory),
) -> dict:
    return memory.pause(session, user_id=access.user.id, paused=body.paused)


@router.post("/forget")
def forget(
    body: ForgetIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    memory: MemoryService = Depends(get_memory),
) -> dict:
    return memory.forget(session, user_id=access.user.id, confirmation=body.confirmation)


@router.post("/sources")
def source(
    body: SourceIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    memory: MemoryService = Depends(get_memory),
) -> dict:
    return memory.set_source(session, user_id=access.user.id, source=body.source, enabled=body.enabled, now=utcnow())
