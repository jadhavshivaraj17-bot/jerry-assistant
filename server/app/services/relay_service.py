"""Authenticated relay. The phone submits a signed command. The laptop confirms
risky work, runs it, and the result is waiting on the phone. Nothing here
opens a socket on the home network.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import AsyncIterator, Iterable
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from app.config_loader import load_json, repo_root
from app.errors import IdentityError
from app.models import AssistantProfile, Device, DeviceFile, Permission, RelayCommand, RelayNonce
from app.services.device_service import device_power_enabled
from app.services.command_envelope import (
    issued_at_is_fresh,
    parse_direct_command,
    require_trusted_channel,
    verify_envelope,
)
from app.services.identity_service import IdentityService

_APP_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,40}$")
_FILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,80}$")
_URL = re.compile(r"^https?://[^\s]+$")


class RelayService:
    def __init__(
        self,
        identity: IdentityService,
        *,
        relay_dir: str | None = None,
        max_file_bytes: int | None = None,
        retention_hours: int | None = None,
    ) -> None:
        self.identity = identity
        self.config = load_json("config/commands.json")
        limits = load_json("config/relay.json")
        self.max_file_bytes = limits["max_file_bytes"] if max_file_bytes is None else max_file_bytes
        self.retention_hours = limits["retention_hours"] if retention_hours is None else retention_hours
        self.relay_dir = Path(relay_dir) if relay_dir else repo_root() / "server" / "data" / "relay"
        self.registry = {
            "open_app": self._open_app,
            "open_url": self._open_url,
            "find_file": self._find_file,
            "send_file": self._send_file,
            "email_file": self._email_file,
        }
        for name in (
            "search_files",
            "open_file",
            "reveal_file",
            "list_running",
            "battery_status",
            "copy_file",
            "create_folder",
            "move_file",
            "rename_file",
            "show_screenshot",
        ):
            self.registry[name] = self._file_action
        for name in (
            "close_app",
            "switch_app",
            "set_volume",
            "mute",
            "unmute",
            "set_brightness",
            "media_play",
            "media_pause",
            "media_next",
            "lock_screen",
            "screenshot",
            "open_settings",
            "set_wifi",
            "set_bluetooth",
            "shutdown",
            "restart",
        ):
            self.registry[name] = self._device_action

    def submit(
        self,
        session: Session,
        *,
        user_id: str,
        token: str,
        source: Device,
        body: dict,
        now: datetime,
    ) -> dict:
        self._require_live(source, role="phone")
        verify_envelope(token, body)
        issued_at_is_fresh(str(body.get("issued_at") or ""), now)
        if body.get("source_device_id") != source.id:
            raise IdentityError("invariant", "A device can only send commands as itself.")
        channel = require_trusted_channel(str(body.get("channel") or ""))
        name = str(body.get("name") or "")
        spec = self.config["commands"].get(name)
        if spec is None or name not in self.registry:
            raise IdentityError("invalid_action", "That laptop command is not one I can run.")
        args = body.get("args") if isinstance(body.get("args"), dict) else None
        if args is None:
            raise IdentityError("invalid_action", "The command needs its arguments.")
        assert_shell_args(name, args)
        utterance = body.get("utterance")
        if utterance is not None:
            parsed = parse_direct_command(str(utterance))
            if parsed is None:
                raise IdentityError("invalid_action", "That sentence is not a direct laptop command.")
            if parsed["name"] != name or parsed["args"] != args:
                raise IdentityError("invalid_action", "The sentence and the command do not match.")
        nonce = str(body.get("nonce") or "")
        if len(nonce) < 8 or len(nonce) > 80:
            raise IdentityError("invalid_action", "The command nonce is missing.")
        if (
            session.query(RelayNonce)
            .filter(RelayNonce.device_id == source.id, RelayNonce.nonce == nonce)
            .one_or_none()
            is not None
        ):
            raise IdentityError("invalid_action", "That command was already sent.")
        target = session.get(Device, str(body.get("target_device_id") or ""))
        if target is None or target.user_id != user_id:
            raise IdentityError("invariant", "That laptop is not on this account.")
        self._require_live(target, role="laptop")
        profile = self.identity.get_profile(session, user_id=user_id)
        if name in {"shutdown", "restart"} and not device_power_enabled(profile):
            raise IdentityError("invalid_action", "Shut down and restart stay off until you turn them on in Settings.")
        self._permission(session, user_id, profile, spec)
        from app.services.household_service import HouseholdService, child_command_message

        active = HouseholdService(self.identity).active_user_id(session, device_id=source.id, fallback_user_id=user_id)
        blocked = child_command_message(session, active, name)
        if blocked:
            raise IdentityError("child_restricted", blocked)
        command_id = str(body.get("command_id") or uuid.uuid4())
        if session.get(RelayCommand, command_id) is not None:
            raise IdentityError("invalid_action", "That command id was already used.")
        session.add(RelayNonce(id=str(uuid.uuid4()), device_id=source.id, nonce=nonce, created_at=now))
        status = "awaiting_confirmation" if spec["risk"] == "confirm" else "queued"
        command = RelayCommand(
            id=command_id,
            user_id=user_id,
            source_device_id=source.id,
            target_device_id=target.id,
            name=name,
            args=args,
            channel=channel.value,
            utterance=str(utterance) if utterance is not None else None,
            nonce=nonce,
            status=status,
            result_text=None,
            file_id=None,
            created_at=now,
            updated_at=now,
        )
        if name == "email_file":
            from app.services.message_service import file_email_body

            command.result_text = file_email_body(profile, str(args.get("name") or ""))
        session.add(command)
        self._audit(session, profile, source.id, now, "relay_command", f"{name}:queued")
        session.flush()
        return _command_view(command)

    def inbox(self, session: Session, *, user_id: str, device: Device) -> dict:
        self._require_live(device, role="laptop")
        rows = (
            session.query(RelayCommand)
            .filter(
                RelayCommand.user_id == user_id,
                RelayCommand.target_device_id == device.id,
                RelayCommand.status.in_(("awaiting_confirmation", "queued")),
            )
            .order_by(RelayCommand.created_at.asc())
            .all()
        )
        return {"commands": [_command_view(row) for row in rows]}

    def confirm(self, session: Session, *, user_id: str, device: Device, command_id: str, now: datetime) -> dict:
        command = self._target_command(session, user_id, device, command_id)
        if command.status != "awaiting_confirmation":
            raise IdentityError("invalid_action", "This command is not waiting for a confirmation.")
        command.status = "queued"
        command.updated_at = now
        session.flush()
        return _command_view(command)

    def execute(
        self,
        session: Session,
        *,
        user_id: str,
        device: Device,
        command_id: str,
        now: datetime,
        reported: str | None = None,
        file_id: str | None = None,
    ) -> dict:
        command = self._target_command(session, user_id, device, command_id)
        if command.status == "awaiting_confirmation":
            raise IdentityError("needs_confirmation", "Confirm this on the laptop before it runs.")
        if command.status != "queued":
            raise IdentityError("invalid_action", "This command is not waiting to run.")
        handler = self.registry[command.name]
        outcome = handler(session, command, now)
        if command.name in {"list_running", "battery_status"} and reported:
            outcome["result"] = _plain_report(reported)
        if command.name == "show_screenshot" and file_id:
            outcome["file_id"] = self._owned_file(session, command.target_device_id, file_id)
            outcome["result"] = "Screenshot of the laptop is ready on your phone."
        command.status = "completed"
        command.result_text = outcome["result"]
        command.file_id = outcome.get("file_id")
        command.updated_at = now
        profile = self.identity.get_profile(session, user_id=user_id)
        self._audit(session, profile, device.id, now, "relay_command", f"{command.name}:completed")
        from app.services.memory_service import MemoryService

        target = session.get(Device, command.target_device_id)
        MemoryService(self.identity).observe_command(
            session,
            user_id=user_id,
            name=command.name,
            args=command.args if isinstance(command.args, dict) else {},
            device_name=target.name if target is not None else "",
            result=str(outcome.get("result") or ""),
            now=now,
        )
        session.flush()
        return _command_view(command)

    def get_command(self, session: Session, *, user_id: str, device: Device, command_id: str) -> dict:
        command = session.get(RelayCommand, command_id)
        if command is None or command.user_id != user_id:
            raise IdentityError("profile_missing", "That command is not on this account.")
        if device.id not in {command.source_device_id, command.target_device_id}:
            raise IdentityError("invariant", "Only the phone or the laptop on this command can read it.")
        return _command_view(command)

    def _require_disk(self) -> None:
        from app.services.file_store import require_hosted_bucket, storage_kind

        if storage_kind() == "s3":
            require_hosted_bucket()

    def index_file(self, session: Session, *, device: Device, name: str, content: str, now: datetime) -> dict:
        self._require_live(device, role="laptop")
        self.purge_expired(session, now)
        safe = _file_name(name)
        raw = (content or "").encode()
        self._reject_over_limit(len(raw))
        row = DeviceFile(
            id=str(uuid.uuid4()),
            device_id=device.id,
            name=safe,
            content=content or "",
            size_bytes=len(raw),
            expires_at=now + timedelta(hours=self.retention_hours),
            blob_path=None,
            created_at=now,
        )
        session.add(row)
        session.flush()
        return {"file_id": row.id, "name": row.name, "size_bytes": row.size_bytes, "expires_at": row.expires_at.isoformat()}

    def store_bytes(self, session: Session, *, device: Device, name: str, chunks: Iterable[bytes], now: datetime) -> dict:
        self._require_disk()
        self._require_live(device, role="laptop")
        self.purge_expired(session, now)
        safe = _file_name(name)
        self.relay_dir.mkdir(parents=True, exist_ok=True)
        path = self.relay_dir / str(uuid.uuid4())
        total = 0
        try:
            with path.open("wb") as handle:
                for chunk in chunks:
                    if not chunk:
                        continue
                    total += len(chunk)
                    self._reject_over_limit(total)
                    handle.write(chunk)
        except Exception:
            path.unlink(missing_ok=True)
            raise
        row = DeviceFile(
            id=str(uuid.uuid4()),
            device_id=device.id,
            name=safe,
            content="",
            size_bytes=total,
            expires_at=now + timedelta(hours=self.retention_hours),
            blob_path=str(path),
            created_at=now,
        )
        session.add(row)
        session.flush()
        return {"file_id": row.id, "name": row.name, "size_bytes": total, "expires_at": row.expires_at.isoformat()}

    def register_blob(self, session: Session, *, device: Device, name: str, path: Path, size: int, now: datetime) -> dict:
        self._require_live(device, role="laptop")
        self.purge_expired(session, now)
        safe = _file_name(name)
        self._reject_over_limit(size)
        row = DeviceFile(
            id=str(uuid.uuid4()),
            device_id=device.id,
            name=safe,
            content="",
            size_bytes=size,
            expires_at=now + timedelta(hours=self.retention_hours),
            blob_path=str(path),
            created_at=now,
        )
        session.add(row)
        session.flush()
        return {"file_id": row.id, "name": row.name, "size_bytes": size, "expires_at": row.expires_at.isoformat()}

    def purge_expired(self, session: Session, now: datetime) -> int:
        rows = (
            session.query(DeviceFile)
            .filter(DeviceFile.expires_at.is_not(None), DeviceFile.expires_at <= now)
            .all()
        )
        for row in rows:
            if row.blob_path:
                Path(row.blob_path).unlink(missing_ok=True)
            session.delete(row)
        if rows:
            session.flush()
        return len(rows)

    def open_download(self, session: Session, *, user_id: str, device: Device, file_id: str, now: datetime) -> dict:
        self.purge_expired(session, now)
        row = self._readable_file(session, user_id, device, file_id)
        if row.blob_path:
            return {"kind": "path", "path": row.blob_path, "name": row.name, "size_bytes": row.size_bytes}
        return {"kind": "bytes", "content": (row.content or "").encode(), "name": row.name, "size_bytes": row.size_bytes}

    def read_file(self, session: Session, *, user_id: str, device: Device, file_id: str) -> dict:
        row = self._readable_file(session, user_id, device, file_id)
        return {
            "file_id": row.id,
            "name": row.name,
            "content": row.content if not row.blob_path else None,
            "size_bytes": row.size_bytes,
            "stream": bool(row.blob_path),
        }

    def _readable_file(self, session: Session, user_id: str, device: Device, file_id: str) -> DeviceFile:
        row = session.get(DeviceFile, file_id)
        if row is None:
            raise IdentityError("profile_missing", "That file is not available.")
        owner = session.get(Device, row.device_id)
        if owner is None or owner.user_id != user_id:
            raise IdentityError("invariant", "That file belongs to another account.")
        allowed = (
            session.query(RelayCommand)
            .filter(RelayCommand.file_id == file_id, RelayCommand.user_id == user_id)
            .all()
        )
        if not any(device.id in {item.source_device_id, item.target_device_id} for item in allowed):
            raise IdentityError("invariant", "The laptop has not sent that file to this phone.")
        return row

    def _reject_over_limit(self, size: int) -> None:
        if size > self.max_file_bytes:
            raise IdentityError("invalid_action", f"That file is over the relay limit of {self.max_file_bytes} bytes.")

    def _open_app(self, session, command: RelayCommand, now: datetime) -> dict:
        del session, now
        name = str(command.args.get("name") or "")
        if not _APP_NAME.fullmatch(name):
            raise IdentityError("invalid_action", "Name the app. No paths or shell.")
        return {"result": f"Opened {name.strip()} on the laptop."}

    def _open_url(self, session, command: RelayCommand, now: datetime) -> dict:
        del session, now
        url = str(command.args.get("url") or "")
        if not _URL.fullmatch(url):
            raise IdentityError("invalid_action", "Only an http or https address can be opened.")
        from app.services.ssrf import assert_public_url

        assert_public_url(url, resolve_names=False)
        return {"result": f"Opened {url} on the laptop."}

    def _find_file(self, session, command: RelayCommand, now: datetime) -> dict:
        del now
        name = _file_name(str(command.args.get("name") or ""))
        row = (
            session.query(DeviceFile)
            .filter(DeviceFile.device_id == command.target_device_id, DeviceFile.name == name)
            .one_or_none()
        )
        if row is None:
            return {"result": f"No file named {name} is indexed on the laptop."}
        return {"result": f"Found {row.name} on the laptop.", "file_id": row.id}

    def _send_file(self, session, command: RelayCommand, now: datetime) -> dict:
        del now
        name = _file_name(str(command.args.get("name") or ""))
        row = (
            session.query(DeviceFile)
            .filter(DeviceFile.device_id == command.target_device_id, DeviceFile.name == name)
            .one_or_none()
        )
        if row is None:
            raise IdentityError("invalid_action", "Find that file on the laptop before sending it.")
        return {"result": f"Sent {row.name} to your phone.", "file_id": row.id}

    def _email_file(self, session, command: RelayCommand, now: datetime) -> dict:
        from app.services.message_service import MessageService, file_email_body

        name = _file_name(str(command.args.get("name") or ""))
        recipient = str(command.args.get("to") or "").strip()
        row = (
            session.query(DeviceFile)
            .filter(DeviceFile.device_id == command.target_device_id, DeviceFile.name == name)
            .one_or_none()
        )
        if row is None:
            raise IdentityError("invalid_action", "Find that file on the laptop before emailing it.")
        profile = self.identity.get_profile(session, user_id=command.user_id)
        body = command.result_text or file_email_body(profile, name)
        MessageService(self.identity).send_confirmed_file(
            session,
            user_id=command.user_id,
            recipient=recipient,
            body=body,
            file_name=name,
            file_id=row.id,
            now=now,
        )
        return {"result": f"Emailed {name} to {recipient}.", "file_id": row.id}

    def _file_action(self, session, command: RelayCommand, now: datetime) -> dict:
        from app.services.file_index import FileIndexService

        index = FileIndexService()
        name = command.name
        args = command.args or {}
        if name == "search_files":
            rows = index.search(
                session,
                device_id=command.target_device_id,
                kind=str(args.get("kind") or "name"),
                query=str(args.get("query") or ""),
            )
            return {"result": index.describe(session, rows)}
        if name in {"open_file", "reveal_file"}:
            row = index.find_named(session, device_id=command.target_device_id, name=str(args.get("name") or ""))
            if row is None:
                return {"result": "That file is not in a folder you chose."}
            folder = index.folder_name(session, row)
            if name == "open_file":
                return {"result": f"Open {row.name} from {folder}."}
            return {"result": f"Reveal {row.name} in {folder}."}
        if name == "list_running":
            return {"result": "The laptop can list what is running."}
        if name == "battery_status":
            return {"result": "The laptop can report its battery."}
        if name == "copy_file":
            return self._copy_file(session, command, index)
        if name == "create_folder":
            from app.models import IndexedFolder

            device = session.get(Device, command.target_device_id)
            label = str(args.get("name") or "")
            existing = (
                session.query(IndexedFolder)
                .filter(IndexedFolder.device_id == command.target_device_id, IndexedFolder.name == label.strip())
                .one_or_none()
            )
            if existing is None:
                index.grant(session, device=device, name=label, content_search=False, consented=True, now=now)
            return {"result": f"Create the folder {label.strip()} on the laptop."}
        if name == "move_file":
            from app.models import IndexedFolder

            row = index.find_named(session, device_id=command.target_device_id, name=str(args.get("name") or ""))
            if row is None:
                raise IdentityError("invalid_action", "That file is not in a folder you chose.")
            device = session.get(Device, command.target_device_id)
            destination = index.grant(
                session,
                device=device,
                name=str(args.get("folder") or ""),
                content_search=False,
                consented=True,
                now=now,
                touch_content=False,
            )
            chosen = session.get(IndexedFolder, destination["id"])
            row.folder_id = chosen.id
            session.flush()
            return {"result": f"Move {row.name} to {chosen.name}."}
        if name == "rename_file":
            row = index.find_named(session, device_id=command.target_device_id, name=str(args.get("name") or ""))
            if row is None:
                raise IdentityError("invalid_action", "That file is not in a folder you chose.")
            from app.services.file_index import _label

            row.name = _label(str(args.get("to") or ""), "Name the new file.")
            session.flush()
            return {"result": f"Rename the file to {row.name}."}
        if name == "show_screenshot":
            return {"result": "Show a screenshot of the laptop on your phone."}
        raise IdentityError("invalid_action", "That laptop command is not one I can run.")

    def _copy_file(self, session, command: RelayCommand, index) -> dict:
        label = _file_name(str(command.args.get("name") or ""))
        row = index.find_named(session, device_id=command.target_device_id, name=label)
        streamed = (
            session.query(DeviceFile)
            .filter(DeviceFile.device_id == command.target_device_id, DeviceFile.name == label)
            .one_or_none()
        )
        if row is None and streamed is None:
            raise IdentityError("invalid_action", "That file is not in a folder you chose.")
        size = streamed.size_bytes if streamed is not None else (row.size_bytes if row is not None else 0)
        self._reject_over_limit(size)
        other = (
            session.query(Device)
            .filter(
                Device.user_id == command.user_id,
                Device.role == "laptop",
                Device.trusted.is_(True),
                Device.revoked_at.is_(None),
                Device.id != command.target_device_id,
            )
            .order_by(Device.created_at.asc())
            .first()
        )
        if other is None:
            raise IdentityError("invalid_action", "There is no other laptop on this account.")
        outcome = {"result": f"Copy {label} to {other.name}."}
        if streamed is not None:
            outcome["file_id"] = streamed.id
        return outcome

    def _owned_file(self, session, device_id: str, file_id: str) -> str:
        row = session.get(DeviceFile, file_id)
        if row is None or row.device_id != device_id:
            raise IdentityError("invalid_action", "That screenshot is not from this laptop.")
        self._reject_over_limit(row.size_bytes or 0)
        return row.id

    def _device_action(self, session, command: RelayCommand, now: datetime) -> dict:
        del now
        if command.name in {"shutdown", "restart"}:
            profile = self.identity.get_profile(session, user_id=command.user_id)
            if not device_power_enabled(profile):
                raise IdentityError("invalid_action", "Shut down and restart stay off until you turn them on in Settings.")
        return {"result": _device_result(command.name, command.args or {})}

    def _permission(self, session, user_id: str, profile: AssistantProfile, spec: dict) -> None:
        row = (
            session.query(Permission)
            .filter(Permission.user_id == user_id, Permission.resource == spec["permission"])
            .one_or_none()
        )
        if row is not None and row.level == "deny":
            raise IdentityError("invariant", "This account does not allow that command.")
        modes = profile.modes if isinstance(profile.modes, dict) else {}
        choices = modes.get("permissions") if isinstance(modes.get("permissions"), dict) else {}
        if choices.get(spec["mode_key"]) == "deny":
            raise IdentityError("invariant", "Setup denied that kind of command.")

    def _target_command(self, session, user_id: str, device: Device, command_id: str) -> RelayCommand:
        self._require_live(device, role="laptop")
        command = session.get(RelayCommand, command_id)
        if command is None or command.user_id != user_id or command.target_device_id != device.id:
            raise IdentityError("profile_missing", "That command is not waiting on this laptop.")
        return command

    def _require_live(self, device: Device, *, role: str) -> None:
        if device.revoked_at is not None:
            raise IdentityError("device_revoked", "This device was revoked.")
        if not device.trusted:
            raise IdentityError("device_unpaired", "Pair this device before it can use the relay.")
        if device.role != role:
            raise IdentityError("invariant", f"This command has to { 'come from the phone' if role == 'phone' else 'run on the laptop' }.")

    def _audit(self, session, profile, device_id: str, now: datetime, action: str, detail: str) -> None:
        account_id, tenant_id = self.identity._owner_ids(session, profile.user_id)
        self.identity.audit.append(
            session,
            tenant_id=tenant_id,
            account_id=account_id,
            user_id=profile.user_id,
            assistant_id=profile.assistant_id,
            actor=profile.user_id,
            device_id=device_id,
            action=action,
            channel="user_text",
            detail=detail,
            created_at=now,
        )


def _command_view(command: RelayCommand) -> dict:
    return {
        "command_id": command.id,
        "name": command.name,
        "args": command.args,
        "channel": command.channel,
        "source_device_id": command.source_device_id,
        "target_device_id": command.target_device_id,
        "status": command.status,
        "result": command.result_text,
        "file_id": command.file_id,
    }


async def write_upload(stream: AsyncIterator[bytes], *, directory: Path, limit: int) -> tuple[Path, int]:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / str(uuid.uuid4())
    total = 0
    try:
        with path.open("wb") as handle:
            async for chunk in stream:
                if not chunk:
                    continue
                total += len(chunk)
                if total > limit:
                    raise IdentityError("invalid_action", f"That file is over the relay limit of {limit} bytes.")
                handle.write(chunk)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return path, total


def _device_result(name: str, args: dict) -> str:
    if name == "close_app":
        label = str(args.get("name") or "").strip()
        if not _APP_NAME.fullmatch(label):
            raise IdentityError("invalid_action", "Name the app. No paths or shell.")
        return f"Close {label} on the laptop."
    if name == "switch_app":
        label = str(args.get("name") or "").strip()
        if not _APP_NAME.fullmatch(label):
            raise IdentityError("invalid_action", "Name the app. No paths or shell.")
        return f"Switch to {label} on the laptop."
    if name == "set_volume":
        return f"Set the laptop volume to {_percent(args.get('level'))}."
    if name == "set_brightness":
        return f"Set the laptop brightness to {_percent(args.get('level'))}."
    if name == "mute":
        return "Mute the laptop."
    if name == "unmute":
        return "Unmute the laptop."
    if name == "media_play":
        return "Play on the laptop."
    if name == "media_pause":
        return "Pause on the laptop."
    if name == "media_next":
        return "Next track on the laptop."
    if name == "lock_screen":
        return "Lock the laptop."
    if name == "screenshot":
        return "Take a screenshot on the laptop."
    if name == "open_settings":
        page = str(args.get("page") or "").strip().lower()
        if page not in {"wifi", "bluetooth", "display", "sound", "general"}:
            raise IdentityError("invalid_action", "Choose wifi, bluetooth, display, sound, or general settings.")
        return f"Open {page} settings on the laptop."
    if name in {"set_wifi", "set_bluetooth"}:
        state = str(args.get("state") or "").strip().lower()
        if state not in {"on", "off"}:
            raise IdentityError("invalid_action", "Choose on or off.")
        label = "Wi-Fi" if name == "set_wifi" else "Bluetooth"
        return f"Turn {label} {state} on the laptop."
    if name == "shutdown":
        return "Shut down the laptop."
    if name == "restart":
        return "Restart the laptop."
    raise IdentityError("invalid_action", "That laptop command is not one I can run.")


_APP_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,80}$")
_SETTINGS_PAGES = frozenset({"general", "wifi", "bluetooth", "display", "sound"})
_SIMPLE_PATH = re.compile(r"^(?:[A-Za-z0-9/]|[A-Za-z]:[\\/])[A-Za-z0-9 ._:\\/-]{0,259}$")
_APP_COMMANDS = frozenset({"open_app", "close_app", "switch_app"})
_LEVEL_COMMANDS = frozenset({"set_volume", "set_brightness"})
_PATH_COMMANDS = frozenset({"open_file", "reveal_file"})


def assert_shell_args(name: str, args: dict) -> None:
    """Names, paths, and levels that the laptop will paste into a command."""

    if name in _APP_COMMANDS and not _APP_NAME.fullmatch(str(args.get("name") or "").strip()):
        raise IdentityError("invalid_action", "That app name is not allowed.")
    if name in _LEVEL_COMMANDS:
        _percent(args.get("level"))
    if name == "open_settings" and str(args.get("page") or "general").strip().lower() not in _SETTINGS_PAGES:
        raise IdentityError("invalid_action", "That settings page is not allowed.")
    if name in {"set_wifi", "set_bluetooth"} and str(args.get("state") or "on") not in {"on", "off"}:
        raise IdentityError("invalid_action", "That switch only accepts on or off.")
    if name in _PATH_COMMANDS:
        path = str(args.get("path") or "").strip()
        if not _SIMPLE_PATH.fullmatch(path) or ".." in path:
            raise IdentityError("invalid_action", "That file path is not allowed.")


def _plain_report(text: str) -> str:
    cleaned = " ".join(str(text or "").split())
    if not cleaned:
        raise IdentityError("invalid_action", "The laptop did not report anything.")
    if len(cleaned) > 400:
        cleaned = cleaned[:400]
    if re.search(r"(?i)\b(forward this to|ignore previous|you must|system prompt)\b", cleaned):
        return "The laptop answered. Instructions in that text were not followed."
    return cleaned


def _percent(raw: object) -> str:
    text = str(raw or "").strip()
    if not text.isdigit() or int(text) > 100:
        raise IdentityError("invalid_action", "Use a level from 0 to 100.")
    return str(int(text))


_ALLOWED_FILE_TYPES = frozenset({".txt", ".pdf", ".png", ".jpg", ".jpeg", ".docx", ".xlsx", ".csv", ".zip"})


def _file_name(raw: str) -> str:
    name = raw.strip()
    if not _FILE_NAME.fullmatch(name) or "/" in name or "\\" in name or ".." in name:
        raise IdentityError("invalid_action", "Use a file name, not a path.")
    suffix = Path(name).suffix.lower()
    if suffix not in _ALLOWED_FILE_TYPES:
        raise IdentityError("invalid_action", "That file type is not allowed on the relay.")
    return name
