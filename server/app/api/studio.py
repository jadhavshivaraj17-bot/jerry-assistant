"""Studio routes. API keys are not accepted and not stored."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.services.identity_service import IdentityService
from app.services.studio import StudioService, catalog, choose_provider, choose_video_plugin, provider_request

from .deps import Access, get_access, get_identity, get_session

router = APIRouter(prefix="/v1/studio")


class ProviderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    model: str = ""
    base_url: str = ""
    has_key: bool = False
    tasks: list[str] = []
    quota: str = "ok"


class AskIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    online: bool = True
    target_device_id: str | None = None
    providers: list[ProviderIn] = []
    video_order: list[str] = []


class EditIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    text: str
    instruction: str


class ExportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: str
    text: str
    name: str = "draft"


class ImageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str
    name: str = "photo.png"
    image_base64: str
    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0
    scale: int = 2


class FinishIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    result: str


def get_studio(identity: IdentityService = Depends(get_identity)) -> StudioService:
    return StudioService()


@router.get("/catalog")
def provider_catalog(access: Access = Depends(get_access)) -> dict:
    del access
    return catalog()


@router.post("/ask")
def ask(
    body: AskIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    studio: StudioService = Depends(get_studio),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    providers = [item.model_dump() for item in body.providers]
    result = studio.consume(
        session,
        profile=profile,
        text=body.text,
        online=body.online,
        now=utcnow(),
        device=access.device,
        target_device_id=body.target_device_id,
        providers=providers,
        channel="user_text",
        video_order=body.video_order,
    )
    if result is None:
        speech = "Say what you want searched, drafted, or made."
        tools: list[dict] = []
    else:
        speech, tools = result
    return {"reply": speech, "tools": tools, "provider": (tools[0].get("provider") if tools else None)}


@router.post("/edit")
def edit_doc(body: EditIn, access: Access = Depends(get_access)) -> dict:
    del access
    from app.services.studio import edit_document

    return edit_document(body.name, body.text, body.instruction)


@router.post("/export")
def export_doc(body: ExportIn, access: Access = Depends(get_access)) -> dict:
    del access
    from app.services.studio import export_document

    return export_document(body.format, body.text, body.name)


@router.post("/image")
def image(body: ImageIn, access: Access = Depends(get_access)) -> dict:
    del access
    import base64

    from app.services.studio import edit_image

    blob = base64.b64decode(body.image_base64)
    return edit_image(blob, body.action, name=body.name, x=body.x, y=body.y, width=body.width, height=body.height, scale=body.scale)


@router.get("/jobs")
def jobs(
    device_id: str | None = None,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    studio: StudioService = Depends(get_studio),
) -> dict:
    return studio.list_jobs(session, user_id=access.user.id, device_id=device_id)


@router.post("/jobs/{job_id}/finish")
def finish(
    job_id: str,
    body: FinishIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    studio: StudioService = Depends(get_studio),
) -> dict:
    return studio.finish_job(session, user_id=access.user.id, job_id=job_id, result=body.result, now=utcnow())


@router.get("/queue")
def queue(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    studio: StudioService = Depends(get_studio),
) -> dict:
    return studio.list_queue(session, user_id=access.user.id)


@router.post("/route")
def route(body: AskIn, access: Access = Depends(get_access)) -> dict:
    del access
    providers = [item.model_dump() for item in body.providers]
    task = "chat"
    lowered = body.text.casefold()
    if lowered.startswith("reason"):
        task = "reasoning"
    elif "image" in lowered:
        task = "image"
    elif "video" in lowered:
        task = "video"
    if task == "video":
        chosen = choose_video_plugin(providers, order=body.video_order)
    else:
        chosen = choose_provider(task, providers)
    if chosen is None:
        return {"provider": None, "task": task, "request": None}
    if task == "video":
        return {"provider": chosen["label"], "task": task, "request": {"plugin": chosen["id"]}}
    shaped = provider_request(chosen["wire"], chosen.get("base_url") or "", chosen.get("model") or "", [{"role": "user", "content": body.text}])
    return {"provider": chosen["label"], "task": task, "request": shaped}
