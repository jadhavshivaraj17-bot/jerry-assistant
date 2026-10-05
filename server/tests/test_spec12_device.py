"""Phase 12: laptop controls confirm the disruptive ones, and power stays off."""

import pytest

from app.errors import IdentityError
from app.models import Device
from app.services.chat_service import ChatService
from app.services.command_envelope import parse_direct_command, render_command, sign_envelope
from app.services.device_service import DeviceService
from app.services.llm_client import ToolCall
from app.services.relay_service import RelayService
from tests.conftest import NOW


def _pair(db, world):
    phone = db.get(Device, world.seed.phone_device_id)
    laptop = db.get(Device, world.seed.laptop_device_id)
    phone.role = "phone"
    laptop.role = "laptop"
    phone.trusted = True
    laptop.trusted = True
    return phone, laptop


def _submit(db, world, relay, phone, laptop, name, args, command_id):
    utterance, public = render_command(name, args)
    parsed = parse_direct_command(utterance)
    assert parsed == {"name": name, "args": public}
    body = {
        "command_id": command_id,
        "name": name,
        "args": public,
        "source_device_id": phone.id,
        "target_device_id": laptop.id,
        "channel": "user_text",
        "nonce": f"nonce-{command_id}",
        "issued_at": NOW.isoformat(timespec="seconds"),
        "utterance": utterance,
    }
    body["signature"] = sign_envelope(world.seed.token, body)
    return relay.submit(db, user_id=world.seed.user_id, token=world.seed.token, source=phone, body=body, now=NOW)


def test_lock_waits_and_volume_does_not(db, world, tmp_path):
    phone, laptop = _pair(db, world)
    relay = RelayService(world.svc, relay_dir=str(tmp_path))
    locked = _submit(db, world, relay, phone, laptop, "lock_screen", {}, "cmd-lock")
    assert locked["status"] == "awaiting_confirmation"
    with pytest.raises(IdentityError) as early:
        relay.execute(db, user_id=world.seed.user_id, device=laptop, command_id="cmd-lock", now=NOW)
    assert early.value.code == "needs_confirmation"
    relay.confirm(db, user_id=world.seed.user_id, device=laptop, command_id="cmd-lock", now=NOW)
    done = relay.execute(db, user_id=world.seed.user_id, device=laptop, command_id="cmd-lock", now=NOW)
    assert done["result"] == "Lock the laptop."
    volume = _submit(db, world, relay, phone, laptop, "set_volume", {"level": "40"}, "cmd-volume")
    assert volume["status"] == "queued"
    assert volume["args"] == {"level": "40"}


def test_shutdown_stays_off_until_settings_enables_it(db, world, tmp_path):
    phone, laptop = _pair(db, world)
    relay = RelayService(world.svc, relay_dir=str(tmp_path))
    with pytest.raises(IdentityError) as blocked:
        _submit(db, world, relay, phone, laptop, "shutdown", {}, "cmd-off")
    assert "stay off" in str(blocked.value)
    choice = DeviceService(world.svc).power(db, user_id=world.seed.user_id)
    assert choice["power"] is False
    enabled = DeviceService(world.svc).set_power(db, user_id=world.seed.user_id, enabled=True, now=NOW)
    assert enabled["power"] is True
    waiting = _submit(db, world, relay, phone, laptop, "restart", {}, "cmd-restart")
    assert waiting["status"] == "awaiting_confirmation"
    relay.confirm(db, user_id=world.seed.user_id, device=laptop, command_id="cmd-restart", now=NOW)
    finished = relay.execute(db, user_id=world.seed.user_id, device=laptop, command_id="cmd-restart", now=NOW)
    assert finished["result"] == "Restart the laptop."


def test_close_waits_and_a_level_past_100_is_not_a_command(db, world, tmp_path):
    phone, laptop = _pair(db, world)
    relay = RelayService(world.svc, relay_dir=str(tmp_path))
    closed = _submit(db, world, relay, phone, laptop, "close_app", {"name": "Notes"}, "cmd-close")
    assert closed["status"] == "awaiting_confirmation"
    switched = _submit(db, world, relay, phone, laptop, "switch_app", {"name": "Notes"}, "cmd-switch")
    assert switched["status"] == "queued"
    assert parse_direct_command("Set the volume to 140 on my laptop.") is None
    settings = parse_direct_command("Open wifi settings on my laptop.")
    assert settings == {"name": "open_settings", "args": {"page": "wifi"}}


def test_an_email_cannot_lock_the_laptop_and_the_phone_tools_stay_on_the_phone(db, world):
    phone, _laptop = _pair(db, world)
    chat = ChatService(world.svc)
    refused = chat.execute_tools(
        db,
        user_id=world.seed.user_id,
        token=world.seed.token,
        device=phone,
        calls=[ToolCall(id="call-lock", name="lock_screen", arguments={})],
        now=NOW,
        target_device_id=world.seed.laptop_device_id,
        channel="email",
    )
    assert refused["tools"][0]["status"] == "rejected"
    light = chat.execute_tools(
        db,
        user_id=world.seed.user_id,
        token=world.seed.token,
        device=phone,
        calls=[ToolCall(id="call-light", name="phone_flashlight", arguments={"state": "on"})],
        now=NOW,
        target_device_id=None,
    )
    assert light["tools"][0]["status"] == "needs_device"
    assert light["tools"][0]["action"] == "flashlight"
    wifi = chat.execute_tools(
        db,
        user_id=world.seed.user_id,
        token=world.seed.token,
        device=phone,
        calls=[ToolCall(id="call-wifi", name="phone_wifi", arguments={})],
        now=NOW,
        target_device_id=None,
    )
    assert wifi["tools"][0]["mode"] == "settings"
    assert any("does not let JERRY toggle" in (item.get("content") or "") for item in wifi["messages"])
