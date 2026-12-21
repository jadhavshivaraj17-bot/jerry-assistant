# Install for the owner

Android first. The phone install that avoids Play Protect and Samsung Auto Blocker is Google Play internal testing, not a sideloaded APK. Follow [PLAY_STORE.md](PLAY_STORE.md). The privacy-policy draft is [PRIVACY_POLICY.md](PRIVACY_POLICY.md).

## Android first launch (v0.1.1)

1. On the laptop, start the relay and set `JERRY_OWNER_EMAILS` to the email you will type on the phone. Check `http://127.0.0.1:8787/health` on the laptop.
2. On the phone, install JERRY from the Play internal-testing opt-in link while signed in as that tester. Leave Auto Blocker on. The GitHub APK is a checksummed fallback and is still an unknown-source install.
3. Open JERRY. Personal mode is the first screen. In **Relay on your laptop**, replace `127.0.0.1` with the laptop’s address on the home network, for example `http://192.168.1.20:8787`. Tap **Sign in** and create the relay account with that email. This is not a Google account and not a bank.
4. Allow the microphone and notifications. The screen should say **Listening for Hi Jerry**. Say “Hi Jerry”.
5. Studio: add a Gemini API key (`gemini-3.8-flash` is already the model name). Add an OpenRouter key only if you want the free fallback.
6. Messages: Gmail or Outlook client id, then sign in, if you want mail triage and the travel calendar. Notification access is optional and only for “read my notifications”.
7. **Advanced** still has the JERRY cloud and the longer setup. You do not need it for this phone.

Jerry will not open banking, cards, or investments. Calls and texts wait until you confirm. The email skill does not send.

The notes below are the earlier Windows-and-phone walkthrough. The APK hash in that table is the old debug-signed universal build. Do not install that file.

This is the setup for one person who has a Windows laptop and an Android phone. The relay runs on that laptop. The owner’s email is not in the repository. You type it when the relay starts.

## Owner walkthrough

No public download link was published. Origin can be read from this machine, and it refused every write: git rejects the session token, and the commit API returns HTTP 403, "not scoped for this operation." Origin has no release or CI-artifact upload, and the GitHub Actions file in this repo does not run there. These three files were built here on 5 October 2026. Open one only if it is attached to the agent run. Check the SHA-256 before you install.

| File | Bytes | SHA-256 |
| --- | --- | --- |
| `jerry-android-release.apk` | 56160238 | `fecaceb022e2a7fcddaa0d1b0eae79d87e4e7766787331071a704e63d8750f7e` |
| `jerry-relay-windows.zip` | 270446 | `a0698905062742ce23a17acd37ea8ed77b5918b57f64b3a20222a25ba357e0e7` |

The Windows download is one folder. `jerry.exe` starts `start-relay.ps1`, which binds `0.0.0.0:8787` once `pair.token` exists, and stops that process when you quit. If the relay does not answer, read `relay.log` next to `jerry.exe`. Windows 11 Smart App Control can block this unsigned `jerry.exe`. Signing is not available yet, so Smart App Control has to be turned off before Jerry will start. Copy `pair.token` into the phone's Pairing token field. Run `allow-lan.ps1` and answer yes to add a Windows Firewall rule for port 8787 on the private profile only. Set `JERRY_RELAY_HOST=127.0.0.1` in `.env` to keep the relay on this PC. The folder contains embedded Python (`python\python.exe`), the relay (`server\`), `config\`, `README.txt`, and `check-vcruntime.ps1`. It also copies `MSVCP140.dll`, `VCRUNTIME140.dll`, and `VCRUNTIME140_1.dll` when the build machine has them. If one is missing, `check-vcruntime.ps1` tells you to install the Microsoft Visual C++ 2015–2022 x64 redistributable. Keys are not in the zip. Copy `.env.example` to `.env` next to `jerry.exe`, or type `GEMINI_API_KEY` and `GROQ_API_KEY` in Settings.

