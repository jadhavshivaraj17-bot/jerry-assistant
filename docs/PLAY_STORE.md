# Publish JERRY to Google Play internal testing

Sideloading the APK is not a reliable install on a Samsung phone. Play Protect and Samsung Auto Blocker treat an APK from outside the Play Store as an unknown source, including a properly signed one. Internal testing is the install path that avoids those warnings. The phone installs JERRY from the Play Store after the owner opts in.

The v0.1.1 bundle is signed with an upload key. Play App Signing keeps the app signing key. Google re-signs what users install. The upload key only proves that a new bundle came from this project.

## What this repository ships

| File | Where it lives | What it is |
| --- | --- | --- |
| `jerry-0.1.1-test.aab` | GitHub release `v0.1.1-test` | The bundle to upload. Signed with the upload key. |
| `jerry-android-arm64.apk` | Same release | Sideload fallback only. Still an unknown source. |
| `client/android/play/upload_certificate.pem` | This repository | Public upload certificate. Safe to commit. |

The private upload key is not in git and is not a release asset. `scripts/check_release_security.py` fails the build if a `.jks` is committed. CI signs with the Actions secrets below. The owner keeps the only other copy in a password manager.

## 1. Keep the upload key

The upload keystore and its password stay in GitHub Actions secrets and in the owner's password manager. They are not attached to a GitHub release. Losing the upload key does not lose the app, because Play holds the app signing key, but the next upload is blocked until Google resets the upload key. That reset is a support request and is slow.

The Actions secrets on this repository (Settings → Secrets and variables → Actions) are:

| Secret | Value |
| --- | --- |
| `JERRY_ANDROID_KEYSTORE_BASE64` | Base64 of the upload keystore |
| `JERRY_ANDROID_KEYSTORE_PASSWORD` | Keystore store password |
| `JERRY_ANDROID_KEY_ALIAS` | `upload` |
| `JERRY_ANDROID_KEY_PASSWORD` | Key password |

CI requires all four and sets `JERRY_REQUIRE_RELEASE_SIGNING=1`. A missing secret fails the Android job. The job does not fall back to the debug key. Install the release bundle through Play, or the APK attached to `v0.1.1-test`.

A local release build reads `client/android/play/key.properties` and `client/android/play/jerry-upload.jks` when the environment variables are unset. Both paths are gitignored. `key.properties` looks like this:

```
storePassword=<password>
keyPassword=<password>
keyAlias=upload
```

Gradle also accepts `JERRY_ANDROID_KEYSTORE` (a file path), `JERRY_ANDROID_KEYSTORE_PASSWORD`, `JERRY_ANDROID_KEY_ALIAS`, and `JERRY_ANDROID_KEY_PASSWORD`. Those override the files.

To mint a replacement upload key later, on a machine with Java:

```bash
keytool -genkeypair -v \
  -keystore jerry-upload.jks \
  -storetype JKS \
  -alias upload \
  -keyalg RSA \
  -keysize 2048 \
  -validity 10000 \
  -dname "CN=JERRY Upload, OU=Personal, O=JERRY, L=Personal, ST=Personal, C=US"
keytool -exportcert -alias upload -keystore jerry-upload.jks -rfc -file upload_certificate.pem
```

Register the new certificate in Play Console only through the upload-key reset flow. Do not upload a bundle signed by a different key and expect it to match.

## 2. Build the bundle

From `client/`, with the upload key in place:

```bash
export JERRY_REQUIRE_RELEASE_SIGNING=1
flutter build appbundle --release --obfuscate --split-debug-info=build/obfuscation-symbols
flutter build apk --release --target-platform android-arm64 --split-per-abi --obfuscate --split-debug-info=build/obfuscation-symbols
```

The bundle is `client/build/app/outputs/bundle/release/app-release.aab`. The phone APK is `client/build/app/outputs/flutter-apk/app-arm64-v8a-release.apk` and must stay under 25 MB. `targetSdk` is at least 35. The manifest does not request `READ_SMS`, `SEND_SMS`, or `CAMERA`. Texts open the system messenger. Calls open the dialer. The flashlight uses the camera device API without the camera permission.

Keep `build/obfuscation-symbols` private.

## 3. Play Console

