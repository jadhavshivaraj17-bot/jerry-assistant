# JERRY

JERRY is a personal assistant for one person’s Windows, macOS, and Android devices (the iOS project is in the same Flutter app). The product name is JERRY. The assistant’s display name is chosen per person. This build does not preset one.

Phases 1 through 18 cover identity, the naming engine, onboarding, wake phrases, the voice profile, sign-in, the phone-to-laptop relay, household profiles, device seats, privacy, text chat, speech, reminders, alarms, calendar, messages, email, device control, file search, the larger laptop command set, learning from the person’s own use, a multi-provider studio, the owner's pilot for jobs, posts, calls, and orders, and the live social, job, and telephony integrations behind those confirmation words. The assistant’s display name is chosen during setup and follows the account onto every paired device. Renaming does not change the account, credentials, subscription, permissions, policies, or memory ownership. Resetting everything keeps the assistant id. Deleting the account removes personal data.

The architecture and the phase list are in [docs/PLAN.md](docs/PLAN.md). What the relay protects, and what the owner still has to do before a public sale, is in [docs/SECURITY.md](docs/SECURITY.md). The Windows ship checklist is in [docs/RELEASE_SECURITY_CHECKLIST.md](docs/RELEASE_SECURITY_CHECKLIST.md). The owner’s install (relay on one laptop, two laptops, one Android phone) is in [docs/INSTALL.md](docs/INSTALL.md). Setup is diagrammed in [docs/ONBOARDING.md](docs/ONBOARDING.md). Tables are in [docs/DATA_MODEL.md](docs/DATA_MODEL.md). Flags are in [docs/FLAGS.md](docs/FLAGS.md). Decisions still open for the product owner are in [docs/OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md).

## What works today

