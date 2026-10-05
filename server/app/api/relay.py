from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.errors import IdentityError
from app.services.relay_service import RelayService, write_upload

from .deps import Access, get_access, get_identity, get_session

router = APIRouter(prefix="/v1/relay")


class CommandIn(BaseModel):
    model_config = ConfigDict(extra="allow")

    command_id: str
    name: str
    args: dict
    source_device_id: str
    target_device_id: str
    channel: str
    nonce: str
    issued_at: str
    signature: str
    utterance: str | None = None


class IndexIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    content: str


def get_relay(request: Request, identity=Depends(get_identity)) -> RelayService:
    directory = request.app.state.settings.relay_dir or None
    return RelayService(identity, relay_dir=directory)


def _device(access: Access):
    if access.device is None:
        raise IdentityError("device_unpaired", "Pair this device before using the relay.")
    return access.device


@router.post("/commands")
def submit(
    body: CommandIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    relay: RelayService = Depends(get_relay),
) -> dict:
    return relay.submit(
        session,
        user_id=access.user.id,
        token=access.token,
        source=_device(access),
        body=body.model_dump(),
        now=utcnow(),
    )


@router.get("/inbox")
def inbox(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    relay: RelayService = Depends(get_relay),
) -> dict:
    return relay.inbox(session, user_id=access.user.id, device=_device(access))


@router.post("/commands/{command_id}/confirm")
def confirm(
    command_id: str,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    relay: RelayService = Depends(get_relay),
) -> dict:
    return relay.confirm(session, user_id=access.user.id, device=_device(access), command_id=command_id, now=utcnow())


class ExecuteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    result: str | None = None
    file_id: str | None = None


@router.post("/commands/{command_id}/execute")
def execute(
    command_id: str,
    body: ExecuteIn | None = None,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    relay: RelayService = Depends(get_relay),
) -> dict:
    payload = body or ExecuteIn()
    return relay.execute(
        session,
        user_id=access.user.id,
        device=_device(access),
        command_id=command_id,
        now=utcnow(),
        reported=payload.result,
        file_id=payload.file_id,
    )


@router.get("/commands/{command_id}")
def fetch(
    command_id: str,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    relay: RelayService = Depends(get_relay),
) -> dict:
    return relay.get_command(session, user_id=access.user.id, device=_device(access), command_id=command_id)


@router.post("/index")
def index_file(
    body: IndexIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    relay: RelayService = Depends(get_relay),
) -> dict:
    return relay.index_file(session, device=_device(access), name=body.name, content=body.content, now=utcnow())


@router.post("/files")
async def upload_file(
    request: Request,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    relay: RelayService = Depends(get_relay),
) -> dict:
    name = request.query_params.get("name") or ""
    path, size = await write_upload(request.stream(), directory=relay.relay_dir, limit=relay.max_file_bytes)
    try:
        return relay.register_blob(session, device=_device(access), name=name, path=path, size=size, now=utcnow())
    except Exception:
        path.unlink(missing_ok=True)
        raise


@router.get("/files/{file_id}/stream")
def stream_file(
    file_id: str,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    relay: RelayService = Depends(get_relay),
):
    opened = relay.open_download(session, user_id=access.user.id, device=_device(access), file_id=file_id, now=utcnow())
    if opened["kind"] == "path":
        return FileResponse(opened["path"], filename=opened["name"], media_type="application/octet-stream")
    return Response(content=opened["content"], media_type="application/octet-stream")


@router.get("/files/{file_id}")
def read_file(
    file_id: str,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    relay: RelayService = Depends(get_relay),
) -> dict:
    return relay.read_file(session, user_id=access.user.id, device=_device(access), file_id=file_id)