1. Unzip the Windows folder and run `jerry.exe`. The relay listens on every interface at port 8787 when pairing is enabled. A browser on the laptop can open `http://127.0.0.1:8787/health` and should show `{"status":"ok","service":"jerry"}`. Assistant routes, including `/api/assistant/keys`, require the `X-Jerry-Pair` header.
2. Optional: copy `.env.example` to `.env` and fill the two keys. Kokoro speaks without them. Gemini Live and Groq Whisper need the keys. The first Kokoro preview downloads the voice model into the user cache.
3. The Android app uses that relay for Kokoro and live audio. After the device recognizer hears “Hi Jerry”, the command microphone (PCM16, 16 kHz) streams to the relay. When the phone cannot reach the relay, Jerry says so and uses the Android system voice.
4. Run setup. Choose **On my own machine**. Name the assistant Jerry. The voice step still asks. It pre-selects a male voice and says he/him. Play the preview. Kokoro's male voices are Jerry, Adam, George, and Lewis. Paid voices stay off. Change it later in Settings. The listening switches start off. Turn on **Listen for the wake phrase** if saying Jerry should answer. Turn on **Start when I sign in** if he should open with Windows. Turn on **Keep listening when the window is closed** if the name should work after you close the window. That leaves a tray icon, opens a small listening window, and answers by voice.
5. Finish setup and sign in with the same email. Open Studio and paste the Gemini key and the OpenRouter key. They stay on this laptop.
6. Install the unsigned arm64 APK from CI on the phone only as a checksummed fallback. Play internal testing is the install that avoids Play Protect. Run the same setup, choose the self-hosted relay, and use the laptop’s address on the home network, for example `http://192.168.1.20:8787`.
7. On the phone, turn on **Listen for the wake phrase**, then **Always listening**, only if you want it. It starts off. When it is on, a notification stays up, listening starts again after a restart, and saying Jerry can answer by voice with the screen off or locked where Android allows it. A post, a purchase, a call, or anything else you must confirm still waits until you unlock.
8. On the laptop, open the account screen and show the pairing QR code. On the phone, scan that code to pair. The phone can then send a command to the laptop.

This is the setup for one person who has two laptops and one Android phone. The relay runs on one of the laptops. The phone chooses which laptop a command goes to. The owner’s email is not in the repository. You set it when you install.

The app asks, on first launch, for the JERRY cloud or a relay on your own machine. For this setup, tap **On my own machine**. Do not leave that choice blank, and do not let an installer pick it.

## 1. Pick the laptop that stays on

Use the laptop that is usually at home and can stay awake. That machine runs the relay. The other laptop is only a client. Both laptops can still be commanded from the phone.

Install Docker on the relay laptop. `docker compose up --build` builds the image from this repository. CI also saves that image as the `jerry-relay-image` artifact (`jerry-relay:local`). Load it with `docker load -i jerry-relay.tar` when you already have the artifact and do not want to build again.

## 2. Set the owner email

In the directory that contains `docker-compose.yml`:

```bash
# Replace this with the real email. Do not commit the change.
export JERRY_OWNER_EMAILS="you@example.com"
```

Or put that line in a `.env` file next to `docker-compose.yml` and do not commit the file. Compose reads `JERRY_OWNER_EMAILS` from the environment. An empty value means the account is a normal customer: one phone and one laptop. The owner plan, which pairs both laptops, exists only when this email matches the account you create in step 5.

`JERRY_RELAY_DEPLOYMENT` stays `self_hosted`. Files then use the shared disk, which is the `jerry-data` volume mounted at `/data`.

## 3. Start the relay

```bash
docker compose up --build
```

The API listens on port 8787. The database and relay files stay in the `jerry-data` volume. Check it:

```bash
curl -s http://127.0.0.1:8787/health
```

You want `{"status":"ok","service":"jerry"}`.

Find the laptop’s address on your home network, for example `http://192.168.1.20:8787`. The phone and the second laptop need that address. `http://127.0.0.1:8787` works only on the relay laptop itself.

If you develop without Docker:

```bash
cd server
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
export JERRY_OWNER_EMAILS="you@example.com"
export JERRY_RELAY_DEPLOYMENT="self_hosted"
uvicorn app.main:app --host 0.0.0.0 --port 8787
```

Binding to `0.0.0.0` is what lets the phone reach the laptop. The development default of `127.0.0.1` is only for the machine you are sitting at.

## 4. Install the app on the phone and both laptops

CI publishes four downloadable artifacts on a green run:

| Artifact | What it is |
| --- | --- |
| `jerry-android-release` | Android arm64 APK and Play app bundle. Signed with the upload key when the Actions secrets are set. Without those secrets the CI file is debug-signed; install the Play bundle or the `v0.1.1-test` release instead. The private keystore is not in this repository. |
| `jerry-windows` | Zip of the Windows release build. Unzip it and run `jerry.exe`. |
| `jerry-macos` | Zip of the macOS `.app`. |
| `jerry-relay-image` | `docker save` of `jerry-relay:local`. Load it with `docker load -i jerry-relay.tar` if you do not want to build the image on the laptop. |

To build on the machine you are sitting at, from `client/`:

```bash
flutter pub get
flutter build apk --release        # Android phone, debug keystore
flutter build windows --release    # Windows laptop
flutter build macos --release      # Mac laptop
```

The Windows files land in `client/build/windows/x64/runner/Release/`. The Mac app lands in `client/build/macos/Build/Products/Release/`. The APK is `client/build/app/outputs/flutter-apk/app-release.apk`.

Install the APK on the phone and the desktop build on each laptop. A browser build is only for a quick look. It is not a phone or a laptop seat:

```bash
flutter run -d web-server --web-hostname 127.0.0.1 --web-port 8791
```

## 5. First launch on the phone

1. Open JERRY.
2. Tap **On my own machine**. Do not tap **JERRY cloud** for this setup.
3. The address to use is the relay laptop’s address from step 3, such as `http://192.168.1.20:8787`. The example `http://127.0.0.1:8787` is only correct when the app is running on the relay laptop.
4. Tap **Sign in**, then **Create account**.
5. Use the same email you put in `JERRY_OWNER_EMAILS`, and a password of at least 8 characters.
6. The phone is the included phone. The response includes an assistant id like `JRY-XXXX-XXXX`. That id does not change if you rename the assistant later.

## 6. Pair both laptops

On the phone, open the account screen and tap **Add a device**. You get a short code and a `jerry://pair` QR image.

On the first laptop:

1. Open JERRY and tap **On my own machine**.
2. Point it at the same relay address. On this laptop, `http://127.0.0.1:8787` is correct only if this is the machine running the relay. The second laptop uses the relay laptop’s network address.
3. Tap **Sign in**, then **I already have an account**, and sign in with the same email and password. That sign-in does not use a laptop seat yet.
4. On the account screen, enter the pairing code, name the laptop (for example `Home laptop`), choose **Mac** or **Windows**, and tap **Pair laptop**.

On the second laptop, repeat with a different name such as `Office laptop` and the matching system. Because the account email is the owner plan, the second laptop is not an extra-fee device. A customer account without `JERRY_OWNER_EMAILS` would be stopped with: “Your plan includes 1 phone and 1 laptop. Add another device for an extra fee.”

The phone lists both laptops. The newest paired laptop is selected until you pick the other one in the laptop menu. Each command goes to the laptop you picked.

Removing a laptop (Remove) revokes it and lapses its seat. Pairing a replacement on a customer plan asks for a transfer. The owner plan does not.

## 7. Household and a parent PIN

On the phone, name the household and tap **Create household**. Add a child from a paired device with `POST /v1/household/members` (the account screen creates the household; adding a child is the members route).

Set a parent PIN of 4 to 8 digits with **Set parent PIN**. Leaving a child profile requires that PIN. Opening a child profile does not. A child cannot set the PIN. The PIN is stored as a hash and is not written into the audit log.

## 8. What do you know about me?

On the signed-in account screen, tap **What do you know about me?**

Learning from your own chat and from a command that already finished is on until you turn on **Pause learning**. Saved notes stay while learning is paused. Another person in the household cannot open this list.

**Chosen folders**, **Email**, **Calendar**, and **Reminders** start off. Turn one on only if you want questions about that data answered from it. A folder index keeps file names, not the text inside the files. Email keeps the sender and a plain subject, not the body. Turning a source off removes the notes that came from it.

Each note can be edited or deleted. **Forget everything** does nothing until the field says `FORGET`. That removes what was learned. The assistant id stays, and the chat transcript stays.

A habit can be offered, for example opening an app around the time you usually do. The offer does not run the command. Proactivity off or low makes no offer.

## 9. Studio

On the signed-in account screen, tap **Studio**.

