# Alexa+ and Siri AI compared with JERRY

Notes for the Android build, checked against public pages on 25 October 2026. This is a capability list, not a claim that JERRY clones either assistant.

Sources:

- Amazon, [What can Alexa+ do?](https://www.aboutamazon.com/news/devices/new-alexa-top-features) and [Alexa+ home](https://www.amazon.com/alexa/smart-home). Voice-created routines, monthly and weather-based routines, Ring camera summaries, conversational smart-home control, Echo Show widgets.
- Amazon help, [Routines](https://www.amazon.com/gp/help/customer/display.html?nodeId=GJWYQVSUF3W9V7N9) and [Routines by voice](https://www.amazon.com/gp/help/customer/display.html?nodeId=TR10VgRL0uV9H384FM). Timers, alarms, weather, music, calendar in a routine, calls.
- Apple newsroom, 8 June 2026, [WWDC26: Apple Intelligence and Siri AI](https://www.apple.com/newsroom/2026/06/apple-unveils-next-generation-of-apple-intelligence-siri-ai-and-more/). Siri AI in iOS 27 answers from the screen, personal context (messages, mail, photos), and the web. A Siri app syncs history with iCloud. Image Playground, Safari Notify Me, Messages suggestions.
- Apple Developer, [WWDC26 App Intents](https://developer.apple.com/videos/play/wwdc2026/343/) and the [Apple Intelligence guide](https://developer.apple.com/wwdc26/guides/apple-intelligence/). On-screen entities come from App Intents view annotations. Android has no equivalent API for other apps’ views.

Financial accounts, cards, and payments are out of scope for JERRY even where Alexa or Siri can pay or shop.

## Alexa and Alexa+

| Capability | Alexa / Alexa+ | JERRY on Android in v0.1.1 | Plan |
| --- | --- | --- | --- |
| Wake word and a spoken greeting | “Alexa”, then a reply | “Hi Jerry”, “Hey Jerry”, or “Jerry”. Greeting defaults to “Hi sir, how are you? What can I do for you?” and then Jerry listens | Done for the personal install |
| Timers and alarms | Native | “Set a 5 minute timer”, “set an alarm for 7 am”. Local notification or the clock alarm | Done |
| Weather and news briefing | Native, and inside routines | Spoken through Gemini when a key is in Studio. No key: Jerry says to add one | Done as a model question |
| General questions | Alexa+ conversational answers | Same, through Gemini, with OpenRouter free models as fallback | Done when a key exists |
| Music | Amazon Music, Spotify, and other skills | “Play Bollywood songs on YouTube” opens a YouTube search. No store account | Done for YouTube |
| Calls and SMS | Alexa calls and messages on supported devices | Opens the dialer or the SMS composer after you confirm. No `CALL_PHONE`, `SEND_SMS`, or `READ_SMS` | Done with confirmation |
| Shopping list | Alexa lists | “Add milk to my shopping list” on the phone. No purchase | Done |
| Jokes | Built in | A short local joke | Done |
| Routines | Voice-created, including weather, monthly, and household members (Alexa+) | “Every weekday at 7 am drink water” saves a reminder. It does not spend money or message anyone | Local reminder only. Weather-triggered and multi-person routines are roadmap |
| Smart home | Conversational control, Ring summaries, Echo Show widgets (Alexa+) | Spoken “not connected”. No locks, no payments, no camera account | Hook only. Real devices need a later opt-in account |
| Calendar and mail | Routines can read the calendar; Alexa+ remembers preferences | Travel and mail skills read Gmail or Outlook after you connect them. Mail is triage and drafts. This skill does not send | Done for connected mail. Sending stays on the existing confirm path, not this skill |
| Payments and Amazon orders | Alexa can shop | Refused. No card, bank, or order placement | Will stay refused |
| Camera and doorbell summaries | Ring highlights on Echo Show | Not available. No camera permission | Not planned for v0.1.1 |
| Always-on far-field microphone in a speaker | Echo hardware | Phone microphone while the foreground service is on, with a visible “Listening for Hi Jerry” line. Not a room microphone | Keep the indicator. Ambient learning is roadmap |

## Siri and Siri AI (Apple Intelligence, announced 8 June 2026)

| Capability | Siri AI | JERRY on Android in v0.1.1 | Plan |
| --- | --- | --- | --- |
| On-screen awareness | App Intents annotations so Siri can act on what is visible, including “play the third one” | Jerry can read text already on the JERRY screen. Other apps’ pixels and views are not available to a normal Android app | Stay inside JERRY. Do not request an accessibility screen scraper for this |
| Personal context across messages, mail, and photos | On-device and private cloud search | Mail and calendar you connect. Photos are not indexed. Notification text only when notification access is on and you ask | Mail and notifications now. Photos later only with an explicit folder |
| Web answers | Siri AI can use the web | Gemini or OpenRouter when a key exists. The relay does not browse on your behalf for these questions | Done via the model |
| App actions by natural language | App Intents schemas, no fixed phrase list | “Open YouTube”, Maps, Wi-Fi settings, Bluetooth settings, flashlight, volume, Do Not Disturb | The quick set is done. A general Android App Actions layer is roadmap |
| Send a message or place a call | System actions, with the platform’s confirmations | Composer and dialer after you confirm | Done |
| Reminders from conversation context | Messages can suggest a reminder | “Remember this and remind me twice a day”, plus water, medicine, and exercise | Done for an explicit sentence. Automatic suggestions from every chat are roadmap |
| Conversation history across devices | Siri app, iCloud sync | Chat is stored on your relay for that account | Already the relay’s job |
| Device settings | System settings | Wi-Fi and Bluetooth open the system panel. Android does not let an ordinary app toggle them. Flashlight and volume change on the device | Done within what Android allows |
| Navigation | Maps | “Navigate to the airport” opens Google Maps search | Done |
| Image generation and Image Playground | Apple Intelligence | Not in this build | Not in v0.1.1 |
| Safari Notify Me / price watches | Announced for Safari | Not in this build, and a price watch must not become a purchase | Roadmap only as a reminder, never a payment |
| Parental controls | New child-account tools in iOS 27 | Existing child profile cannot pay, call, post, or apply | Keep that boundary |

## What v0.1.1 deliberately does not copy

- Paying, ordering, or reading a financial account.
- Sending mail, SMS, or a social post without a confirmation you type. The new email skill does not send even after confirm; it leaves the draft.
- Seeing or controlling other apps’ screens.
- A smart-home account, a lock, or a camera.
- Ambient audio that is learned from while you did not ask. The listening indicator is the wake microphone, not a recorder for memory.
