# Open questions

These are product decisions. The assumptions in `docs/PLAN.md` are what the current build uses until you say otherwise.

Still open: 3 (rename cap), 4 (bulk change), 7 (model hosting), 8 (which region), 13 (`assistant_id` in the UI), 15 (iOS release), 19 (offline first run), 20 (LAN when the relay is down), 21 (locale name review), 35 (speaker engine), 37 (fees and provider), 38 (grace period for a lost device), 44 (a later embedding model), 45 (whether forget also clears chat), 46 (whether a paid search API replaces the free fallback as the default), 49 (which extra official job boards to add later), 50 (the legal review before recording, and which voice model speaks), 51 (spending-limit currency and who can raise it), 53 (connector secrets on the device). Item 8 is decided for retention periods. Items 47, 48, and 52 are decided. Everything else through 43 is decided.

1. **Who runs the relay?** Decided: the installer and the first screen always ask. The person chooses the JERRY cloud or a relay on their own machine. The app does not assume either one. Your own account uses the relay on your laptop. The hosted option stays available for everyone else. The hosted address in `config/relay.json` is `https://relay.jerry.app`. The same Docker image is what a hosted deploy and a laptop deploy run.

2. **How does a person sign in?** Decided: email and password. Passwords are stored with scrypt. The seeded dev bearer token is still a random token hash, not a password. Magic link and SSO are later. A second device joins with a one-time pairing code, not with the password alone.

3. **Is 10 renames per UTC day, and a 10-minute undo, the right policy?** Undo does not consume a slot and does not reset the counter. A capitalization-only change is ignored. Should fixing “nova” to “Nova” count as a rename?

4. **What is a bulk change that needs a fresh sign-in?** Phase 1 treats two or more personalization fields on a sensitive device as bulk. A single rename does not. Should every rename on the laptop require re-auth?

5. **Wake word engine.** Decided: an on-device engine behind an interface, off until the person opts in. The built-in engine uses the platform speech recognizer. It is not a licensed keyword model. Setup asks, and every background switch starts off. On Windows and macOS, Start when I sign in and Keep listening when the window is closed are separate. The second one leaves a system-tray or menu-bar icon, and saying the name opens a small listening window and answers by voice. On Android, Always listening is a foreground service with a notification. When it is on, it starts again after a restart, and the wake phrase can work with the screen off or locked where Android allows it. The answer is spoken. A post, purchase, call, or other confirmation waits until the phone is unlocked. A licensed spotter can replace the engine later without changing chat or setup.

6. **Which laptop commands need a second confirmation on the laptop?** Decided: opening an app, opening a URL, sending a file, copying a file to the other laptop, emailing a file, creating a folder, moving a file, renaming a file, closing an app, and locking the screen stop and ask on the laptop. Shut down and restart also ask, and they stay off until Settings turns them on. Finding a file, searching chosen folders, opening or revealing a file, what is running, battery status, switching apps, volume, mute, brightness, media, a screenshot (including one returned to the phone), settings pages, and Wi-Fi or Bluetooth do not ask again.

7. **Model hosting.** Bring-your-own OpenAI-compatible key only, or a JERRY-hosted model as well? The key will live in the device keystore either way. Nothing is hard-coded.

8. **Data residency.** Retention is decided: name history is kept 24 months and the audit log 12 months (`config/privacy.json`), under GDPR storage limitation and the UAE PDPL rule that personal data is kept only as long as it is needed. Account erasure deletes both immediately. Still open: one region, or separate EU and UAE clusters.

9. **Household identification.** Decided: a shared device switches profiles explicitly. Speaker recognition is scaffolded and off. Turning it on requires an explicit yes, and deleting the enrollment does not delete the profile or its memories.

10. **Tenant naming policy.** Decided: the owner can set unrestricted, an extra blocklist, an allow list, or one required name. The safety filter still runs, so a workspace cannot require a blocked name. Tone and the other personalization fields stay personal inside any bounds the owner sets. With no policy row, names stay unrestricted apart from the safety filter.

11. **Child profiles.** Decided for now: under 13 is a child. Calm, Friendly, Minimal, and Professional are allowed. Humorous, Highly proactive, and Energetic are not, even if a parent asks. A child cannot rename, change the wake phrase, open or close an app, open a URL, send or email a file, copy a file, create a folder, move or rename a file, open or reveal a file, list what is running, report the battery, or return a screenshot unless a parent turns that control on. Finding a file by name and searching chosen folders stay allowed. The safety filter still applies.

12. **Seed-pool names that are trademark-adjacent.** Decided: Jarvis, Friday, and Alex stay in the seed pool because you listed them there. Alexa, Siri, Cortana, Bixby, Google, ChatGPT, Claude, Gemini, and Copilot stay blocked.

13. **Is `assistant_id` public?** It is an identifier, not a secret and not a password. Confirm it may appear in the client UI and in support logs.

