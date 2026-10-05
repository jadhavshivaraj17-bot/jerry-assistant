"""Device seats, the owner plan, and the first-run relay choice."""

from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app.config_loader import load_json
from app.main import create_app
from app.models import AuditLog, BillingEvent, Device, DeviceEntitlement, DeviceSync, PairingCode, Subscription
from app.services.account_service import AccountService
from app.services.billing import EXTRA_MESSAGE, TRANSFER_MESSAGE
from app.services.identity_service import IdentityService
from app.settings import Settings

NOW = datetime(2026, 10, 5, 14, 0, 0)


def _customer(db, email="customer@example.com", platform="android"):
    identity = IdentityService()
    accounts = AccountService(identity)
    phone = accounts.register(
        db,
        email=email,
        password="correct-horse",
        device_name="Phone",
        platform=platform,
        now=NOW,
    )
    return identity, accounts, phone


def _pair(accounts, db, user_id, name, platform, minutes, accept_fee=False):
    code = accounts.create_pairing_code(db, user_id=user_id, now=NOW + timedelta(minutes=minutes))
    return code, accounts.pair(
        db,
        code=code["code"],
        device_name=name,
        platform=platform,
        now=NOW + timedelta(minutes=minutes),
        accept_fee=accept_fee,
    )


def test_billing_config_is_the_base_plan_and_a_stub():
    billing = load_json("config/billing.json")
    assert billing["provider"] == "stub"
    assert billing["addon_fee_cents"] is None
    assert billing["transfer_fee_cents"] is None
    assert billing["plans"]["base"]["slots"] == {"phone": 1, "laptop": 1}
    assert billing["plans"]["owner"]["unlimited"] is True
    assert billing["owner_emails"] == []
    relay = load_json("config/relay.json")
    assert relay["hosted_base_url"] == "https://relay.jerry.app"
    assert relay["self_hosted_example"] == "http://127.0.0.1:8787"


def test_customer_gets_one_phone_and_one_laptop_then_pays_to_add_or_replace(db):
    identity, accounts, phone = _customer(db)
    plan = db.query(Subscription).filter(Subscription.account_id.isnot(None)).all()
    assert any(row.plan == "base" for row in plan)
    _code, laptop = _pair(accounts, db, phone["user_id"], "Office laptop", "macos", 1)
    assert laptop["status"] == "paired"
    assert laptop["seat"] == "included"
    assert laptop["fee"] is None
    assert laptop["sync"]["status"] == "in_sync"
    profile = identity.get_profile(db, user_id=phone["user_id"])
    profile.wake_phrase = "Hey Nova"
    db.flush()
    code, rejected = _pair(accounts, db, phone["user_id"], "Home laptop", "windows", 2)
    assert rejected["status"] == "rejected"
    assert rejected["error"] == "plan_limit"
    assert rejected["message"] == EXTRA_MESSAGE
    assert rejected["message"] == "Your plan includes 1 phone and 1 laptop. Add another device for an extra fee."
    assert db.query(Device).filter(Device.user_id == phone["user_id"], Device.role == "laptop").count() == 1
    stored_code = db.query(PairingCode).filter(PairingCode.user_id == phone["user_id"]).order_by(PairingCode.created_at.desc()).first()
    assert stored_code.consumed_at is None
    assert db.query(AuditLog).filter(AuditLog.action == "pairing_rejected", AuditLog.user_id == phone["user_id"]).count() == 1
    home = accounts.pair(
        db,
        code=code["code"],
        device_name="Home laptop",
        platform="windows",
        now=NOW + timedelta(minutes=3),
        accept_fee=True,
    )
    assert home["status"] == "paired"
    assert home["fee"] == "addon"
    assert home["sync"]["wake_phrase"] == "Hey Nova"
    assert db.get(DeviceSync, home["device_id"]).status == "in_sync"
    event = db.query(BillingEvent).filter(BillingEvent.user_id == phone["user_id"]).one()
    assert event.kind == "addon"
    assert event.provider == "stub"
    assert event.amount_cents is None
    assert db.query(AuditLog).filter(AuditLog.action == "billing_recorded", AuditLog.user_id == phone["user_id"]).count() == 1

    renamed = accounts.rename_device(
        db,
        user_id=phone["user_id"],
        device_id=home["device_id"],
        name="Kitchen laptop",
        actor_device_id=phone["device_id"],
        now=NOW + timedelta(minutes=4),
    )
    assert renamed["name"] == "Kitchen laptop"
    assert db.query(AuditLog).filter(AuditLog.action == "device_renamed").one().new_value == "Kitchen laptop"


