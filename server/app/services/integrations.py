"""Device-side Pilot integrations. The relay never stores a token.

Request builders return the call the device sends to a known provider host.
A host chosen by the relay is refused when the call carries a credential.
"""

from __future__ import annotations

import base64
import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from urllib.parse import quote, urlencode, urlparse

from app.config_loader import load_json
from app.errors import IdentityError

RECORDING_LINE = "This call is being recorded."
_CLOSED = frozenset({"", "unknown", "off"})
_HOSTS = frozenset(
    {
        "graph.facebook.com",
        "www.facebook.com",
        "api.linkedin.com",
        "www.linkedin.com",
        "www.googleapis.com",
        "oauth2.googleapis.com",
        "accounts.google.com",
        "api.adzuna.com",
        "boards-api.greenhouse.io",
        "api.lever.co",
        "api.twilio.com",
    }
)


@dataclass
class HttpCall:
    method: str
    url: str
    headers: dict
    body: str | None = None


@dataclass
class HttpReply:
    status: int
    body: str
    headers: dict | None = None


class MemoryTransport:
    def __init__(self, replies: list[HttpReply] | None = None) -> None:
        self.replies = list(replies or [])
        self.calls: list[HttpCall] = []

    def send(self, call: HttpCall) -> HttpReply:
        self.calls.append(call)
        if not self.replies:
            return HttpReply(status=599, body="")
        return self.replies.pop(0)


def catalog() -> dict:
    return load_json("config/integrations.json")


def provider_host_ok(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    if host in _HOSTS or host.endswith(".googleapis.com"):
        return True
    return False


def classify_http(status: int, body: str) -> str:
    text = (body or "").lower()
    if status == 429 or "rate limit" in text or "too many requests" in text:
        return "rate_limit"
    if status == 401 or "invalid_token" in text or "token expired" in text or (status >= 400 and "expired" in text):
        return "expired"
    if status >= 400:
        return "platform"
    return "ok"


def error_message(kind: str) -> str:
    if kind == "expired":
        return "That sign-in expired. Connect the account again on this device. Nothing was published."
    if kind == "rate_limit":
        return "The platform is rate limiting this account. Wait and try again. Nothing was published."
    if kind == "platform":
        return "The platform rejected the request. Nothing was published."
    return ""


def exchange(transport: MemoryTransport, call: HttpCall) -> tuple[HttpCall, HttpReply, str]:
    if call.headers.get("Authorization") and not provider_host_ok(call.url):
        raise IdentityError("invariant", "The device will not send a token to a host chosen by the relay.")
    reply = transport.send(call)
    return call, reply, classify_http(reply.status, reply.body)


def oauth_plan(provider: str, *, client_id: str, redirect_uri: str, state: str) -> dict:
    item = catalog()["social"].get(provider)
    if not item:
        raise IdentityError("invalid_action", "Choose Instagram, Facebook, LinkedIn, or YouTube.")
    query = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "state": state,
        "response_type": "code",
        "scope": item["scopes"],
    }
    if item.get("pkce"):
        query["code_challenge_method"] = "S256"
    return {
        "provider": provider,
        "authorize_url": item["authorize"],
        "token_url": item["token"],
        "pkce": bool(item.get("pkce")),
        "scopes": item["scopes"],
        "query": query,
        "token_stored": False,
    }


def token_exchange_call(
    provider: str,
    *,
    code: str,
    redirect_uri: str,
    client_id: str,
    verifier: str,
    client_secret: str | None = None,
) -> HttpCall:
    item = catalog()["social"][provider]
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "client_id": client_id,
    }
    if item.get("pkce"):
        form["code_verifier"] = verifier
    if client_secret:
        form["client_secret"] = client_secret
    return HttpCall(
        "POST",
        item["token"],
        {"Content-Type": "application/x-www-form-urlencoded"},
        urlencode(form),
    )


