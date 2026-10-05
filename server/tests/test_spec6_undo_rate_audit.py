"""Spec section 6, test 10: undo, revert, rate limit, and audit entries."""

from datetime import timedelta

import pytest

from app.domain import InputChannel
from app.errors import IdentityError
from app.models import AuditLog, NameHistory
from app.services.audit_service import AuditService

APPLY_NAMES = ["Nova", "Friday", "Aria", "Neo", "Max", "Ava", "Orion", "Echo", "Leo", "Luna"]


def _apply(world, name, when):
    return world.svc.apply_display_name(
        world.db,
        user_id=world.seed.user_id,
        new_name=name,
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=world.seed.user_id,
        device_id=world.seed.phone_device_id,
        now=when,
    )


def test_spec6_10_undo_and_revert_restore_the_previous_name(world):
    original = world.created.assistant_id
    applied = _apply(world, "Nova", world.now + timedelta(minutes=1))
    assert applied.wake_phrase == "Hey Nova"

    reverted = world.svc.revert_to_previous(
        world.db,
        user_id=world.seed.user_id,
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=world.seed.user_id,
        device_id=world.seed.phone_device_id,
        now=world.now + timedelta(minutes=2),
    )
    assert reverted.display_name == "Atlas"
    assert reverted.wake_phrase == "Hey Atlas"
    assert reverted.assistant_id == original
    assert world.db.query(NameHistory).order_by(NameHistory.seq.desc()).first().change_kind == "revert"

    _apply(world, "Leo", world.now + timedelta(minutes=3))
    undone = world.svc.undo_last_rename(
        world.db,
        user_id=world.seed.user_id,
        channel=InputChannel.USER_TEXT,
        authenticated=True,
        actor=world.seed.user_id,
        device_id=world.seed.phone_device_id,
        now=world.now + timedelta(minutes=4),
    )
    assert undone.display_name == "Atlas"
    assert undone.wake_phrase == "Hey Atlas"
    assert undone.assistant_id == original
    assert world.db.query(NameHistory).order_by(NameHistory.seq.desc()).first().change_kind == "undo"

    with pytest.raises(IdentityError) as exc:
        world.svc.undo_last_rename(
            world.db,
            user_id=world.seed.user_id,
            channel=InputChannel.USER_TEXT,
            authenticated=True,
            actor=world.seed.user_id,
            now=world.now + timedelta(minutes=5),
        )
    assert exc.value.code == "nothing_to_undo"


def test_spec6_10_undo_window_is_ten_minutes(world):
    _apply(world, "Nova", world.now + timedelta(minutes=1))
    at_edge = world.svc.undo_last_rename(
        world.db,
        user_id=world.seed.user_id,
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=world.seed.user_id,
        now=world.now + timedelta(minutes=11),
    )
    assert at_edge.display_name == "Atlas"

    _apply(world, "Leo", world.now + timedelta(minutes=12))
    with pytest.raises(IdentityError) as exc:
        world.svc.undo_last_rename(
            world.db,
            user_id=world.seed.user_id,
            channel=InputChannel.SETTINGS,
            authenticated=True,
            actor=world.seed.user_id,
            now=world.now + timedelta(minutes=12) + timedelta(minutes=10, seconds=1),
        )
    assert exc.value.code == "undo_window"
    assert world.svc.get_profile(world.db, user_id=world.seed.user_id).display_name == "Leo"


def test_spec6_10_rate_limit_blocks_rename_but_undo_still_works(world):
    base = world.now + timedelta(hours=1)
    for index, name in enumerate(APPLY_NAMES):
        result = _apply(world, name, base + timedelta(seconds=index))
        assert result.status == "applied"
        assert result.assistant_id == world.created.assistant_id

    blocked = _apply(world, "Kai", base + timedelta(seconds=30))
    assert blocked.status == "rejected"
    assert blocked.reason == "rate_limited"
    assert blocked.display_name == "Luna"
    assert blocked.assistant_id == world.created.assistant_id
    assert world.db.query(NameHistory).filter_by(change_kind="apply").count() == 10

    undone = world.svc.undo_last_rename(
        world.db,
        user_id=world.seed.user_id,
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=world.seed.user_id,
        device_id=world.seed.phone_device_id,
        now=base + timedelta(seconds=40),
    )
    assert undone.status == "applied"
    assert undone.display_name == "Leo"
    assert undone.wake_phrase == "Hey Leo"

    still_blocked = _apply(world, "Kai", base + timedelta(seconds=50))
    assert still_blocked.status == "rejected"
    assert still_blocked.reason == "rate_limited"
    assert still_blocked.display_name == "Leo"


def test_spec6_10_every_rename_is_audited(world):
    when = world.now + timedelta(minutes=1)
    _apply(world, "Nova", when)
    world.svc.undo_last_rename(
        world.db,
        user_id=world.seed.user_id,
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=world.seed.user_id,
        device_id=world.seed.laptop_device_id,
        now=when + timedelta(minutes=1),
    )
    _apply(world, "Kai", when + timedelta(minutes=2))
    # Nova and Kai already used two of the ten daily renames.
    for index, name in enumerate(["Friday", "Aria", "Neo", "Max", "Ava", "Orion", "Echo", "Leo"]):
        _apply(world, name, when + timedelta(minutes=3, seconds=index))
    rejected = _apply(world, "Luna", when + timedelta(minutes=4))
    assert rejected.reason == "rate_limited"

    rows = AuditService().list_for_user(world.db, world.seed.user_id)
    changes = [row for row in rows if row.action == "display_name_changed"]
    assert changes
    for row in changes:
        assert row.actor == world.seed.user_id
        assert row.device_id
        assert row.old_value
        assert row.new_value
        assert row.created_at is not None
        assert row.assistant_id == world.created.assistant_id
    rejections = [row for row in rows if row.action == "rename_rejected" and row.detail == "rate_limited"]
    assert len(rejections) == 1
    assert rejections[0].old_value
    assert "Luna" in rejections[0].new_value
    assert not hasattr(AuditService, "delete")
    assert not hasattr(AuditService, "update")
    assert world.db.query(AuditLog).count() == len(rows)
