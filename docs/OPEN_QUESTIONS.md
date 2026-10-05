# Open questions

These are product decisions. The assumptions in `docs/PLAN.md` are what the current build uses until you say otherwise. Items 12, 18, 22, and 23 are decided for now.

1. **Who runs the relay?** The plan is one service the user can self-host or that we host, with device tokens and an audit row for every laptop command. Do you want a JERRY-operated cloud only, self-host only, or both?

2. **How does a person sign in?** Phase 1 has a bearer token and a SHA-256 dev secret. Before any real account: password, magic link, or SSO? Password storage needs a real KDF (argon2 or bcrypt), not SHA-256.

3. **Is 10 renames per UTC day, and a 10-minute undo, the right policy?** Undo does not consume a slot and does not reset the counter. A capitalization-only change is ignored. Should fixing “nova” to “Nova” count as a rename?

4. **What is a bulk change that needs a fresh sign-in?** Phase 1 treats two or more personalization fields on a sensitive device as bulk. A single rename does not. Should every rename on the laptop require re-auth?

5. **Wake word engine.** Continuous speech-to-text while the app is in front of the user, or an on-device spotter (those usually need a license)? Phones will not keep listening in the background the way a laptop can. Which failure is acceptable?

6. **Which laptop commands need a second confirmation on the laptop?** Sending a message already needs a confirmation in the spec. Opening an app, reading a file, and sending a file to the phone may not. What must stop and ask when the user is away?

7. **Model hosting.** Bring-your-own OpenAI-compatible key only, or a JERRY-hosted model as well? The key will live in the device keystore either way. Nothing is hard-coded.

8. **Data residency.** One region, or separate EU and UAE clusters for GDPR and UAE PDPL? Name history and the audit log need a retention period you choose.

9. **Household identification.** Explicit profile switch only for the first multi-user version, or speaker recognition? A voiceprint needs its own consent and its own delete path.

10. **Tenant naming policy.** Can a workspace admin force one assistant name? The product principle is that the name is personal. The spec also allows a lock. What is the default: unrestricted, a blocklist only, or a required name?

11. **Child profiles.** What age cutoff, and which personalities are not allowed? A persona must not override the safety policy.

12. **Seed-pool names that are trademark-adjacent.** Decided: Jarvis, Friday, and Alex stay in the seed pool because you listed them there. Alexa, Siri, Cortana, Bixby, Google, ChatGPT, Claude, Gemini, and Copilot stay blocked.

13. **Is `assistant_id` public?** It is an identifier, not a secret and not a password. Confirm it may appear in the client UI and in support logs.

14. **SMS.** After the in-app confirmation, should Android open the SMS app with the message filled in, or send it with `SmsManager` when permission is granted? Email without SMTP can only open a compose window.

15. **iOS.** The Flutter project includes it. CI does not build it. Is iOS in the first installable release or explicitly later?

16. **Billing.** Is a subscription charged in the first public version, or is the `subscriptions` table only there so a rename can be proven not to touch it?

17. **Custom wake phrase vs `Hey <Name>`.** Phase 1 always regenerates `Hey <Name>` unless `wake_phrase_custom` is already set. There is no UI to set that flag yet. Should a custom phrase survive a rename forever, or be cleared when the name changes?

18. **Names outside the seed pool.** Decided: the list stays open. Any typed assistant name that passes the structural rules and the safety filter is allowed.

19. **Offline first run.** `assistant_id` is server-generated, so the first profile needs the service. If the phone is offline, do we block setup, or queue it and refuse renames until the id exists?

20. **Direct messages from the phone to the laptop while the relay is down.** Is “try the LAN, then the relay” acceptable, or must every command go through the relay so the audit log stays complete?

21. **Locale overlay review.** `config/names/locales.json` adds a few Arabic, Hindi, Tamil, and Kannada suggestions with a weight bonus. A native speaker should review that list before a public launch. Should any of those names be removed or replaced?

22. **Do rejected names spend a daily rename?** Decided: a blocked or structurally invalid attempt does not count toward the 10 applies per UTC day.

23. **When does “choose another” stick?** Decided: suggesting another name and applying a name stay two steps. The stored name changes only on accept.

24. **The person’s own name.** Setup uses the same 2–20 character structural rules and does not run the assistant blocklist, so a person named Siri can use that as what the assistant calls them. Should a person’s name allow more than 20 characters?

25. **Quick setup and an empty “what I’ll call you”.** Quick setup leaves that blank, writes a suggested assistant name, and stops on the summary card. Say if quick setup should ask for the person’s name anyway.

26. **Where permission choices live.** Setup stores them on the profile, not in the security `permissions` table. When should those choices become real grants?

27. **The setup screens and the API.** The Flutter flow follows the same steps on the device. It does not call `/v1/onboarding` yet, because the shell has no sign-in. The service is what resumes a session across devices. Should the next client slice be a token field, or wait for the real sign-in from question 2?
