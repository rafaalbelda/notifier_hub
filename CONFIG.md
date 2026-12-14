# Notifier Hub — Configuration Reference

[English](CONFIG.md) | [Español](CONFIG.es.md) · [Back to README](README.md)

Notifier Hub combines initial setup (`entry.data`), UI options (`entry.options`), runtime entities (`switch.*`, `time.*`, `number.*`), and the admin-only `notifier_hub.set_config` service.

## Contents

- [Configuration Methods](#configuration-methods)
- [General](#general)
- [Persons & Presence](#persons--presence)
- [Text & Home Assistant Events](#text--home-assistant-events)
- [Voice / TTS (Global)](#voice--tts-global)
- [Alexa](#alexa)
- [Google / Cast](#google--cast)
- [Phone Calls (`ha-sip`)](#phone-calls-ha-sip)
- [Auto Volume & Night DND](#auto-volume--night-dnd)
- [Control Modes & External Entities](#control-modes--external-entities)
- [YAML & `notifier_hub.set_config` Example](#yaml--notifier_hubset_config-example)

---

## Configuration Methods

1. **Integration UI**: **Settings > Devices & services > Notifier Hub > Configure** (organized into collapsible sections).
2. **Runtime Entities**: Toggle switches (`switch.notifier_hub_*`), Auto Volume period start times (`time.notifier_hub_*`), and period volume levels (`number.notifier_hub_*`) update and persist configuration in `entry.options` immediately without reloading.
3. **Service `notifier_hub.set_config`** *(admin only)*: Updates allowed configuration keys in memory at runtime without restarting Home Assistant (changes remain until the integration is reloaded or Home Assistant restarts).
4. **YAML Import** *(legacy)*: `notifier_hub:` in `configuration.yaml` imports settings on first setup into a single config entry (`entry.data`).

Effective resolution order: internal defaults → `entry.data` (initial setup / YAML) → `entry.options` (UI / runtime entities) → `notifier_hub.set_config` (in-memory) → per-message parameters in `notifier_hub.send`.

---

## General

| Key | Type | Default | UI / Runtime | Description |
|---|---|---|---|---|
| `personal_assistant` | `string` | `"Assistant"` | UI, `set_config`, YAML | Assistant name shown in notification titles (Telegram, `mobile_app`, persistent notifications) and `sensor.notifier_hub_personal_assistant`. |
| `debug` | `boolean` | `false` | `set_config`, YAML | Enables detailed status/error attributes on `sensor.notifier_hub_debug` and emits `[DEBUG]` traces to Home Assistant logs. |
| `wrap_text` | `boolean` | `false` | `set_config`, YAML | Controls text substitution wrapping (`SUB_WRAP` vs `SUB_NOWRAP`) when formatting persistent/text notifications. |

---

## Persons & Presence

| Key | Type | Default | UI / Runtime | Description |
|---|---|---|---|---|
| `persons` | `list[entity_id]` | `[]` | UI, `set_config`, YAML | `person.*` entities used to determine home occupancy (`binary_sensor.notifier_hub_home_occupied` and `sensor.notifier_hub_home_people`). |
| `location_tracker` | `entity_id` | `""` | UI, `set_config`, YAML | Fallback presence entity (`group`, `person`, `device_tracker`, or `sensor`) used when `persons` is empty. |

---

## Text & Home Assistant Events

| Key | Type | Default | UI / Runtime | Description |
|---|---|---|---|---|
| `text_notifications` | `boolean` | `true` | UI, Switch, `set_config`, YAML | Enables/disables text delivery via `notify.*` services. |
| `screen_notifications` | `boolean` | `true` | UI, Switch, `set_config`, YAML | Enables/disables Home Assistant persistent notifications (`no_show` overrides per message). |
| `notify_services` | `list[string]` | `[]` | UI, `set_config`, YAML | Default `notify.*` services or `notify.*` entities used when `notify: true`. Falls back to `persistent_notification` if empty. In the UI this is split into service targets and entity targets. |
| `ha_event_notifications` | `boolean` | `true` | UI, Switch, `set_config`, YAML | Enables/disables notifications for Home Assistant lifecycle events (`started`, `stop`, `final_write`, `close`, `restart`). |
| `ha_event_notify_services` | `list[string]` | `[]` | UI, `set_config`, YAML | Dedicated `notify.*` targets for HA lifecycle events. Falls back to `notify_services` if empty. In the UI this is split into service targets and entity targets. |

---

## Voice / TTS (Global)

| Key | Type | Default | UI / Runtime | Description |
|---|---|---|---|---|
| `speech_notifications` | `boolean` | `true` | UI, Switch, `set_config`, YAML | Master toggle for all speech/TTS channels (Alexa and Google). |
| `speech_home_only` | `boolean` | `false` | UI, Switch, `set_config`, YAML | Adds an implicit `location: home` requirement to speech channels when enabled (unless `guest_mode` or `priority` is active). |
| `resume_media` | `boolean` | `false` | UI, `set_config`, YAML | Captures target `media_player` playback state before TTS/`play_media` and attempts to resume previous playback after restoring volume. |
| `greeting_enabled` | `boolean` | `false` | UI, Switch, `set_config`, YAML | Enables randomized/contextual greeting prefixes on voice/TTS channels (Alexa, Google, Phone). |
| `greeting_contextual` | `boolean` | `true` | UI, `set_config`, YAML | Selects `morning` (`early_morning`/`morning`), `afternoon` (`afternoon`), or `evening` (`evening`/`night`/`late_night`) greetings based on the current Auto Volume period (`day_period_key`). When `false`, uses `generic`. |
| `greeting_pool` | `list` / `dict` | `None` | `set_config`, YAML | Custom list of greeting phrases (`["Hello", "Attention"]`) or time-of-day map (`{"morning": [...], "afternoon": [...], "evening": [...]}`). When `None`, uses built-in multilingual defaults (`es`, `en`, `pt`, `pt-BR`). Can also be overridden per message via `greeting` / `greeting_pool`. |
| `default_language` | `string` | `"es-ES"` | UI, `set_config`, YAML | Default locale for TTS, SSML, and phone calls (e.g. `en-US`, `es-ES`, `pt-BR`). |
| `default_volume` | `float` (`0.0–1.0`) | `0.30` | UI, `set_config`, YAML | Fallback TTS volume when Auto Volume is disabled and no per-message `volume` is specified. |
| `tts_wait_time` | `float` (`0.0–60.0`) | `3.0` | UI, `set_config`, YAML | Extra buffer (seconds) added to estimated speech duration before restoring player volume. |
| `voice_clean` | `boolean` | `true` | `set_config`, YAML | Strips Markdown, URLs, emojis, and technical prefixes from spoken messages when no `message_tts` is provided. |
| `voice_substitutions` | `dict` / `list` | `None` | `set_config`, YAML | Custom regex/text replacements applied before speaking when `voice_clean` is active (supports `{pattern: replacement}` dict, `[[pattern, replacement]]`, or `[{"pattern": ..., "replacement": ...}]`). |

---

## Alexa

| Key | Type | Default | UI / Runtime | Description |
|---|---|---|---|---|
| `alexa_notifications` | `boolean` | `true` | UI, Switch, `set_config`, YAML | Enables/disables the Alexa channel. |
| `alexa_players` | `list[entity_id]` | `[]` | UI, `set_config`, YAML | Default Alexa `media_player.*` or `notify.*` entities used when `alexa: true` or no `media_player` is passed in the message (supports both *Alexa Media Player* and official *Alexa Devices*). |

---

## Google / Cast

| Key | Type | Default | UI / Runtime | Description |
|---|---|---|---|---|
| `google_notifications` | `boolean` | `true` | UI, Switch, `set_config`, YAML | Enables/disables the Google/Cast channel. |
| `google_players` | `list[entity_id]` | `[]` | UI, `set_config`, YAML | Default Cast/Google `media_player.*` entities. |
| `google_notify_service` | `string` | `"google_assistant"` | UI, `set_config`, YAML | Default `notify.*` service used when `google` is called with `mode: notify` / `assistant`. |
| `google_tts_service` | `string` | `"google_translate_say"` | UI, `set_config`, YAML | Default TTS service or `tts.*` entity used for Google/Cast TTS playback. |

---

## Phone Calls (`ha-sip`)

| Key | Type | Default | UI / Runtime | Description |
|---|---|---|---|---|
| `phone_notifications` | `boolean` | `false` | UI, Switch, `set_config`, YAML | Enables/disables outbound SIP voice calls via the `ha-sip` add-on. |
| `sip_server_name` | `string` | `"fritz.box:5060"` | UI, `set_config`, YAML | SIP server host and port used to build `sip:<number>@<sip_server_name>`. |
| `called_number` | `string` | `""` | `set_config`, YAML | Default destination phone number when not provided per message. |

---

## Auto Volume & Night DND

| Key | Type | Default | UI / Runtime | Description |
|---|---|---|---|---|
| `auto_volume` | `boolean` | `false` | UI, Switch, `set_config`, YAML | Enables period-based volume calculation (`sensor.notifier_hub_day_period` and `sensor.notifier_hub_day_period_volume`). |
| `auto_volume_control_players` | `boolean` | `true` | UI, Switch, `set_config`, YAML | When enabled, Auto Volume also adjusts configured players every 5 minutes and on period changes. When disabled, it only acts as the default TTS volume for hub messages. |
| `night_dnd` | `boolean` | `false` | UI, Switch, `set_config`, YAML | Automatically activates DND during the `Night` and `Late night` Auto Volume periods. |
| `auto_volume_exclude_players` | `list[entity_id]` | `[]` | UI, `set_config`, YAML | `media_player.*` entities excluded from automatic background volume adjustments. |

### Auto Volume Periods

Each period has an editable `time.notifier_hub_<period>_start` entity (start time, `HH:MM:SS`) and `number.notifier_hub_<period>_volume` entity (volume `0–100`), also configurable via `set_config`:

| Period key | Label | Default start (`auto_volume_<period>_time`) | Default volume (`auto_volume_<period>_volume`) |
|---|---|---|---|
| `late_night` | Late night | `01:00:00` | `10` |
| `early_morning` | Early morning | `05:00:00` | `20` |
| `morning` | Morning | `07:00:00` | `30` |
| `afternoon` | Afternoon | `12:00:00` | `40` |
| `evening` | Evening | `18:00:00` | `30` |
| `night` | Night | `22:00:00` | `20` |

---

## Control Modes & External Entities

| Key | Type | Default | UI / Runtime | Description |
|---|---|---|---|---|
| `dnd_mode` | `boolean` | `false` | Switch, `set_config` | Blocks TTS and phone calls (unless `priority` is active). |
| `guest_mode` | `boolean` | `false` | Switch, `set_config` | Overrides location checks for speech notifications. |
| `priority_message` | `boolean` | `false` | Switch, `set_config` | Forces the next message to bypass toggles, location, and DND (auto-resets to `off` after dispatch). |
| `dnd_entity` | `entity_id` | `"switch.notifier_hub_dnd"` | `set_config`, YAML | External boolean entity used to read DND state. |
| `guest_mode_entity` | `entity_id` | `"switch.notifier_hub_guest_mode"` | `set_config`, YAML | External boolean entity used to read Guest Mode state. |
| `priority_message_entity` | `entity_id` | `"switch.notifier_hub_priority_message"` | `set_config`, YAML | External boolean entity used to read Priority state. |

---

## YAML & `notifier_hub.set_config` Example

### `notifier_hub.set_config` (runtime update)

```yaml
action: notifier_hub.set_config
data:
  auto_volume: true
  auto_volume_control_players: true
  config:
    default_language: "en-US"
    default_volume: 0.35
    tts_wait_time: 3.0
    speech_home_only: true
    night_dnd: true
    auto_volume_night_time: "22:30:00"
    auto_volume_night_volume: 15
    greeting_enabled: true
    greeting_contextual: true
    greeting_pool:
      morning: ["Good morning", "Morning"]
      afternoon: ["Good afternoon", "Hey there"]
      evening: ["Good evening", "Excuse me"]
```

### `configuration.yaml` (initial import)

```yaml
notifier_hub:
  personal_assistant: "Jarvis"
  persons:
    - person.alice
    - person.bob
  notify_services:
    - notify.mobile_app_alice
    - notify.telegram_home
  alexa_players:
    - media_player.echo_living_room
  google_players:
    - media_player.nest_kitchen
  default_language: "en-US"
  default_volume: 0.35
  tts_wait_time: 3.0
  auto_volume: true
  night_dnd: true
  greeting_enabled: true
  greeting_contextual: true
  greeting_pool:
    morning:
      - "Good morning"
      - "Hey there, good morning"
    afternoon:
      - "Good afternoon"
      - "Attention"
    evening:
      - "Good evening"
      - "Excuse me"
```
