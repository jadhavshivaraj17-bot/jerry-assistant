# Feature flags

Flags live in `config/features.json`. The service reads them at call time. Turning a flag off makes that route refuse with `feature_disabled`.

| Flag | This build | What it gates |
| --- | --- | --- |
| `household_multi_user` | on | Creating a household, adding a person, and switching the active profile. |
| `shared_household_space` | on | The opt-in shared note. Private memories stay per person either way. |
| `child_profiles` | on | A member under 13, the short personality list, and the restricted controls. |
| `tenant_naming_policy` | on | A workspace blocklist, allow list, or required name. The safety filter still runs first. |
| `speaker_recognition` | **off** | Enrollment. The engine is not chosen. The placeholder is not audio. Leave this off until an engine is picked and a person has agreed. |
| `device_specific_personalities` | off | A personality that belongs to one device instead of the account. |
| `ai_self_identity_advanced` | off | The assistant inventing or arguing about its own identity. The display name stays the one the person accepted. |

## Speaker recognition

The flag stays off (open question 35). When it is turned on later, enrollment still needs an explicit yes, and deleting the enrollment must not delete the profile or its memories. Which on-device engine to use is still open. Do not turn the flag on to “try it.”

## Related switches that are not flags

| Switch | Where | Default |
| --- | --- | --- |
| Relay deployment | `JERRY_RELAY_DEPLOYMENT` | `self_hosted` (shared disk). `hosted` selects S3-compatible storage. |
| Owner plan | `JERRY_OWNER_EMAILS` | Empty. Set the owner’s email at install. It is not in `config/billing.json`. |
| Parent PIN | Household row | Unset until a parent saves 4 to 8 digits. Required to leave a child profile. |
| File cap and file lifetime | `config/relay.json` | 50 MB, 24 hours. |
| Name-history and audit lifetime | `config/privacy.json` | 730 days and 365 days. |
| Confirmation words | `config/privacy.json` | `RESET` and `DELETE`. |
