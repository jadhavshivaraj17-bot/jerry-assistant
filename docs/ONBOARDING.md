# Onboarding state machine

The steps live in `config/onboarding.json`. The client follows the same lines. The relay choice is on the welcome screen. It is not an extra step, so the shorter commercial path stays seven steps before ready.

Nothing is selected until the person taps **JERRY cloud** or **On my own machine**. Setup and sign-in stay disabled until that tap.

## Full path

```mermaid
flowchart TD
  welcome["Welcome: choose the relay"]
  personality[Personality]
  proposal[Name proposal]
  confirm[Name confirm]
  userName[What to call you]
  voice[Voice and wake phrase]
  devices[Devices]
  permissions[Permissions]
  summary[Summary card]
  ready[Ready]
  welcome --> personality
  personality --> proposal
  proposal --> confirm
  confirm --> userName
  userName --> voice
  voice --> devices
  devices --> permissions
  permissions --> summary
  summary --> ready
```

“Choose another” stays on the proposal step. Accepting a name is a separate step. A blocked name does not move forward and does not consume a daily rename.

## Shorter commercial path

Seven steps before ready. Voice and devices are skipped. The relay choice is still the welcome screen, not an eighth step.

```mermaid
flowchart TD
  welcome["Welcome: choose the relay"]
  personality[Personality]
  proposal[Name proposal]
  confirm[Name confirm]
  userName[What to call you]
  permissions[Permissions]
  summary[Summary card]
  ready[Ready]
  welcome --> personality
  personality --> proposal
  proposal --> confirm
  confirm --> userName
  userName --> permissions
  permissions --> summary
  summary --> ready
```

## Quick setup

Quick setup writes the defaults in `config/onboarding.json`, then asks “What would you like me to call you?” That question can be skipped. The summary card is next. A skipped name stays empty.

```mermaid
flowchart TD
  welcome["Welcome: choose the relay"]
  userName[What to call you]
  summary[Summary card]
  ready[Ready]
  welcome --> userName
  userName --> summary
  summary --> ready
```

## What each step stores

| Step | Stored |
| --- | --- |
| Welcome | `relay_mode` and `relay_url` on the onboarding row. `set_relay` does not change the step. Finish refuses until a mode is chosen. |
| Personality | One or more styles. A child profile may only use Calm, Friendly, Minimal, and Professional. |
| Name proposal | A suggestion. Turning it down stores it on the session so the next suggestion is different. |
| Name confirm | The accepted display name, the name source, and the wake phrase `Hey <Name>`. |
| What to call you | The person’s name, up to 60 characters, or empty if skipped. |
| Voice | Voice label, speed, pitch, tone, formality, humor, reply length, wake style, and an optional pronunciation. Setup can finish with no audio. |
| Devices | Friendly names. Pairing a second device happens after sign-in. |
| Permissions | Microphone, notifications, files, and messages, on the profile. They are not written to the security permissions table. |
| Summary | A card the person can read before ready. An Arabic name is shown right to left and is isolated inside English sentences. Before finish, the person chooses a language model or taps Not now. Neither is selected in advance. The API key is not shown on the card. |
| Ready | The profile is complete. The assistant id was already issued at registration and does not change here. |

Sign-in is available from the welcome screen after the relay is chosen. It is not one of the setup steps.