def instagram_container(ig_user_id: str, caption: str, token: str, *, image_url: str = "", video_url: str = "") -> HttpCall:
    version = catalog()["graph_version"]
    body: dict = {"caption": caption}
    if video_url:
        body["media_type"] = "REELS"
        body["video_url"] = video_url
    else:
        body["image_url"] = image_url
    return HttpCall(
        "POST",
        f"https://graph.facebook.com/{version}/{ig_user_id}/media",
        {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json.dumps(body),
    )


def instagram_publish(ig_user_id: str, creation_id: str, token: str) -> HttpCall:
    version = catalog()["graph_version"]
    return HttpCall(
        "POST",
        f"https://graph.facebook.com/{version}/{ig_user_id}/media_publish",
        {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json.dumps({"creation_id": creation_id}),
    )


def publish_instagram(transport: MemoryTransport, *, ig_user_id: str, caption: str, token: str, image_url: str = "", video_url: str = "") -> dict:
    _call, reply, kind = exchange(transport, instagram_container(ig_user_id, caption, token, image_url=image_url, video_url=video_url))
    if kind != "ok":
        return {"ok": False, "error": error_message(kind), "status": kind}
    creation = str(json.loads(reply.body).get("id") or "")
    _call, reply, kind = exchange(transport, instagram_publish(ig_user_id, creation, token))
    if kind != "ok":
        return {"ok": False, "error": error_message(kind), "status": kind}
    data = json.loads(reply.body)
    return {"ok": True, "id": data.get("id") or "", "url": data.get("permalink") or "", "status": "published"}


def linkedin_post(person_id: str, text: str, token: str, *, image_urn: str = "") -> HttpCall:
    version = catalog()["linkedin_version"]
    body: dict = {
        "author": f"urn:li:person:{person_id}",
        "commentary": text,
        "visibility": "PUBLIC",
        "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    }
    if image_urn:
        body["content"] = {"media": {"id": image_urn}}
    return HttpCall(
        "POST",
        "https://api.linkedin.com/rest/posts",
        {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "LinkedIn-Version": version,
            "X-Restli-Protocol-Version": "2.0.0",
        },
        json.dumps(body),
    )


def youtube_resumable(title: str, description: str, token: str, *, privacy: str = "private", content_length: int = 1) -> HttpCall:
    chosen = privacy if privacy in {"private", "unlisted", "public"} else "private"
    body = {"snippet": {"title": title, "description": description}, "status": {"privacyStatus": chosen}}
    return HttpCall(
        "POST",
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Length": str(content_length),
            "X-Upload-Content-Type": "video/mp4",
        },
        json.dumps(body),
    )


def facebook_page_post(page_id: str, message: str, token: str, *, image_url: str = "") -> HttpCall:
    version = catalog()["graph_version"]
    path = "photos" if image_url else "feed"
    body: dict = {"message": message}
    if image_url:
        body["url"] = image_url
    return HttpCall(
        "POST",
        f"https://graph.facebook.com/{version}/{page_id}/{path}",
        {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json.dumps(body),
    )


def adzuna_search(country: str, what: str, app_id: str, app_key: str) -> HttpCall:
    host = catalog()["jobs"]["adzuna"]["host"]
    query = urlencode({"app_id": app_id, "app_key": app_key, "what": what})
    return HttpCall("GET", f"{host}/{quote(country)}/search/1?{query}", {}, None)


def parse_adzuna(payload: dict) -> list[dict]:
    found = []
    for row in payload.get("results") or []:
        found.append(
            {
                "source": "adzuna",
                "title": row.get("title") or "Role",
                "company": (row.get("company") or {}).get("display_name") or "",
                "url": row.get("redirect_url") or "",
                "text": row.get("description") or "",
                "allow_apply": False,
            }
        )
    return found


def greenhouse_jobs(board: str) -> HttpCall:
    host = catalog()["jobs"]["greenhouse"]["host"]
    return HttpCall("GET", f"{host}/{quote(board)}/jobs", {}, None)


def parse_greenhouse(payload: dict, *, board: str) -> list[dict]:
    found = []
    for row in payload.get("jobs") or []:
        found.append(
            {
                "source": "greenhouse",
                "title": row.get("title") or "Role",
                "company": board,
                "url": row.get("absolute_url") or "",
                "text": row.get("content") or "",
                "board": board,
                "job_ref": str(row.get("id") or ""),
                "allow_apply": False,
            }
        )
    return found


def greenhouse_apply_call(board: str, job_id: str, letter: str) -> HttpCall:
    host = catalog()["jobs"]["greenhouse"]["host"]
    return HttpCall(
        "POST",
        f"{host}/{quote(board)}/jobs/{quote(job_id)}",
        {"Content-Type": "application/json"},
        json.dumps({"cover_letter": letter}),
    )


def lever_jobs(site: str) -> HttpCall:
    host = catalog()["jobs"]["lever"]["host"]
    return HttpCall("GET", f"{host}/{quote(site)}?mode=json", {}, None)


def parse_lever(rows: list, *, site: str) -> list[dict]:
    found = []
    for row in rows:
        categories = row.get("categories") or {}
        found.append(
            {
                "source": "lever",
                "title": row.get("text") or "Role",
                "company": categories.get("team") or site,
                "url": row.get("hostedUrl") or "",
                "text": row.get("descriptionPlain") or "",
                "site": site,
                "job_ref": str(row.get("id") or ""),
                "allow_apply": False,
            }
        )
    return found


def lever_apply_call(site: str, posting_id: str, letter: str) -> HttpCall:
    host = catalog()["jobs"]["lever"]["host"]
    return HttpCall(
        "POST",
        f"{host}/{quote(site)}/{quote(posting_id)}/apply",
        {"Content-Type": "application/json"},
        json.dumps({"comments": letter}),
    )


def parse_rss(xml_text: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    found = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "Role").strip()
        link = (item.findtext("link") or "").strip()
        description = (item.findtext("description") or "").strip()
        found.append({"source": "rss", "title": title, "company": "", "url": link, "text": description, "allow_apply": False})
    return found


def apply_path(job: dict) -> str:
    source = str(job.get("source") or "").strip().lower()
    if source in {"linkedin", "indeed"}:
        return "open"
    if source in {"greenhouse", "lever"} and job.get("allow_apply") is True:
        return "api"
    email = str(job.get("email") or "").strip()
    if email and job.get("prefer_email") is True:
        return "email"
    return "open"


def email_preview(*, to: str, subject: str, body: str) -> dict:
    return {"to": to, "subject": subject, "body": body, "sent": False}


def _basic(account_sid: str, auth_token: str) -> str:
    raw = base64.b64encode(f"{account_sid}:{auth_token}".encode()).decode()
    return f"Basic {raw}"


def _xml(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def twilio_call(account_sid: str, auth_token: str, from_number: str, to_number: str, say_text: str, *, record: bool) -> HttpCall:
    spoken = say_text
    if record:
        spoken = f"{RECORDING_LINE} {say_text}"
    twiml = f"<Response><Say>{_xml(spoken)}</Say></Response>"
    host = catalog()["telephony"]["host"]
    return HttpCall(
        "POST",
        f"{host}/{quote(account_sid)}/Calls.json",
        {"Authorization": _basic(account_sid, auth_token), "Content-Type": "application/x-www-form-urlencoded"},
        urlencode({"To": to_number, "From": from_number, "Twiml": twiml}),
    )


def twilio_sms(account_sid: str, auth_token: str, from_number: str, to_number: str, body: str) -> HttpCall:
    host = catalog()["telephony"]["host"]
    return HttpCall(
        "POST",
        f"{host}/{quote(account_sid)}/Messages.json",
        {"Authorization": _basic(account_sid, auth_token), "Content-Type": "application/x-www-form-urlencoded"},
        urlencode({"To": to_number, "From": from_number, "Body": body}),
    )


def twilio_hangup(account_sid: str, auth_token: str, call_sid: str) -> HttpCall:
    host = catalog()["telephony"]["host"]
    return HttpCall(
        "POST",
        f"{host}/{quote(account_sid)}/Calls/{quote(call_sid)}.json",
        {"Authorization": _basic(account_sid, auth_token), "Content-Type": "application/x-www-form-urlencoded"},
        urlencode({"Status": "completed"}),
    )


def inbound_message(form: dict) -> dict:
    text = str(form.get("Body") or form.get("text") or "")[:500]
    return {"from": str(form.get("From") or form.get("from") or ""), "text": text, "acted": False}


def region_allows(region: str) -> bool:
    return (region or "").strip().lower() not in _CLOSED


def recording_allowed(*, region: str, record_opt_in: bool, callee_consent: bool) -> bool:
    return region_allows(region) and bool(record_opt_in) and bool(callee_consent)


def reserve_spend(*, limit_cents: int, spent_cents: int, estimate_cents: int, today: str, spent_on: str) -> tuple[int, str]:
    spent = 0 if spent_on != today else int(spent_cents)
    estimate = int(estimate_cents)
    if estimate < 0:
        raise IdentityError("invalid_action", "A call cost cannot be negative. Nothing was dialed.")
    if estimate > int(limit_cents) - spent:
        raise IdentityError("invalid_action", "That call is over the daily spending limit. Nothing was dialed.")
    return spent + estimate, today


def call_estimate_cents() -> int:
    return int(catalog()["telephony"]["estimate_cents"])
