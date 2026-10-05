"""Phase 10: reminders, alarms, calendar, and the morning briefing."""

from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app.main import create_app
from app.models import CalendarEvent, Device, ScheduleItem
from app.services.briefing import briefing_line
from app.services.chat_service import ChatService, ModelConfig
from app.services.llm_client import LlmTurn, ScriptedLlm, ToolCall
from app.services.schedule_service import ScheduleService
from app.services.when_text import WhenError, parse_when
from app.settings import Settings
from tests.conftest import NOW

MODEL = ModelConfig(base_url="https://models.example/v1", model="example-model", api_key="sk-test-secret")


def test_natural_language_times_use_the_persons_timezone():
    due = parse_when("tomorrow at 8", now=NOW, zone="Asia/Kolkata")
    assert due == datetime(2026, 10, 6, 2, 30, 0)
    assert parse_when("in 2 hours", now=NOW, zone="UTC") == NOW + timedelta(hours=2)
    assert parse_when("at 7:30am", now=NOW, zone="UTC") == datetime(2026, 10, 6, 7, 30, 0)
    try:
        parse_when("today at 3pm", now=datetime(2026, 10, 5, 16, 0, 0), zone="UTC")
    except WhenError as exc:
        assert "already passed" in str(exc)
    else:
        raise AssertionError("a past time should be refused")


def test_a_phone_reminder_shows_up_for_the_laptop(db, world):
    schedule = ScheduleService(world.svc)
    created = schedule.create_item(
        db,
        user_id=world.seed.user_id,
        now=NOW,
        kind="reminder",
        title="Call the school",
        when="tomorrow at 8",
        timezone="Asia/Kolkata",
        device_id=world.seed.phone_device_id,
    )
    listed = schedule.list_items(db, user_id=world.seed.user_id)
    assert listed["items"][0]["id"] == created["id"]
    assert listed["items"][0]["source_device_id"] == world.seed.phone_device_id
    assert listed["items"][0]["due_at"] == "2026-10-06T02:30:00"
    updated = schedule.update_item(
        db,
        user_id=world.seed.user_id,
        item_id=created["id"],
        now=NOW,
        title="Call the clinic",
    )
    assert updated["title"] == "Call the clinic"
    assert updated["version"] == 2
    removed = schedule.delete_item(db, user_id=world.seed.user_id, item_id=created["id"])
    assert removed["deleted"] is True
    assert schedule.list_items(db, user_id=world.seed.user_id)["items"] == []


def test_morning_briefing_follows_the_voice_profile(db, world):
    profile = world.svc.get_profile(db, user_id=world.seed.user_id)
    profile.user_display_name = "Alex"
    profile.formality = "medium"
    profile.humor_level = "medium"
    profile.response_length = "medium"
    profile.tone = "warm"
    schedule = ScheduleService(world.svc)
    for hour, title in ((9, "School"), (10, "Dentist"), (11, "Package")):
        schedule.create_item(
            db,
            user_id=world.seed.user_id,
            now=NOW,
            kind="reminder",
            title=title,
            when=f"today at {hour}",
            timezone="UTC",
        )
    spoken = schedule.briefing(db, user_id=world.seed.user_id, now=NOW, timezone="UTC")
    assert spoken["speech"] == "Good morning, Alex. You have three important things today."
    assert spoken["count"] == 3
    profile.formality = "high"
    profile.response_length = "short"
    formal = schedule.briefing(db, user_id=world.seed.user_id, now=NOW, timezone="UTC")
    assert formal["speech"] == "Good morning, Alex. Three matters today."
    assert briefing_line(
        user_name="Alex",
        count=0,
        titles=[],
        formality="medium",
        humor="medium",
        length="medium",
        tone="warm",
        hour=8,
    ) == "Good morning, Alex. You have a clear day."


