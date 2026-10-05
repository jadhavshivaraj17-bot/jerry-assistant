"""Opt-in folders. The relay stores names, and document text only when that folder asked for it."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.errors import IdentityError
from app.services.file_index import FileIndexService
from app.services.identity_service import IdentityService

from .deps import Access, get_access, get_identity, get_session

router = APIRouter(prefix="/v1/files")


class FolderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    content_search: bool = False
    consented: bool = False


class EntryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    kind: str
    modified: str | None = None
    size_bytes: int = 0
    excerpt: str | None = None


class PublishIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    folder: str
    entries: list[EntryIn]


def get_index(identity: IdentityService = Depends(get_identity)) -> FileIndexService:
    del identity
    return FileIndexService()


def _device(access: Access):
    if access.device is None:
        raise IdentityError("device_unpaired", "Pair this device before using files.")
    return access.device


@router.post("/folders")
def grant_folder(
    body: FolderIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    index: FileIndexService = Depends(get_index),
) -> dict:
    return index.grant(
        session,
        device=_device(access),
        name=body.name,
        content_search=body.content_search,
        consented=body.consented,
        now=utcnow(),
    )


@router.post("/index")
def publish(
    body: PublishIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    index: FileIndexService = Depends(get_index),
) -> dict:
    return index.publish(
        session,
        device=_device(access),
        folder=body.folder,
        entries=[item.model_dump() for item in body.entries],
        now=utcnow(),
    )


@router.get("/search")
def search(
    kind: str = "name",
    q: str = "",
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    index: FileIndexService = Depends(get_index),
) -> dict:
    device = _device(access)
    rows = index.search(session, device_id=device.id, kind=kind, query=q)
    return {"speech": index.describe(session, rows), "count": len(rows)}