OpenAI, Google Gemini, OpenRouter, Anthropic Claude, Moonshot Kimi, an OpenAI-compatible endpoint, Runway, Google Veo, and OpenAI Sora are listed. Every switch starts off. The base URL, model, and API key start empty. A suggested order, once you turn providers on, is Gemini, then OpenRouter, then a paid provider. An empty model uses `gemini-3.8-flash`, the first zero-price OpenRouter model, `gpt-4o-mini`, `claude-haiku-4-5`, or `kimi-k3`. On Gemini, **Load models** lists the models that key can call with `generateContent`. On OpenRouter, **Free models only** loads `GET /api/v1/models` and keeps ids with a zero price. The call uses a Bearer key and sends `HTTP-Referer` and `X-Title` as `JERRY`. A Gemini model that is gone or at high demand, and an OpenRouter model that returns 404, 429, 403, or an empty reply, tries the next free model. Turn one on only after you type your own key. The key stays on the device. The relay does not store it.

**Search** looks up a public page and cites it. **Deep research** and **Video** show a cost first. Nothing runs until you confirm. **Draft a letter** uses your voice profile and can be exported as DOCX or PDF. A document or photo edit is saved as a new copy.

Turn on **Offline** when there is no internet. Drafts and local edits still work. A search or a provider call waits until you are back online.

**Save keys on this device** writes the keys into the device keystore. The relay is told only that a key exists. Chat, vision, search, image, and video then run on this device. Brave, Tavily, and Google Programmable Search start empty. If none of those is on, search uses DuckDuckGo. Move a video plugin up to choose the order. A short video and deep research show the price from `config/pricing.json` and wait for a yes. Background removal uses the image model, not a light-colour cutout. Paste a laptop job id if a finished video should be sent to the phone.

A live check is `python scripts/live_smoke.py`. It does nothing until you export a provider key. It does not spend on image or video unless you also set `JERRY_LIVE_MEDIA=1`.

A heavy job can name the laptop, for example “Deep research on Northwind on my laptop.” The laptop does the work and the result comes back to the phone.

## 10. Export, reset, and delete

On the signed-in account screen:

- **Export** downloads the email, the profile, name history, memories, and devices. Passwords and tokens are not included.
- **Reset personality** asks you to type `RESET`. Memory stays. The name stays.
- **Reset everything** asks you to type `RESET`. The name, voice, wake phrase, and memories are cleared. The assistant id stays.
- **Delete account** asks you to type `DELETE`. Personal data, including that user’s name history and audit rows, is removed. One anonymized “account erased” row remains for up to 12 months.

Before sign-in, Settings says to sign in before any of those actions.

## Hosted relay, for someone else

`https://relay.jerry.app` is the address in `config/relay.json`. It is not a live host in this repository. A hosted deploy sets:

```bash
export JERRY_RELAY_DEPLOYMENT="hosted"
export JERRY_S3_ENDPOINT="https://s3.example.com"
export JERRY_S3_BUCKET="jerry-relay"
export JERRY_S3_ACCESS_KEY="..."
export JERRY_S3_SECRET_KEY="..."
```

Without those four S3 variables, a hosted relay refuses to store a file. With them, this build still writes the file on the relay disk after the check. It does not upload to the bucket yet. The owner’s laptop does not need any of those variables.

## 11. Files, laptop commands, and mail

On each laptop, open **Files**. Type a folder name and, if you want JERRY to index that directory, its location. Content search starts off. Turn it on only for a folder whose PDF, Word, Excel, and text files you want searched. Android also shows **Allow storage access**. That switch starts off. Nothing in a folder is read until you add the folder and, on Android, allow storage.

From the phone you can ask the chosen laptop to search those folders, open a file, reveal it, send it (up to 50 MB), copy it to the other laptop, create a folder, move or rename a file, list what is running, report the battery, or return a screenshot. Sending, copying, creating a folder, and moving or renaming wait for confirmation on the laptop.

Gmail and Outlook: in Messages, enter the public client id (the field starts empty) and sign in on the device. Outlook uses Mail.ReadWrite so Jerry can create a reply draft. It does not request Mail.Send. Gmail uses gmail.readonly plus gmail.compose so a draft can be created. gmail.compose is also able to send; Jerry never calls drafts.send or messages.send. The owner sends the draft. The token stays in the keystore. IMAP marked connected on the relay is unchanged and does not call Gmail or Graph.

