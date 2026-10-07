"""Block fetches of private, link-local, and metadata addresses.

Hostnames are resolved before the connection. A redirect is refused so a public
page cannot bounce the relay at an internal address. Tests pass `resolve`.
"""

from __future__ import annotations

import ipaddress
import re
import socket
from collections.abc import Callable
import urllib.request
from urllib.parse import urlparse

from app.errors import IdentityError

_METADATA_HOSTS = frozenset(
    {
        "metadata",
        "metadata.google.internal",
        "metadata.google.com",
        "instance-data",
        "instance-data.ec2.internal",
    }
)
_MESSAGE = "That address is not a public web page."


def assert_public_url(
    url: str,
    *,
    resolve: Callable[[str], list[str]] | None = None,
    resolve_names: bool = True,
    https_only: bool = False,
) -> str:
    parsed = urlparse((url or "").strip())
    if parsed.username or parsed.password:
        raise IdentityError("invalid_action", _MESSAGE)
    allowed = {"https"} if https_only else {"http", "https"}
    if parsed.scheme not in allowed:
        raise IdentityError("invalid_action", _MESSAGE)
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or host in {"localhost"} or host.endswith(".local") or host.endswith(".internal"):
        raise IdentityError("invalid_action", _MESSAGE)
    if host in _METADATA_HOSTS:
        raise IdentityError("invalid_action", _MESSAGE)
    literal = _literal_ip(host)
    if literal is not None:
        _reject_ip(literal)
        return url.strip()
    if not resolve_names:
        return url.strip()
    lookup = resolve or _resolve
    try:
        addresses = lookup(host)
    except OSError as exc:
        raise IdentityError("invalid_action", _MESSAGE) from exc
    if not addresses:
        raise IdentityError("invalid_action", _MESSAGE)
    for address in addresses:
        _reject_ip(ipaddress.ip_address(address))
    return url.strip()


def _literal_ip(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        pass
    if re.fullmatch(r"\d{1,10}", host):
        try:
            return ipaddress.ip_address(int(host))
        except ValueError:
            return None
    if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", host):
        parts = host.split(".")
        if any(len(part) > 1 and part.startswith("0") for part in parts):
            try:
                numbers = [int(part, 8) for part in parts]
            except ValueError as exc:
                raise IdentityError("invalid_action", _MESSAGE) from exc
            if any(number > 255 for number in numbers):
                raise IdentityError("invalid_action", _MESSAGE)
            return ipaddress.ip_address(".".join(str(number) for number in numbers))
    return None


def _reject_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> None:
    if (
        ip.is_multicast
        or ip.is_reserved
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_private
        or ip.is_unspecified
        or not ip.is_global
    ):
        raise IdentityError("invalid_action", _MESSAGE)


class RefuseRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise IdentityError("invalid_action", "That page redirected. Nothing was fetched.")


def _resolve(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, None)
    return sorted({str(info[4][0]) for info in infos})
