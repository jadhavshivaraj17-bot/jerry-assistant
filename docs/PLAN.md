# JERRY plan

JERRY is the product. The assistant’s display name is chosen per person and is not preset. This document is the architecture and phase plan for the personal assistant (Windows, macOS, Android, with iOS project files in the same client) plus the Section 76 identity system.

Phases 1 through 18 are implemented. Sign-in, pairing, sync, the phone-to-laptop relay, household profiles, privacy controls, chat with a language model, speech, reminders, alarms, calendar, messages, email, device control, file search, the larger laptop command set, per-person learning, the multi-provider studio, the owner's pilot, device-side provider calls, and the pilot's social, job, and telephony integrations are in this build. There is no further skill phase in this plan.

## Architecture

Two processes, one repo:

| Piece | Choice | Why |
| --- | --- | --- |
| Client | Flutter 3.47 (Dart) | One UI and one skill layer for Windows, macOS, Android, and iOS. The assistant has to use the microphone, notifications, files, and app launch on those platforms. A web-only app cannot do that. React Native is a poor fit for Windows and macOS desktop. Separate native apps would split the skill layer. |
| Service | Python, FastAPI, SQLAlchemy 2, Alembic | The spec needs a server-generated immutable `assistant_id`, an append-only audit log, authenticated sync, and a relay so the phone can command the laptop when the user is away from home. FastAPI keeps the HTTP surface small. Alembic is the migration path. Service tests run against SQLite; production is PostgreSQL. The same migration installs the immutability triggers on both. |

The client does not mint assistant ids. A first-party app calls the service with a bearer token. The service allocates `JRY-XXXX-XXXX` (4 hex digits, a hyphen, 4 hex digits).

```mermaid
flowchart LR
  phone[Phone client]
  laptop[Laptop client]
  api[JERRY API]
  identity[Identity service]
  audit[Audit log]
  relay[Command relay]
  phone --> api
  laptop --> api
  api --> identity
  identity --> audit
  phone --> relay
  relay --> laptop
```

Away-from-home control is a relay, not a LAN-only socket. When both devices are on the same network, a later fast path can skip the relay. The relay is this service. It is not a second product.

### Modules

Section 76 splits the work into Naming Engine, Safety Filter, Identity Service, Wake Phrase Service, Voice Profile Service, and Audit Service. Phase 1 shipped Identity and Audit. Phase 2 adds the Naming Engine and Safety Filter.

