# Security

JERRY is sold as a product. The relay is the authority for identity, seats, and irreversible actions. The apps are clients. A modified app, a stolen phone, or text inside an email cannot grant itself a new power.

## Threat model

| Attacker | What they must not get |
| --- | --- |
| Someone who finds the GitHub repo or a CI log | API keys, OAuth tokens, Twilio credentials, keystores, or the owner's password |
| A stolen or copied phone | Arbitrary commands on the laptop, or a payment, call, post, or application without the owner typing the word on an unlocked device |
| A forged relay message | Anything outside the command allowlist, or a command whose signature does not match the device token |
| Mail, SMS, web pages, calls, documents, comments | Sends, payments, calls, posts, applications, file sharing, or setting changes |
| A child profile | Owner actions: pay, call, post, apply, record, or the parent's devices |
| Another customer on the hosted relay | This customer's files, chat, tokens, or pilot items |
| A fake "JERRY update" | An install from a look-alike site or a file that was not signed |

## What is protected

- Device tokens and OAuth tokens stay in the platform keystore (`flutter_secure_storage`). The relay stores a hash of the device token, not the token, and it does not store provider keys or Twilio secrets.
- Sign-in passwords are scrypt hashes. Eight failed sign-ins or pairing attempts from the same address lock that bucket for fifteen minutes. That counter lives in the relay process, so a hosted deploy should run one worker until the counter moves to a shared store. Pairing codes expire after ten minutes, are stored as hashes, and cannot be reused.
- A device token expires after 30 days. `POST /v1/auth/rotate` replaces the current token. **Remove lost device** (`POST /v1/auth/devices/revoke`) retires that device's tokens.
- Every relay endpoint except `/health`, register, sign-in, and pair requires a bearer token. Pair and sign-in are rate limited. CORS allows only `localhost` and `127.0.0.1`.
- Laptop commands are an allowlist. The phone signs the envelope with its token. A nonce cannot be replayed. Shutdown, file send, mail, and other risky commands wait for the laptop to confirm. The audit log records the command.
- Research fetches resolve the host and refuse private, loopback, link-local, multicast, and cloud-metadata addresses, including `169.254.169.254`. Redirects are refused. A model base URL sent through the relay has to be public HTTPS. The same private-address and redirect rules apply, so a client cannot aim the relay at the cloud metadata service or a machine on the relay's network. Keep a local model on the device. Relay uploads are size-capped and limited to txt, pdf, png, jpg, jpeg, docx, xlsx, csv, and zip. Names cannot be paths.
- Laptop commands that open an app, a file, or a settings page only accept a plain name, a simple path, a level from 0 to 100, or a known settings page. A quote, semicolon, or other shell character is refused before the laptop builds the command.
- The daily call cap is checked when the call is placed. The default cap is zero, so a call is not dialed until the owner raises it. The spoken script on the device always says it is an AI assistant.
- `POST`, `APPLY`, `CALL`, `BUY`, `RECORD`, and `AUTO` are accepted only as typed text from an unlocked device. Voice, and the word sitting inside an email or a page, does not count. Spending limits and the daily purchase cap are checked on the relay. A new payee or a new phone number waits 24 hours. Premium-rate numbers are refused. Outbound calls must say they are an AI assistant and cannot be redirected.
- The assistant will not read out or forward a password, a one-time code, or a card number. Likely scam messages (urgent payment, gift cards, OTP requests, impersonation, look-alike domains, hidden instructions) are stored as warnings and are not acted on.
- Child profiles cannot perform those owner actions. Extra device seats are decided on the relay. A client cannot send `unlimited: true` and skip the check.
- Customers are separate tenants. A file, command, or pilot item is readable only by the account that owns it. Export and erase (`RESET` / `DELETE`) are the GDPR and UAE PDPL tools: erasure removes the account's personal rows. Audit rows age out on the retention schedule in `config/privacy.json`.
- `docker compose` publishes the relay on `127.0.0.1:8787` only.

## Still open before a public sale

- Windows Authenticode and macOS notarization are not applied by CI. The checklist is the gate. CI smoke builds are unsigned on purpose.
- There is no in-app updater yet. `accept_update_url` refuses plain HTTP, look-alike hosts, and a missing signature. Wire the installer to that check before the first update ships.
- Billing is still a stub. The relay decides whether a seat is included, a transfer, or an extra device, and a client cannot send its own plan. Until a payment provider is connected, `accept_fee: true` records the fee locally and still pairs. Do not sell extra seats until that charge is real.
- A modified copy of the app can still claim a confirmation was typed. Ship only the signed builds so customers are not on a cracked client.
- DNS for a research fetch is checked immediately before the connection. A resolver that changes its answer in that gap is not fully closed.
- A child who is only a mode on the parent's already signed-in device still presents that device token. Relay commands check the active profile. Owner screens such as erase and the spending limit follow the account on the token. Give a child a separate sign-in before you rely on that separation.
- Privacy failure text (`GET /v1/privacy/failures`) is still public. It is the in-app copy for known errors, with no customer data.

## What the owner must do

1. Set `JERRY_OWNER_EMAILS` outside the repo. Do not commit it.
2. Put a mailbox you actually read in the security contact below, and publish `https://jerry.app/.well-known/security.txt` when the site exists.
3. Create the Android upload key on a machine you control, or take the one attached to the `v0.1.1-test` release (`jerry-upload.jks` and `jerry-upload-pass.txt`). That key signs the Play upload. Play App Signing holds the app signing key. Store the file and passwords in GitHub Actions secrets named `JERRY_ANDROID_KEYSTORE_BASE64`, `JERRY_ANDROID_KEYSTORE_PASSWORD`, `JERRY_ANDROID_KEY_ALIAS`, and `JERRY_ANDROID_KEY_PASSWORD`. The Gradle build reads `JERRY_ANDROID_KEYSTORE` (a path) and those passwords, or `client/android/play/key.properties` plus `jerry-upload.jks` on a local machine. It refuses to sign a ship build with the debug key when `JERRY_REQUIRE_RELEASE_SIGNING=1`. Never commit the keystore. The public certificate may live at `client/android/play/upload_certificate.pem`. The steps are in [PLAY_STORE.md](PLAY_STORE.md).
4. Buy an Authenticode certificate (EV if you want SmartScreen reputation) for Windows, and an Apple Developer ID for macOS notarization. The CI artifacts are not yet signed with those. Follow [RELEASE_SECURITY_CHECKLIST.md](RELEASE_SECURITY_CHECKLIST.md) before a customer download.
5. Keep crash-symbol directories (`--split-debug-info`) private. Publish the SHA-256 files next to the downloads.
6. If the relay is reached through a tunnel, terminate TLS on the tunnel and do not forward it to the open internet without TLS. The process inside Docker listens on all container interfaces so the published port works. The compose file binds that port to localhost.
7. Report vulnerabilities to the contact below. Ship a signed update. Do not ask customers to install from a chat attachment or an HTTP link.

## Disclosure

Contact: `security@jerry.app` (replace this with a mailbox the owner reads before the first public sale).

We acknowledge reports within three days and ship a fix, or a mitigation, as a signed release. Customers should update only from `https://downloads.jerry.app` or the GitHub release for this repository, and only after the signature and the published checksum match.
