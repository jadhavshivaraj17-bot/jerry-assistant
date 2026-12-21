"""Join plans and suggested replies for Zoom and Teams."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.services.knowledge import WorkKnowledge
from app.services.meetings import MeetingBook

router = APIRouter(prefix="/api/meetings")
_book = MeetingBook()


class JoinIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    link: str
    project: str = "weekly review"


class NoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: str
    platform: str
    lines: list[str] = Field(default_factory=list)
    notes: str = ""


class DraftIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: str
    question: str
    live_replies: bool = False


@router.post("/join")
def join(body: JoinIn) -> dict:
    plan = _book.parse_link(body.link)
    if plan is None:
        return {"ok": False, "speech": "Paste a Zoom or Teams link."}
    return {"ok": True, "project": body.project, **plan}


@router.post("/notes")
def notes(body: NoteIn) -> dict:
    _book.remember(body.project, body.platform, body.lines, body.notes)
    return {"saved": len(_book.project_history(body.project))}


@router.post("/draft")
def draft(body: DraftIn) -> dict:
    store = WorkKnowledge.shared
    rules = [] if store is None or store.paused or not store.pack else list(store.pack["rules"])
    reply = _book.draft(project=body.project, question=body.question, rules=rules, live_replies=body.live_replies)
    return reply
