"""Checks the release pipeline can enforce without the owner's private keys."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def fail(message: str) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(1)


def main() -> None:
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    if "127.0.0.1:8787:8787" not in compose:
        fail("docker-compose must publish the relay on 127.0.0.1 only.")
    if "0.0.0.0:8787" in compose:
        fail("docker-compose must not publish the relay on every interface.")

    gradle = (ROOT / "client/android/app/build.gradle.kts").read_text(encoding="utf-8")
    for needle in ("JERRY_ANDROID_KEYSTORE", "JERRY_REQUIRE_RELEASE_SIGNING", "debug key"):
        if needle not in gradle:
            fail(f"Android release signing is missing {needle}.")

    manifest = (ROOT / "client/windows/runner/runner.exe.manifest").read_text(encoding="utf-8")
    if "asInvoker" not in manifest or "requireAdministrator" in manifest:
        fail("The Windows app must stay a per-user install.")

    android_manifest = (ROOT / "client/android/app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
    if 'android:debuggable="true"' in android_manifest:
        fail("The Android manifest must not force a debuggable release.")

    for name in ("docs/SECURITY.md", "docs/RELEASE_SECURITY_CHECKLIST.md", ".gitleaks.toml"):
        if not (ROOT / name).is_file():
            fail(f"Missing {name}.")

    tracked = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    ).stdout.split(b"\0")
    tracked_paths = {item.decode() for item in tracked if item}
    for rel in sorted(tracked_paths):
        path = ROOT / rel
        if path.suffix.lower() in {".jks", ".keystore", ".p12", ".pfx"} and "build" not in path.parts:
            fail(f"A private key was committed: {rel}")

    checklist = (ROOT / "docs/RELEASE_SECURITY_CHECKLIST.md").read_text(encoding="utf-8")
    folded = checklist.casefold()
    for needle in ("authenticode", "notar", "https", "checksum"):
        if needle not in folded:
            fail(f"The release checklist is missing {needle}.")
    print("release security checks passed")


if __name__ == "__main__":
    main()
