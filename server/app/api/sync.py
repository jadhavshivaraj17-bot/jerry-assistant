from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.errors import IdentityError
from app.services.sync_service import SyncService

from .deps import Access, get_access, get_identity, get_session

router = APIRouter(prefix="/v1/sync")


class SyncIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: str | None = None
    seen_version: int = 0
    pending: dict | None = None


def get_sync(identity=Depends(get_identity)) -> SyncService:
    return SyncService(identity)


@router.post("")
def reconcile(
    body: SyncIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    sync: SyncService = Depends(get_sync),
) -> dict:
    device_id = body.device_id or (access.device.id if access.device else None)
    if not device_id:
        raise IdentityError("device_unpaired", "Sync needs a paired device.")
    return sync.reconcile(
        session,
        user_id=access.user.id,
        device_id=device_id,
        seen_version=body.seen_version,
        pending=body.pending,
        now=utcnow(),
    )
