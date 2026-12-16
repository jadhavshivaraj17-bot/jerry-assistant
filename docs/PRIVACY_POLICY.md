# JERRY privacy policy

Draft for the Google Play Data safety form and the public privacy-policy URL. Host this page at a public `https://` address before you upload the bundle. Replace the contact address before a public sale. This draft describes the v0.1.1 personal build.

**Effective date:** 25 October 2026  
**App:** JERRY (`app.jerry.jerry`)  
**Controller:** the person who runs the relay for their own account (the owner).  
**Contact:** security@jerry.app (replace with a mailbox you read).

## What JERRY is

JERRY is a personal assistant on your phone. It talks to a relay you run, usually on your laptop. It is not a bank, a payment app, or an advertising service. It does not sell personal information.

## Information the app handles

| Information | When | Where it goes |
| --- | --- | --- |
| Account email and password | You create or sign in to the relay | Password is stored as a scrypt hash on the relay. The device token stays in the phone keystore. |
| Microphone audio | You allow the microphone, and while “Listening for Hi Jerry” is on, or while you tap Talk | The Android speech recognizer. On this build that recognizer is the one supplied by the phone (often Google speech services), because no offline speech pack is required. JERRY does not upload a recording to the relay. |
| Wake phrase and voice choice | After you sign in in personal mode | On the phone. The wake phrase is also stored so listening can resume after a restart, only if you left listening on. |
| Chat text | You speak or type to Jerry | The relay stores the conversation for that account. A request about banking, cards, investments, or a financial account is stored as “[financial request withheld]” and is not sent to a model. |
| Model provider key | You paste a Gemini or OpenRouter key in Studio | The phone keystore only. The relay is told that a key exists. The device calls the provider. |
| Gmail or Outlook mail and calendar | You connect an account in Messages | OAuth tokens stay in the phone keystore. The phone reads recent mail and calendar events to answer a question you asked. The relay does not store the token. |
| Notifications | You turn on notification access and then ask for a summary | Read on the phone when you ask. Codes, passwords, and financial lines are not spoken. |
| Reminders you ask Jerry to keep | For example “remind me twice a day” | A local notification on the phone, and a short memory on the relay if the phrase is a normal habit. |
| Shopping list and routines | You ask for them | On the phone for the list. A routine reminder is a local notification. |
| On-screen controls | You turn on screen control and allow the accessibility service | Read on the phone for that request, then dropped. Screen images are not saved. A frame is sent to Gemini only when the control list is empty and a Gemini key is saved, and it is not stored. |

JERRY does not request permission to read SMS, send SMS, or use the camera. Screen control uses the accessibility service instead of an SMS permission. A text opens the system messaging app after you confirm. A call opens the phone dialer after you confirm. The flashlight does not use the camera permission.

## Information JERRY does not collect

JERRY is built to refuse banking, card numbers, investments, brokerage, account balances, and similar financial data. It will not look them up, store them, or act on them. A JERRY account, a sign-in, or the word “account” on its own is not treated as financial data.

JERRY does not use advertising identifiers, does not show ads, and does not sell or share personal information with data brokers.

## Why it is used

The data above is used to sign you in, listen for the wake phrase, answer you, remind you, and show mail or calendar facts you asked for. Model providers (Google Gemini, and OpenRouter if you add a key) receive the question the device sends, under those providers’ terms, and only after a key is saved.

## How long it is kept

Chat, memories, and audit rows follow the retention schedule in `config/privacy.json` on the relay you run. Signing out removes the device token from the phone. In the app, typing `DELETE` erases the account’s personal rows on the relay. Typing `RESET` resets the assistant and keeps the account. Uninstalling the app removes the on-phone keystore data for JERRY; it does not erase the relay until you delete the account or delete the relay’s data volume.

## Sharing

The relay is yours when you choose the laptop address. The hosted address in the project config is `https://relay.jerry.app` and is used only if you explicitly choose JERRY cloud under Advanced. Personal mode does not choose it for you.

Speech audio is processed by the phone’s speech recognizer. Questions sent to Gemini or OpenRouter leave the phone only when you have saved that provider’s key. YouTube, Maps, the dialer, and the SMS app open on the phone; JERRY does not receive your YouTube account.

## Children

This personal build is for the owner. It is not directed at children, and the Play listing should say so. A child profile in the product cannot pay, call, post, or apply.

## Security

The release installed from Play is signed. Play App Signing holds the app signing key. The upload key is kept out of git. See [PLAY_STORE.md](PLAY_STORE.md) and [SECURITY.md](SECURITY.md).

## Changes

The owner will replace this draft on the public URL when the product changes. The date at the top is the date of this draft.

## Contact

security@jerry.app — replace this before anyone other than the owner relies on it.