| Area | Status |
| --- | --- |
| Flutter shell, light and dark | Runs. Home and Settings. No assistant name is hard-coded. |
| Identity API | Create a profile, suggest a name, validate a typed name, apply a name, accept a direct rename utterance, undo, revert, list name history. |
| Security invariants | Spec section 6 tests 2, 3, 5, and 10 pass at the service layer, plus schema guards. |
| Naming engine and blocklist | Weighted suggestions, structural checks, and the safety filter. Alexa, Siri, and the other configured blocklist names are rejected on create, validate, apply, utterance, and setup, with alternatives. |
| Onboarding | Server state machine with resume, quick setup, a 7-step shorter path, and a summary card. Quick setup asks what to call you and lets you skip. The Flutter screens follow the same lines and do not call the API yet. |
| Wake phrase | `Hey <Name>` is the default. The name alone and a custom phrase are options. Short names, everyday words, and other assistants' wake words are checked. A custom phrase survives a rename. |
| Voice and pronunciation | Speed, pitch, tone, formality, humor, and reply length choose the wording. The voice step plays a preview when the device can speak. “Say it again” replays it. “That’s wrong” saves a pronunciation without changing the display name. |
| Sign-in and pairing | Email and password (scrypt). A second device pairs with a one-time code. Each device has its own token, and a device can be renamed or removed. The first screen asks for the JERRY cloud or a relay on your own machine. |
| Device seats | The owner plan has no device limit. A customer’s base plan includes one phone and one laptop. An extra device or a replacement is recorded by a billing stub and is not charged yet. |
| Sync | One assistant identity per account. Device overrides inherit the base. Version last-write-wins, including an offline edit. Each device records the wake phrase it applied. |
| Relay | A paired phone can ask a chosen laptop to open an app, open a URL, find or search files, open or reveal a file, send or copy a file, email a found file, run a device control, list what is running, report the battery, or return a screenshot. Lock, close, send, copy, create folder, move, rename, shut down, and restart wait on the laptop. Shut down and restart stay off until Settings turns them on. |
| Privacy | Export, reset personality (memory stays), reset everything (assistant id stays), and delete the account. Each reset or delete asks for RESET or DELETE. |
| Retention | Name history 24 months, audit log 12 months. Erasure removes both for that person immediately. Counts have no email, name, or utterance. |
| Display | An Arabic name is shown right to left and does not reverse the English sentence around it. |
| Chat | Text or push-to-talk after sign-in. Setup and Settings ask for the base URL, model, API key, and where the call is made. On this device keeps the key on the device. Through the relay is the other choice. Nothing is preselected. No key is in the repo. |
| Speech | Tap Talk on setup or in chat. Replies are spoken in the voice profile. Jerry starts on a male voice you can change, and the copy uses he/him. The wake phrase is off until you turn it on. Windows and macOS can start at login and keep listening from the tray or menu bar. Android always-listening starts off, restarts after a reboot when you turn it on, and can answer by voice with the screen off. A purchase, post, or call still waits until you unlock. |
| Reminders, alarms, calendar | Create, edit, and delete on the Reminders screen or by asking in chat. A reminder saved on the phone shows on every signed-in laptop. Times can be phrases such as “tomorrow at 8” in your timezone. The morning briefing follows the voice profile. Setup and Settings ask whether to speak it, and nothing is selected until you choose a time. The device calendar is asked for before anything is read or added. Android and macOS can write the system calendar. iOS EventKit is later. |
| Messages and email | Draft an SMS or an email, then confirm the exact recipient and text. Nothing is sent on its own. Incoming mail, SMS, and notifications are not instructions. Android can send SMS when permission is granted, and otherwise opens the system SMS app. Gmail and Outlook sign in on the device with PKCE. Setup asks for the public client id. The token stays in the keystore. Refresh reads that inbox on the device. After confirmation, a connected Gmail or Outlook account sends through the Gmail API or Microsoft Graph on the device. With no connected account, the mail app opens. The phone can ask the laptop to email a file it found, and the laptop confirms first. |
| Device control | On a laptop: open, close, and switch apps, volume, mute, brightness where the OS allows it, media, lock, screenshot, settings pages, and Wi-Fi or Bluetooth. On Android: open an app, volume, flashlight, Do Not Disturb, media, settings, and Wi-Fi or Bluetooth as settings panels. The same laptop actions are chat tools and remote commands. |
| Files | Add a folder by name before JERRY reads it. Content search of PDF, DOCX, XLSX, and TXT stays off until you turn it on for that folder. Android storage access starts off. Search by name, type, recent, or content. Open a file, reveal it, or send it to another device up to 50 MB. From the phone: what is running, battery, copy to the other laptop, create a folder, move or rename with confirmation, and a screenshot of the laptop. |
| Learning | Notes stay with this person and this assistant id. A rename does not move them, and another household member cannot read them. Chat and finished commands teach until you pause. Confidence rises when the same habit repeats and falls a little each day. A routine can be offered. Nothing runs until you ask. Folders, email, calendar, and reminders start off. **What do you know about me?** lists every note. Forget everything asks for `FORGET` and leaves the assistant id and the chat. |
| Studio | OpenAI, Gemini, OpenRouter, Claude, Kimi, and any OpenAI-compatible endpoint, plus Runway, Veo, and Sora. Nothing is selected until you add a key. A suggested order is Gemini, then OpenRouter, then a paid provider. An empty OpenRouter model is `nvidia/nemotron-3-super-120b-a12b:free`. Free models only lists ids ending in `:free`. A 429, a 403, or an empty reply tries the next free model. The device places the call and keeps the key. Brave, Tavily, and Google Programmable Search are optional. DuckDuckGo is the free fallback. Deep research reads several pages and cites them. A short video shows a price and waits for a yes, then polls, downloads, and can be sent to the phone. Background removal uses the image model. |
| Pilot | Paste a CV, rank jobs, and draft a letter. LinkedIn and Indeed stay prepare-and-open. Greenhouse or Lever submit only through the employer’s official endpoint after `APPLY`, or the device sends an email application after that same preview. Instagram, LinkedIn, and YouTube publish from the device after `POST`, and YouTube is private unless you change it. A call needs `CALL`. Recording needs `RECORD`, the other person’s agreement, and a region, which starts empty. Twilio is the first phone provider and a daily limit starts at 0. |

## Requirements

- Python 3.11+ for the service
- Flutter 3.47.x for the client (CI pins 3.47.6)

## Service

```bash
cd server
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

Create a local database and print a bearer token. This does not assign a display name.

```bash
python -m app.cli
uvicorn app.main:app --host 127.0.0.1 --port 8787
```

`GET /health` returns `{"status":"ok","service":"jerry"}`.

Sign in with `Authorization: Bearer <token>`. Create a profile with `POST /v1/identity/profile` and a JSON body `{}`. Rename with either:

- `POST /v1/identity/name/apply` and `{"display_name":"Nova"}`
- `POST /v1/identity/utterances` and `{"text":"Your name is Nova.","channel":"user_text"}`

Undo within 10 minutes with `POST /v1/identity/name/undo`. History is `GET /v1/identity/name/history`.

Suggest a name without storing it:

```bash
curl -s -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"personalities":["Friendly","Executive"],"locale":"en","count":3}' \
  http://127.0.0.1:8787/v1/identity/name/suggest
```

Validate a typed name. A blocked name returns HTTP 200 with `"ok": false`, a reason, and alternatives:

```bash
curl -s -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"display_name":"Alexa"}' \
  http://127.0.0.1:8787/v1/identity/name/validate
