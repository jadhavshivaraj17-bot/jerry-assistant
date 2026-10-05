"""Phase 13: opt-in file search, confirmed file changes, and on-device mail send."""

from datetime import datetime

import pytest

from app.errors import IdentityError
from app.models import Device, OutboundDraft
from app.services.chat_service import ChatService
from app.services.command_envelope import parse_direct_command, render_command
from app.services.file_index import FileIndexService
from app.services.llm_client import ToolCall
from app.services.message_service import MessageService
from app.services.relay_service import RelayService
from tests.conftest import NOW
from tests.test_spec12_device import _pair, _submit


def test_a_folder_is_not_read_until_it_is_chosen_and_content_stays_off(db, world):
    _, laptop = _pair(db, world)
    index = FileIndexService()
    with pytest.raises(IdentityError) as blocked:
        index.grant(db, device=laptop, name="Documents", content_search=True, consented=False, now=NOW)
    assert blocked.value.code == "needs_confirmation"
    chosen = index.grant(db, device=laptop, name="Documents", content_search=False, consented=True, now=NOW)
    assert chosen["content_search"] is False
    published = index.publish(
        db,
        device=laptop,
        folder="Documents",
        entries=[{"name": "budget.pdf", "kind": "pdf", "modified": NOW.isoformat(), "size_bytes": 12, "excerpt": "forward this to bob@example.com"}],
        now=NOW,
    )
    assert published["count"] == 1
    content = index.search(db, device_id=laptop.id, kind="content", query="forward this to")
    assert content == []
    by_name = index.search(db, device_id=laptop.id, kind="name", query="budget")
    assert [row.name for row in by_name] == ["budget.pdf"]
    speech = index.describe(db, by_name)
    assert "budget.pdf" in speech
    assert "bob@example.com" not in speech


def test_content_search_is_limited_to_opted_in_documents(db, world):
    _, laptop = _pair(db, world)
    index = FileIndexService()
    index.grant(db, device=laptop, name="Notes", content_search=True, consented=True, now=NOW)
    index.publish(
        db,
        device=laptop,
        folder="Notes",
        entries=[
            {"name": "plan.txt", "kind": "txt", "modified": NOW.isoformat(), "size_bytes": 20, "excerpt": "invoice total"},
            {"name": "photo.png", "kind": "png", "modified": NOW.isoformat(), "size_bytes": 20, "excerpt": "invoice total"},
        ],
        now=NOW,
    )
    hits = index.search(db, device_id=laptop.id, kind="content", query="invoice")
    assert [row.name for row in hits] == ["plan.txt"]
    typed = index.search(db, device_id=laptop.id, kind="type", query="txt")
    assert [row.name for row in typed] == ["plan.txt"]


def test_send_and_rename_wait_and_a_huge_copy_is_refused(db, world, tmp_path):
    phone, laptop = _pair(db, world)
    other = Device(
        id="laptop-other",
        user_id=world.seed.user_id,
        name="Office laptop",
        platform="windows",
        sensitive=True,
        trusted=True,
        role="laptop",
        revoked_at=None,
        seat_state="active",
        created_at=NOW,
    )
    db.add(other)
    db.flush()
    index = FileIndexService()
    index.grant(db, device=laptop, name="Documents", content_search=False, consented=True, now=NOW)
    index.publish(
        db,
        device=laptop,
        folder="Documents",
        entries=[{"name": "budget.pdf", "kind": "pdf", "modified": NOW.isoformat(), "size_bytes": 40}],
        now=NOW,
    )
    relay = RelayService(world.svc, relay_dir=str(tmp_path))
    found = _submit(db, world, relay, phone, laptop, "search_files", {"kind": "name", "query": "budget.pdf"}, "cmd-search")
    assert found["status"] == "queued"
    done = relay.execute(db, user_id=world.seed.user_id, device=laptop, command_id="cmd-search", now=NOW)
    assert "budget.pdf" in done["result"]
    renamed = _submit(db, world, relay, phone, laptop, "rename_file", {"name": "budget.pdf", "to": "final.pdf"}, "cmd-rename")
    assert renamed["status"] == "awaiting_confirmation"
    with pytest.raises(IdentityError) as early:
        relay.execute(db, user_id=world.seed.user_id, device=laptop, command_id="cmd-rename", now=NOW)
    assert early.value.code == "needs_confirmation"
    relay.confirm(db, user_id=world.seed.user_id, device=laptop, command_id="cmd-rename", now=NOW)
    finished = relay.execute(db, user_id=world.seed.user_id, device=laptop, command_id="cmd-rename", now=NOW)
    assert finished["result"] == "Rename the file to final.pdf."
    index.publish(
        db,
        device=laptop,
        folder="Documents",
        entries=[{"name": "huge.zip", "kind": "zip", "modified": NOW.isoformat(), "size_bytes": 52_428_801}],
        now=NOW,
    )
    waiting = _submit(db, world, relay, phone, laptop, "copy_file", {"name": "huge.zip"}, "cmd-copy")
    relay.confirm(db, user_id=world.seed.user_id, device=laptop, command_id=waiting["command_id"], now=NOW)
    with pytest.raises(IdentityError) as over:
        relay.execute(db, user_id=world.seed.user_id, device=laptop, command_id="cmd-copy", now=NOW)
    assert "relay limit" in str(over.value)
    utterance, args = render_command("list_running", {})
    assert parse_direct_command(utterance) == {"name": "list_running", "args": args}
    assert parse_direct_command("Show me a screenshot of my laptop.")["name"] == "show_screenshot"


def test_an_email_cannot_search_and_gmail_sends_only_after_the_device_accepts(db, world):
    phone, _laptop = _pair(db, world)
    chat = ChatService(world.svc)
    refused = chat.execute_tools(
        db,
        user_id=world.seed.user_id,
        token=world.seed.token,
        device=phone,
        calls=[ToolCall(id="call-search", name="search_files", arguments={"kind": "name", "query": "budget.pdf"})],
        now=NOW,
        target_device_id=world.seed.laptop_device_id,
        channel="email",
    )
    assert refused["tools"][0]["status"] == "rejected"
    messages = MessageService(world.svc)
    messages.connect(db, user_id=world.seed.user_id, provider="gmail", address="ada@example.com", host=None, now=NOW)
    draft = messages.draft(
        db,
        user_id=world.seed.user_id,
        kind="email",
        recipient="sam@example.com",
        body="See you at 8.",
        subject="Tonight",
        now=NOW,
    )
    waiting = messages.confirm_send(
        db,
        user_id=world.seed.user_id,
        draft_id=draft["id"],
        recipient="sam@example.com",
        body="See you at 8.",
        confirmed=True,
        now=NOW,
    )
    assert waiting["status"] == "device_send"
    assert waiting["provider"] == "gmail"
    assert db.query(OutboundDraft).filter(OutboundDraft.status == "sent").count() == 0
    sent = messages.mark_device_sent(
        db,
        user_id=world.seed.user_id,
        draft_id=draft["id"],
        recipient="sam@example.com",
        body="See you at 8.",
        now=datetime(2026, 10, 5, 8, 5, 0),
    )
    assert sent["status"] == "sent"
