from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.models import User
from app.services.account_service import AccountService
from app.services.identity_service import IdentityService

from .deps import Access, current_user, get_access, get_identity, get_session

router = APIRouter(prefix="/v1/auth")


class RegisterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    password: str
    device_name: str
    platform: str


class SignInIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    password: str
    device_id: str | None = None


class PairIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    device_name: str
    platform: str
    accept_fee: bool = False


class RevokeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: str


class RenameIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: str
    name: str


def get_accounts(identity: IdentityService = Depends(get_identity)) -> AccountService:
    return AccountService(identity)


@router.post("/register")
def register(
    body: RegisterIn,
    session: Session = Depends(get_session),
    accounts: AccountService = Depends(get_accounts),
) -> dict:
    return accounts.register(
        session,
        email=body.email,
        password=body.password,
        device_name=body.device_name,
        platform=body.platform,
        now=utcnow(),
    )


@router.post("/sign-in")
def sign_in(
    body: SignInIn,
    session: Session = Depends(get_session),
    accounts: AccountService = Depends(get_accounts),
) -> dict:
    return accounts.sign_in(
        session,
        email=body.email,
        password=body.password,
        device_id=body.device_id,
        now=utcnow(),
    )


@router.post("/pairing-codes")
def pairing_code(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    accounts: AccountService = Depends(get_accounts),
) -> dict:
    return accounts.create_pairing_code(session, user_id=access.user.id, now=utcnow())


@router.post("/pair")
def pair(
    body: PairIn,
    request: Request,
    session: Session = Depends(get_session),
    accounts: AccountService = Depends(get_accounts),
) -> dict:
    host = request.client.host if request.client is not None else "unknown"
    result = accounts.pair(
        session,
        code=body.code,
        device_name=body.device_name,
        platform=body.platform,
        now=utcnow(),
        accept_fee=body.accept_fee,
        attempt_key=host,
    )
    if result.get("status") == "rejected":
        return JSONResponse(result, status_code=402)
    return result


@router.post("/rotate")
def rotate(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    accounts: AccountService = Depends(get_accounts),
) -> dict:
    token = accounts.rotate_token(
        session,
        user_id=access.user.id,
        token=access.token,
        device_id=access.device.id if access.device else None,
        now=utcnow(),
    )
    return {"token": token, "device_id": access.device.id if access.device else None}


@router.post("/devices/revoke")
def revoke(
    body: RevokeIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    accounts: AccountService = Depends(get_accounts),
) -> dict:
    return accounts.revoke_device(
        session,
        user_id=access.user.id,
        device_id=body.device_id,
        actor_device_id=access.device.id if access.device else None,
        now=utcnow(),
    )


@router.post("/devices/rename")
def rename_device(
    body: RenameIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    accounts: AccountService = Depends(get_accounts),
) -> dict:
    return accounts.rename_device(
        session,
        user_id=access.user.id,
        device_id=body.device_id,
        name=body.name,
        actor_device_id=access.device.id if access.device else None,
        now=utcnow(),
    )


@router.get("/devices")
def devices(
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    accounts: AccountService = Depends(get_accounts),
) -> dict:
    return accounts.list_devices(session, user_id=user.id)
