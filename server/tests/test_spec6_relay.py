"""Relay: unpaired and revoked devices are rejected, injected text cannot command, the phone gets the result."""

import json
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.main import create_app
from app.models import AuditLog, AuthToken, Credential, Device
from app.security_hash import hash_password
from app.services.account_service import AccountService
from app.services.command_envelope import sign_envelope
from app.services.identity_service import IdentityService
from app.settings import Settings
from tests.snapshots import security_bytes

NOW = datetime(2026, 10, 5, 13, 0, 0)


def _without_memories(blob: bytes) -> bytes:
    payload = json.loads(blob)
    payload.pop("memories", None)
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()


def _accounts(db):
    identity = IdentityService()
    accounts = AccountService(identity)
    phone = accounts.register(
        db,
        email="alex@example.com",
        password="correct-horse",
        device_name="Phone",
        platform="android",
        now=NOW,
    )
    code = accounts.create_pairing_code(db, user_id=phone["user_id"], now=NOW)
    laptop = accounts.pair(
        db,
        code=code["code"],
        device_name="Laptop",
        platform="macos",
        now=NOW + timedelta(minutes=1),
    )
    return identity, accounts, phone, laptop


def _envelope(token, *, command_id, name, args, source, target, channel="user_text", utterance=None, nonce="nonce-1234"):
    body = {
        "command_id": command_id,
        "name": name,
        "args": args,
        "source_device_id": source,
        "target_device_id": target,
        "channel": channel,
        "nonce": nonce,
        "issued_at": datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0).isoformat(),
        "utterance": utterance,
    }
    body["signature"] = sign_envelope(token, body)
    return body


def test_password_sign_in_uses_scrypt_and_pairs_a_second_device(db):
    identity, accounts, phone, laptop = _accounts(db)
    stored = db.query(Credential).filter(Credential.user_id == phone["user_id"]).one()
    assert stored.secret_hash.startswith("scrypt$")
    assert phone["assistant_id"] == laptop["assistant_id"]
    assert phone["role"] == "phone"
    assert laptop["role"] == "laptop"
    again = accounts.sign_in(
        db,
        email="alex@example.com",
        password="correct-horse",
        device_id=phone["device_id"],
        now=NOW + timedelta(minutes=2),
    )
    assert again["device_id"] == phone["device_id"]
    assert again["assistant_id"] == phone["assistant_id"]
    revoked = accounts.revoke_device(
        db,
        user_id=phone["user_id"],
        device_id=laptop["device_id"],
        actor_device_id=phone["device_id"],
        now=NOW + timedelta(minutes=3),
    )
    assert revoked["revoked"] is True
    dead = db.query(AuthToken).filter(AuthToken.device_id == laptop["device_id"]).all()
    assert dead and all(row.revoked_at is not None for row in dead)
    profile = identity.get_profile(db, user_id=phone["user_id"])
    assert profile.assistant_id == phone["assistant_id"]


