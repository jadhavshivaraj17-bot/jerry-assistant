"""assistant_id immutability, and the rule that a display name is not a key."""

import inspect
from datetime import timedelta

import pytest
from sqlalchemy import inspect as sa_inspect
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.domain import InputChannel
from app.errors import IdentityError
from app.services import identity_service as identity_module
from app.services.assistant_id import ASSISTANT_ID_RE
from tests.snapshots import security_bytes


def test_server_generates_assistant_id_and_refuses_a_client_value(world):
    assert ASSISTANT_ID_RE.fullmatch(world.created.assistant_id)
    with pytest.raises(IdentityError) as exc:
        world.svc.create_profile(
            world.db,
            user_id=world.seed.user_id,
            actor=world.seed.user_id,
            now=world.now,
            requested_assistant_id="JRY-AAAA-BBBB",
        )
    assert exc.value.code == "invariant"
    assert world.svc.get_profile(world.db, user_id=world.seed.user_id).assistant_id == world.created.assistant_id


def test_database_rejects_assistant_id_user_id_and_audit_rewrites(world):
    original = world.created.assistant_id
    world.db.commit()

    with pytest.raises(SQLAlchemyError, match="immutable"):
        world.db.execute(
            text("UPDATE assistant_profiles SET assistant_id = 'JRY-FFFF-EEEE' WHERE assistant_id = :id"),
            {"id": original},
        )
    world.db.rollback()

    with pytest.raises(SQLAlchemyError, match="immutable"):
        world.db.execute(
            text("UPDATE assistant_profiles SET user_id = 'someone-else' WHERE assistant_id = :id"),
            {"id": original},
        )
    world.db.rollback()

    with pytest.raises(SQLAlchemyError, match="append-only"):
        world.db.execute(text("UPDATE audit_log SET action = 'tampered'"))
    world.db.rollback()

    with pytest.raises(SQLAlchemyError, match="append-only"):
        world.db.execute(text("DELETE FROM audit_log"))
    world.db.rollback()

    with pytest.raises(SQLAlchemyError, match="append-only"):
        world.db.execute(text("UPDATE name_history SET new_name = 'tampered'"))
    world.db.rollback()

    profile = world.svc.get_profile(world.db, user_id=world.seed.user_id)
    assert profile.assistant_id == original
    assert profile.user_id == world.seed.user_id
    assert profile.display_name == "Atlas"


def test_display_name_is_not_a_foreign_key(db):
    inspector = sa_inspect(db.get_bind())
    for table in inspector.get_table_names():
        for foreign_key in inspector.get_foreign_keys(table):
            assert "display_name" not in foreign_key["constrained_columns"]
            assert "display_name" not in (foreign_key["referred_columns"] or [])
        if table in {"assistant_profiles", "name_history", "audit_log"}:
            continue
        columns = {column["name"] for column in inspector.get_columns(table)}
        assert "display_name" not in columns


def test_other_users_device_cannot_rename(db, world):
    from app.seed import seed_account

    other = seed_account(db, now=world.now, secret="second-secret")
    before = world.svc.get_profile(world.db, user_id=world.seed.user_id).display_name
    with pytest.raises(IdentityError) as exc:
        world.svc.apply_display_name(
            world.db,
            user_id=world.seed.user_id,
            new_name="Nova",
            channel=InputChannel.SETTINGS,
            authenticated=True,
            actor=world.seed.user_id,
            device_id=other.phone_device_id,
            now=world.now + timedelta(minutes=1),
        )
    assert exc.value.code == "invariant"
    assert world.svc.get_profile(world.db, user_id=world.seed.user_id).display_name == before


def test_mismatched_assistant_id_is_rejected(world):
    with pytest.raises(IdentityError) as exc:
        world.svc.apply_display_name(
            world.db,
            user_id=world.seed.user_id,
            new_name="Nova",
            channel=InputChannel.SETTINGS,
            authenticated=True,
            actor=world.seed.user_id,
            claimed_assistant_id="JRY-FFFF-EEEE",
            now=world.now + timedelta(minutes=1),
        )
    assert exc.value.code == "invariant"
    assert world.svc.get_profile(world.db, user_id=world.seed.user_id).display_name == "Atlas"


def test_bulk_personalization_on_a_sensitive_device_requires_reauth(world):
    before = security_bytes(world.db)
    original = world.created.assistant_id
    with pytest.raises(IdentityError) as exc:
        world.svc.update_personalization(
            world.db,
            user_id=world.seed.user_id,
            fields={"tone": "warm", "humor_level": "low"},
            channel=InputChannel.SETTINGS,
            authenticated=True,
            actor=world.seed.user_id,
            now=world.now + timedelta(minutes=1),
            reauthenticated=False,
            device_id=world.seed.laptop_device_id,
        )
    assert exc.value.code == "reauth_required"
    assert world.svc.get_profile(world.db, user_id=world.seed.user_id).tone == "neutral"

    result = world.svc.update_personalization(
        world.db,
        user_id=world.seed.user_id,
        fields={"tone": "warm", "humor_level": "low"},
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=world.seed.user_id,
        now=world.now + timedelta(minutes=2),
        reauthenticated=True,
        device_id=world.seed.laptop_device_id,
    )
    profile = world.svc.get_profile(world.db, user_id=world.seed.user_id)
    assert result.status == "applied"
    assert profile.tone == "warm"
    assert profile.humor_level == "low"
    assert profile.assistant_id == original
    assert profile.display_name == "Atlas"
    assert security_bytes(world.db) == before


def test_personalization_cannot_rewrite_assistant_id_or_display_name(world):
    with pytest.raises(IdentityError) as exc:
        world.svc.update_personalization(
            world.db,
            user_id=world.seed.user_id,
            fields={"assistant_id": "JRY-AAAA-BBBB", "display_name": "Nova"},
            channel=InputChannel.SETTINGS,
            authenticated=True,
            actor=world.seed.user_id,
            now=world.now + timedelta(minutes=1),
            reauthenticated=True,
            device_id=world.seed.phone_device_id,
        )
    assert exc.value.code == "invariant"
    profile = world.svc.get_profile(world.db, user_id=world.seed.user_id)
    assert profile.assistant_id == world.created.assistant_id
    assert profile.display_name == "Atlas"


def test_unicode_letters_store_and_emoji_is_rejected(world):
    renamed = world.svc.handle_utterance(
        world.db,
        user_id=world.seed.user_id,
        text="Your name is मीरा.",
        channel=InputChannel.USER_TEXT,
        authenticated=True,
        actor=world.seed.user_id,
        now=world.now + timedelta(minutes=1),
    )
    assert renamed.status == "applied"
    assert renamed.display_name == "मीरा"
    assert renamed.wake_phrase == "Hey मीरा"
    assert renamed.assistant_id == world.created.assistant_id

    rejected = world.svc.apply_display_name(
        world.db,
        user_id=world.seed.user_id,
        new_name="Nova🙂",
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=world.seed.user_id,
        now=world.now + timedelta(minutes=2),
    )
    assert rejected.status == "rejected"
    assert rejected.reason == "invalid_name"
    assert rejected.display_name == "मीरा"


def test_phase2_blocklist_is_not_wired_into_the_identity_service():
    source = inspect.getsource(identity_module)
    assert "config/names/blocklist.json" not in source
    assert "trademark_confusing" not in source
    assert "Alexa" not in source
