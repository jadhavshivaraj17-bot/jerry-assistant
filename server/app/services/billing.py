"""Plan seats and the billing stub.

Customers get the slots in config/billing.json. An extra device or a
replacement is recorded here and is not charged, because no provider is
connected yet. An owner plan, or an email in owner_emails, is not limited.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.config_loader import load_json
from app.errors import IdentityError
from app.models import BillingEvent, Device, DeviceEntitlement, Subscription

EXTRA_MESSAGE = "Your plan includes 1 phone and 1 laptop. Add another device for an extra fee."
TRANSFER_MESSAGE = "Replacing a device needs a device-transfer fee. The previous device's seat has lapsed."


@dataclass(frozen=True)
class SeatDecision:
    action: str
    message: str | None = None
    fee: str | None = None
    entitlement_id: str | None = None


def load_billing() -> dict:
    return load_json("config/billing.json")


def owner_emails(config: dict | None = None) -> set[str]:
    """Addresses from config plus JERRY_OWNER_EMAILS. The install sets the env var."""
    config = config or load_billing()
    found = {item.strip().lower() for item in config.get("owner_emails", []) if str(item).strip()}
    raw = os.environ.get("JERRY_OWNER_EMAILS", "")
    found.update(part.strip().lower() for part in raw.split(",") if part.strip())
    return found


def is_owner_email(email: str | None, config: dict | None = None) -> bool:
    normalized = (email or "").strip().lower()
    return bool(normalized) and normalized in owner_emails(config)


def plan_name_for(email: str | None, config: dict | None = None) -> str:
    return "owner" if is_owner_email(email, config) else "base"


class BillingGateway:
    """Records a fee. The stub does not call a payment provider."""

    def __init__(self, config: dict | None = None) -> None:
        self.config = config or load_billing()

    def record(
        self,
        session: Session,
        *,
        account_id: str,
        user_id: str,
        kind: str,
        role: str,
        device_id: str | None,
        detail: str,
        now: datetime,
    ) -> BillingEvent:
        provider = self.config.get("provider") or "stub"
        if provider != "stub":
            raise IdentityError("invalid_action", "Billing is not connected yet.")
        amount_key = "addon_fee_cents" if kind == "addon" else "transfer_fee_cents"
        event = BillingEvent(
            id=str(uuid.uuid4()),
            account_id=account_id,
            user_id=user_id,
            kind=kind,
            role=role,
            provider=provider,
            amount_cents=self.config.get(amount_key),
            currency=self.config.get("currency") or "USD",
            device_id=device_id,
            detail=detail,
            created_at=now,
        )
        session.add(event)
        session.flush()
        return event


def decide_seat(session: Session, *, email: str | None, account_id: str, user_id: str, role: str) -> SeatDecision:
    if role == "other":
        return SeatDecision("allow")
    config = load_billing()
    subscription = session.query(Subscription).filter(Subscription.account_id == account_id).one_or_none()
    plan_name = subscription.plan if subscription is not None else "base"
    if is_owner_email(email, config) or _unlimited(config, plan_name):
        return SeatDecision("owner")
    slots = _slots(config, plan_name)
    included = int(slots.get(role, 0))
    devices = session.query(Device).filter(Device.user_id == user_id, Device.role == role).all()
    active = [row for row in devices if row.revoked_at is None and row.trusted and row.seat_state == "active"]
    lapsed = [row for row in devices if row.seat_state == "lapsed"]
    if len(active) < included and not lapsed:
        return SeatDecision("allow")
    if len(active) < included and lapsed and config.get("transfer_fee_required", True):
        return SeatDecision("transfer", TRANSFER_MESSAGE, "transfer")
    prepaid = (
        session.query(DeviceEntitlement)
        .filter(
            DeviceEntitlement.account_id == account_id,
            DeviceEntitlement.role == role,
            DeviceEntitlement.status == "available",
        )
        .order_by(DeviceEntitlement.created_at.asc())
        .first()
    )
    if prepaid is not None:
        return SeatDecision("consume_addon", entitlement_id=prepaid.id)
    return SeatDecision("addon", _extra_message(slots), "addon")


def consume_entitlement(session: Session, entitlement_id: str, *, device_id: str, now: datetime) -> None:
    row = session.get(DeviceEntitlement, entitlement_id)
    if row is None or row.status != "available":
        raise IdentityError("invalid_action", "That extra device seat is no longer available.")
    row.status = "consumed"
    row.device_id = device_id
    row.consumed_at = now


def grant_consumed(session: Session, *, account_id: str, role: str, device_id: str, now: datetime) -> DeviceEntitlement:
    row = DeviceEntitlement(
        id=str(uuid.uuid4()),
        account_id=account_id,
        role=role,
        kind="addon",
        status="consumed",
        device_id=device_id,
        created_at=now,
        consumed_at=now,
    )
    session.add(row)
    session.flush()
    return row


def _unlimited(config: dict, plan_name: str) -> bool:
    plan = config.get("plans", {}).get(plan_name)
    return bool(plan and plan.get("unlimited"))


def _slots(config: dict, plan_name: str) -> dict:
    plans = config.get("plans", {})
    plan = plans.get(plan_name) or plans.get("base") or {}
    if plan.get("unlimited"):
        return {}
    return dict(plan.get("slots") or {})


def _extra_message(slots: dict) -> str:
    phone = int(slots.get("phone", 1))
    laptop = int(slots.get("laptop", 1))
    if phone == 1 and laptop == 1:
        return EXTRA_MESSAGE
    return f"Your plan includes {phone} phone and {laptop} laptop. Add another device for an extra fee."
