from pathlib import Path

from app.services.reply_drafts import StyleBook, eligible, save_draft, spoken_summary


def test_drafts_match_style_skip_financial_and_never_send(tmp_path):
    book = StyleBook(tmp_path / "style.sqlite")
    profile = book.learn(
        [
            {"sender": "owner@example.com", "body": "Hello,\n\nPlease find the note.\n\nRegards,"},
            {"sender": "owner@example.com", "body": "Hello,\n\nPlease find the update.\n\nRegards,"},
        ],
        months=6,
    )
    assert profile["greeting"] == "Hello,"
    assert profile["signoff"] == "Regards,"
    assert profile["sent"] is False
    incoming = {
        "id": "m1",
        "owner": "owner@example.com",
        "to": ["owner@example.com"],
        "cc": [],
        "sender": "site@example.com",
        "subject": "Weekly progress",
        "body": "Please confirm the dates.",
    }
    first = save_draft(book, incoming, book.profile())
    second = save_draft(book, incoming, book.profile())
    assert first["action"] == "draft" and "Hello," in first["body"] and "Regards," in first["body"]
    assert first["sent"] is False
    assert "Private mode" in first["body"]
    assert second["action"] == "duplicate"
    money = {**incoming, "id": "m2", "subject": "Invoice payment", "body": "Please transfer the invoice payment."}
    flagged = save_draft(book, money, book.profile())
    assert flagged["action"] == "flag"
    assert eligible({"to": [], "cc": ["owner@example.com"], "sender": "a", "subject": "n", "body": "hi"}, owner="owner@example.com") == "not-to-owner"
    unsure = save_draft(book, {**incoming, "id": "m3", "body": "Please attach the drawing."}, book.profile())
    assert "[CHECK]" in unsure["body"]
    assert spoken_summary(1) == "I prepared 1 drafts in your Drafts folder. I will not send them."
    book.close()


def test_prepare_reply_creates_the_mailbox_draft(tmp_path):
    from app.services.reply_drafts import prepare_reply

    book = StyleBook(tmp_path / "style.sqlite")
    book.learn([{"body": "Hello,\n\nPlease find the note.\n\nRegards,"}])
    calls = []

    def poster(method, url, body):
        calls.append((method, url))
        return {"id": "draft-9"}

    message = {
        "id": "m9",
        "thread_id": "thread-9",
        "owner": "owner@example.com",
        "to": ["owner@example.com"],
        "sender": "site@example.com",
        "subject": "Weekly progress",
        "body": "Please confirm the dates.",
    }
    outlook = prepare_reply(book, message, provider="outlook", poster=poster)
    gmail = prepare_reply(book, {**message, "id": "m10"}, provider="gmail", poster=poster)
    book.close()
    assert outlook["sent"] is False and outlook["folder"] == "Drafts"
    assert calls[0] == ("POST", "https://graph.microsoft.com/v1.0/me/messages/m9/createReply")
    assert calls[1][0] == "PATCH"
    assert gmail["mailbox"]["threadId"] == "thread-9"
    assert calls[-1][0] == "POST" and calls[-1][1].endswith("/drafts")
    assert all("/send" not in url.lower() for _, url in calls)