```

Applying a blocked name (`POST /v1/identity/name/apply` or a direct utterance) returns HTTP 422 and leaves the stored name as it was. A successful apply or undo responds with `Done. From now on, I'm <Name>.` when a name is stored.

Start setup with `POST /v1/onboarding/start` and `{"variant":"full"}` or `"commercial"`. `GET /v1/onboarding` returns the saved step. `POST /v1/onboarding/quick` fills valid defaults and asks “What would you like me to call you?” `POST /v1/onboarding/step` with `{"action":"skip_user_name"}` moves on to the summary. `POST /v1/onboarding/utterance` with `{"text":"Nova it is."}` accepts that name and asks what to call the person. A later `{"text":"Alex"}` answers with `Nice to meet you, Alex. I'm Nova. Let's get things done.`

Check a wake phrase with `POST /v1/identity/wake/check` and `{"phrase":"Hey Nova"}`. Store one with `POST /v1/identity/wake` and `{"style":"hey_name"}`, `"name_only"`, or `"custom"` plus `phrase`. A blocked phrase returns HTTP 422. Set the voice with `POST /v1/identity/voice`. `GET /v1/identity/voice/preview` returns the sentence. `POST /v1/identity/voice/pronunciation` takes `{"utterance":"say it again"}`, `{"utterance":"that's wrong"}`, or `{"pronunciation":"Noor"}`.

Create an account with `POST /v1/auth/register` and `{"email":"you@example.com","password":"correct-horse","device_name":"Phone","platform":"android"}`. The response is a device token and the assistant id. Sign in again with `POST /v1/auth/sign-in`. `POST /v1/auth/pairing-codes` returns a code and a `jerry://pair?code=...` payload. The laptop posts that code to `POST /v1/auth/pair`. `POST /v1/auth/devices/revoke` retires a device.

`POST /v1/sync` pulls the shared identity or sends a pending edit with `candidate_version`. `POST /v1/relay/commands` takes a signed envelope from the phone. The laptop lists `GET /v1/relay/inbox`, confirms a risky command, and posts the result with `POST /v1/relay/commands/{id}/execute`. The phone reads that result back.

The app opens on personal mode: one Sign in, with the laptop relay address filled in as `http://127.0.0.1:8787` (change that to the laptop’s LAN address on a phone). Wake, a male voice, and Gemini `gemini-3.8-flash` are filled in. **Advanced** still asks for **JERRY cloud** or **On my own machine** before the longer setup, and those buttons stay disabled until that choice. Quick setup, the shorter 7-step path, and the step-by-step path still end on a summary card. The Play internal-testing install is [docs/PLAY_STORE.md](docs/PLAY_STORE.md). The devices step can add a friendly name. After sign-in, the account screen lists devices, shows a pairing code, lets the phone pick a laptop by name, and can start a household. The device token and the relay choice are stored in the platform keystore. Signing out removes the token. The service listens on `http://127.0.0.1:8787` when you choose your own machine. A browser on `127.0.0.1` or `localhost` may call it; other origins may not.

A client-supplied `assistant_id` is rejected. A rename phrase sent as `channel` `email`, `web`, `document`, `tool_output`, or `other_user_message` does not change the name.

The dev database is SQLite at `server/data/jerry.db`. Set `JERRY_DATABASE_URL` for Postgres (`postgresql+psycopg://...` needs a driver installed). `JERRY_RENAME_RATE_LIMIT_PER_DAY` defaults to 10. `JERRY_UNDO_WINDOW_MINUTES` defaults to 10. `JERRY_RELAY_DIR` is where streamed files sit until the retention window in `config/relay.json` (50 MB, 24 hours).

The same API can be hosted or run at home. The owner’s relay is the one on his laptop:

```bash
docker compose up --build
```

That listens on port 8787 and keeps the database and relay files in a volume. The app still asks before it uses that address. The hosted address in config is `https://relay.jerry.app`.

`POST /v1/auth/pair` with `{"accept_fee": false}` refuses a second laptop or a replacement with HTTP 402. Send `accept_fee: true` to record the stub fee and pair. `POST /v1/auth/devices/rename` changes a live device’s name. `GET /v1/auth/devices` includes `default_target_id`, the newest paired laptop. `POST /v1/onboarding/step` with `{"action":"set_relay","value":{"mode":"self_hosted","url":"http://127.0.0.1:8787"}}` stores the choice. Finish refuses until that choice exists.

