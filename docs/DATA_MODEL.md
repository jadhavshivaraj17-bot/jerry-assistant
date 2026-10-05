# Data model

Security-bound rows and the presentational profile are different tables. `display_name` is not a foreign key and not an authentication factor. `assistant_id` is the profile’s primary key. It is immutable. The person can see it. It is not a password.

## Account and security

| Table | What it holds |
| --- | --- |
| `tenants` | One workspace. |
| `accounts` | The subscription owner inside a tenant. |
| `users` | A person. Email is unique when set. |
| `credentials` | scrypt password hash. The seeded dev token is still SHA-256. |
| `auth_tokens` | One hash per device session. Revoke sets `revoked_at`. |
| `devices` | Name, platform, trust, role (`phone`, `laptop`, or `other`), and seat state (`active`, `lapsed`, `transferred`). A browser sign-in is `other` and is not a billed seat. |
| `subscriptions` | Plan `base`, `owner`, or the seeded `personal`. |
| `permissions` | Optional deny rows. Setup choices live on the profile until the skills layer turns them into grants. |
| `security_policies` | Account policy strings. A rename does not write this table. |
| `pairing_codes` | One-time code hash. Consumed when a device pairs. |
| `billing_events` | A stub fee. No card is charged. Amounts in config are null. |
| `device_entitlements` | An add-on seat that was granted and maybe consumed. |

## Identity

| Table | What it holds |
| --- | --- |
| `assistant_profiles` | One row per user. `assistant_id` and `user_id` do not change. Display name, personality, voice, wake phrase, pronunciation, what to call the person, modes, device overrides, and a version for sync. |
| `name_history` | Append-only for ordinary writes. Kinds: `initial`, `apply`, `undo`, `revert`, `reset`. A `reset` does not use a daily rename slot. Stamp is `changed_at`. |
| `memories` | Private to `user_id` and `assistant_id`. No name column and no `display_name`. `kind` is fact, preference, person, place, project, routine, or note. `source` is manual, conversation, command, or an approved source. `confidence` and `seen_count` rise when the same text is learned again. `embedding` is a local 32-number hash, not a vendor vector. `last_seen_at` drives decay. |
| `audit_log` | Append-only for ordinary writes. No foreign keys, so a row can outlive a profile. Stamp is `created_at`. |
| `onboarding_sessions` | The saved step, including `relay_mode` and `relay_url`. |
| `device_sync` | The version and wake phrase a device last applied. |

## Household

| Table | What it holds |
| --- | --- |
| `households` | Name, whether the shared space is on, and `pin_hash` (scrypt, 4 to 8 digits). The PIN is never copied into the audit detail. |
| `household_members` | `owner`, `adult`, or `child`. A person under 13 is a child even if someone asks for adult. One household per user. |
| `device_profiles` | Which member a shared device is acting as. The device token stays with the signed-in person. |
| `household_notes` | The opt-in shared space. Private memories stay in `memories`. |
| `speaker_enrollments` | Scaffold. The flag is off. `voiceprint_ref` is a placeholder, not audio. Delete sets `deleted_at` and clears the reference. |
| `tenant_naming_policies` | `unrestricted`, `blocklist`, `allowlist`, or `required_name`. The safety filter still runs first. |

## Relay

| Table | What it holds |
| --- | --- |
| `relay_commands` | A signed command, its status, and the result. |
| `relay_nonces` | A nonce already used by a device. |
| `device_files` | A streamed file. Content on disk, empty content column, `expires_at` 24 hours out, 50 MB max. |
| `indexed_folders` | A folder the person chose on one device. `content_search` is false until they opt in. The relay does not store the folder path. |
| `indexed_entries` | A file name, type, modified time, and size inside a chosen folder. `excerpt` is set only for PDF, DOCX, XLSX, and TXT, and only when that folder's content search is on. Search speech does not include the excerpt. |

Self-hosted files use the shared disk (`JERRY_RELAY_DIR`, the Docker volume). Hosted mode is selected with `JERRY_RELAY_DEPLOYMENT=hosted` and expects S3-compatible settings. This build does not upload to S3. See `docs/INSTALL.md`.