def test_the_model_can_save_a_reminder_without_a_laptop_command(db, world):
    profile = world.svc.get_profile(db, user_id=world.seed.user_id)
    profile.user_display_name = "Alex"
    llm = ScriptedLlm(
        [
            LlmTurn(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="call-1",
                        name="create_reminder",
                        arguments={"title": "School", "when": "tomorrow at 8", "timezone": "Asia/Kolkata"},
                    )
                ],
            ),
            LlmTurn(content="I'll remind you about school tomorrow at 8."),
        ]
    )
    chat = ChatService(world.svc, llm=llm)
    device = db.get(Device, world.seed.phone_device_id)
    result = chat.reply(
        db,
        user_id=world.seed.user_id,
        token=world.seed.token,
        device=device,
        text="Remind me tomorrow at 8 about school.",
        channel="user_text",
        now=NOW,
        model=MODEL,
        target_device_id=None,
        timezone="Asia/Kolkata",
    )
    assert result["reply"] == "I'll remind you about school tomorrow at 8."
    assert result["tools"][0]["status"] == "saved"
    assert result["tools"][0]["title"] == "School"
    assert db.query(ScheduleItem).filter(ScheduleItem.user_id == world.seed.user_id).count() == 1
    alarm = chat.execute_tools(
        db,
        user_id=world.seed.user_id,
        token=world.seed.token,
        device=device,
        calls=[ToolCall(id="call-2", name="set_alarm", arguments={"title": "Wake", "when": "at 7:30am", "timezone": "UTC"})],
        now=NOW,
        target_device_id=None,
        timezone="UTC",
    )
    assert alarm["tools"][0]["kind"] == "alarm"
    assert alarm["tools"][0]["status"] == "saved"
    event = chat.execute_tools(
        db,
        user_id=world.seed.user_id,
        token=world.seed.token,
        device=device,
        calls=[ToolCall(id="call-3", name="add_calendar_event", arguments={"title": "Standup", "when": "tomorrow at 9", "timezone": "UTC"})],
        now=NOW,
        target_device_id=None,
        timezone="UTC",
    )
    assert event["tools"][0]["status"] == "needs_device"
    assert db.query(CalendarEvent).count() == 1
    refused = chat.execute_tools(
        db,
        user_id=world.seed.user_id,
        token=world.seed.token,
        device=device,
        calls=[ToolCall(id="call-4", name="create_reminder", arguments={"title": "Nope", "when": "sometime"})],
        now=NOW,
        target_device_id=None,
        timezone="UTC",
    )
    assert refused["tools"][0]["status"] == "rejected"


def test_schedule_http_is_the_same_list_for_both_devices(tmp_path):
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'schedule.db'}"))
    with TestClient(app) as client:
        registered = client.post(
            "/v1/auth/register",
            json={"email": "schedule@example.com", "password": "correct-horse", "device_name": "Phone", "platform": "android"},
        )
        assert registered.status_code == 200
        phone = registered.json()
        headers = {"Authorization": f"Bearer {phone['token']}"}
        client.post("/v1/identity/profile", headers=headers, json={})
        created = client.post(
            "/v1/schedule/items",
            headers=headers,
            json={"kind": "reminder", "title": "School", "when": "tomorrow at 8", "timezone": "UTC"},
        )
        assert created.status_code == 200
        listed = client.get("/v1/schedule/items", headers=headers)
        assert listed.status_code == 200
        assert listed.json()["items"][0]["title"] == "School"
        paired = client.post("/v1/auth/pairing-codes", headers=headers)
        laptop = client.post(
            "/v1/auth/pair",
            json={"code": paired.json()["code"], "device_name": "Home laptop", "platform": "macos"},
        )
        assert laptop.status_code == 200
        laptop_headers = {"Authorization": f"Bearer {laptop.json()['token']}"}
        again = client.get("/v1/schedule/items", headers=laptop_headers)
        assert again.status_code == 200
        assert again.json()["items"][0]["title"] == "School"
        assert again.json()["items"][0]["id"] == created.json()["id"]
