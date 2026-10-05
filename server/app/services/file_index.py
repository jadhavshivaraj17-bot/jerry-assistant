"""Folders the person chose, and the file names inside them.

Content text is stored only for PDF, DOCX, XLSX, and TXT, and only after that
folder's content search is turned on. A search result names the file. It does
not repeat the document, so text inside a file cannot become a command.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime

from sqlalchemy.orm import Session

from app.config_loader import load_json
from app.errors import IdentityError
from app.models import Device, IndexedEntry, IndexedFolder

CONTENT_KINDS = frozenset({"pdf", "docx", "xlsx", "txt"})
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,80}$")
_KIND = re.compile(r"^[a-z0-9]{1,8}$")


class FileIndexService:
    def __init__(self) -> None:
        self.max_file_bytes = int(load_json("config/relay.json")["max_file_bytes"])

    def grant(
        self,
        session: Session,
        *,
        device: Device,
        name: str,
        content_search: bool,
        consented: bool,
        now: datetime,
        touch_content: bool = True,
    ) -> dict:
        _live(device)
        if not consented:
            raise IdentityError("needs_confirmation", "Choose this folder before JERRY reads it.")
        label = _label(name, "Name the folder.")
        row = (
            session.query(IndexedFolder)
            .filter(IndexedFolder.device_id == device.id, IndexedFolder.name == label)
            .one_or_none()
        )
        if row is None:
            row = IndexedFolder(
                id=str(uuid.uuid4()),
                device_id=device.id,
                name=label,
                content_search=bool(content_search),
                created_at=now,
            )
            session.add(row)
        elif touch_content:
            row.content_search = bool(content_search)
            if not row.content_search:
                session.query(IndexedEntry).filter(IndexedEntry.folder_id == row.id).update({IndexedEntry.excerpt: None})
        session.flush()
        return _folder_view(row)

    def publish(
        self,
        session: Session,
        *,
        device: Device,
        folder: str,
        entries: list[dict],
        now: datetime,
    ) -> dict:
        _live(device)
        label = _label(folder, "Name the folder.")
        chosen = (
            session.query(IndexedFolder)
            .filter(IndexedFolder.device_id == device.id, IndexedFolder.name == label)
            .one_or_none()
        )
        if chosen is None:
            raise IdentityError("needs_confirmation", "Choose this folder before JERRY reads it.")
        session.query(IndexedEntry).filter(IndexedEntry.folder_id == chosen.id).delete()
        kept = 0
        for item in entries:
            name = _label(str(item.get("name") or ""), "Use a file name, not a path.")
            kind = str(item.get("kind") or "").strip().lower().lstrip(".")
            if not _KIND.fullmatch(kind):
                raise IdentityError("invalid_action", "Use a file type such as pdf or txt.")
            modified = _when(item.get("modified") or item.get("modified_at"), now)
            size = int(item.get("size_bytes") or 0)
            if size < 0:
                raise IdentityError("invalid_action", "A file size cannot be negative.")
            excerpt = item.get("excerpt")
            stored = None
            if chosen.content_search and kind in CONTENT_KINDS and isinstance(excerpt, str) and excerpt.strip():
                stored = excerpt.strip()[:2000]
            session.add(
                IndexedEntry(
                    id=str(uuid.uuid4()),
                    device_id=device.id,
                    folder_id=chosen.id,
                    name=name,
                    kind=kind,
                    modified_at=modified,
                    size_bytes=size,
                    excerpt=stored,
                    created_at=now,
                )
            )
            kept += 1
        session.flush()
        return {"folder": chosen.name, "count": kept, "content_search": chosen.content_search}

    def search(self, session: Session, *, device_id: str, kind: str, query: str) -> list[IndexedEntry]:
        mode = (kind or "name").strip().lower()
        text = (query or "").strip()
        rows = (
            session.query(IndexedEntry)
            .filter(IndexedEntry.device_id == device_id)
            .order_by(IndexedEntry.modified_at.desc(), IndexedEntry.name.asc())
            .all()
        )
        if mode == "recent":
            if text:
                rows = [row for row in rows if text.casefold() in row.name.casefold()]
            return rows[:10]
        if mode == "type":
            wanted = text.lower().lstrip(".")
            return [row for row in rows if row.kind == wanted][:20]
        if mode == "content":
            if not text:
                return []
            needle = text.casefold()
            matched = []
            for row in rows:
                folder = session.get(IndexedFolder, row.folder_id)
                if folder is None or not folder.content_search or row.kind not in CONTENT_KINDS:
                    continue
                if row.excerpt and needle in row.excerpt.casefold():
                    matched.append(row)
            return matched[:20]
        if not text:
            return []
        needle = text.casefold()
        return [row for row in rows if needle in row.name.casefold()][:20]

    def describe(self, session: Session, rows: list[IndexedEntry]) -> str:
        if not rows:
            return "No matching files in the folders you chose."
        parts = []
        for row in rows[:8]:
            folder = session.get(IndexedFolder, row.folder_id)
            label = folder.name if folder is not None else "a folder"
            parts.append(f"{row.name} ({row.kind}) in {label}")
        return "; ".join(parts) + "."

    def find_named(self, session: Session, *, device_id: str, name: str) -> IndexedEntry | None:
        label = _label(name, "Use a file name, not a path.")
        return (
            session.query(IndexedEntry)
            .filter(IndexedEntry.device_id == device_id, IndexedEntry.name == label)
            .order_by(IndexedEntry.modified_at.desc())
            .first()
        )

    def folder_name(self, session: Session, row: IndexedEntry) -> str:
        folder = session.get(IndexedFolder, row.folder_id)
        return folder.name if folder is not None else "a folder"


def _folder_view(row: IndexedFolder) -> dict:
    return {"id": row.id, "name": row.name, "content_search": bool(row.content_search)}


def _live(device: Device) -> None:
    if device.revoked_at is not None:
        raise IdentityError("device_revoked", "This device was revoked.")
    if not device.trusted:
        raise IdentityError("device_unpaired", "Pair this device before it can use the relay.")


def _label(raw: str, message: str) -> str:
    text = (raw or "").strip()
    if not _NAME.fullmatch(text) or "/" in text or "\\" in text or ".." in text:
        raise IdentityError("invalid_action", message)
    return text


def _when(raw: object, fallback: datetime) -> datetime:
    if isinstance(raw, datetime):
        return raw.replace(tzinfo=None) if raw.tzinfo else raw
    text = str(raw or "").strip()
    if not text:
        return fallback
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise IdentityError("invalid_action", "Use a timestamp for when the file changed.") from exc
    if parsed.tzinfo is not None:
        parsed = parsed.replace(tzinfo=None)
    return parsed
