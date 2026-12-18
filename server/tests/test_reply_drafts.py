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
