# JERRY plan

JERRY is the product. The assistant’s display name is chosen per person and is not preset. This document is the architecture and phase plan for the personal assistant (Windows, macOS, Android, with iOS project files in the same client) plus the Section 76 identity system.

Phases 1 through 6 are implemented. Sign-in, pairing, sync, the phone-to-laptop relay, and household profiles are in this build. Phase 7 has not been started.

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
- **Audit Service** appends rows. It has no update or delete method. The database triggers reject UPDATE and DELETE on `audit_log` and `name_history`.
- **Naming Engine** draws weighted suggestions from `config/names/`. Pool names start at weight 1. Personality affinity and a locale overlay add to that. Calm and any personality without an affinity row use the whole pool at equal weight. There is no single default name. Onboarding stores the names turned down in this session, and the previous suggestion, on the onboarding row.
- **Safety Filter** runs on suggest, validate, create, and rename. It normalizes to NFC, then rejects length outside 2–20, URLs, emoji, and other symbols. Blocklist matching is exact after compacting to letters and marks, so Alex is distinct from Alexa, and `chat gpt` matches ChatGPT. A blocked or invalid name comes back with a short explanation and up to three alternatives. Accepting a name is a separate apply. Undo and revert restore the stored previous name and do not consult the blocklist again. A rejected attempt does not use a daily rename slot.
- **Onboarding** is the state machine in `config/onboarding.json`. The full path is welcome, personality, name proposal, name confirm, what to call the person, voice, devices, permissions, summary, ready. The commercial path is the same seven steps before ready, without the voice and device screens. Quick setup writes valid defaults, then asks “What would you like me to call you?” That question can be skipped. The summary card is next. Each step is saved, and the next visit resumes there.
- **Wake Phrase Service** derives `Hey <Name>` by default and also offers the name alone. A custom phrase is stored when it passes the checks in `config/wake.json`, or when the person accepts a warning that is not a hard block. Another assistant’s wake word, and a phrase that is only an everyday word, are blocked and cannot be overridden. A very short name is a high false-trigger risk and can be kept on purpose. Similarity to a common word is a high risk. A three-letter token one letter short of another assistant’s name (Sir / Siri) is a medium warning. A custom phrase survives a later rename. `Hey <Name>` and the name-only style are regenerated from the new display name.
- **Voice Profile Service** stores voice, speed, pitch, tone, formality, humor, and response length. Those fields choose the wording of the preview. Speed and pitch stay between 0.8 and 1.2. The sample sentences are ordinary speech. Lines such as “Affirmative” or “Processing” are rejected if they appear. A pronunciation override is what gets spoken. The stored display name does not change. “Say it again” replays the current sentence. “That’s wrong” asks how to say it, and the next pronunciation replaces the override.
- **Sign-in** is email and password, hashed with scrypt. The first device is trusted. Another device becomes trusted by exchanging a one-time pairing code, shown as text and as a `jerry://pair` QR payload. Each device gets its own token. Revoking a device retires those tokens. Dev bearer tokens remain for the older service tests.
- **Sync** keeps one assistant identity on the account. A device may override presentation fields and inherits the rest from the base. Offline edits reconcile by version number: the higher version wins, and a tie goes to the edit that arrives last. Each device stores the wake phrase it last applied.
- **Relay** accepts a signed command envelope from a paired phone. Unpaired and revoked devices are rejected. Email, web pages, documents, tool output, and another person’s messages cannot issue a command, and a sentence that only contains a command is not a command. Opening an app, opening a URL, and sending a file wait for confirmation on the laptop. Finding a file by name does not. Every remote command writes an audit row. The starter registry is `open_app`, `open_url`, `find_file`, and `send_file`.
- **Permissions** chosen during setup stay on `assistant_profiles.modes`. A deny there, or a deny row for that command, blocks the relay. They are not otherwise copied into the security `permissions` table. The skills layer still turns the rest of those choices into grants. A child profile also refuses opening an app, opening a URL, and sending a file unless a parent turns that control on.
- **Household** is several users on one workspace. Each person has their own assistant id, memories, and permissions. A shared device switches the active profile explicitly. Speaker recognition is off until the flag and an explicit yes; deleting that enrollment leaves the profile and memories. A shared note exists only after the household opts in. A child is under 13, with a short personality list. A workspace owner can require a name or bound personalization; the safety filter still wins.
- **Relay files** stream to disk, up to the limit in `config/relay.json` (50 MB), and are removed 24 hours after they arrive. The same image can be hosted or run with Docker Compose.
- **Relay choice** is asked on the first screen. The app does not pick the JERRY cloud or a machine on the person’s behalf. The owner’s own relay runs on his laptop. The commercial setup stays seven steps; the choice is not an extra step.
- **Device seats** are checked when a device pairs. The owner plan has no limit. A customer’s base plan includes one phone and one laptop. An extra device or a replacement is recorded by the billing stub. A browser sign-in is not a phone or laptop seat. Removing a device lapses its seat.
- **The LLM** is later. The Flutter shell does not call a model and does not ship an API key.