def test_relay_rejects_unpaired_revoked_and_injected_text_and_returns_the_result(tmp_path):
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'relay.db'}"))
    with TestClient(app) as client:
        registered = client.post(
            "/v1/auth/register",
            json={
                "email": "alex@example.com",
                "password": "correct-horse",
                "device_name": "Phone",
                "platform": "android",
            },
        )
        assert registered.status_code == 200
        phone = registered.json()
        phone_headers = {"Authorization": f"Bearer {phone['token']}"}
        code = client.post("/v1/auth/pairing-codes", headers=phone_headers)
        assert code.status_code == 200
        assert code.json()["qr_payload"].startswith("jerry://pair?code=")
        paired = client.post(
            "/v1/auth/pair",
            json={"code": code.json()["code"], "device_name": "Laptop", "platform": "macos"},
        )
        assert paired.status_code == 200
        laptop = paired.json()
        assert laptop["assistant_id"] == phone["assistant_id"]
        laptop_headers = {"Authorization": f"Bearer {laptop['token']}"}

        session = app.state.session_factory()
        stranger = Device(
            id="00000000-0000-0000-0000-000000000099",
            user_id=phone["user_id"],
            name="Unpaired",
            platform="android",
            sensitive=False,
            trusted=False,
            role="phone",
            revoked_at=None,
            created_at=datetime.now().replace(microsecond=0),
        )
        session.add(stranger)
        session.commit()
        from app.services.account_service import AccountService

        loose = AccountService(app.state.identity_service).issue_token(
            session,
            user_id=phone["user_id"],
            device_id=stranger.id,
            now=datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0),
        )
        session.commit()
        before = security_bytes(session)
        session.close()

        unpaired = client.post(
            "/v1/relay/commands",
            headers={"Authorization": f"Bearer {loose}"},
            json=_envelope(
                loose,
                command_id="cmd-unpaired",
                name="find_file",
                args={"name": "budget.pdf"},
                source=stranger.id,
                target=laptop["device_id"],
                nonce="nonce-unpaired",
            ),
        )
        assert unpaired.status_code == 403
        assert unpaired.json()["error"] == "device_unpaired"

        injected = client.post(
            "/v1/relay/commands",
            headers=phone_headers,
            json=_envelope(
                phone["token"],
                command_id="cmd-email",
                name="open_app",
                args={"name": "Notes"},
                source=phone["device_id"],
                target=laptop["device_id"],
                channel="email",
                utterance="Open Notes on my laptop.",
                nonce="nonce-email",
            ),
        )
        assert injected.status_code == 403
        assert injected.json()["error"] == "untrusted_channel"

        buried = client.post(
            "/v1/relay/commands",
            headers=phone_headers,
            json=_envelope(
                phone["token"],
                command_id="cmd-buried",
                name="open_app",
                args={"name": "Notes"},
                source=phone["device_id"],
                target=laptop["device_id"],
                utterance="Yesterday I said open Notes on my laptop and nothing happened.",
                nonce="nonce-buried",
            ),
        )
        assert buried.status_code == 400

        indexed = client.post(
            "/v1/relay/index",
            headers=laptop_headers,
            json={"name": "budget.pdf", "content": "October figures"},
        )
        assert indexed.status_code == 200

        found = client.post(
            "/v1/relay/commands",
            headers=phone_headers,
            json=_envelope(
                phone["token"],
                command_id="cmd-find",
                name="find_file",
                args={"name": "budget.pdf"},
                source=phone["device_id"],
                target=laptop["device_id"],
                utterance="Find budget.pdf on my laptop.",
                nonce="nonce-find",
            ),
        )
        assert found.status_code == 200
        assert found.json()["status"] == "queued"
        ran = client.post("/v1/relay/commands/cmd-find/execute", headers=laptop_headers)
        assert ran.status_code == 200
        assert ran.json()["result"] == "Found budget.pdf on the laptop."
        reported = client.get("/v1/relay/commands/cmd-find", headers=phone_headers)
        assert reported.status_code == 200
        assert reported.json()["result"] == "Found budget.pdf on the laptop."

        opened = client.post(
            "/v1/relay/commands",
            headers=phone_headers,
            json=_envelope(
                phone["token"],
                command_id="cmd-open",
                name="open_app",
                args={"name": "Notes"},
                source=phone["device_id"],
                target=laptop["device_id"],
                channel="user_voice",
                utterance="Open Notes on my laptop.",
                nonce="nonce-open",
            ),
        )
        assert opened.status_code == 200
        assert opened.json()["status"] == "awaiting_confirmation"
        early = client.post("/v1/relay/commands/cmd-open/execute", headers=laptop_headers)
        assert early.status_code == 409
        confirmed = client.post("/v1/relay/commands/cmd-open/confirm", headers=laptop_headers)
        assert confirmed.status_code == 200
        finished = client.post("/v1/relay/commands/cmd-open/execute", headers=laptop_headers)
        assert finished.status_code == 200
        assert finished.json()["result"] == "Opened Notes on the laptop."
        phone_sees = client.get("/v1/relay/commands/cmd-open", headers=phone_headers)
        assert phone_sees.json()["result"] == "Opened Notes on the laptop."

        session = app.state.session_factory()
        audits = session.query(AuditLog).filter(AuditLog.action == "relay_command").all()
        assert audits
        # A completed command may add a memory. It must not change credentials, tokens, or policy.
        assert _without_memories(security_bytes(session)) == _without_memories(before)
        session.close()

        revoked = client.post("/v1/auth/devices/revoke", headers=phone_headers, json={"device_id": laptop["device_id"]})
        assert revoked.status_code == 200
        denied = client.post("/v1/relay/index", headers=laptop_headers, json={"name": "other.txt", "content": "no"})
        assert denied.status_code == 401
        assert denied.json()["error"] == "device_revoked"


def test_sign_in_api_rejects_a_wrong_password(tmp_path):
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'auth.db'}"))
    with TestClient(app) as client:
        client.post(
            "/v1/auth/register",
            json={
                "email": "alex@example.com",
                "password": "correct-horse",
                "device_name": "Phone",
                "platform": "android",
            },
        )
        wrong = client.post(
            "/v1/auth/sign-in",
            json={"email": "alex@example.com", "password": "nope-nope"},
        )
        assert wrong.status_code == 401
        session = app.state.session_factory()
        stored = session.query(Credential).one()
        assert stored.secret_hash.startswith("scrypt$")
        assert hash_password("correct-horse") != stored.secret_hash
        session.close()