def test_replacing_the_only_laptop_needs_a_transfer_fee(db):
    _identity, accounts, phone = _customer(db, email="replace@example.com")
    _code, laptop = _pair(accounts, db, phone["user_id"], "Office laptop", "macos", 1)
    accounts.revoke_device(
        db,
        user_id=phone["user_id"],
        device_id=laptop["device_id"],
        actor_device_id=phone["device_id"],
        now=NOW + timedelta(minutes=2),
    )
    assert db.get(Device, laptop["device_id"]).seat_state == "lapsed"
    assert db.query(AuditLog).filter(AuditLog.action == "seat_lapsed", AuditLog.user_id == phone["user_id"]).count() == 1
    code, replacement = _pair(accounts, db, phone["user_id"], "Replacement laptop", "linux", 3)
    assert replacement["status"] == "rejected"
    assert replacement["message"] == TRANSFER_MESSAGE
    assert "token" not in replacement
    assert db.query(Device).filter(Device.user_id == phone["user_id"], Device.role == "laptop", Device.revoked_at.is_(None)).count() == 0
    paid = accounts.pair(
        db,
        code=code["code"],
        device_name="Replacement laptop",
        platform="linux",
        now=NOW + timedelta(minutes=4),
        accept_fee=True,
    )
    assert paid["fee"] == "transfer"
    assert db.get(Device, laptop["device_id"]).seat_state == "transferred"
    assert db.query(BillingEvent).filter(BillingEvent.kind == "transfer").one().provider == "stub"


def test_owner_plan_pairs_two_laptops_without_a_fee_and_names_the_newest(db, monkeypatch):
    monkeypatch.setenv("JERRY_OWNER_EMAILS", "alex@example.com")
    identity = IdentityService()
    accounts = AccountService(identity)
    phone = accounts.register(
        db,
        email="alex@example.com",
        password="correct-horse",
        device_name="Pixel",
        platform="android",
        now=NOW,
    )
    assert db.query(Subscription).filter(Subscription.plan == "owner").count() == 1
    _pair(accounts, db, phone["user_id"], "Office laptop", "macos", 1)
    _code, home = _pair(accounts, db, phone["user_id"], "Home laptop", "windows", 2)
    assert home["status"] == "paired"
    assert home["seat"] == "owner"
    assert home["fee"] is None
    assert db.query(BillingEvent).count() == 0
    listed = accounts.list_devices(db, user_id=phone["user_id"])
    assert listed["default_target_id"] == home["device_id"]
    names = {row["id"]: row["name"] for row in listed["devices"]}
    assert names[home["device_id"]] == "Home laptop"


def test_a_prepaid_add_on_is_consumed_and_a_browser_is_not_a_seat(db):
    _identity, accounts, phone = _customer(db, email="prepaid@example.com")
    _pair(accounts, db, phone["user_id"], "Office laptop", "macos", 1)
    user_id = phone["user_id"]
    from app.models import User

    user = db.get(User, user_id)
    entitlement = DeviceEntitlement(
        id="ent-1",
        account_id=user.account_id,
        role="laptop",
        kind="addon",
        status="available",
        device_id=None,
        created_at=NOW,
        consumed_at=None,
    )
    db.add(entitlement)
    db.flush()
    _code, extra = _pair(accounts, db, user_id, "Travel laptop", "linux", 2)
    assert extra["status"] == "paired"
    assert extra["fee"] is None
    assert extra["seat"] == "addon"
    assert db.get(DeviceEntitlement, "ent-1").status == "consumed"
    assert db.query(BillingEvent).count() == 0
    _code, browser = _pair(accounts, db, user_id, "Browser", "web", 3)
    assert browser["role"] == "other"
    assert browser["seat"] == "unmetered"
    assert db.query(BillingEvent).count() == 0


def test_pair_api_returns_402_until_the_fee_is_accepted(tmp_path):
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'plans.db'}"))
    with TestClient(app) as client:
        phone = client.post(
            "/v1/auth/register",
            json={
                "email": "customer@example.com",
                "password": "correct-horse",
                "device_name": "Phone",
                "platform": "android",
            },
        ).json()
        headers = {"Authorization": f"Bearer {phone['token']}"}
        first = client.post("/v1/auth/pairing-codes", headers=headers).json()
        laptop = client.post(
            "/v1/auth/pair",
            json={"code": first["code"], "device_name": "Office laptop", "platform": "macos"},
        )
        assert laptop.status_code == 200
        second = client.post("/v1/auth/pairing-codes", headers=headers).json()
        blocked = client.post(
            "/v1/auth/pair",
            json={"code": second["code"], "device_name": "Home laptop", "platform": "windows"},
        )
        assert blocked.status_code == 402
        assert blocked.json()["message"] == EXTRA_MESSAGE
        accepted = client.post(
            "/v1/auth/pair",
            json={
                "code": second["code"],
                "device_name": "Home laptop",
                "platform": "windows",
                "accept_fee": True,
            },
        )
        assert accepted.status_code == 200
        assert accepted.json()["fee"] == "addon"
        renamed = client.post(
            "/v1/auth/devices/rename",
            headers=headers,
            json={"device_id": accepted.json()["device_id"], "name": "Home laptop"},
        )
        assert renamed.status_code == 200
        listed = client.get("/v1/auth/devices", headers=headers).json()
        assert listed["default_target_id"] == accepted.json()["device_id"]
