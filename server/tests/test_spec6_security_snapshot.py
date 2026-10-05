"""Spec section 6, test 3: a rename leaves security state byte-for-byte unchanged."""

from datetime import timedelta

from app.domain import InputChannel
from app.models import AuditLog, Credential
from app.services.auth_service import authenticate, authenticate_by_display_name
from app.errors import IdentityError
from tests.snapshots import audit_bytes, security_bytes


def test_spec6_3_rename_leaves_security_state_byte_for_byte(world):
    original_id = world.created.assistant_id
    before = security_bytes(world.db)
    audit_ids = [row.id for row in world.db.query(AuditLog).order_by(AuditLog.seq).all()]
    before_audit = audit_bytes(world.db, audit_ids)
    secret_hash = world.db.query(Credential).filter_by(user_id=world.seed.user_id).one().secret_hash

    result = world.svc.handle_utterance(
        world.db,
        user_id=world.seed.user_id,
        text="From now on, call yourself Orion.",
        channel=InputChannel.USER_VOICE,
        authenticated=True,
        actor=world.seed.user_id,
        device_id=world.seed.phone_device_id,
        now=world.now + timedelta(minutes=3),
    )

    assert result.status == "applied"
    assert result.display_name == "Orion"
    assert result.wake_phrase == "Hey Orion"
    assert result.assistant_id == original_id
    assert security_bytes(world.db) == before
    assert audit_bytes(world.db, audit_ids) == before_audit
    assert world.db.query(AuditLog).count() == len(audit_ids) + 1

    profile = world.svc.get_profile(world.db, user_id=world.seed.user_id)
    assert profile.user_id == world.seed.user_id
    assert profile.assistant_id == original_id
    assert world.db.query(Credential).filter_by(user_id=world.seed.user_id).one().secret_hash == secret_hash
    assert authenticate(world.db, user_id=world.seed.user_id, secret=world.seed.secret) is True
    assert authenticate(world.db, user_id=world.seed.user_id, secret="nope") is False


def test_display_name_is_not_an_auth_factor():
    with pytest_raises_identity():
        authenticate_by_display_name("Orion", "dev-secret")


def test_rename_does_not_touch_another_users_profile(db):
    from app.seed import attach_memory, seed_account
    from app.services.identity_service import IdentityService

    now = world_now()
    svc = IdentityService()
    first = seed_account(db, now=now)
    second = seed_account(db, now=now, secret="other-secret")
    a = svc.create_profile(
        db,
        user_id=first.user_id,
        display_name="Nova",
        name_source="ai_generated",
        actor=first.user_id,
        now=now,
    )
    b = svc.create_profile(
        db,
        user_id=second.user_id,
        display_name="Atlas",
        name_source="ai_generated",
        actor=second.user_id,
        now=now,
    )
    attach_memory(db, user_id=second.user_id, assistant_id=b.assistant_id, content="Private to the second person.", now=now)
    before = security_bytes(db)

    result = svc.handle_utterance(
        db,
        user_id=first.user_id,
        text="Your name is Leo.",
        channel=InputChannel.USER_TEXT,
        authenticated=True,
        actor=first.user_id,
        now=now + timedelta(minutes=1),
    )

    assert result.display_name == "Leo"
    assert result.assistant_id == a.assistant_id
    assert a.assistant_id != b.assistant_id
    other = svc.get_profile(db, user_id=second.user_id)
    assert other.display_name == "Atlas"
    assert other.assistant_id == b.assistant_id
    assert other.wake_phrase == "Hey Atlas"
    # The second user's security rows are inside the full dump, which also includes
    # the first user's credential rows. Those must not change either.
    assert security_bytes(db) == before


def world_now():
    from datetime import datetime

    return datetime(2026, 10, 5, 8, 0, 0)


def pytest_raises_identity():
    import pytest

    return pytest.raises(IdentityError, match="not an authentication factor")
