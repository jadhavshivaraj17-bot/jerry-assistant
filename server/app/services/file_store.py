"""Where relay files live.

A self-hosted relay uses the shared disk (the Docker volume). A hosted relay
uses S3-compatible object storage. The dev default is the shared disk.
"""

from __future__ import annotations

import os
from pathlib import Path

from app.config_loader import load_json
from app.errors import IdentityError


def storage_kind(deployment: str | None = None) -> str:
    config = load_json("config/relay.json")
    mode = deployment or os.environ.get("JERRY_RELAY_DEPLOYMENT", "self_hosted")
    stores = config.get("storage") or {}
    kind = stores.get(mode)
    if kind not in {"shared_disk", "s3"}:
        raise IdentityError("invalid_action", "Choose shared disk or S3-compatible storage for the relay.")
    return kind


def require_hosted_bucket() -> None:
    """Hosted mode does not store files on one laptop's disk."""
    missing = [
        name
        for name in ("JERRY_S3_ENDPOINT", "JERRY_S3_BUCKET", "JERRY_S3_ACCESS_KEY", "JERRY_S3_SECRET_KEY")
        if not os.environ.get(name)
    ]
    if missing:
        raise IdentityError(
            "invalid_action",
            "Hosted relay storage needs an S3-compatible bucket. Set "
            + ", ".join(missing)
            + ".",
        )


def relay_root(path: str) -> Path:
    if storage_kind() == "s3":
        require_hosted_bucket()
    root = Path(path) if path else Path("data/relay")
    return root
