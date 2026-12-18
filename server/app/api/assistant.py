"""Local assistant routes. No key value is accepted or returned."""

from __future__ import annotations

import os

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.services.assistant_local import RecallStore, plan_agent, plan_display, plan_open, plan_trip, search_files, suggest_inbox, voice_plan

router = APIRouter(prefix="/api/assistant")


class MemoryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    kind: str = "fact"


class MemoryEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str


class PauseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    paused: bool


class LearnIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    learning: bool


class SearchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    paths: list[str] = Field(default_factory=list)
    excluded: list[str] = Field(default_factory=list)


class OpenIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    excluded: list[str] = Field(default_factory=list)


class TextIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    files: list[str] = Field(default_factory=list)


class MailIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    messages: list[dict] = Field(default_factory=list)
    method: str = "graph"


def store() -> RecallStore:
    if RecallStore.shared is None:
        path = os.environ.get("JERRY_RECALL_PATH") or ":memory:"
        if os.environ.get("PYTEST_CURRENT_TEST") and not os.environ.get("JERRY_RECALL_PATH"):
            path = ":memory:"
        RecallStore.shared = RecallStore(path)
    return RecallStore.shared


@router.get("/voice")
def voice() -> dict:
    return voice_plan()


@router.get("/memory")
def view_memory(q: str = "") -> dict:
    return store().view(q)


@router.post("/memory/learning")
def learning(body: LearnIn) -> dict:
    book = store()
    book.learning = body.learning
    return book.view("")


@router.post("/memory")
def add_memory(body: MemoryIn) -> dict:
    return store().remember(body.text, body.kind)


@router.patch("/memory/{row_id}")
def edit_memory(row_id: str, body: MemoryEdit) -> dict:
    return store().edit(row_id, body.text)


@router.delete("/memory/{row_id}")
def delete_memory(row_id: str) -> dict:
    return store().delete(row_id)


@router.post("/memory/pause")
def pause_memory(body: PauseIn) -> dict:
    return store().set_paused(body.paused)


@router.delete("/memory")
def wipe_memory() -> dict:
    return store().wipe()


@router.post("/display")
def display(body: TextIn) -> dict:
    planned = plan_display(body.text)
    return planned or {"mode": "", "needs_confirmation": False}


@router.post("/files/search")
def files(body: SearchIn) -> dict:
    return {"hits": search_files(body.query, body.paths, body.excluded)}


@router.post("/files/open")
def open_file(body: OpenIn) -> dict:
    return plan_open(body.path, body.excluded)


@router.post("/mail/suggest")
def mail(body: MailIn) -> dict:
    return suggest_inbox(body.messages, body.method)


@router.post("/travel/plan")
def travel(body: TextIn) -> dict:
    return plan_trip(body.text)


@router.post("/agent/plan")
def agent(body: TextIn) -> dict:
    return plan_agent(body.text, body.files)
