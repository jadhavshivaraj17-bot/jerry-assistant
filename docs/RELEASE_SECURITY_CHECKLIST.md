# Release security checklist

The Windows (and Android and macOS) pipeline must pass this list before a customer download. `python scripts/check_release_security.py` enforces the items that do not need the owner's private keys. CI runs that script, gitleaks, and `pip-audit` on every push.

## Secrets and CI

- [ ] Gitleaks is clean on the full history (`gitleaks/gitleaks-action` in `.github/workflows/ci.yml`).
- [ ] `pip-audit` is clean for the relay environment.
- [ ] No `.jks`, `.keystore`, `.p12`, or `.pfx` file is in the repo. Android secrets exist only as GitHub Actions secrets.
- [ ] CI logs do not print tokens. The live smoke step skips when keys are absent.
- [ ] Release builds are not debuggable. Android does not set `android:debuggable="true"`. Flutter release is built with `--obfuscate --split-debug-info`. The symbol directory is kept by the owner and is not attached to the customer download.

## Signing

- [ ] Android ship builds set `JERRY_REQUIRE_RELEASE_SIGNING=1` and `JERRY_ANDROID_KEYSTORE` to the upload keystore. The four `JERRY_ANDROID_*` Actions secrets are set. CI fails if they are missing. The debug keystore is only for a local build that has no upload key. The keystore and its password are not release assets.
- [ ] Play App Signing is enabled. The upload key is the one in GitHub secrets (alias `upload`). The public certificate is `client/android/play/upload_certificate.pem`. The app id stays `app.jerry.jerry`. Install from Play internal testing, not a sideload. See `docs/PLAY_STORE.md`.
- [ ] Windows: Authenticode-sign `jerry.exe` and the installer with the EV or standard code-signing certificate. Timestamp the signature (`/tr http://timestamp.digicert.com` is the timestamp server, not the download). SmartScreen reputation starts after signed downloads accumulate.
- [ ] macOS: sign with Developer ID and notarize (`notarytool`), then staple the ticket. Do not ship an ad-hoc signature.

## Updates and integrity

- [ ] Download URLs are `https://` on `downloads.jerry.app` or this GitHub repository's release assets. `accept_update_url` refuses other hosts and refuses a missing signature.
- [ ] The pipeline verifies the Authenticode signature, the Android signature, or the notarization ticket before it publishes the file.
- [ ] A `.sha256` checksum file is uploaded next to the zip or APK (CI already writes these for the smoke artifacts).
- [ ] The app does not offer an update prompt that points at a look-alike domain. Customers who receive a "JERRY update" in chat should ignore it.

## Installer

- [ ] Windows `runner.exe.manifest` requests `asInvoker`, not `requireAdministrator`. The install is per user.
- [ ] Uninstall instructions tell the owner to sign out in the app, or type `DELETE` in Privacy, so keystore secrets are removed. The uninstaller does not need admin.
- [ ] The first-run relay bind stays on localhost. A tunnel is documented in `docs/SECURITY.md` and uses TLS.

## Seats and customers

- [ ] A second phone or laptop still goes through `decide_seat` on the relay. The client cannot set its own plan.
- [ ] Hosted mode uses one database with tenant filters. Do not point two customers at one shared device token.

## Before the GitHub mirror

- [ ] Confirm `git log` and the gitleaks job show no live credentials.
- [ ] Replace `security@jerry.app` in `docs/SECURITY.md` with the mailbox you read.
- [ ] Run this checklist on the tag you ship, not only on `main`.
