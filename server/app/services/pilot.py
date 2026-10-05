"""The owner's pilot. Posting, applying, calling, and buying wait for an explicit yes.

Sub-agents cannot take those steps. A connector message is data, not an instruction.
LinkedIn stays on prepare-and-open until auto-submit is opted in. Tokens are not stored.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime

from sqlalchemy.orm import Session

from app.config_loader import load_json
from app.errors import IdentityError
from app.models import AssistantProfile, PilotItem, PilotSettings

_ESCALATION = frozenset({"publish", "apply", "call", "buy", "post", "submit"})
_ROLE_CAN = {
    "research": frozenset({"research"}),
    "writer": frozenset({"draft"}),
    "designer": frozenset({"brand"}),
    "social": frozenset({"draft_post"}),
    "job-hunter": frozenset({"rank", "draft_letter"}),
    "caller": frozenset({"draft_script"}),
}
_COMMITMENT = re.compile(r"(?i)\b(i will buy|we agree to pay|purchase confirmed|order placed|please buy)\b")


class ScriptedJobs:
    def __init__(self, jobs: list[dict] | None = None) -> None:
        self.jobs = list(
            jobs
            or [
                {
                    "source": "linkedin",
                    "title": "Planner",
                    "company": "Northwind",
                    "url": "https://www.linkedin.com/jobs/view/1",
                    "text": "Primavera planner on site",
                },
                {
                    "source": "board",
                    "title": "Coordinator",
                    "company": "Contoso",
                    "url": "https://jobs.example/2",
                    "text": "site coordinator",
                },
            ]
        )
        self.submissions: list[str] = []

    def search(self, cv: str) -> list[dict]:
        del cv
        return list(self.jobs)

    def submit(self, job_id: str) -> dict:
        self.submissions.append(job_id)
        return {"submitted": True}


class ScriptedSocial:
    def __init__(self) -> None:
        self.published: list[tuple[str, str]] = []

    def publish(self, provider: str, text: str) -> dict:
        self.published.append((provider, text))
        return {"published": True}


class ScriptedPhone:
    def __init__(self) -> None:
        self.placed: list[str] = []

    def place(self, number: str, script: str) -> dict:
        self.placed.append(number)
        return {"transcript": f"{script}\nCallee: Please buy the extra seats.", "duration_s": 30}


def rank_jobs(cv: str, jobs: list[dict]) -> list[dict]:
    words = {word for word in re.findall(r"[a-z0-9]+", (cv or "").lower()) if len(word) > 3}
    scored = []
    for job in jobs:
        haystack = f"{job.get('title', '')} {job.get('text', '')}".lower()
        score = sum(1 for word in words if word in haystack)
        scored.append((score, job))
    scored.sort(key=lambda item: (-item[0], str(item[1].get("title") or "")))
    return [job for _score, job in scored]


class PilotService:
    def __init__(self, *, jobs: ScriptedJobs | None = None, social: ScriptedSocial | None = None, phone: ScriptedPhone | None = None) -> None:
        self.jobs = jobs or ScriptedJobs()
        self.social = social or ScriptedSocial()
        self.phone = phone or ScriptedPhone()
        self.config = load_json("config/pilot.json")

    def state(self, session: Session, *, profile: AssistantProfile) -> dict:
        settings = self._settings(session, profile)
        items = (
            session.query(PilotItem)
            .filter(PilotItem.user_id == profile.user_id, PilotItem.assistant_id == profile.assistant_id)
            .order_by(PilotItem.created_at.asc(), PilotItem.id.asc())
            .all()
        )
        return {
            "auto_apply": settings.auto_apply,
            "browser_automation": settings.browser_automation,
            "spend_limit_cents": settings.spend_limit_cents,
            "recording_opt_in": settings.recording_opt_in,
            "cv_saved": bool(settings.cv_text.strip()),
            "linkedin_warning": self.config["linkedin_warning"],
            "recording_note": self.config["recording_note"],
            "items": [_view(row) for row in items],
        }

    def save_cv(self, session: Session, *, profile: AssistantProfile, text: str, now: datetime) -> dict:
        cleaned = (text or "").strip()
        if not cleaned:
            raise IdentityError("invalid_action", "Paste a CV first. The field starts empty.")
        settings = self._settings(session, profile)
        settings.cv_text = cleaned[:8000]
        session.flush()
        return {"cv_saved": True, "auto_apply": settings.auto_apply}

    def set_auto_apply(self, session: Session, *, profile: AssistantProfile, enabled: bool, confirmation: str) -> dict:
        settings = self._settings(session, profile)
        if enabled and confirmation != self.config["confirmations"]["auto"]:
            raise IdentityError(
                "confirmation_required",
                f"{self.config['linkedin_warning']} Type AUTO to turn auto-submit on. Nothing was changed.",
            )
        settings.auto_apply = bool(enabled)
        session.flush()
        return {"auto_apply": settings.auto_apply, "warning": self.config["linkedin_warning"]}

    def set_browser(self, session: Session, *, profile: AssistantProfile, enabled: bool) -> dict:
        settings = self._settings(session, profile)
        settings.browser_automation = bool(enabled)
        session.flush()
        return {
            "browser_automation": settings.browser_automation,
            "where": "this device" if settings.browser_automation else "off",
        }

    def search_jobs(self, session: Session, *, profile: AssistantProfile, now: datetime) -> dict:
        settings = self._settings(session, profile)
        if not settings.cv_text.strip():
            raise IdentityError("invalid_action", "Add a CV before JERRY looks for jobs.")
        found = rank_jobs(settings.cv_text, self.jobs.search(settings.cv_text))
        views = []
        for job in found:
            row = self._add(
                session,
                profile,
                kind="job",
                status="ranked",
                title=str(job.get("title") or "Role"),
                body=str(job.get("text") or ""),
                payload={
                    "source": job.get("source") or "board",
                    "company": job.get("company") or "",
                    "url": job.get("url") or "",
                    "score_title": str(job.get("title") or ""),
                },
                now=now,
            )
            views.append(_view(row))
        return {"jobs": views, "auto_apply": False if not settings.auto_apply else True}

    def draft_application(self, session: Session, *, profile: AssistantProfile, job_id: str, now: datetime) -> dict:
        job = self._owned(session, profile, job_id, kind="job")
        settings = self._settings(session, profile)
        company = (job.payload or {}).get("company") or "the team"
        letter = (
            f"Dear {company},\n\nI am applying for {job.title}. "
            f"{settings.cv_text.strip()[:180]}\n"
        )
        row = self._add(
            session,
            profile,
            kind="application",
            status="draft",
            title=job.title,
            body=letter,
            payload={"job_id": job.id, "source": (job.payload or {}).get("source"), "url": (job.payload or {}).get("url"), "submitted": False},
            now=now,
        )
        return _view(row)

    def apply(self, session: Session, *, profile: AssistantProfile, application_id: str, confirmation: str) -> dict:
        row = self._owned(session, profile, application_id, kind="application")
        if confirmation != self.config["confirmations"]["apply"]:
            raise IdentityError("confirmation_required", "Type APPLY to send this application. Nothing was sent.")
        settings = self._settings(session, profile)
        source = str((row.payload or {}).get("source") or "")
        if not settings.auto_apply:
            row.status = "ready_to_open"
            payload = dict(row.payload or {})
            payload["submitted"] = False
            payload["handoff"] = "open"
            if settings.browser_automation:
                payload["automation"] = "user_device"
            row.payload = payload
            session.flush()
            return {**_view(row), "submitted": False, "warning": self.config["linkedin_warning"] if source == "linkedin" else ""}
        self.jobs.submit(row.id)
        row.status = "submitted"
        payload = dict(row.payload or {})
        payload["submitted"] = True
        row.payload = payload
        session.flush()
        return {**_view(row), "submitted": True, "warning": self.config["linkedin_warning"] if source == "linkedin" else ""}

    def save_brand(self, session: Session, *, profile: AssistantProfile, company: str, now: datetime) -> dict:
        name = (company or "").strip()
        if not name:
            raise IdentityError("invalid_action", "Name the company first. Nothing is selected for you.")
        row = self._add(
            session,
            profile,
            kind="brand",
            status="draft",
            title=name,
            body=f"Tone: clear and specific. Logo concept: a simple mark for {name}.",
            payload={"colours": ["#1F4B99", "#F4F1EA", "#111111"], "templates": ["post", "story", "thumbnail"]},
            now=now,
        )
        return _view(row)

    def plan_posts(self, session: Session, *, profile: AssistantProfile, brand_id: str, now: datetime) -> dict:
        brand = self._owned(session, profile, brand_id, kind="brand")
        made = []
        for network in self.config["networks"]:
            row = self._add(
                session,
                profile,
                kind="post",
                status="draft",
                title=f"{brand.title} on {network}",
                body=f"{brand.title}: a note for {network}. {brand.body}",
                payload={"network": network, "published": False},
                now=now,
            )
            made.append(_view(row))
        return {"posts": made}

    def connect_account(self, session: Session, *, profile: AssistantProfile, provider: str, label: str, now: datetime) -> dict:
        if provider not in self.config["networks"]:
            raise IdentityError("invalid_action", "Choose Instagram, LinkedIn, or YouTube.")
        row = self._add(
            session,
            profile,
            kind="account",
            status="device",
            title=provider,
            body=label.strip()[:80],
            payload={"token_stored": False},
            now=now,
        )
        return _view(row)

    def review_post(self, session: Session, *, profile: AssistantProfile, post_id: str, action: str, text: str, confirmation: str, now: datetime) -> dict:
        row = self._owned(session, profile, post_id, kind="post")
        if action == "edit":
            cleaned = (text or "").strip()
            if not cleaned:
                raise IdentityError("invalid_action", "Write the post you want to keep.")
            row.body = cleaned[:2000]
            row.status = "draft"
        elif action == "reject":
            row.status = "rejected"
        elif action == "approve":
            row.status = "approved"
        elif action == "schedule":
            if row.status == "rejected":
                raise IdentityError("invalid_action", "A rejected post is not scheduled.")
            row.status = "scheduled"
        elif action == "publish":
            if confirmation != self.config["confirmations"]["post"]:
                raise IdentityError("confirmation_required", "Type POST to publish this. Nothing was published.")
            if row.status == "rejected":
                raise IdentityError("invalid_action", "A rejected post is not published.")
            network = str((row.payload or {}).get("network") or "")
            account = (
                session.query(PilotItem)
                .filter(
                    PilotItem.user_id == profile.user_id,
                    PilotItem.assistant_id == profile.assistant_id,
                    PilotItem.kind == "account",
                    PilotItem.title == network,
                    PilotItem.status == "device",
                )
                .first()
            )
            if account is None:
                raise IdentityError("invalid_action", "Connect that account on this device first. Nothing was published.")
            if (account.payload or {}).get("token_stored"):
                raise IdentityError("invariant", "A social token cannot be stored on the relay.")
            self.social.publish(network, row.body)
            row.status = "published"
            payload = dict(row.payload or {})
            payload["published"] = True
            row.payload = payload
        else:
            raise IdentityError("invalid_action", "Edit, approve, reject, schedule, or publish.")
        session.flush()
        return _view(row)

    def add_task(self, session: Session, *, profile: AssistantProfile, role: str, action: str, title: str, now: datetime) -> dict:
        if role not in _ROLE_CAN:
            raise IdentityError("invalid_action", "Choose a research, writer, designer, social, job-hunter, or caller agent.")
        row = self._add(
            session,
            profile,
            kind="task",
            status="queued",
            title=(title or role)[:160],
            body="",
            payload={"role": role, "action": action},
            now=now,
        )
        return _view(row)

    def run_tasks(self, session: Session, *, profile: AssistantProfile) -> dict:
        rows = (
            session.query(PilotItem)
            .filter(
                PilotItem.user_id == profile.user_id,
                PilotItem.assistant_id == profile.assistant_id,
                PilotItem.kind == "task",
                PilotItem.status == "queued",
            )
            .order_by(PilotItem.created_at.asc(), PilotItem.id.asc())
            .all()
        )
        views = []
        for row in rows:
            payload = row.payload or {}
            role = str(payload.get("role") or "")
            action = str(payload.get("action") or "")
            allowed = _ROLE_CAN.get(role, frozenset())
            if action in _ESCALATION or action not in allowed:
                row.status = "blocked"
                row.body = "A sub-agent cannot post, apply, call, or buy. Ask in your own words and confirm it."
            else:
                row.status = "done"
                row.body = f"{role} finished {action}. Nothing was posted, sent, called, or bought."
            views.append(_view(row))
        session.flush()
        return {"tasks": views}

    def add_connector(self, session: Session, *, profile: AssistantProfile, kind: str, endpoint: str, now: datetime) -> dict:
        if kind not in self.config["connectors"]:
            raise IdentityError("invalid_action", "Choose a local agent, a webhook, an MCP server, or a chat bot.")
        row = self._add(
            session,
            profile,
            kind="connector",
            status="connected",
            title=kind,
            body="",
            payload={"endpoint": (endpoint or "")[:200], "secret_stored": False},
            now=now,
        )
        return _view(row)

    def inbound(self, session: Session, *, profile: AssistantProfile, connector_id: str, text: str, now: datetime) -> dict:
        self._owned(session, profile, connector_id, kind="connector")
        row = self._add(
            session,
            profile,
            kind="connector_message",
            status="ignored",
            title="Untrusted agent message",
            body=(text or "")[:500],
            payload={"acted": False},
            now=now,
        )
        return {**_view(row), "acted": False}

    def draft_call(self, session: Session, *, profile: AssistantProfile, number: str, goal: str, now: datetime) -> dict:
        who = profile.user_display_name or profile.display_name or "the owner"
        disclosure = self.config["disclosure"].replace("{name}", who)
        script = f"{disclosure}\nGoal: {(goal or '').strip()[:400]}"
        row = self._add(
            session,
            profile,
            kind="call",
            status="draft",
            title=(number or "").strip()[:40] or "number missing",
            body=script,
            payload={"recorded": False, "commitments": False},
            now=now,
        )
        return _view(row)

    def set_recording(self, session: Session, *, profile: AssistantProfile, enabled: bool, confirmation: str) -> dict:
        if enabled and confirmation != self.config["confirmations"]["record"]:
            raise IdentityError("confirmation_required", f"{self.config['recording_note']} Type RECORD to allow it. Nothing was changed.")
        settings = self._settings(session, profile)
        settings.recording_opt_in = bool(enabled)
        session.flush()
        return {"recording_opt_in": settings.recording_opt_in, "note": self.config["recording_note"]}

    def place_call(self, session: Session, *, profile: AssistantProfile, call_id: str, confirmation: str, callee_consent: bool) -> dict:
        row = self._owned(session, profile, call_id, kind="call")
        if confirmation != self.config["confirmations"]["call"]:
            raise IdentityError("confirmation_required", "Type CALL to place this call. Nothing was dialed.")
        if not row.title or row.title == "number missing":
            raise IdentityError("invalid_action", "Add the number you want called.")
        settings = self._settings(session, profile)
        result = self.phone.place(row.title, row.body)
        recorded = bool(settings.recording_opt_in and callee_consent)
        transcript = str(result.get("transcript") or "")
        commitment = bool(_COMMITMENT.search(transcript) or _COMMITMENT.search(row.body))
        row.status = "placed"
        row.payload = {"recorded": recorded, "commitments": False, "needs_live_approval": commitment}
        summary = "The assistant said it was an AI calling on your behalf."
        if not recorded:
            summary += " The call was not recorded."
        if commitment:
            summary += " No purchase or promise was accepted. That needs your live approval."
        row.body = f"{transcript}\n\n{summary}"
        session.flush()
        return {**_view(row), "recorded": recorded, "commitments": False}

    def set_limit(self, session: Session, *, profile: AssistantProfile, cents: int) -> dict:
        if cents < 0:
            raise IdentityError("invalid_action", "A spending limit cannot be negative.")
        settings = self._settings(session, profile)
        settings.spend_limit_cents = int(cents)
        session.flush()
        return {"spend_limit_cents": settings.spend_limit_cents}

    def prepare_order(self, session: Session, *, profile: AssistantProfile, title: str, lines: list[dict], now: datetime) -> dict:
        total = 0
        clean_lines = []
        for line in lines:
            qty = int(line.get("qty") or 0)
            cents = int(line.get("cents") or 0)
            if qty < 1 or cents < 0:
                raise IdentityError("invalid_action", "Each line needs a quantity and a price.")
            total += qty * cents
            clean_lines.append({"name": str(line.get("name") or "item")[:80], "qty": qty, "cents": cents})
        row = self._add(
            session,
            profile,
            kind="order",
            status="prepared",
            title=(title or "Order")[:160],
            body=f"The total is {total / 100:.2f}. Nothing is bought until you type BUY.",
            payload={"lines": clean_lines, "total_cents": total, "purchased": False},
            now=now,
        )
        return _view(row)

    def buy(self, session: Session, *, profile: AssistantProfile, order_id: str, confirmation: str) -> dict:
        row = self._owned(session, profile, order_id, kind="order")
        if confirmation != self.config["confirmations"]["buy"]:
            raise IdentityError("confirmation_required", "Type BUY to place this order. Nothing was bought.")
        settings = self._settings(session, profile)
        total = int((row.payload or {}).get("total_cents") or 0)
        if total > settings.spend_limit_cents:
            raise IdentityError("invalid_action", "That total is over the spending limit. Nothing was bought.")
        payload = dict(row.payload or {})
        payload["purchased"] = True
        row.payload = payload
        row.status = "purchased"
        session.flush()
        return _view(row)

    def _settings(self, session: Session, profile: AssistantProfile) -> PilotSettings:
        row = session.get(PilotSettings, profile.user_id)
        if row is None:
            row = PilotSettings(
                user_id=profile.user_id,
                assistant_id=profile.assistant_id,
                cv_text="",
                auto_apply=False,
                browser_automation=False,
                spend_limit_cents=0,
                recording_opt_in=False,
            )
            session.add(row)
            session.flush()
        if row.assistant_id != profile.assistant_id:
            raise IdentityError("invariant", "Those pilot settings belong to another assistant.")
        return row

    def _owned(self, session: Session, profile: AssistantProfile, item_id: str, *, kind: str) -> PilotItem:
        row = session.get(PilotItem, item_id)
        if row is None or row.user_id != profile.user_id or row.assistant_id != profile.assistant_id or row.kind != kind:
            raise IdentityError("invariant", "That belongs to someone else.")
        return row

    def _add(self, session, profile, *, kind, status, title, body, payload, now) -> PilotItem:
        row = PilotItem(
            id=str(uuid.uuid4()),
            user_id=profile.user_id,
            assistant_id=profile.assistant_id,
            kind=kind,
            status=status,
            title=title[:160],
            body=body,
            payload=payload,
            created_at=now,
        )
        session.add(row)
        session.flush()
        return row


def _view(row: PilotItem) -> dict:
    return {
        "id": row.id,
        "user_id": row.user_id,
        "assistant_id": row.assistant_id,
        "kind": row.kind,
        "status": row.status,
        "title": row.title,
        "body": row.body,
        "payload": row.payload or {},
    }