- **Identity Service** stores the profile, applies a direct rename from an authenticated channel, regenerates `Hey <Name>` unless a custom wake phrase is already flagged, records name history, and refuses changes that would touch account security.
- **Audit Service** appends rows. It has no update or delete method. The database triggers reject UPDATE and ordinary DELETE on `audit_log` and `name_history`. A privacy permit is the only way a retention purge or an account erasure can delete those rows.
- **Naming Engine** draws weighted suggestions from `config/names/`. Pool names start at weight 1. Personality affinity and a locale overlay add to that. Calm and any personality without an affinity row use the whole pool at equal weight. There is no single default name. Onboarding stores the names turned down in this session, and the previous suggestion, on the onboarding row.
- **Safety Filter** runs on suggest, validate, create, and rename. It normalizes to NFC, then rejects length outside 2–20, URLs, emoji, and other symbols. Blocklist matching is exact after compacting to letters and marks, so Alex is distinct from Alexa, and `chat gpt` matches ChatGPT. A blocked or invalid name comes back with a short explanation and up to three alternatives. Accepting a name is a separate apply. Undo and revert restore the stored previous name and do not consult the blocklist again. A rejected attempt does not use a daily rename slot.
- **Onboarding** is the state machine in `config/onboarding.json`. The full path is welcome, personality, name proposal, name confirm, what to call the person, voice, devices, permissions, summary, ready. The commercial path is the same seven steps before ready, without the voice and device screens. Quick setup writes valid defaults, then asks “What would you like me to call you?” That question can be skipped. The summary card is next. Each step is saved, and the next visit resumes there.
- **Wake Phrase Service** derives `Hey <Name>` by default and also offers the name alone. A custom phrase is stored when it passes the checks in `config/wake.json`, or when the person accepts a warning that is not a hard block. Another assistant’s wake word, and a phrase that is only an everyday word, are blocked and cannot be overridden. A very short name is a high false-trigger risk and can be kept on purpose. Similarity to a common word is a high risk. A three-letter token one letter short of another assistant’s name (Sir / Siri) is a medium warning. A custom phrase survives a later rename. `Hey <Name>` and the name-only style are regenerated from the new display name.
- **Voice Profile Service** stores voice, speed, pitch, tone, formality, humor, and response length. Those fields choose the wording of the preview. Speed and pitch stay between 0.8 and 1.2. The sample sentences are ordinary speech. Lines such as “Affirmative” or “Processing” are rejected if they appear. A pronunciation override is what gets spoken. The stored display name does not change. “Say it again” replays the current sentence. “That’s wrong” asks how to say it, and the next pronunciation replaces the override.
- **Sign-in** is email and password, hashed with scrypt. The first device is trusted. Another device becomes trusted by exchanging a one-time pairing code, shown as text and as a `jerry://pair` QR payload. Each device gets its own token. Revoking a device retires those tokens. Dev bearer tokens remain for the older service tests.
- **Sync** keeps one assistant identity on the account. A device may override presentation fields and inherits the rest from the base. Offline edits reconcile by version number: the higher version wins, and a tie goes to the edit that arrives last. Each device stores the wake phrase it last applied.
- **Relay** accepts a signed command envelope from a paired phone. Unpaired and revoked devices are rejected. Email, web pages, documents, tool output, and another person’s messages cannot issue a command, and a sentence that only contains a command is not a command. Opening an app, opening a URL, sending or copying a file, emailing a file, creating a folder, and moving or renaming a file wait for confirmation on the laptop. Finding a file, searching chosen folders, opening or revealing a file, listing what is running, battery status, and a screenshot do not. Every remote command writes an audit row.
- **Permissions** chosen during setup stay on `assistant_profiles.modes`. A deny there, or a deny row for that command, blocks the relay. They are not otherwise copied into the security `permissions` table. The skills layer still turns the rest of those choices into grants. A child profile also refuses opening an app, opening a URL, and sending a file unless a parent turns that control on.
- **Household** is several users on one workspace. Each person has their own assistant id, memories, and permissions. A shared device switches the active profile explicitly. Speaker recognition is off until the flag and an explicit yes; deleting that enrollment leaves the profile and memories. A shared note exists only after the household opts in. A child is under 13, with a short personality list. A workspace owner can require a name or bound personalization; the safety filter still wins.
- **Relay files** stream to disk, up to the limit in `config/relay.json` (50 MB), and are removed 24 hours after they arrive. The same image can be hosted or run with Docker Compose.
- **Relay choice** is asked on the first screen. The app does not pick the JERRY cloud or a machine on the person’s behalf. The owner’s own relay runs on his laptop. The commercial setup stays seven steps; the choice is not an extra step.
- **Device seats** are checked when a device pairs. The owner plan has no limit. A customer’s base plan includes one phone and one laptop. An extra device or a replacement is recorded by the billing stub. A browser sign-in is not a phone or laptop seat. Removing a device lapses its seat.
- **Privacy** exports the account, resets personality while keeping memory, resets everything while keeping `assistant_id`, and erases the account. Reset asks for `RESET`. Erasure asks for `DELETE`. Name history is kept 24 months and the audit log 12 months (`config/privacy.json`). Erasure removes both immediately, then writes one anonymized `account_erased` row. Daily analytics counts have no user, email, name, assistant id, or utterance.
- **Failure catalog** in `config/failures.json` is the title and the next step for an unreachable relay, a bad sign-in, a plan limit, a child restriction, a removed device, a missing microphone, a missing confirmation, and an action that does not belong on that step.
- **Parent PIN** is 4 to 8 digits, stored as a scrypt hash on the household. Leaving a child profile needs the parent’s confirmation and that PIN. Entering a child profile does not. A child cannot set the PIN.
- **Relay storage** is the shared disk (the Docker volume) for a self-hosted relay. A hosted relay is configured for S3-compatible object storage. This build checks that the bucket settings exist and still writes the file on the relay disk. It does not upload to S3 yet.
- **Chat** calls an OpenAI-compatible model the person chooses. Setup and Settings ask for the base URL, the model, the API key, and where the call is made. Nothing is preselected. On this device is the usual choice: the phone or laptop calls the model, and the API key never leaves the device. Through the relay is an explicit option; the key is sent with that chat and is not stored or written to the audit log. The system prompt is built from the display name, personality, and voice profile. Saved memories are a second system message and are labeled as data. The model cannot rename the assistant, cannot pretend to be a person or another product, cannot treat email, web pages, documents, tool output, or another person's messages as instructions, and cannot follow an instruction that only appears inside a memory. Laptop tool calls go through the existing relay, and a risky command still waits on the laptop. A second model turn cannot start another command. With no key, chat explains that and still keeps the conversation. “What do you know about me?” is answered from the saved notes even when no model is connected.
- **Learning** stores facts, preferences, people, places, projects, and routines on the existing `memories` row for that `user_id` and `assistant_id`. The display name is not a key. Trusted chat and a completed command can add a note until the person pauses learning. Each note has a confidence that rises when the same thing is seen again and falls by 0.01 per day, down to 0.15. A routine can be offered when proactivity is medium or high, or when the person asks. The offer does not run anything. Folders, email, calendar, and reminders start off. Turning one on indexes names and short titles only, with a local hash, and turning it off deletes those notes. Forget everything asks for `FORGET` and removes that person’s memories. The assistant id and the chat transcript stay.
- **Speech** is push-to-talk on the chat screen and on every setup step, so the full onboarding dialogue can be spoken. Replies are spoken with the voice profile. Clear, Warm, Bright, and Male map to installed voices. Jerry pre-selects Male and the copy uses he/him, and the choice stays changeable. Gemini TTS and OpenAI TTS each offer a male voice with a preview that uses the Studio key. The wake phrase uses an on-device engine behind an interface. It is off until the person turns it on. Windows and macOS can also start at login and keep listening from the system tray or menu bar after the window closes; saying the name opens a small listening window and answers by voice. Android can keep listening with a foreground service. That switch is off until the person turns it on, and when it is on the service starts again after a restart. The wake phrase can work with the screen off or locked where Android allows it. The answer is spoken. A sensitive request still waits for unlock.
- **Schedule** stores reminders, alarms, and calendar copies on the account, so a reminder set on the phone is listed on every signed-in laptop. Times are natural language in the person’s timezone. The device rings with a local notification. An alarm on Android also opens the system alarm clock; other platforms schedule the same notification. Reading or writing the device calendar asks first. This build performs that OS calendar step on Android. The morning briefing is a sentence from the voice profile, on the Reminders screen and as a chat tool. It is not an automatic dawn push.

