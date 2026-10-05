"""Workspace naming policy. A required name still leaves tone, voice, and humor personal within bounds.

The safety filter runs first. A workspace cannot require a blocked name.
"""

from __future__ import annotations

from app.domain import PERSONALIZATION_FIELDS
from app.models import Account, HouseholdMember, TenantNamingPolicy, User
from app.services.features import enabled


def name_policy_message(session, user_id: str, name: str, *, flags: dict | None = None) -> str | None:
    if not enabled("tenant_naming_policy", flags):
        return None
    policy = _policy(session, user_id)
    if policy is None or policy.mode == "unrestricted":
        return None
    allowed = [item.casefold() for item in (policy.names or [])]
    folded = name.casefold()
    if policy.mode == "required_name" and folded not in allowed:
        required = (policy.names or ["the workspace name"])[0]
        return f"This workspace requires the assistant to be named {required}."
    if policy.mode == "allowlist" and folded not in allowed:
        return "That name is outside the workspace list."
    if policy.mode == "blocklist" and folded in allowed:
        return "This workspace does not allow that name."
    return None


def bounds_violation(session, user_id: str, fields: dict, *, flags: dict | None = None) -> str | None:
    if not enabled("tenant_naming_policy", flags):
        return None
    policy = _policy(session, user_id)
    if policy is None:
        return None
    bounds = policy.bounds if isinstance(policy.bounds, dict) else {}
    for key, value in fields.items():
        allowed = bounds.get(key)
        if not allowed:
            continue
        if key not in PERSONALIZATION_FIELDS or key == "personality":
            continue
        if value not in allowed:
            return f"{key} has to stay within the workspace bounds."
    return None


def _policy(session, user_id: str) -> TenantNamingPolicy | None:
    user = session.get(User, user_id)
    if user is None:
        return None
    account = session.get(Account, user.account_id)
    if account is None:
        return None
    return session.get(TenantNamingPolicy, account.tenant_id)


def member_row(session, user_id: str) -> HouseholdMember | None:
    return session.query(HouseholdMember).filter(HouseholdMember.user_id == user_id).one_or_none()
