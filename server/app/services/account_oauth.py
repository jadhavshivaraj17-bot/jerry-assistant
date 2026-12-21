"""Official account sign-in. Client secrets come from the environment or settings, never from the repo."""

from __future__ import annotations

import os
from urllib.parse import urlencode

PROVIDERS = {
    "youtube": {
        "auth": "https://accounts.google.com/o/oauth2/v2/auth",
        "token": "https://oauth2.googleapis.com/token",
        "scope": "https://www.googleapis.com/auth/youtube.upload",
        "secret_env": "GOOGLE_CLIENT_SECRET",
    },
    "instagram": {
        "auth": "https://www.facebook.com/v21.0/dialog/oauth",
        "token": "https://graph.facebook.com/v21.0/oauth/access_token",
        "scope": "instagram_basic,instagram_content_publish,pages_show_list",
        "secret_env": "META_CLIENT_SECRET",
    },
    "linkedin": {
        "auth": "https://www.linkedin.com/oauth/v2/authorization",
        "token": "https://www.linkedin.com/oauth/v2/accessToken",
        "scope": "openid profile w_member_social",
        "org_scope": "w_organization_social",
        "secret_env": "LINKEDIN_CLIENT_SECRET",
    },
}


def redirect_uri(*, desktop: bool) -> str:
    if desktop:
        return "http://127.0.0.1:8765/oauth"
    return "app.jerry.jerry://oauth"


def authorize_url(provider: str, *, client_id: str, challenge: str, state: str, desktop: bool, organization: bool = False) -> str:
    spec = PROVIDERS[provider]
    scope = spec["scope"]
    if provider == "linkedin" and organization:
        scope = scope + " " + spec["org_scope"]
    query = {
        "client_id": client_id,
        "redirect_uri": redirect_uri(desktop=desktop),
        "response_type": "code",
        "scope": scope,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if provider == "youtube":
        query["access_type"] = "offline"
        query["prompt"] = "consent"
    return spec["auth"] + "?" + urlencode(query)


def client_secret(provider: str, override: str = "") -> str:
    if override.strip():
        return override.strip()
    return (os.environ.get(PROVIDERS[provider]["secret_env"]) or "").strip()


def exchange_code(provider: str, *, client_id: str, code: str, verifier: str, desktop: bool, secret: str = "", poster=None) -> dict:
    spec = PROVIDERS[provider]
    body = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri(desktop=desktop),
        "client_id": client_id,
        "code_verifier": verifier,
    }
    held = client_secret(provider, secret)
    if held:
        body["client_secret"] = held
    payload = (poster or _post_form)(spec["token"], body)
    return _tokens(payload)


def refresh_tokens(provider: str, *, client_id: str, refresh_token: str, secret: str = "", poster=None) -> dict:
    spec = PROVIDERS[provider]
    body = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": client_id,
    }
    held = client_secret(provider, secret)
    if held:
        body["client_secret"] = held
    payload = (poster or _post_form)(spec["token"], body)
    tokens = _tokens(payload)
    if not tokens.get("refresh_token"):
        tokens["refresh_token"] = refresh_token
    return tokens


def _tokens(payload: dict) -> dict:
    access = str(payload.get("access_token") or "")
    if not access:
        return {"ok": False, "access_token": "", "refresh_token": "", "expires_in": 0}
    return {
        "ok": True,
        "access_token": access,
        "refresh_token": str(payload.get("refresh_token") or ""),
        "expires_in": int(payload.get("expires_in") or 0),
    }


def _post_form(url: str, body: dict) -> dict:
    import json
    import urllib.parse
    import urllib.request

    request = urllib.request.Request(
        url,
        data=urllib.parse.urlencode(body).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": "Jerry/0.1"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read().decode())