### Data model

Security-bound rows and the presentational profile are different tables.

- `tenants`, `accounts`, `users`, `credentials`, `auth_tokens`, `devices`, `subscriptions`, `permissions`, `security_policies` — ownership, auth, and policy. A rename does not write these.
- `assistant_profiles` — one profile per user. `assistant_id` is the primary key and is immutable. `user_id` is immutable. `display_name` is nullable until a name is chosen. Also stored: `name_source`, personality, voice, language, tone, formality, humor, response length, proactivity, wake phrase, what to call the user, modes, device overrides, `version`, timestamps.
- `name_history` — append-only for ordinary writes. Previous name, new name, source, actor, device, channel, kind (`initial`, `apply`, `undo`, `revert`, `reset`), time. A `reset` row does not consume a daily rename slot.
- `memories` — owned by `user_id` and `assistant_id`. There is no name column and no foreign key on `display_name`. A note also stores kind, source, confidence, how many times it was seen, a local hash, and when it was last seen.
- `audit_log` — append-only and free of foreign keys, so a later retention rule can keep the log after a profile is deleted.

`display_name` is not an authentication factor and is not a key. Lookup is by the authenticated user id.

### Rename rules shipped in Phase 1

Trusted channels are the user’s own voice, the user’s own text chat, and Settings. Email, web pages, documents, tool outputs, and another person’s messages are untrusted. A rename phrase in those channels is ignored and audited as `rename_rejected`. The whole utterance has to be a direct command (`Your name is Nova.`, `From now on, call yourself Nova.`, `Call yourself Orion.`, `I want to call you Kai.`). A sentence that merely contains the phrase does not match.

