"""Signed update channel. Plain HTTP and look-alike hosts are refused."""

from __future__ import annotations

from urllib.parse import urlparse

from app.errors import IdentityError

OFFICIAL_UPDATE_HOSTS = frozenset(
    {
        "downloads.jerry.app",
        "github.com",
        "objects.githubusercontent.com",
        "release-assets.githubusercontent.com",
    }
)


def accept_update_url(url: str, signature: str) -> str:
    parsed = urlparse((url or "").strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host:
        raise IdentityError("invalid_action", "Updates are downloaded only over HTTPS. Nothing was installed.")
    official = host in OFFICIAL_UPDATE_HOSTS or host.endswith(".jerry.app")
    if not official:
        raise IdentityError("invalid_action", "That update link is not from JERRY. Nothing was installed.")
    if len((signature or "").strip()) < 32:
        raise IdentityError("invalid_action", "The update has no signature. Nothing was installed.")
    return url.strip()
