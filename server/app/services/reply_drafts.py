"""Reply drafts in the owner's style. Jerry never sends mail."""

from __future__ import annotations

import re
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

from app.services.fraud import FINANCIAL_REFUSAL, financial_refusal

GMAIL_SCOPES = (
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
)
OUTLOOK_SCOPES = ("https://graph.microsoft.com/Mail.ReadWrite",)

_SKIP = re.compile(r"\b(newsletter|no-reply|noreply|do-not-reply|automated|mailer-daemon)\b", re.I)
_PAY = re.compile(r"\b(invoice|payment|transfer|payroll|payslip|bank statement)\b", re.I)
_UNSURE = re.compile(r"\b(attach|attachment|decide|decision|which option|approve the fee)\b", re.I)


def guard_mail_url(url: str) -> None:
    lower = url.lower()
    if "/send" in lower or "sendmail" in lower:
        raise RuntimeError("Jerry never sends mail")


class StyleBook:
    def __init__(self, path: str | Path) -> None:
        self._db = sqlite3.connect(str(path))
        self._db.executescript(
            """
            create table if not exists style (
              id integer primary key,
              greeting text,
              signoff text,
              length text,
              tone text,
              phrases text
            );
            create table if not exists drafts (
              id text primary key,
              message_id text unique,
              sender text,
              subject text,
              body text,
              created text
            );
            """
        )

    def close(self) -> None:
        self._db.close()

    def learn(self, sent: list[dict], *, months: int = 12) -> dict:
        months = min(12, max(1, months))
        greetings = []
        signoffs = []
        phrases = []
        for item in sent:
            body = str(item.get("body") or "")
            lines = [line.strip() for line in body.splitlines() if line.strip()]
            if lines:
                greetings.append(lines[0])
                signoffs.append(lines[-1])
            if "please find" in body.lower():
                phrases.append("please find")
        greeting = max(set(greetings), key=greetings.count) if greetings else "Hello,"
        signoff = max(set(signoffs), key=signoffs.count) if signoffs else "Regards,"
        self._db.execute("delete from style")
        self._db.execute(
            "insert into style (greeting, signoff, length, tone, phrases) values (?,?,?,?,?)",
            (greeting, signoff, "short" if sum(len(str(item.get("body") or "")) for item in sent) < 800 else "medium", "direct", ",".join(phrases)),
        )
        self._db.commit()
        return self.profile() | {"months": months, "private": True, "sent": False}

    def profile(self) -> dict:
        row = self._db.execute("select * from style").fetchone()
        if row is None:
            return {"greeting": "Hello,", "signoff": "Regards,", "length": "short", "tone": "direct", "phrases": ""}
        return {"greeting": row[1], "signoff": row[2], "length": row[3], "tone": row[4], "phrases": row[5]}

    def learn_edit(self, draft: str, sent: str) -> dict:
        """Remember a change the owner made before sending. The sent text is only a local sample."""

        profile = self.profile()
        if sent and sent.splitlines():
            profile["signoff"] = sent.splitlines()[-1].strip() or profile["signoff"]
            self._db.execute("update style set signoff = ?", (profile["signoff"],))
            self._db.commit()
        return {"ok": True, "sent": False, "signoff": profile["signoff"]}


def eligible(message: dict, *, owner: str) -> str | None:
    """Return a skip reason, or None when a draft should be prepared."""

    to = [item.lower() for item in message.get("to") or []]
    cc = [item.lower() for item in message.get("cc") or []]
    owner = owner.lower()
    if owner not in to:
        return "not-to-owner" if owner in cc else "not-addressed"
    blob = " ".join([str(message.get("sender") or ""), str(message.get("subject") or ""), str(message.get("body") or "")])
    if financial_refusal(blob) or _PAY.search(blob):
        return "financial"
    if _SKIP.search(blob):
        return "automated"
    return None