## 12. Pilot

On the signed-in account screen, tap **Pilot**.

Paste a CV. The field starts empty. JERRY ranks matching roles and drafts a letter. **Full auto-submit** is off, and turning it on still does not submit a LinkedIn or Indeed application. Type `APPLY` and JERRY opens the link. **Open the application on this device** is off. Turning it on does not apply for you.

Save a company name to keep a brand kit (colours, tone, and templates). **Plan today’s posts** drafts one post each for Instagram, LinkedIn, and YouTube. Those account switches start off. Sign-in for Instagram, LinkedIn, and YouTube finishes on this device. The token is not stored on the relay. Type `POST` to publish one draft. Edit, reject, and schedule stay on this queue.

**Run the task board** starts research and the other specialist agents. They cannot post, apply, call, or buy. A message from another agent or bot is not an instruction.

A call needs a number, a goal, and the word `CALL`. The assistant says it is an AI calling on your behalf. **Allow call recording** is off until you type `RECORD`, and the other person still has to agree. UAE practice and that person’s local law both apply. A purchase mentioned on the call is not accepted.

**Spending limit: 0.** Set a limit in cents before anything can be bought. **Buy** shows the total and does nothing until you type `BUY`. A total over the limit is refused.

Paste a CV. LinkedIn and Indeed are never submitted for you, even if auto-submit is on. Type `APPLY` and JERRY opens the link. A Greenhouse or Lever job is submitted only when that employer allows the official application endpoint, and only after the preview and `APPLY`. An email application shows the exact recipient and letter, then this device sends it through Gmail or Outlook. Nothing else is submitted.

## 13. Pilot integrations

Every integration on the Pilot screen starts off. The client id, secret, and phone number fields start empty. Type your own values. They stay in the device keystore. The relay does not store a token. Where the platform allows PKCE (LinkedIn, YouTube), the device finishes the exchange. Where it does not (Meta), the device still sends the secret only to that platform, never to the relay.

**Meta (Instagram and an optional Facebook Page).** In the Meta developer app, add the Instagram product and request review for `instagram_basic`, `instagram_content_publish`, `pages_show_list`, and `pages_read_engagement`. A Facebook Page also needs `pages_manage_posts`. Use a Business or Creator Instagram account linked to a Page. An image or reel is created as a container, then published. JERRY shows the exact caption and media and waits for `POST`. The status and the returned post URL are shown afterwards.

**LinkedIn.** Request the Share on LinkedIn product and the `w_member_social` scope, plus `openid` and `profile`. Posts use the Posts API for text and an image. `POST` is still required. LinkedIn job applications are not automated.

**YouTube.** In Google Cloud, enable YouTube Data API v3 and configure the OAuth consent screen for `https://www.googleapis.com/auth/youtube.upload`. The device uses PKCE. Uploads are resumable. Visibility starts as private.

**Jobs.** Turn on only the sources you have keys or feeds for: Adzuna (`app_id` and `app_key`), a public Greenhouse board, a public Lever site, or an RSS or email alert. Do not connect a logged-in LinkedIn or Indeed session. JERRY will not scrape those sites.

**Twilio.** Buy or choose a number, then set the voice and SMS webhook to the self-hosted relay, for example through a tunnel, at `/v1/pilot/calls/inbound`. Inbound stays off until you opt in, and a caller’s text is stored as a message, not followed as an instruction. Outbound calls and texts use the account SID and auth token from the keystore. Set a daily limit in cents before a paid call can be placed. Recording stays off until you set a region, type `RECORD`, and the other person agrees. The call starts with the recording disclosure only when all three are true.

`scripts/live_smoke.py` skips social unless `JERRY_LIVE_SOCIAL=1`, and skips Twilio unless `JERRY_LIVE_TWILIO=1`. Missing keys skip cleanly and do not fail the run.

## What this install does not include

No API key is compiled into the app. iOS is in the Flutter project and is not a CI build. A hosted relay still writes files on the relay disk after the S3 settings check. It does not upload to the bucket. PDF and Word text extraction reads uncompressed documents. A compressed DOCX or XLSX is indexed by name until the folder's content search can read it. Brightness on macOS and Linux, and direct Wi-Fi or Bluetooth toggles on Android, stay limited to what those systems allow.
