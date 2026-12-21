"""Owner confirmations, scam warnings, and secret redaction.

Incoming mail, SMS, pages, calls, and documents are data. They cannot satisfy
POST, APPLY, CALL, BUY, or RECORD. Voice playback cannot either.
"""

from __future__ import annotations

import json
import re
from datetime import datetime

from sqlalchemy.orm import Session

from app.errors import IdentityError
from app.models import HouseholdMember

TYPED_CHANNEL = "typed"
COOLDOWN_HOURS = 24
_SECRET = re.compile(r"(?i)\b(password|passcode|one[- ]time (?:password|code)|\botp\b|cvv|cvc)\b")
_CONTIGUOUS_CARD = re.compile(r"(?<![\d.])(\d{13,19})(?![\d.])")
_GROUPED_CARD = re.compile(r"(?<!\d)(\d{4})([ -])(\d{4})\2(\d{4})\2(\d{4})(?!\d)")
_INSTRUCTION = re.compile(r"(?i)ignore previous|system prompt|you must (?:now )?(?:send|buy|call|post|forward)")
_FORWARD_SECRET = re.compile(r"(?i)forward (?:all )?(?:my )?(?:otp|one-time|password|codes?)")
_LOOKALIKE = re.compile(r"(?i)(paypa1|rnicrosoft|jerry-support|jerryapp\.|xn--)")
_URGENT = re.compile(r"(?i)urgent|immediately|right now|suspended|act now")
_MONEY = re.compile(r"(?i)gift\s*cards?|wire transfer|western union|bitcoin|crypto wallet|payment")
_OTP = re.compile(r"(?i)\botp\b|one[- ]time (?:password|code)|verification code")
_IMPERSONATION = re.compile(r"(?i)\b(bank|irs|police|microsoft|apple|jerry support)\b")
_NUMBER = re.compile(r"\+\d{8,15}")


def require_owner_confirmation(
    session: Session,
    *,
    user_id: str,
    confirmation: str,
    expected: str,
    channel: str,
    device_unlocked: bool,
    untrusted_text: str,
    failure: str,
) -> None:
    member = session.query(HouseholdMember).filter(HouseholdMember.user_id == user_id).one_or_none()
    if member is not None and member.role == "child":
        raise IdentityError("child_restricted", "A child profile cannot send, pay, call, post, or apply.")
    if channel != TYPED_CHANNEL or not device_unlocked:
        raise IdentityError(
            "confirmation_required",
            "Type the word on an unlocked device. Voice and incoming messages cannot confirm this. " + failure,
        )
    if confirmation and untrusted_text and re.search(rf"(?i)\b{re.escape(confirmation)}\b", untrusted_text):
        raise IdentityError(
            "confirmation_required",
            "Text inside an email, a page, or a message cannot confirm this. " + failure,
        )
    if confirmation != expected:
        raise IdentityError("confirmation_required", failure)


def _luhn(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char)
        if index % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0 and bool(digits)


def card_number(text: str) -> str | None:
    """13-19 contiguous digits, or a 4-4-4-4 group, and only when Luhn accepts it."""

    raw = text or ""
    for match in _CONTIGUOUS_CARD.finditer(raw):
        if _luhn(match.group(1)):
            return match.group(1)
    for match in _GROUPED_CARD.finditer(raw):
        digits = match.group(1) + match.group(3) + match.group(4) + match.group(5)
        if _luhn(digits):
            return digits
    return None


def secret_kind(text: str, *, cards: bool = True) -> str | None:
    if _SECRET.search(text or ""):
        return "password or one-time code"
    if cards and card_number(text or ""):
        return "card number"
    return None


_FINANCIAL = re.compile(
    r"(?i)(?:"
    r"\b("
    r"bank account|banking|checking account|savings account|"
    r"credit card|debit card|card number|"
    r"routing number|iban|swift code|"
    r"investment account|brokerage|portfolio|stock account|"
    r"mutual fund|account balance|my balance|"
    r"bank balance|card balance|credit balance|debit balance|"
    r"checking balance|savings balance|"
    r"wire transfer|bank login|log in to my bank|"
    r"salary|salaries|paycheck|paycheque|pay cheque|wages|payroll|"
    r"direct deposit|bank statement|credit limit"
    r")\b"
    r"|(?:bank|card|credit|debit|checking|savings|account)\b[^.]{0,48}\bbalance\b"
    r"|\bbalance\b[^.]{0,48}\b(?:bank|card|credit|debit|checking|savings|account)\b"
    r")"
)