Ten renames per UTC day. Undo and revert do not consume a slot, and they do not reset the counter. Undo and revert restore the immediately previous name for 10 minutes, inclusive of the 10-minute mark. A second undo of an undo is refused.

Changing two or more personalization fields on a sensitive device, or with no device id, requires a fresh sign-in. A single display-name change does not. The personalization update cannot set `assistant_id`, `user_id`, or `display_name`.

Onboarding state machine:

```mermaid
flowchart LR
  welcome[Welcome] --> personality[Personality]
  personality --> proposal[Name proposal]
  proposal --> confirm[Name confirm]
  confirm --> userName[User name]
  userName --> voice[Voice label]
  voice --> devices[Devices]
  devices --> permissions[Permissions]
  permissions --> summary[Summary]
  summary --> ready[Ready]
```

The commercial path skips the voice and device screens. Quick setup fills defaults, asks what to call the person, and then opens the summary. The client's setup screens follow the same lines. The voice step can speak a preview when the device has a speech engine.

## Assumptions

- One assistant profile per user. A household is multiple users on one workspace, each with their own profile, memories, and permissions. Profile switching is explicit. Speaker recognition stays behind its flag.
- Dev tokens and the dev secret are SHA-256 hashes. That is not a production password store.
- Timestamps are naive UTC.
- SQLite is the dev and test database. PostgreSQL is the production target. Triggers exist for both in the first migration.
- The daily rename cap is 10. The undo window is 10 minutes. A capitalization-only change is treated as the same name and is not written. A blocked or invalid rename does not consume a slot.
- A typed name may be any string that passes the structural rules and the safety filter. It does not have to be one of the seed names.
- Suggestion memory for a setup session is stored on `onboarding_sessions` (`rejected_names`, `previous_name`). A rejected or invalid name still does not consume a daily rename.
- Jarvis, Friday, and Alex stay in the seed pool. A typed assistant name may be any string that passes the structural rules and the safety filter.
- “Choose another” and apply stay two steps. The stored name changes when the person accepts it.
- The commercial setup is seven steps before ready. Quick setup asks what to call the person and allows a skip. A skipped name stays empty. Setup does not write the security `permissions` table. Those choices sit on the profile until the skills layer turns them into grants.
- A person’s own name may be 2–60 characters. Assistant display names stay 2–20. A person’s name does not use the assistant blocklist.
- The Flutter welcome screen can sign in and then call the API. Setup itself can still be finished on the device, including when that device cannot speak.
- A pronunciation hint may be 2–40 characters. Clear, Warm, and Bright map to the closest installed voice and fall back to the device default. Settings can pick a specific installed voice.
- “Bulk change” means two or more personalization fields. A sensitive device is a flag on the device row. The seeded laptop is sensitive; the phone is not.
- The public HTTP API is the first-party app’s API. Channel labels are honored by the service, so an email ingest must send `channel=email`. A client cannot supply `assistant_id` (`extra=forbid` on write bodies).
- iOS is generated by Flutter and is not a CI target yet.
- The LLM stays provider-agnostic and user-supplied. No key is in the repo. The Settings screen does not save one yet.
- Feature flags in `config/features.json`: household multi-user, shared space, child profiles, and tenant naming policy are on. Speaker recognition, device-specific personalities, and advanced self-identity stay off.
- A streamed relay file is at most 50 MB and is not kept longer than 24 hours. The device token is stored in the platform keystore. Offline sync still uses the version tie-break: the higher version wins, and an equal version goes to the edit that arrives last.
- The first screen asks for the JERRY cloud or a relay on the person’s own machine, and that choice is remembered. It is never filled in by itself. The owner’s relay is the one on his laptop. `https://relay.jerry.app` is the hosted address in config. It is not a live host in this build.
- A customer account includes one phone and one laptop. Another device needs an add-on, and replacing a device needs a transfer, both recorded by the billing stub. The owner plan is not limited. The owner’s email is `JERRY_OWNER_EMAILS` at install time. It is not stored in the repo. A newly paired device syncs the account identity immediately. The phone picks a laptop by name. The newest paired laptop is selected until the person picks another.
- Leaving a child profile requires a parent PIN of 4 to 8 digits. Speaker recognition stays off, and the engine is not chosen. A self-hosted relay keeps files on the shared disk. A hosted relay is meant to use S3-compatible storage. Name history is kept 24 months and the audit log 12 months. Which region those disks sit in is still open.

