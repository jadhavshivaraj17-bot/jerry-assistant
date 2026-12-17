"""Import and edit the local work-knowledge pack."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.services.knowledge import WorkKnowledge

router = APIRouter(prefix="/api/knowledge")


class PackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile: str = ""
    workstreams: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    rules: list[str] = Field(default_factory=list)
    preferences: list[str] = Field(default_factory=list)


class RuleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule: str


class PauseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    paused: bool


def _store() -> WorkKnowledge:
    store = WorkKnowledge.shared
    assert store is not None
    return store


@router.get("")
def view() -> dict:
    return _store().view()


@router.post("/import")
def import_pack(body: PackIn) -> dict:
    return _store().import_pack(body.model_dump())


@router.post("/rules")
def add_rule(body: RuleIn) -> dict:
    return _store().add_rule(body.rule)


@router.delete("/rules")
def remove_rule(body: RuleIn) -> dict:
    return _store().remove_rule(body.rule)


@router.post("/pause")
def pause(body: PauseIn) -> dict:
    return _store().set_paused(body.paused)


@router.delete("")
def wipe() -> dict:
    return _store().wipe()
