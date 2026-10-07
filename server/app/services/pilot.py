"""The owner's pilot. Posting, applying, calling, and buying wait for an explicit yes.

Sub-agents cannot take those steps. A connector message is data, not an instruction.
LinkedIn stays on prepare-and-open until auto-submit is opted in. Tokens are not stored.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime

from sqlalchemy.orm import Session

from app.config_loader import load_json
from app.errors import IdentityError
from app.models import AssistantProfile, PilotItem, PilotSettings
from app.services.integrations import (
    RECORDING_LINE,
    MemoryTransport,
    apply_path,
    email_preview,
    error_message,
    exchange,
    greenhouse_apply_call,
    inbound_message,
    lever_apply_call,
    recording_allowed,
    reserve_spend,
)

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
    def __init__(
        self,
        *,
        jobs: ScriptedJobs | None = None,
        social: ScriptedSocial | None = None,
        phone: ScriptedPhone | None = None,
        transport: MemoryTransport | None = None,
    ) -> None:
        self.jobs = jobs or ScriptedJobs()
        self.social = social or ScriptedSocial()
        self.phone = phone or ScriptedPhone()
        self.transport = transport
        self.config = load_json("config/pilot.json")
        self.integrations = load_json("config/integrations.json")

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
            "recording_region": settings.recording_region,
            "inbound_enabled": settings.inbound_enabled,
            "daily_call_limit_cents": settings.daily_call_limit_cents,
            "daily_spent_cents": settings.daily_spent_cents,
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

    def set_auto_apply(
        self,
        session: Session,
        *,
        profile: AssistantProfile,
        enabled: bool,
        confirmation: str,
        confirmation_channel: str = "typed",
        device_unlocked: bool = True,
        untrusted_text: str = "",
    ) -> dict:
        settings = self._settings(session, profile)
        if enabled:
            self._owner_word(
                session,
                profile,
                confirmation=confirmation,
                expected=self.config["confirmations"]["auto"],
                channel=confirmation_channel,
                device_unlocked=device_unlocked,
                untrusted_text=untrusted_text,
                failure=f"{self.config['linkedin_warning']} Type AUTO to turn auto-submit on. Nothing was changed.",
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
                payload=_job_payload(job),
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
            payload=_application_payload(job),
            now=now,
        )
        return _view(row)

    def apply(
        self,
        session: Session,
        *,
        profile: AssistantProfile,
        application_id: str,
        confirmation: str,
        confirmation_channel: str = "typed",
        device_unlocked: bool = True,
        untrusted_text: str = "",
    ) -> dict:
        row = self._owned(session, profile, application_id, kind="application")
        self._owner_word(
            session,
            profile,
            confirmation=confirmation,
            expected=self.config["confirmations"]["apply"],
            channel=confirmation_channel,
            device_unlocked=device_unlocked,
            untrusted_text=untrusted_text,
            failure="Type APPLY to send this application. Nothing was sent.",
        )
        settings = self._settings(session, profile)
        payload = dict(row.payload or {})
        source = str(payload.get("source") or "")
        path = apply_path(payload)
        warning = self.config["linkedin_warning"] if source in {"linkedin", "indeed"} else ""
        if path == "api":
            call = self._apply_call(payload, row.body)
            preview = {"method": call.method, "url": call.url, "body": row.body, "sent": False}
            if self.transport is None:
                row.status = "confirmed"
                payload["submitted"] = False
                payload["apply_path"] = "api"
                payload["needs_device"] = True
                payload["preview"] = preview
            else:
                _sent, reply, kind = exchange(self.transport, call)
                if kind != "ok":
                    raise IdentityError("invalid_action", error_message(kind))
                self.jobs.submit(row.id)
                row.status = "submitted"
                payload["submitted"] = True
                payload["apply_path"] = "api"
                payload["needs_device"] = False
                payload["preview"] = {**preview, "sent": True}
                try:
                    payload["provider_id"] = str(json.loads(reply.body).get("id") or "")
                except json.JSONDecodeError:
                    payload["provider_id"] = ""
        elif path == "email":
            preview = email_preview(to=str(payload.get("email") or ""), subject=f"Application for {row.title}", body=row.body)
            row.status = "email_ready"
            payload["submitted"] = False
            payload["apply_path"] = "email"
            payload["needs_device"] = True
            payload["preview"] = preview
        else:
            row.status = "ready_to_open"
            payload["submitted"] = False
            payload["apply_path"] = "open"
            payload["handoff"] = "open"
            if settings.browser_automation:
                payload["automation"] = "user_device"
        row.payload = payload
        session.flush()
        return {**_view(row), "submitted": bool(payload.get("submitted")), "warning": warning}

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
            payload = {"network": network, "published": False, "media": "", "post_url": ""}
            if network == "youtube":
                payload["visibility"] = "private"
            row = self._add(
                session,
                profile,
                kind="post",
                status="draft",
                title=f"{brand.title} on {network}",
                body=f"{brand.title}: a note for {network}. {brand.body}",
                payload=payload,
                now=now,
            )
            made.append(_view(row))
        return {"posts": made}

    def connect_account(self, session: Session, *, profile: AssistantProfile, provider: str, label: str, now: datetime) -> dict:
        optional = [name for name, item in (self.integrations.get("social") or {}).items() if item.get("optional")]
        if provider not in set(self.config["networks"]) | set(optional):
            raise IdentityError("invalid_action", "Choose Instagram, LinkedIn, YouTube, or a Facebook Page.")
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

    def review_post(
        self,
        session: Session,
        *,
        profile: AssistantProfile,
        post_id: str,
        action: str,
        text: str,
        confirmation: str,
        now: datetime,
        confirmation_channel: str = "typed",
        device_unlocked: bool = True,
        untrusted_text: str = "",
    ) -> dict:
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
            self._owner_word(
                session,
                profile,
                confirmation=confirmation,
                expected=self.config["confirmations"]["post"],
                channel=confirmation_channel,
                device_unlocked=device_unlocked,
                untrusted_text=untrusted_text,
                failure="Type POST to publish this. Nothing was published.",
            )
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
            payload["preview_caption"] = row.body
            payload["preview_media"] = str(payload.get("media") or "")
            payload["needs_device"] = True
            payload["platform_status"] = "queued_on_device"
            payload["post_url"] = ""
            if network == "youtube" and not payload.get("visibility"):
                payload["visibility"] = "private"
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
        from app.services.fraud import scam_warning

        return {**_view(row), "acted": False, "warning": scam_warning(text)}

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

    def set_recording(
        self,
        session: Session,
        *,
        profile: AssistantProfile,
        enabled: bool,
        confirmation: str,
        confirmation_channel: str = "typed",
        device_unlocked: bool = True,
        untrusted_text: str = "",
    ) -> dict:
        if enabled:
            self._owner_word(
                session,
                profile,
                confirmation=confirmation,
                expected=self.config["confirmations"]["record"],
                channel=confirmation_channel,
                device_unlocked=device_unlocked,
                untrusted_text=untrusted_text,
                failure=f"{self.config['recording_note']} Type RECORD to allow it. Nothing was changed.",
            )
        settings = self._settings(session, profile)
        settings.recording_opt_in = bool(enabled)
        session.flush()
        return {"recording_opt_in": settings.recording_opt_in, "note": self.config["recording_note"]}

    def place_call(
        self,
        session: Session,
        *,
        profile: AssistantProfile,
        call_id: str,
        confirmation: str,
        callee_consent: bool,
        confirmation_channel: str = "typed",
        device_unlocked: bool = True,
        untrusted_text: str = "",
        now: datetime | None = None,
    ) -> dict:
        from app.clock import utcnow
        from app.services.fraud import assert_ai_disclosure, assert_customer_number, assert_no_redirect, touch_counterparty

        row = self._owned(session, profile, call_id, kind="call")
        self._owner_word(
            session,
            profile,
            confirmation=confirmation,
            expected=self.config["confirmations"]["call"],
            channel=confirmation_channel,
            device_unlocked=device_unlocked,
            untrusted_text=untrusted_text,
            failure="Type CALL to place this call. Nothing was dialed.",
        )
        if not row.title or row.title == "number missing":
            raise IdentityError("invalid_action", "Add the number you want called.")
        number = assert_customer_number(row.title)
        assert_ai_disclosure(row.body)
        assert_no_redirect(row.body, number)
        settings = self._settings(session, profile)
        moment = now or utcnow()
        stored, ready = touch_counterparty(settings.known_parties, "number", number, moment)
        settings.known_parties = stored
        if not ready:
            session.flush()
            raise IdentityError(
                "confirmation_required",
                "That number is new. Wait 24 hours after you first save it. Nothing was dialed.",
            )
        from app.services.integrations import call_estimate_cents

        self.authorize_live_call(session, profile=profile, estimate_cents=call_estimate_cents(), now=moment)
        recorded = recording_allowed(region=settings.recording_region, record_opt_in=settings.recording_opt_in, callee_consent=callee_consent)
        script = f"{RECORDING_LINE}\n{row.body}" if recorded else row.body
        result = self.phone.place(row.title, script)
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

    def set_region(self, session: Session, *, profile: AssistantProfile, region: str) -> dict:
        settings = self._settings(session, profile)
        settings.recording_region = (region or "").strip()[:32]
        session.flush()
        return {"recording_region": settings.recording_region, "recording_allowed": bool(settings.recording_region) and settings.recording_region.strip().lower() not in {"unknown", "off"}}

    def set_inbound(self, session: Session, *, profile: AssistantProfile, enabled: bool) -> dict:
        settings = self._settings(session, profile)
        settings.inbound_enabled = bool(enabled)
        session.flush()
        return {"inbound_enabled": settings.inbound_enabled}

    def set_daily_limit(self, session: Session, *, profile: AssistantProfile, cents: int) -> dict:
        if cents < 0:
            raise IdentityError("invalid_action", "A daily call limit cannot be negative.")
        settings = self._settings(session, profile)
        settings.daily_call_limit_cents = int(cents)
        session.flush()
        return {"daily_call_limit_cents": settings.daily_call_limit_cents}

    def authorize_live_call(self, session: Session, *, profile: AssistantProfile, estimate_cents: int, now: datetime) -> dict:
        settings = self._settings(session, profile)
        today = now.date().isoformat()
        spent, day = reserve_spend(
            limit_cents=settings.daily_call_limit_cents,
            spent_cents=settings.daily_spent_cents,
            estimate_cents=estimate_cents,
            today=today,
            spent_on=settings.spent_on,
        )
        settings.daily_spent_cents = spent
        settings.spent_on = day
        session.flush()
        return {"daily_spent_cents": settings.daily_spent_cents, "daily_call_limit_cents": settings.daily_call_limit_cents, "spent_on": settings.spent_on}

    def record_post_result(self, session: Session, *, profile: AssistantProfile, post_id: str, status: str, url: str) -> dict:
        row = self._owned(session, profile, post_id, kind="post")
        if _looks_like_token(url) or _looks_like_token(status):
            raise IdentityError("invariant", "A token cannot be stored on the relay.")
        payload = dict(row.payload or {})
        payload["platform_status"] = (status or "")[:80]
        payload["post_url"] = (url or "")[:500]
        payload["token_stored"] = False
        row.payload = payload
        session.flush()
        return _view(row)

    def take_inbound(self, session: Session, *, profile: AssistantProfile, form: dict, now: datetime) -> dict:
        settings = self._settings(session, profile)
        if not settings.inbound_enabled:
            raise IdentityError("invalid_action", "Inbound calls and texts are off. Nothing was acted on.")
        message = inbound_message(form)
        row = self._add(
            session,
            profile,
            kind="inbound",
            status="message",
            title=(message["from"] or "unknown")[:40],
            body=message["text"],
            payload={"acted": False},
            now=now,
        )
        from app.services.fraud import scam_warning

        return {**_view(row), "acted": False, "warning": scam_warning(message["text"])}

    def hangup(self, session: Session, *, profile: AssistantProfile, call_id: str) -> dict:
        row = self._owned(session, profile, call_id, kind="call")
        row.status = "hung_up"
        session.flush()
        return _view(row)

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

    def buy(
        self,
        session: Session,
        *,
        profile: AssistantProfile,
        order_id: str,
        confirmation: str,
        confirmation_channel: str = "typed",
        device_unlocked: bool = True,
        untrusted_text: str = "",
        now: datetime | None = None,
    ) -> dict:
        from app.clock import utcnow
        from app.services.fraud import charge_daily, touch_counterparty

        row = self._owned(session, profile, order_id, kind="order")
        self._owner_word(
            session,
            profile,
            confirmation=confirmation,
            expected=self.config["confirmations"]["buy"],
            channel=confirmation_channel,
            device_unlocked=device_unlocked,
            untrusted_text=untrusted_text,
            failure="Type BUY to place this order. Nothing was bought.",
        )
        settings = self._settings(session, profile)
        total = int((row.payload or {}).get("total_cents") or 0)
        moment = now or utcnow()
        spent, day = charge_daily(
            settings.daily_purchase_cents,
            settings.purchase_day,
            total,
            settings.spend_limit_cents,
            moment.date().isoformat(),
        )
        payee = (row.title or "Order").strip()
        stored, ready = touch_counterparty(settings.known_parties, "payee", payee, moment)
        settings.known_parties = stored
        if not ready:
            session.flush()
            raise IdentityError(
                "confirmation_required",
                "That payee is new. Wait 24 hours after you first save them. Nothing was bought.",
            )
        settings.daily_purchase_cents = spent
        settings.purchase_day = day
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
                recording_region="",
                inbound_enabled=False,
                daily_call_limit_cents=0,
                daily_spent_cents=0,
                spent_on="",
                known_parties="{}",
                daily_purchase_cents=0,
                purchase_day="",
            )
            session.add(row)
            session.flush()
        if row.assistant_id != profile.assistant_id:
            raise IdentityError("invariant", "Those pilot settings belong to another assistant.")
        return row

    def remember_counterparty(self, session: Session, *, profile: AssistantProfile, kind: str, value: str, seen_at: datetime) -> None:
        import json

        settings = self._settings(session, profile)
        try:
            data = json.loads(settings.known_parties or "{}")
        except json.JSONDecodeError:
            data = {}
        if not isinstance(data, dict):
            data = {}
        data[f"{kind}:{value}"] = seen_at.isoformat()
        settings.known_parties = json.dumps(data, sort_keys=True)
        session.flush()

    def _owner_word(
        self,
        session: Session,
        profile: AssistantProfile,
        *,
        confirmation: str,
        expected: str,
        channel: str,
        device_unlocked: bool,
        untrusted_text: str,
        failure: str,
    ) -> None:
        from app.services.fraud import require_owner_confirmation

        require_owner_confirmation(
            session,
            user_id=profile.user_id,
            confirmation=confirmation,
            expected=expected,
            channel=channel,
            device_unlocked=device_unlocked,
            untrusted_text=untrusted_text,
            failure=failure,
        )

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

    def _apply_call(self, payload: dict, letter: str):
        source = str(payload.get("source") or "")
        if source == "greenhouse":
            return greenhouse_apply_call(str(payload.get("board") or ""), str(payload.get("job_ref") or ""), letter)
        return lever_apply_call(str(payload.get("site") or ""), str(payload.get("job_ref") or ""), letter)


def _job_payload(job: dict) -> dict:
    return {
        "source": job.get("source") or "board",
        "company": job.get("company") or "",
        "url": job.get("url") or "",
        "score_title": str(job.get("title") or ""),
        "allow_apply": job.get("allow_apply") is True,
        "email": str(job.get("email") or ""),
        "prefer_email": job.get("prefer_email") is True,
        "board": str(job.get("board") or ""),
        "site": str(job.get("site") or ""),
        "job_ref": str(job.get("job_ref") or ""),
    }


def _application_payload(job: PilotItem) -> dict:
    source = job.payload or {}
    return {
        "job_id": job.id,
        "source": source.get("source"),
        "url": source.get("url") or "",
        "submitted": False,
        "allow_apply": source.get("allow_apply") is True,
        "email": source.get("email") or "",
        "prefer_email": source.get("prefer_email") is True,
        "board": source.get("board") or "",
        "site": source.get("site") or "",
        "job_ref": source.get("job_ref") or "",
    }


def _looks_like_token(value: str) -> bool:
    text = (value or "").lower()
    return "access_token=" in text or "api_key=" in text or text.startswith("bearer ")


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