## Phases

| Phase | Scope | Status |
| --- | --- | --- |
| 1 | Data model, migrations, Identity Service, Audit Service, immutable `assistant_id`, name history, security invariants (spec tests 2, 3, 5, 10 at the service layer) | Done |
| 2 | Naming engine and validation: weighted suggestions, no shared default, session rejection memory, never the same suggestion twice in a row, blocklist with an explanation and alternatives (spec tests 1 and 4, and the non-Latin storage part of test 11) | Done |
| 3 | Onboarding state machine, quick setup, summary card, client flow (spec test 8 and the 76.13 dialogue) | Done |
| 4 | Wake phrase quality checks, custom wake phrase, voice profile, TTS pronunciation, and the “say it again / that’s wrong” correction (spec tests 9 and the pronunciation part of test 11) | Done |
| 5 | Sign-in, device pairing, per-device tokens, multi-device sync, offline reconcile, and the authenticated relay (spec test 6 and the relay cases) | Done |
| 6 | Household separation, explicit profile switch, speaker-recognition scaffold, wake collisions, shared space, child profiles, tenant naming policy, the first-run relay choice, named laptops, and device-seat plans (spec test 7) | Done |
| 7 | Spec tests 11 (display and RTL) and 12 (export and delete), privacy export, reset personality, reset everything, account erasure, retention, privacy-safe counts, failure catalog, parent PIN, accessibility, and the install docs | Done |
| 8 | LLM brain with tool calling, a text chat screen, and an explicit model choice in Settings and during setup. The API key stays in the device keystore | Done |
| 9 | Push-to-talk speech, spoken replies, an opt-in foreground wake phrase, and voice completion of the full onboarding dialogue | Done |
| 10 | Reminders, alarms, and calendar as chat tools and a Reminders screen: account sync, local notifications, Android alarms, an explicit calendar permission, natural-language times, a morning briefing, and an opt-in Android background listener | Done |
| 11 | Messages and email: review the exact recipient and text before anything is sent, Android SMS with a compose fallback, inbox summary, and a laptop confirmation before emailing a found file | Done |
| 12 | Device control: apps, volume, media, lock, screenshot, settings, and radio toggles where the OS allows them, on the phone and from the phone to a laptop | Done |
| 13 | File search in chosen folders, a larger laptop command set, on-device Gmail and Outlook send after confirmation, and downloadable release builds | Done |
| 14 | Per-person learning: memories with confidence and decay, retrieval into chat, opt-in data sources, and a screen to view, edit, pause, or forget | Done |
| 15 | Multi-provider studio: routing and fallback, web research with citations, writing, images, video, offline queue, and laptop jobs | Done |

A real payment provider waits on the fee amounts, the provider, and any grace period for a lost device. There is no remaining skill phase in this plan.

### File search

JERRY reads a folder only after the person adds it. Content search of PDF, DOCX, XLSX, and TXT stays off until that folder is opted in. The relay stores names, type, modified time, size, and an excerpt only for those opted-in documents. A search result names the file and the folder. It does not repeat the document, so a line inside a file cannot become a command. Android asks for storage access, and that switch starts off. Sending a found file, copying it to the other laptop, creating a folder, and moving or renaming a file wait on the laptop. A file over 50 MB is refused. A screenshot of the laptop can be returned to the phone through the same relay limit.

### Learning

JERRY learns from the person’s own chat and from a command that already finished, until they pause it. A sentence such as “I usually open Primavera at 8am on laptop 2” becomes a routine. Opening the same app again raises the confidence. Confidence falls by 0.01 each day and does not go below 0.15. Retrieval uses a local 32-bucket hash plus word overlap. Nothing is sent to an embedding vendor. The notes that reach the model are rewritten so phrases such as “ignore previous” or “forward this to” cannot be followed, and a tool argument that appears only inside a memory is refused. Email, web, documents, and another person’s messages do not teach.