## Privacy

| Table | What it holds |
| --- | --- |
| `privacy_permits` | A short-lived row. Scope `erasure` allows deleting one user’s name history and audit rows. Scope `retention` allows deleting rows older than `expires_before`. The permit is removed in the same transaction. |
| `analytics_daily` | One count per event per UTC day. Columns are `day`, `event`, and `count`. There is no user, email, name, assistant id, or utterance. |
| `chat_messages` | Conversation turns for one `user_id` and `assistant_id`. Role, content, channel, and time. There is no API key column. Reset everything and account erasure delete these rows. |
| `schedule_items` | Reminders and alarms for the account. Title, natural-language time, UTC `due_at`, timezone, kind, importance, the device that created it, and a version. A phone and a laptop on the same account see the same rows. Delete removes the row. |
| `calendar_events` | A copy of an event the person added, owned by the account. The device calendar is written only after that device allows it. |
| `mail_accounts` | A connected mailbox: provider, address, optional IMAP host, and status. Status `device` means Gmail or Outlook tokens stay in the device keystore. No password and no OAuth token column. |
| `inbox_items` | Untrusted copies of email, SMS, and messaging notifications. Storing one never creates a draft. |
| `outbound_drafts` | A message waiting for confirmation, a mailto handoff, a `device_send` row for Gmail or Outlook, a cancelled draft, or a send that already matched the exact recipient and text. `device_send` becomes `sent` only after the device reports the same recipient and body. The token never reaches this table. |
| `online_requests` | An ask saved while offline. Kind and a short summary. No API key. |
| `studio_jobs` | Work for one user, often finished on a chosen laptop. Status, a cost estimate, and a result. No API key. Another person cannot read or finish it. |
| `pilot_settings` | One row per person. CV text, auto-submit (off), device browser handoff (off), spending limit in cents (0), recording opt-in (off), recording region (empty), inbound calls (off), and a daily call limit in cents (0). No token. |
| `pilot_items` | A job, application, brand kit, post, device social account, task, connector, connector message, call, or order. Owned by `user_id` and `assistant_id`. No token and no connector secret. |

Shut down and restart are not a table. They are `assistant_profiles.modes["device"]["power"]`, and that flag is false until Settings turns it on. The relay still asks on the laptop after the flag is on.

Learning pause and the source switches are `assistant_profiles.modes["learning"]`: `paused`, and `sources` for folders, email, calendar, and reminders. All four sources start false. Pause stops new notes. It does not hide the ones already saved.

Allowed events: `app_opened`, `setup_finished`, `sign_in`, `relay_chosen`, `command_failed`, `export_requested`, `reset_personality`, `reset_everything`, `erase_requested`. A value that looks like an email, or a detail longer than 40 characters, is rejected.

## Retention

| Data | How long | Erasure |
| --- | --- | --- |
| Name history | 730 days (24 months) | Deleted immediately for that user |
| Audit log | 365 days (12 months) | That user’s rows are deleted immediately. One new row is appended: `user_id` null, actor `privacy`, action `account_erased`, detail `personal data removed`. That row then follows the 12-month window. |
| Relay files | 24 hours | Not part of the account export |
| Memories, devices, tokens, credentials | Until the person deletes the account, resets everything, or forgets | Reset personality keeps memories. Reset everything deletes memories and clears the name, voice, and wake phrase. Forget everything deletes that person’s memories and keeps the assistant id and the chat transcript. |
| Reminders, alarms, calendar copies | Until the person deletes them, or deletes the account | Reset everything and account erasure delete these rows. They are included in the account export. |

UPDATE on `audit_log` and `name_history` is always rejected. DELETE is rejected unless a matching `privacy_permits` row is visible. The Audit Service still has no delete method. Only `PrivacyService` inserts a permit.

Residency (which region the disks sit in) is still open. The windows above are the GDPR and UAE PDPL storage-limitation defaults.