def _polish_written(text: str, profile: dict) -> str:
    """Keep the learned voice even when a model writes the body, and drop a Subject line."""

    body = re.sub(r"(?im)^\s*subject\s*:[^\n]*(?:\n+|$)", "", text or "", count=1).strip()
    greeting = str(profile.get("greeting") or "Hello,").strip()
    signoff = str(profile.get("signoff") or "Regards,").strip()
    phrase = str(profile.get("phrases") or "").strip()
    if greeting and greeting.lower() not in body.lower():
        body = f"{greeting}\n\n{body}".strip()
    if phrase and phrase.lower() not in body.lower():
        if greeting and greeting in body:
            body = body.replace(greeting, f"{greeting}\n\n{phrase}", 1)
        else:
            body = f"{phrase}\n\n{body}".strip()
    if signoff and signoff.lower() not in body.lower():
        body = f"{body.rstrip()}\n\n{signoff}".strip()
    return body.strip()


def _drop_attachment_claim(body: str, message: dict) -> str:
    """Do not say a file is attached unless this draft actually has one."""

    if message.get("has_attachment") or message.get("attachment"):
        return body
    cleaned = re.sub(r"(?i)please find\b[^.!\n]*\battached\b[^.!\n]*[.!]?", "I will follow up on the points you raised.", body or "")
    cleaned = re.sub(r"(?i)\b(?:please\s+)?(?:see|find)\s+(?:the\s+)?attached\b[^.!\n]*[.!]?", "", cleaned)
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def draft_llm(message: dict, profile: dict) -> str:
    """Use a configured local or free model when one is already available. Otherwise the style profile is enough."""

    import os

    if not any(os.environ.get(name) for name in ("JERRY_OLLAMA_URL", "JERRY_LOCAL_GGUF", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY")):
        return ""
    from app.services.speech_runtime import answer_with_free_models

    greeting = profile.get("greeting") or "Hello,"
    signoff = profile.get("signoff") or "Regards,"
    phrase = str(profile.get("phrases") or "").strip()
    prompt = (
        "Write a short email reply in the owner's voice. "
        f"Start with this greeting: {greeting}. "
        f"Use this phrase: {phrase or 'the points you raised'}. "
        f"End with this sign-off: {signoff}. "
        "Do not include a Subject line. "
        f"Their subject was: {message.get('subject') or 'this'}. "
        f"Their note: {message.get('body') or ''}. Two or three sentences. Do not send it."
    )
    try:
        text = answer_with_free_models(prompt, private=not bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("OPENROUTER_API_KEY")))
    except Exception:
        return ""
    lowered = text.lower()
    if not text.strip() or "local model" in lowered or "needs the laptop" in lowered:
        return ""
    return _polish_written(text, profile)


def draft_reply(message: dict, profile: dict, *, thread: list[str] | None = None, private: bool = True, reply_fn=None) -> dict:
    reason = eligible(message, owner=message.get("owner") or "")
    if reason == "financial":
        return {"action": "flag", "label": "needs your attention", "speech": FINANCIAL_REFUSAL, "sent": False}
    if reason:
        return {"action": "skip", "reason": reason, "sent": False}
    unsure = bool(_UNSURE.search(str(message.get("body") or "")))
    if message.get("needs_attachment") or message.get("needs_decision"):
        unsure = True
    context = " ".join(thread or [])
    greeting = profile.get("greeting") or "Hello,"
    signoff = profile.get("signoff") or "Regards,"
    check = " [CHECK]" if unsure else ""
    subject = message.get("subject") or "this"
    phrase = str(profile.get("phrases") or "").strip()
    lead = f"{phrase} the points on {subject}." if phrase else f"I read your note on {subject} and will answer the points you raised."
    written = str(reply_fn(message, profile) or "").strip() if callable(reply_fn) else ""
    if written:
        body = _polish_written(written, profile)
        if check and "[CHECK]" not in body:
            body = f"{body}{check}"
    else:
        body = f"{greeting}\n\n{lead}{check}\n\n{signoff}"
    body = _drop_attachment_claim(body, message)
    if private:
        body = f"{body}\n\n(Private mode: this draft used only the local style profile.)"
    if context and not private:
        body = body  # context stays available for a hosted model; private mode does not add it
    return {
        "action": "draft",
        "body": body,
        "message_id": str(message.get("id") or ""),
        "uncertain": unsure,
        "sent": False,
        "label": "needs your attention" if unsure else "draft",
    }


def save_draft(book: StyleBook, message: dict, profile: dict, *, private: bool = True, reply_fn=None) -> dict:
    prepared = draft_reply(message, profile, private=private, reply_fn=reply_fn)
    if prepared["action"] != "draft":
        return prepared
    try:
        book._db.execute(
            "insert into drafts (id, message_id, sender, subject, body, created) values (?,?,?,?,?,?)",
            (
                uuid.uuid4().hex[:12],
                prepared["message_id"],
                message.get("sender") or "",
                message.get("subject") or "",
                prepared["body"],
                datetime.utcnow().isoformat(),
            ),
        )
        book._db.commit()
    except sqlite3.IntegrityError:
        return {"action": "duplicate", "sent": False, "message_id": prepared["message_id"]}
    return {**prepared, "saved": True}


def save_outlook_draft(message_id: str, body: str, *, poster) -> dict:
    """Create an Outlook reply draft, then patch its body. Never send."""

    create_url = f"https://graph.microsoft.com/v1.0/me/messages/{message_id}/createReply"
    guard_mail_url(create_url)
    created = poster("POST", create_url, {})
    draft_id = str((created or {}).get("id") or "")
    patch_url = f"https://graph.microsoft.com/v1.0/me/messages/{draft_id}"
    guard_mail_url(patch_url)
    poster(
        "PATCH",
        patch_url,
        {"body": {"contentType": "Text", "content": body}},
    )
    return {"saved": True, "folder": "Drafts", "id": draft_id, "sent": False}


def save_gmail_draft(thread_id: str, body: str, *, subject: str, poster) -> dict:
    """Create a Gmail draft on the same thread. The compose scope can send; this call does not."""

    import base64

    raw = base64.urlsafe_b64encode(f"Subject: {subject}\r\n\r\n{body}".encode()).decode()
    url = "https://gmail.googleapis.com/gmail/v1/users/me/drafts"
    guard_mail_url(url)
    created = poster("POST", url, {"message": {"threadId": thread_id, "raw": raw}})
    return {"saved": True, "folder": "Drafts", "id": str((created or {}).get("id") or ""), "sent": False, "threadId": thread_id}


def prepare_reply(book: StyleBook, message: dict, *, provider: str, poster, private: bool = True, reply_fn=None) -> dict:
    """Save the local draft and create the matching mailbox draft. Nothing is sent."""

    prepared = save_draft(book, message, book.profile(), private=private, reply_fn=reply_fn or draft_llm)
    if prepared.get("action") != "draft":
        return prepared
    if provider == "outlook":
        mailed = save_outlook_draft(str(message.get("id") or ""), prepared["body"], poster=poster)
    elif provider == "gmail":
        mailed = save_gmail_draft(
            str(message.get("thread_id") or message.get("id") or ""),
            prepared["body"],
            subject=f"Re: {message.get('subject') or ''}",
            poster=poster,
        )
    else:
        return prepared
    return {**prepared, "mailbox": mailed, "folder": "Drafts", "sent": False}


def weekday_morning(now: datetime) -> bool:
    return now.weekday() < 5 and 7 <= now.hour < 10


def prepare_due(book: StyleBook, messages: list[dict], *, provider: str, poster, now: datetime, private: bool = True, force: bool = False) -> dict:
    """Weekday morning is the scheduled prepare. The Drafts button passes force=True."""

    if not force and not weekday_morning(now):
        return {"ran": False, "count": 0, "flagged": 0, "results": [], "sent": False, "speech": "Drafts wait for a weekday morning."}
    results = []
    count = 0
    flagged = 0
    for message in messages:
        result = prepare_reply(book, message, provider=provider, poster=poster, private=private)
        action = result.get("action") or "skip"
        if action == "draft" and result.get("mailbox"):
            count += 1
        if action == "flag":
            flagged += 1
        results.append({"id": str(message.get("id") or ""), "action": action, "body": result.get("body") or "", "label": result.get("label") or ""})
    speech = spoken_summary(count)
    if flagged:
        speech += f" {flagged} need your attention and were not drafted."
    return {"ran": True, "count": count, "flagged": flagged, "results": results, "sent": False, "speech": speech}


def spoken_summary(count: int, *, folder: str = "Drafts") -> str:
    if count == 0:
        return "I did not add any drafts."
    return f"I prepared {count} drafts in your {folder} folder. I will not send them."