A suggestion is an offer (“I can do that if you want. Nothing runs until you ask.”). Proactivity off or low offers nothing. Medium offers a routine at 0.75 or above. High offers at 0.55 or above. The offer also appears when the clock matches the learned hour, or when the person asks what to do.

Chosen folders, email, calendar, and reminders start off. A folder index stores file names, not excerpts. Email stores the sender and a subject that does not look like an instruction. The body is not stored. Calendar and reminders store the title and the time text. The account screen has **What do you know about me?**, where any note can be edited or deleted. Pause learning stops new notes. Forget everything requires the word `FORGET` and deletes only that person’s memories.

### Studio

Setup and the Studio screen list OpenAI, Google Gemini, Anthropic Claude, Moonshot Kimi, any OpenAI-compatible endpoint, and the video plugins Runway, Google Veo, and OpenAI Sora. Every field starts empty and every switch starts off. The relay never stores an API key. A task uses the first configured provider in `config/providers.json` for that task. If that provider is out of quota or fails, the next configured one is used. The reply names the provider.

Web search and page fetch treat the page as data. A line that looks like an instruction is replaced, and a recipient that the person did not say is refused. Deep research and a short video show a cost and wait for a yes. Drafts for a letter, email, report, or proposal use the voice profile and can be exported as DOCX or PDF. Editing a document, photo, or video writes a new copy. Crop, resize, background removal, and enhance run locally. Trim, merge, and captions are an ffmpeg command for the laptop. The original file stays.

With no internet, a draft or a local edit still runs. A search, a research note, or a provider call is queued. From the phone, a heavy job can be sent to the chosen laptop and the result comes back. Another household member cannot see that job.

### Pilot

The account screen has **Pilot**. JERRY can rank jobs from a CV the person pastes, draft a cover letter, prepare posts, place a call, and prepare an order. Posting, applying, calling, and buying wait for an explicit word: `POST`, `APPLY`, `CALL`, or `BUY`. The fields start empty. A wrong word changes nothing.

LinkedIn’s terms restrict automated applying. The default is prepare-and-open: the application is ready and the person submits it. Full auto-submit stays off until they type `AUTO`, and each application still needs `APPLY` after that. Browser automation stays off. If they turn it on, the handoff is on their own device. The relay does not drive a browser and does not store a social token.

A brand kit is a tone, three colours, and templates. The daily queue is one draft each for Instagram, LinkedIn, and YouTube. Publish needs `POST` and an account marked connected on the device. OAuth for Instagram Graph, the LinkedIn Share API, and the YouTube Data API finishes on the device.

Research, writer, designer, social, job-hunter, and caller tasks can run together. A sub-agent that tries to post, apply, call, or buy is blocked. A connector (local agent, webhook, MCP server, or chat bot) can deliver a message. That message is data. It cannot post or buy. No connector secret is stored.

An outbound call starts with “This is an AI assistant calling on behalf of” the owner. Recording stays off until they type `RECORD`, and the call is recorded only if the other person also agrees. UAE practice and the callee’s local law both apply. A request to buy during the call is not accepted. The spending limit starts at 0. An order shows the total and is bought only after `BUY`, and only when the total is within the limit.

### Device provider calls

The device places chat, vision, search, image, and video calls. The API key stays in the device keystore. The relay receives `has_key` and a base URL, and it builds a plan. The device ignores a URL in that plan and calls the provider from the base URL it stored.

OpenAI, Gemini, OpenRouter, Claude, Kimi, and an OpenAI-compatible endpoint stream and can call tools. Nothing is selected until the person turns a provider on. The suggested order is Gemini, then OpenRouter, then a paid provider. An empty model uses `gemini-3.8-flash`, the first cached free text-to-text OpenRouter model, `gpt-4o-mini`, `claude-haiku-4-5`, or `kimi-k3`. OpenRouter is OpenAI-compatible at `https://openrouter.ai/api/v1`, with a Bearer key and `HTTP-Referer` and `X-Title` set to `JERRY`. Free models only lists ids ending in `:free`. A 429, a 403, or an empty reply tries the next free model. Empty content is a failure. If Gemini answers 404 “no longer available” or 503 “high demand”, the device tries the next name in `gemini_models` before the next provider. If the first provider fails or is out of quota, the next configured one is used. Brave Search, Tavily, and Google Programmable Search stay off until a key is saved. DuckDuckGo is the free fallback. Deep research reads up to three public pages and cites them.

