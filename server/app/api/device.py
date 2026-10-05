"""Device-control preferences. Shut down and restart stay off until this is turned on."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.services.device_service import DeviceService
from app.services.identity_service import IdentityService

from .deps import Access, get_access, get_identity, get_session

router = APIRouter(prefix="/v1/device")


class PowerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool


def get_device(identity: IdentityService = Depends(get_identity)) -> DeviceService:
    return DeviceService(identity)


@router.get("/power")
def power(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    device: DeviceService = Depends(get_device),
) -> dict:
    return device.power(session, user_id=access.user.id)


@router.put("/power")
def set_power(
    body: PowerIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    device: DeviceService = Depends(get_device),
) -> dict:
    return device.set_power(session, user_id=access.user.id, enabled=body.enabled, now=utcnow())