### Data model

Security-bound rows and the presentational profile are different tables.

- `tenants`, `accounts`, `users`, `credentials`, `auth_tokens`, `devices`, `subscriptions`, `permissions`, `security_policies` — ownership, auth, and policy. A rename does not write these.
- `assistant_profiles` — one profile per user. `assistant_id` is the primary key and is immutable. `user_id` is immutable. `display_name` is nullable until a name is chosen. Also stored: `name_source`, personality, voice, language, tone, formality, humor, response length, proactivity, wake phrase, what to call the user, modes, device overrides, `version`, timestamps.
- `name_history` — append-only. Previous name, new name, source, actor, device, channel, kind (`initial`, `apply`, `undo`, `revert`), time.
- `memories` — owned by `user_id` and `assistant_id`. There is no name column and no foreign key on `display_name`.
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
- A customer account includes one phone and one laptop. Another device needs an add-on, and replacing a device needs a transfer, both recorded by the billing stub. The owner plan is not limited. A newly paired device syncs the account identity immediately. The phone picks a laptop by name. The newest paired laptop is selected until the person picks another.

## Phases

| Phase | Scope | Status |
| --- | --- | --- |
| 1 | Data model, migrations, Identity Service, Audit Service, immutable `assistant_id`, name history, security invariants (spec tests 2, 3, 5, 10 at the service layer) | Done |
| 2 | Naming engine and validation: weighted suggestions, no shared default, session rejection memory, never the same suggestion twice in a row, blocklist with an explanation and alternatives (spec tests 1 and 4, and the non-Latin storage part of test 11) | Done |
| 3 | Onboarding state machine, quick setup, summary card, client flow (spec test 8 and the 76.13 dialogue) | Done |
| 4 | Wake phrase quality checks, custom wake phrase, voice profile, TTS pronunciation, and the “say it again / that’s wrong” correction (spec tests 9 and the pronunciation part of test 11) | Done |
| 5 | Sign-in, device pairing, per-device tokens, multi-device sync, offline reconcile, and the authenticated relay (spec test 6 and the relay cases) | Done |
| 6 | Household separation, explicit profile switch, speaker-recognition scaffold, wake collisions, shared space, child profiles, tenant naming policy, the first-run relay choice, named laptops, and device-seat plans (spec test 7) | Done |
| 7 | Remaining spec tests, privacy export/delete, retention, and docs hardening. A real payment provider waits on the fee amounts, the provider, and any grace period for a lost device. | Not started |

After the identity phases, the assistant skills (voice in and out, tool-calling LLM, apps and device control, reminders, messages with a confirmation step, file search) sit on this profile and on the relay. They are not part of Phase 2.

## Repo

```
client/                 Flutter app (Windows, macOS, Android, iOS, Linux, web)
server/                 FastAPI identity service and Alembic migrations
config/names/           Pool, blocklist, personality map, locale overlays, structural rules
config/onboarding.json  Step lists, prompts, quick-setup defaults
config/wake.json        Wake-phrase length, common words, and other assistants' wake words
config/voice.json       Voice labels, speed and pitch bounds, and the preview sentences
config/commands.json    Starter laptop command registry
config/relay.json       Relay file size, retention, and the hosted and self-hosted addresses
config/billing.json     Plans, included phone and laptop slots, and the billing stub
config/household.json   Child age, personalities, and parental controls
config/features.json    Section 5 feature flags
Dockerfile              Hosted or self-hosted API image
docs/PLAN.md            This plan
docs/OPEN_QUESTIONS.md  Product-owner decisions
.github/workflows/ci.yml
```

CI runs the server tests on Ubuntu, a debug Android APK, a Windows desktop build, and a macOS desktop build.