def test_weekday_morning_prepare_calls_the_mailbox(tmp_path, monkeypatch):
    from datetime import datetime

    from app.services.reply_drafts import prepare_due

    for name in ("GEMINI_API_KEY", "OPENROUTER_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY", "JERRY_OLLAMA_URL", "JERRY_LOCAL_GGUF"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr("app.services.reply_drafts.draft_llm", lambda message, profile: "Subject: Weekly\n\nI will reply tomorrow.")

    book = StyleBook(tmp_path / "style.sqlite")
    book.learn([{"body": "Hello,\n\nPlease find the note.\n\nRegards,"}])
    calls = []

    def poster(method, url, body):
        calls.append(method)
        return {"id": "draft-4"}

    message = {
        "id": "m4",
        "owner": "owner@example.com",
        "to": ["owner@example.com"],
        "sender": "site@example.com",
        "subject": "Weekly progress",
        "body": "Please confirm the dates.",
    }
    weekend = prepare_due(book, [message], provider="outlook", poster=poster, now=datetime(2026, 12, 19, 8))
    assert weekend["ran"] is False and calls == []
    morning = prepare_due(book, [{**message, "id": "m5"}], provider="outlook", poster=poster, now=datetime(2026, 12, 15, 8))
    assert morning["ran"] is True and morning["count"] == 1 and morning["sent"] is False
    assert calls[0] == "POST"
    calls.clear()
    mixed = prepare_due(
        book,
        [
            {**message, "id": "m5"},
            {**message, "id": "news", "sender": "noreply@example.com", "subject": "Newsletter"},
            {**message, "id": "cc", "to": [], "cc": ["owner@example.com"]},
            {**message, "id": "pay", "subject": "Payroll", "body": "Please see the payroll."},
        ],
        provider="outlook",
        poster=poster,
        now=datetime(2026, 12, 15, 8),
        force=True,
    )
    actions = {item["id"]: item["action"] for item in mixed["results"]}
    assert actions["m5"] == "duplicate"
    assert actions["news"] == "skip"
    assert actions["cc"] == "skip"
    assert actions["pay"] == "flag"
    assert calls == []
    fresh = prepare_due(
        book,
        [{**message, "id": "fresh"}],
        provider="outlook",
        poster=poster,
        now=datetime(2026, 12, 15, 8),
        force=True,
    )["results"][0]["body"]
    assert "please find" in fresh.lower()
    assert "regards," in fresh.lower()
    assert not fresh.lower().lstrip().startswith("subject:")
    book.close()


def test_draft_does_not_claim_an_attachment_it_does_not_have(tmp_path):
    from app.services.reply_drafts import draft_reply

    profile = {"greeting": "Hello,", "signoff": "Regards,", "phrases": "Please find"}
    message = {
        "id": "m-attach",
        "owner": "owner@example.com",
        "to": ["owner@example.com"],
        "sender": "site@example.com",
        "subject": "Drawing",
        "body": "Can you send the drawing?",
    }
    drafted = draft_reply(message, profile, private=False, reply_fn=lambda *_args: "Please find the drawing attached.")
    assert "attached" not in drafted["body"].lower()
    kept = draft_reply({**message, "has_attachment": True}, profile, private=False, reply_fn=lambda *_args: "Please find the drawing attached.")
    assert "attached" in kept["body"].lower()


def test_provider_drafts_use_create_reply_and_never_send():
    from app.services.reply_drafts import save_gmail_draft, save_outlook_draft

    calls = []

    def poster(method, url, body):
        calls.append((method, url, body))
        return {"id": "draft-1"}

    outlook = save_outlook_draft("msg-1", "Hello,\n\nThanks.\n\nRegards,", poster=poster)
    gmail = save_gmail_draft("thread-7", "Thanks.", subject="Re: Weekly", poster=poster)
    assert outlook["sent"] is False and outlook["folder"] == "Drafts"
    assert gmail["threadId"] == "thread-7" and gmail["sent"] is False
    assert calls[0][0] == "POST" and calls[0][1].endswith("/messages/msg-1/createReply")
    assert calls[1][0] == "PATCH" and calls[1][1].endswith("/messages/draft-1")
    assert calls[2][0] == "POST" and calls[2][1].endswith("/drafts")
    assert calls[2][2]["message"]["threadId"] == "thread-7"
    assert all("/send" not in url.lower() for _, url, _ in calls)


def test_mail_scopes_and_source_never_send():
    root = Path(__file__).resolve().parents[2]
    banned = []
    for folder in (root / "server" / "app", root / "client" / "lib", root / "config"):
      files = list(folder.rglob("*.py")) + list(folder.rglob("*.dart")) + list(folder.rglob("*.json"))
      for path in files:
        if path.name == "test_reply_drafts.py":
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for token in ("Mail.Send", "drafts.send", "messages.send", "/me/sendMail"):
            if token in text:
                banned.append(f"{path}:{token}")
    assert banned == []
    from app.services.reply_drafts import guard_mail_url

    try:
        guard_mail_url("https://graph.microsoft.com/v1.0/me/sendMail")
    except RuntimeError as exc:
        assert "never sends" in str(exc)
    else:
        raise AssertionError("send url was allowed")