1. Sign in at [Google Play Console](https://play.google.com/console). A developer account is a one-time registration fee.
2. Create the app. Name it **JERRY**. Choose App, Free, and the default language you will list.
3. The application id is `app.jerry.jerry`. It has to match the bundle. Do not change it after the first upload.
4. When Play offers Play App Signing, accept it. Google generates the app signing key. The key that signed this bundle becomes the upload key. Download the app signing certificate from **Test and release → App integrity** (or **Setup → App signing**) and keep it with the upload keystore.
5. Finish every task Play marks as required before an internal release can roll out. In current Play Console that is the store listing basics, the privacy policy, ads declaration, content rating, target audience, news declaration if asked, and Data safety. Internal testing still will not roll out while those tasks are open.
6. Privacy policy URL: host [PRIVACY_POLICY.md](PRIVACY_POLICY.md) at a public `https://` address. A file in this private repository is not a URL Play can fetch. A public gist or a page you control is enough for this personal test. Paste that URL into the store listing and into Data safety.
7. Store listing minimum: short description, full description, a 512×512 icon, and a phone screenshot. Use a screenshot of the personal Sign in screen. You can replace the listing before production.
8. Data safety, answered from the privacy draft: the app collects the account email, chat text, microphone audio sent to the Android speech recognizer, and (only after you connect them) mail and calendar content. Data is not sold. Data is not used for ads. The relay is your laptop. Financial accounts are not collected.
9. Content rating: complete the questionnaire. JERRY is a personal assistant, not a game, and it does not contain user-generated public content.
10. Advertising: JERRY does not show ads. Declare that.

## 4. Internal testing release

1. Open **Test and release → Testing → Internal testing**.
2. Create a new release.
3. Upload `jerry-0.1.1-test.aab` (or `app-release.aab` from a build you just signed with the same upload key).
4. Release name: `0.1.1-test`. The version name in the bundle is `0.1.1` and the version code is `1`.
5. Review and roll out to internal testing. Start the rollout even if Play says production setup is still incomplete, as long as the internal track itself is unblocked.
6. Open the **Testers** tab. Create an email list and add the Google account that is signed in on the Samsung phone.
7. Copy the opt-in link.

## 5. Install on the Samsung phone

1. On the phone, open the opt-in link in Chrome while that Google account is signed in. Accept the invitation.
2. Install **JERRY** from the Play Store page the link opens. Wait until Play says the app is installed. Do not download the APK from GitHub on the phone.
3. Leave Samsung Auto Blocker on. **Settings → Security and privacy → Auto Blocker** blocks installs that did not come from an authorized store. A Play internal-testing install is an authorized store install. Turning Auto Blocker off is only a sideload workaround, and Play Protect can still warn about that APK. Do not use that workaround for this phone.
4. If the Play listing is not visible yet, wait a few minutes and refresh. The tester email has to be the same account as the Play Store on the phone.

The arm64 APK on the GitHub release is there so you can check the signature and the checksum. It is not the install you want on a phone with Auto Blocker.

## 6. First launch

The laptop relay has to be running before the phone can sign in. On the laptop, `docker compose up --build` (or the relay zip) and set `JERRY_OWNER_EMAILS` to the email you will type on the phone. From the phone's browser, `http://<laptop-lan-ip>:8787/health` should return `{"status":"ok","service":"jerry"}`. `127.0.0.1` on the phone is the phone, not the laptop.

On the phone:

1. Open JERRY. The first screen is personal mode. In **Relay on your laptop**, replace `127.0.0.1` with the laptop address, for example `http://192.168.1.20:8787`.
2. Tap **Sign in**. Create the account with the owner email and a password. That is the relay account. It is not a Google account and not a bank.
3. Allow the microphone and notifications when Android asks. The screen shows **Listening for Hi Jerry**.
4. Say “Hi Jerry”, “Hey Jerry”, or “Jerry”. Jerry should come forward and say “Hi sir, how are you? What can I do for you?” then listen.
5. Open **Settings → Studio**. Paste a Gemini API key. The model name is already `gemini-3.8-flash`. Add an OpenRouter key if you want the free fallback. Both stay in the phone keystore. Until a key exists, weather, news, and other open questions are answered out loud with the missing-key line.
6. For “check my emails” and “check my travel schedule”, open **Messages**, enter the Gmail or Outlook public client id, and sign in. Gmail also requests read-only calendar access. Nothing is sent unless you confirm, and the email skill does not send at all.
7. For “read my notifications”, turn on notification access for JERRY in Android settings. Jerry reads them only when you ask, and skips codes and financial lines.
8. YouTube, Maps, the dialer, and the SMS app open only after the matching request. A call or a text waits for you to confirm. Jerry does not place the call or send the text by itself.

**Advanced** on the first screen still has JERRY cloud, a relay on your own machine, and the longer setup. Personal mode is the path for this phone.

Jerry will not look up banking, cards, investments, or financial accounts. The word “account” by itself, and the JERRY sign-in, are not that.

## 7. Screen control and Play Protect

Screen control is off until the owner turns it on. It needs the Android accessibility service so Jerry can read controls and, in Do mode, tap, type, and scroll. The manifest does not add `READ_SMS` or `SEND_SMS` for this. Play Console will ask for an accessibility declaration. Say that the service is used only while the owner leaves screen control on, that a Stop bar is visible, and that banking apps are refused.

Play Protect can still warn about an accessibility service when the app is sideloaded. An internal-testing install from Play is the path that avoids most of those warnings. The in-app permission page says the same thing before it opens Android’s accessibility settings.