14. **SMS.** Decided: Android sends with `SmsManager` only after the in-app confirmation and only when SMS permission is granted. Otherwise it opens the system SMS app with the recipient and the text filled in. JERRY is not a default SMS app. A connected Gmail or Outlook account sends through that provider on the device after the same confirmation. Email without a connected mailbox opens a compose window. Passwords and OAuth tokens are not stored on the server.

15. **iOS.** The Flutter project includes it. CI does not build it. Is iOS in the first installable release or explicitly later?

16. **Billing.** A plan is enforced at pairing. The owner plan is unlimited. A customer’s base plan includes one phone and one laptop. An extra device and a replacement are recorded by a billing stub and are not charged yet. See 37 and 38 for the amounts, the provider, and a grace period.

17. **Custom wake phrase vs `Hey <Name>`.** Decided: a custom phrase survives a rename. `Hey <Name>` and the name alone are regenerated from the new display name. A blocked phrase (another assistant, or an everyday word by itself) cannot be kept. A short name can be kept after the warning.

18. **Names outside the seed pool.** Decided: the list stays open. Any typed assistant name that passes the structural rules and the safety filter is allowed.

19. **Offline first run.** `assistant_id` is server-generated, so the first profile needs the service. If the phone is offline, do we block setup, or queue it and refuse renames until the id exists?

20. **Direct messages from the phone to the laptop while the relay is down.** Is “try the LAN, then the relay” acceptable, or must every command go through the relay so the audit log stays complete?

21. **Locale overlay review.** `config/names/locales.json` adds a few Arabic, Hindi, Tamil, and Kannada suggestions with a weight bonus. A native speaker should review that list before a public launch. Should any of those names be removed or replaced?

22. **Do rejected names spend a daily rename?** Decided: a blocked or structurally invalid attempt does not count toward the 10 applies per UTC day.

23. **When does “choose another” stick?** Decided: suggesting another name and applying a name stay two steps. The stored name changes only on accept.

24. **The person’s own name.** Decided: up to 60 characters. The other structural rules stay (NFC, letters, marks, spaces, apostrophes, hyphens, no emoji or URLs). Assistant display names stay 2–20. A person’s name does not run the assistant blocklist, so a person named Siri can use that.

25. **Quick setup and “what I’ll call you”.** Decided: quick setup still asks “What would you like me to call you?” before the summary. The question can be skipped, and then that field stays empty on the summary.

26. **Where permission choices live.** Decided: they stay on the profile (`modes.permissions`) until the skills and permissions layer is built. That layer is what turns the choices into real grants. They are not written to the security `permissions` table in the meantime.

27. **The setup screens and the API.** Decided: wait for a real sign-in. That sign-in is its own slice, and it has to land before the client goes live. The setup screens stay on the device until then. Do not add a token field as a stand-in.

28. **Pronunciation length.** Decided: a phonetic hint may be 2–40 characters. The other structural rules stay. The stored display name is still 2–20.

29. **Voice labels and the system voice.** Decided: Clear, Warm, Bright, and Male map to the best-matching installed voice on that platform, and fall back to the device default when nothing matches. Settings can pick a specific installed voice instead. When the chosen name is Jerry, setup still asks and pre-selects Male. Gemini TTS (Charon, Fenrir, Orus) and OpenAI TTS (Onyx, Echo, Ash) each have a male voice with a preview. The preview does nothing until that provider's key is in Studio. For this owner, onboarding copy that refers to Jerry uses he/him. The voice stays changeable in Settings.

30. **A device with no speech engine.** Decided: the written sentence is enough. Setup can finish without audio.

31. **Where does the device token live?** Decided: the signed-in session, including the device token, is stored with `flutter_secure_storage` (the platform keystore, or the browser’s secure storage on web). Signing out deletes it.

32. **How large a file can the laptop send?** Decided: 50 MB, streamed through the relay, and deleted at 24 hours. Both numbers live in `config/relay.json`.

33. **Two devices edit the same fields offline.** Decided: the higher version wins. If both claim the same version, the edit that syncs last wins and the version moves one step ahead.

34. **Leaving a child profile.** Decided: a parent PIN of 4 to 8 digits is required, in addition to the parent confirming the switch. The PIN is stored as a scrypt hash and is not written to the audit log. Entering a child profile does not ask for it. A child cannot set it.

35. **Speaker recognition engine.** Decided for now: the `speaker_recognition` flag stays off. The row stores a placeholder reference, not audio and not a model. Which on-device engine should run when you turn the flag on is still open.