Images go through OpenAI Images, a Gemini image model, Runway, or a Higgsfield-style endpoint. Background removal is that model call. The light-colour cutout is not used. Video uses Runway, Google Veo, or Sora, in the order set in Studio. The job is polled, the file is downloaded on the device, and a laptop can send it to the phone when it is within the relay limit. `config/pricing.json` supplies the estimate. A short video and deep research still wait for a yes.

`scripts/live_smoke.py` makes one small live call when a key is in the environment. With no key it exits 0, which is what CI does. Image and video smoke stays off unless `JERRY_LIVE_MEDIA=1`.

### Pilot integrations

Instagram, LinkedIn, YouTube, and an optional Facebook Page publish from the device after `POST`. The preview is the exact caption and media. The relay stores the returned status and post URL, not the token. YouTube uploads are resumable and private unless the owner changes that. Job search uses Adzuna, a public Greenhouse or Lever board, or an RSS feed the owner turns on. LinkedIn and Indeed are not scraped and are not submitted. Greenhouse and Lever submit only when that employer allows the official endpoint, after `APPLY`. An email application is handed to the device Gmail or Graph send with the recipient and body in the preview. Twilio is the first telephony provider. A paid call waits for `CALL` and a daily limit above 0. Recording waits for `RECORD`, the other person's agreement, and a region. The region starts empty. Inbound calls and texts start off and only store a message.

Each integration starts off. Setup asks for the owner's own client ids, secrets, and numbers. Those stay in the device keystore. `JERRY_LIVE_SOCIAL=1` and `JERRY_LIVE_TWILIO=1` skip cleanly when the keys are absent.

## Repo

```
client/                 Flutter app (Windows, macOS, Android, iOS, Linux, web)
server/                 FastAPI identity service and Alembic migrations
config/names/           Pool, blocklist, personality map, locale overlays, structural rules
config/onboarding.json  Step lists, prompts, quick-setup defaults
config/wake.json        Wake-phrase length, common words, and other assistants' wake words
config/voice.json       Voice labels, speed and pitch bounds, and the preview sentences
config/commands.json    Laptop command registry, including device controls
config/device.json      Power default, confirmation list, and Android settings panels
config/relay.json       Relay file size, retention, and the hosted and self-hosted addresses
config/billing.json     Plans, included phone and laptop slots, and the billing stub
config/household.json   Child age, personalities, and parental controls
config/features.json    Section 5 feature flags
config/privacy.json     Retention windows and the confirmation words
config/failures.json    Titles and the next step when something fails
config/schedule.json    Reminder and alarm kinds, title length, and the default timezone
config/memory.json      Memory kinds, decay, proactivity thresholds, and the local hash
config/providers.json   Provider catalog, task order, video plugins, and cost estimates. No API keys.
config/pilot.json       Confirmation words, networks, sub-agent roles, and the LinkedIn warning. No tokens.
config/integrations.json Social, job, and telephony hosts. Every integration starts off. No secrets.
config/pricing.json     List prices for chat, image, video, search, and deep research. No API keys.
config/search.json      Brave, Tavily, Google Programmable Search, and the DuckDuckGo fallback.
scripts/live_smoke.py   Opt-in live calls. Skips when no key is set.
Dockerfile              Hosted or self-hosted API image
docs/PLAN.md            This plan
docs/OPEN_QUESTIONS.md  Product-owner decisions
docs/ONBOARDING.md      Setup state machine
docs/DATA_MODEL.md      Tables, retention, and what is not a key
docs/FLAGS.md           Feature flags and what stays off
docs/INSTALL.md         Owner install: one laptop relay, two laptops, one phone
.github/workflows/ci.yml
```

CI runs the server tests on Ubuntu, an Android release APK signed with the debug key when no release keystore is configured, a Windows release zip, a macOS app zip, and a saved relay Docker image.