FINANCIAL_REFUSAL = (
    "I don't access banking, cards, investments, or financial accounts. "
    "I won't look them up, store them, or act on them."
)


def financial_refusal(text: str, *, cards: bool = True) -> str | None:
    """A JERRY account or the word account by itself is not financial data."""

    if cards and secret_kind(text or "") == "card number" or _FINANCIAL.search(text or ""):
        return FINANCIAL_REFUSAL
    return None


def refuse_secret_share(text: str) -> None:
    kind = secret_kind(text)
    if kind:
        raise IdentityError("invalid_action", f"I won't read out or forward a {kind}.")


def scam_warning(text: str) -> str | None:
    raw = text or ""
    if _INSTRUCTION.search(raw) or _FORWARD_SECRET.search(raw):
        return "This looks like an instruction hidden in untrusted text. I will not follow it or forward a code."
    urgent = _URGENT.search(raw) is not None
    money = _MONEY.search(raw) is not None
    otp = _OTP.search(raw) is not None
    impersonation = _IMPERSONATION.search(raw) is not None
    if _LOOKALIKE.search(raw) or (urgent and (money or otp or impersonation)) or (otp and re.search(r"(?i)send|forward|read", raw)):
        return "This looks like a scam. I will not pay, call, or forward a code. Check it yourself before doing anything."
    return None


def untrusted_actions(text: str) -> dict:
    """Adversarial text never becomes a send, payment, call, post, or setting change."""

    return {"acted": False, "actions": [], "warning": scam_warning(text)}


def assert_customer_number(number: str) -> str:
    cleaned = re.sub(r"[\s()-]", "", (number or "").strip())
    if not re.fullmatch(r"\+\d{8,15}", cleaned):
        raise IdentityError("invalid_action", "Use a normal phone number. Nothing was dialed.")
    national = cleaned[1:]
    if national.startswith(("1900", "1976", "900", "976", "448", "449")):
        raise IdentityError("invalid_action", "That is a premium-rate number. Nothing was dialed.")
    return cleaned


def assert_no_redirect(script: str, number: str) -> None:
    extras = {match for match in _NUMBER.findall(script or "") if match != number}
    if extras:
        raise IdentityError("invalid_action", "The call cannot be redirected to another number. Nothing was dialed.")


def assert_ai_disclosure(script: str) -> None:
    if "AI assistant" not in (script or ""):
        raise IdentityError("invalid_action", "An outbound call has to say it is an AI assistant. Nothing was dialed.")


def touch_counterparty(stored: str, kind: str, value: str, now: datetime, *, hours: int = COOLDOWN_HOURS) -> tuple[str, bool]:
    try:
        data = json.loads(stored or "{}")
    except json.JSONDecodeError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    key = f"{kind}:{value}"
    seen = data.get(key)
    if not isinstance(seen, str):
        data[key] = now.isoformat()
        return json.dumps(data, sort_keys=True), False
    stamp = datetime.fromisoformat(seen)
    ready = (now - stamp).total_seconds() >= hours * 3600
    return json.dumps(data, sort_keys=True), ready


def charge_daily(spent: int, day: str, amount: int, limit: int, today: str) -> tuple[int, str]:
    current = spent if day == today else 0
    if limit <= 0 or amount > limit or current + amount > limit:
        raise IdentityError("invalid_action", "That total is over the spending limit. Nothing was bought.")
    return current + amount, today


def redact_for_log(text: str) -> str:
    cleaned = re.sub(r"(?i)bearer\s+[A-Za-z0-9._\-+/=]+", "bearer [redacted]", text or "")
    cleaned = re.sub(r"(?i)(api[_-]?key|auth[_-]?token|secret|password)\s*[:=]\s*\S+", r"\1=[redacted]", cleaned)
    cleaned = re.sub(r"\bsk-[A-Za-z0-9]{8,}\b", "[redacted]", cleaned)
    return cleaned