36. **Relay file disk.** Decided: a self-hosted relay uses the shared disk (the Docker volume). A hosted relay uses S3-compatible object storage. This build refuses hosted uploads until `JERRY_S3_ENDPOINT`, `JERRY_S3_BUCKET`, `JERRY_S3_ACCESS_KEY`, and `JERRY_S3_SECRET_KEY` are set, and it still writes the bytes on the relay disk after that check. An S3 upload client is not wired yet. The owner’s laptop uses the shared disk, so that gap does not block the install.

37. **Device fees and the payment provider.** The extra-device fee and the device-transfer fee have no amounts yet (`addon_fee_cents` and `transfer_fee_cents` are null). No card is charged. Which provider should collect them, and what should each fee be?

38. **A lost or broken device.** Replacing a phone or a laptop lapses the old seat and asks for a transfer fee before the new device can pair. Should a lost or broken device have a grace period where the replacement is free?

39. **Where the model is called.** Decided: by default the device calls the model, and the API key never leaves the device. Through the relay remains an option the person picks in setup or Settings. Setup asks; neither path is preselected. The relay still does not store the key.

40. **Do reminders sync?** Decided: yes. A reminder or alarm belongs to the account, so a reminder set on the phone is listed on every signed-in laptop. Each device schedules its own local notification from that shared row. This replaces the earlier plan that a reminder stayed on one device unless the person asked to sync it.

41. **Device calendar.** Decided: reading and adding events ask on that device first. The account stores a copy either way, so other devices can see the title and time. Android writes the system calendar. macOS uses EventKit after the same permission. iOS EventKit is later. Windows, Linux, and web keep the account copy. Android alarms stay inexact.

42. **When is the morning briefing spoken?** Decided: it stays off until the person chooses. Setup and Settings ask, and neither “don’t speak it” nor a time is selected for them. A chosen time schedules the briefing on that device. Chat can still ask for it at any time.

43. **Mailbox secrets.** Decided: the device finishes the OAuth exchange. Gmail and Outlook are public clients with PKCE. Setup and Settings ask for the client id, and the field starts empty. Access and refresh tokens stay in the device keystore. The relay stores the mailbox address and a `device` status. It never stores a token, a client secret, or an authorize URL. IMAP metadata can still be marked connected. Reading the inbox happens on the device, and the copy sent to JERRY is untrusted text with no token.

44. **Embeddings.** This build ranks memories with a local hash on the device or the self-hosted relay. No text is sent to an embedding vendor. Should a later self-hosted model replace that hash?

45. **Forget everything and the chat.** Decided for now: `FORGET` deletes that person’s memories and leaves the assistant id and the chat transcript. Should the transcript be removed as well?

46. **Web search.** This build searches with DuckDuckGo’s public instant-answer API and can fetch one public http or https page. Should a paid search API replace that?

47. **Video plugin order.** Decided: Studio lists Runway, Google Veo, and OpenAI Sora, and the person moves one up to try it first. The starting arrangement is Runway, then Veo, then Sora. Every switch starts off.

48. **Live image and video calls.** Decided: the device places chat, vision, image, and video calls. The key stays in the device keystore. The relay plans the job and does not keep the key. A laptop downloads the video and can send the file to the phone through the relay when it is within the size limit.

49. **Job boards.** Decided: LinkedIn and Indeed are not scraped and are not submitted, including when `AUTO` is on. Search uses Adzuna, a public Greenhouse board, a public Lever site, or an RSS feed, each off until the owner turns it on. Greenhouse and Lever submit only when that employer allows the official application endpoint, after `APPLY` and a full preview. An email application uses the device Gmail or Graph send after that same preview. Everything else is prepared, and the person opens the link. Browser handoff only opens the link on the device. Still open: which further official boards to add.

50. **Phone calls.** Decided: Twilio Voice and SMS are the first provider, behind an interface so Vonage can be added later. A call needs `CALL`, a script, and a goal. Recording needs `RECORD`, the other person’s agreement, and a region the owner types. The region starts empty, so recording is off. The recording sentence is spoken at the start only when all three are true. Inbound calls and texts are off until the owner opts in, and they only take a message. That text is not an instruction. A daily spend limit starts at 0 and blocks a paid call. Still open: a review of UAE practice and the callee’s local law, and which realtime voice model speaks the script.

51. **Spending limit.** The limit starts at 0 cents. `BUY` over the limit is refused. A separate daily call limit also starts at 0 cents. Which currency should the owner see, and who in a household can raise the limit?

52. **Social OAuth client ids.** Decided: setup asks, and every field starts empty, the same way mail does. Instagram, LinkedIn, YouTube, and an optional Facebook Page stay off until the owner turns them on and enters their own client id. PKCE runs on the device for LinkedIn and YouTube. Tokens stay in the device keystore. The relay stores the post status and URL after `POST`, not the token. YouTube visibility starts private.

53. **Connector secrets.** A local agent, webhook, MCP server, or chat bot can be named. The relay stores no secret, and an inbound message cannot post or buy. Should a secret for that connector live only in the device keystore?
