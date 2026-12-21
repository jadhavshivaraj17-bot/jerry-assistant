from fastapi.testclient import TestClient

from app.main import create_app
from app.services.knowledge import WorkKnowledge
from app.services.meetings import FALLBACK, MeetingBook
from app.settings import Settings


def test_zoom_and_teams_links_stay_in_listen_mode():
    book = MeetingBook()
    zoom = book.parse_link("https://zoom.us/j/123456789")
    assert zoom["platform"] == "zoom"
    assert zoom["web_url"] == "https://zoom.us/wc/join/123456789"
    assert zoom["mode"] == "listen"
    teams = book.parse_link("https://teams.microsoft.com/l/meetup-join/abc")
    assert teams["platform"] == "teams"
    assert book.parse_link("https://example.com/meet") is None


def test_unsure_and_financial_replies_use_the_fallback_and_wait():
    book = MeetingBook()
    unsure = book.draft(project="weekly review", question="What is the launch date?", rules=[])
    assert unsure["text"] == FALLBACK
    assert unsure["needs_confirmation"] is True
    money = book.draft(project="weekly review", question="What is my bank balance?", rules=["Be brief."])
    assert money["refused"] is True
    assert money["text"] == FALLBACK
    book.remember("weekly review", "zoom", ["The launch date is next month."], "Launch next month.")
    grounded = book.draft(project="weekly review", question="When is the launch?", rules=["Be brief."])
    assert "Launch next month" in grounded["text"]
    assert grounded["needs_confirmation"] is True
    live = book.draft(project="weekly review", question="When is the launch?", rules=["Be brief."], live_replies=True)
    assert live["needs_confirmation"] is False


def test_knowledge_import_pause_and_wipe(tmp_path):
    store = WorkKnowledge()
    assert store.context_block() == ""
    store.import_pack(
        {"profile": "Writes release notes", "workstreams": ["weekly review"], "rules": ["Be brief."], "sources": [], "preferences": []}
    )
    assert "Be brief." in store.context_block()
    store.learning = True
    store.learn("Prefer short answers.")
    store.set_paused(True)
    assert store.context_block() == ""
    store.learn("This should not stick.")
    assert store.learned == ["Prefer short answers."]
    store.wipe()
    assert store.pack is None

    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'knowledge.db'}"))
    WorkKnowledge.shared.reset()
    with TestClient(app) as client:
        imported = client.post(
            "/api/knowledge/import",
            json={"profile": "Writes release notes", "workstreams": ["weekly review"], "rules": ["Be brief."], "sources": ["the weekly notes"], "preferences": []},
        )
        assert imported.status_code == 200
        assert "Be brief." in imported.json()["context"]
        paused = client.post("/api/knowledge/pause", json={"paused": True})
        assert paused.json()["context"] == ""
        wiped = client.delete("/api/knowledge")
        assert wiped.json()["pack"] is None
        joined = client.post("/api/meetings/join", json={"link": "https://zoom.us/j/42", "project": "weekly review"})
        assert joined.status_code == 200
        assert joined.json()["platform"] == "zoom"
        client.post(
            "/api/meetings/notes",
            json={"project": "weekly review", "platform": "zoom", "lines": ["Ship the notes."], "notes": "Ship the notes."},
        )
        draft = client.post("/api/meetings/draft", json={"project": "weekly review", "question": "Should we ship?", "live_replies": False})
        assert draft.json()["needs_confirmation"] is True
        assert "Ship the notes." in draft.json()["text"]
    WorkKnowledge.shared.reset()