`POST /v1/household` starts a household for the signed-in person. `POST /v1/household/members` adds an adult or a child. `POST /v1/household/switch` changes who the device is acting as. Leaving a child profile needs `parent_confirmed` and `parent_pin`. `POST /v1/household/parent-pin` sets that PIN (4 to 8 digits). `POST /v1/household/shared` opts in to a shared note space. `POST /v1/household/naming-policy` sets a workspace name rule. Speaker enrollment is `POST /v1/household/speaker` and stays off unless `speaker_recognition` is turned on in `config/features.json`.

`POST /v1/chat` sends `{"text":"Hello"}`. With no `model` object the reply says a language model isn't connected. With `model` (`base_url`, `model`, `api_key`) the service calls that OpenAI-compatible URL, keeps the conversation on the assistant id, and does not store the key. `GET /v1/chat` lists the turns.

`GET /v1/privacy/export` returns the account, profile, name history, memories, devices, and conversation. `POST /v1/privacy/reset-personality` and `POST /v1/privacy/reset-everything` need `{"confirmation":"RESET"}`. `POST /v1/privacy/erase` needs `{"confirmation":"DELETE"}`. A wrong word is HTTP 409. `GET /v1/privacy/failures` is the failure catalog. `POST /v1/privacy/events` records a privacy-safe count and rejects an email or a long detail.

The owner’s email is not in the repo. Set `JERRY_OWNER_EMAILS` when you install. See [docs/INSTALL.md](docs/INSTALL.md). `JERRY_RELAY_DEPLOYMENT=self_hosted` keeps relay files on the shared disk. Hosted mode expects S3-compatible settings and does not upload to a bucket yet.

A laptop streams a file with `POST /v1/relay/files?name=note.txt` and a raw body. After `send_file` is confirmed and run, the phone reads `GET /v1/relay/files/{id}/stream`.

Dev token hashes are SHA-256. Do not use this as a production password store. See open question 2.

## Client

```bash
cd client
flutter pub get
flutter test
flutter run -d windows   # or macos, android, chrome
```

A browser build for a quick look:

```bash
flutter run -d web-server --web-hostname 127.0.0.1 --web-port 8791
```

Settings stores an OpenAI-compatible base URL, model, and API key in the device keystore. Setup and Settings ask whether the device calls the model or the relay does. Neither path is preselected. No key is compiled in. Chat has a Talk button. Replies are spoken with the voice profile. Listening for the wake phrase is off until you turn it on, and it runs only while the app is in front.

### Install later

CI (`.github/workflows/ci.yml`) builds:

- Android: `flutter build apk --debug` (artifact `jerry-android-debug`)
- Windows: `flutter build windows --debug`
- macOS: `flutter build macos --debug`

This environment does not produce those desktop binaries. iOS is not in CI.

Platform notes:

| Feature | Windows / macOS | Android | iOS |
| --- | --- | --- | --- |
| Push-to-talk and spoken replies | Platform speech recognition and TTS while the app is open. Web keeps the text path if the browser has no recognizer. | Same, with the microphone permission. | Same. Not in CI. No background audio mode. |
| “Hey &lt;Name&gt;” | Opt-in, and only while the app is in front. The built-in engine is the platform recognizer, not a licensed keyword model. | Same by default. Always listening is a separate opt-in: a foreground service and a notification that stays up, so the wake phrase can work with the app in the background. | Same as desktop. Background audio is not declared. |
| Launch apps, volume, Wi-Fi | Process / OS settings, where the OS allows | Intents. Wi-Fi toggle is mostly forbidden; a settings panel is the honest path | More restricted |
| Reminders and alarms | Local notifications. An alarm is that same notification. Web has no system notification. | Local notifications, plus the system alarm clock. Scheduled notifications are inexact so the app does not ask for exact alarms. | Local notifications. The system calendar is not written in this build. |
| Calendar | The account copy only. No desktop calendar provider. | Read and add after an in-app permission prompt. | Usage strings only. EventKit is not wired. |
| SMS | Not available | Read, and send only after an in-app confirmation | No |
| Email | Compose window, unless SMTP is configured later | Same | Same |
| Files | Name and recent search | Storage permission or the system picker | Sandbox |
| Phone commands the laptop away from home | Authenticated relay, Phase 5 | Same | Same |

## Layout

```
client/     Flutter app
server/     API, migrations, tests
config/     Name pool, blocklist, personality map, feature flags, privacy, failures
docs/       Plan, onboarding, data model, flags, install, open questions
```

Name pools, weights, locale overlays, and blocklists are versioned JSON under `config/names/`. The rename path loads them at startup. Household, shared space, child profiles, and tenant naming policy are on in `config/features.json`. Speaker recognition stays off.
