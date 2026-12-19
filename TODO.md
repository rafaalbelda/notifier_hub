# Notifier Hub - TODO & Feature Roadmap

This document tracks feature requests, suggestions, and architectural improvements inspired by user feedback and comparisons with alternative notification tools (such as Universal Notifier).

---

## 1. Text vs. Voice Separation & Formatting
- [x] **Automated Voice-Specific Stripping & Formatting**:
  - Automatically strip markdown, URLs, emojis, symbols, and formatting/prefixes (e.g., timestamps or technical tags) when dispatching messages to TTS/voice engines (Alexa / Google / Phone).
  - Retain rich markers and formatting for written text notifications (mobile app, Telegram, Pushover, Discord, etc.).
  - Allow per-channel or template-based text transformation so users can send a single payload without manually maintaining distinct versions or regex substitutions.

## 2. TTS Queuing & Concurrency Management
> *Note: AlexaManager and GoogleManager already implement internal `asyncio.Queue` workers, but concurrency across players or multi-target dispatches can still overlap under certain conditions.*
- [x] **Cross-Manager / Global Media Player Queue**:
  - Review queue locking per `media_player` entity: ensure that if multiple automations trigger simultaneously on the same speaker (or across Alexa and Google platforms sharing speakers), notifications are cleanly queued per-device.
  - Implement sequential playback guarantees across shared targets to avoid cutting off or clipping simultaneous announcements.

## 3. Randomized Greetings & Humanized Speech
- [x] **Greeting / Prefix Pools**:
  - Support configurable pools of randomized greetings or opening phrases (e.g., *"Hey there"*, *"Good morning"*, *"Attention"*, etc.).
  - Allow random phrase injection via service call parameters (e.g., `greeting: true` or `greeting_pool: [ ... ]`) or global configuration.
  - Optional time-of-day contextual greetings (morning, afternoon, evening).

## 4. Media Snapshot and Resume
- [x] **Player State Snapshot & Restore**:
  - Before sending a TTS announcement or playing media, snapshot the target `media_player` state (current source, media track / URL, content type, app, playback state `playing`/`paused`, and volume).
  - Automatically resume playback of previous media after TTS has completed, rather than solely restoring the volume level.
  - Provide fallback / timeout handling if HA or speaker integrations do not cleanly report track completion.

## 5. RAW Companion App Command Support
- [x] **Native Companion App Command Pass-through**:
  - Allow raw `command` mode payloads for Home Assistant Companion App notifications (e.g., `command_volume_level`, `command_screen_on`, `command_bluetooth`, TTS alarms, etc.).
  - Ensure raw payloads can bypass standard text notification wrapper formatting and pass custom `data` directly to `notify.mobile_app_*`.

## 6. Official Alexa Devices Integration & Entity-Based `notify.*` Support
- [x] **Support Entity-Based `notify.*` Targets (`notify.send_message`) in Alexa and Text Channels**:
  - **Context**: `alexa_manager.py` currently assumes the legacy *Alexa Media Player* custom component which registers a `notify.alexa_media` service (`hass.services.async_call("notify", "alexa_media", ...)`). Home Assistant's official Alexa Devices integration (and modern HA notify architecture) does not register a legacy `notify.<service>` call, but instead creates per-device notify entities (e.g., `notify.<device>_speak`, `notify.<device>_announce`). Similarly, `notification_manager.py` (`send_notify`) assumes classic service names.
  - **Detection & Dispatch**:
    - Detect when a target/player/service string is a `notify.*` entity ID (or exists in the entity registry under the `notify` domain).
    - Route calls through `notify.send_message` with `{"entity_id": entity_id, "message": message}` (plus supported entity parameters) instead of `notify.<service>`.
  - **Alexa Channel Compatibility**:
    - Allow users who migrated from *Alexa Media Player* to the official *Alexa Devices* integration to use the `alexa:` channel by mapping announcements/TTS to `notify.<device>_announce` / `notify.<device>_speak`.
  - **Volume & Media Player Coupling Review**:
    - The Alexa channel currently has extra behavior tied specifically to `media_player.*` entities, such as temporary volume changes and volume restoration. Before switching or expanding to entity-based notify targets, review the best compatibility path to ensure volume adjustment/restoration or associated media player lookup can still function smoothly or degrade gracefully.

## 7. Integration with Home Assistant Marketplace / HACS Default Store
- [x] **Home Assistant Marketplace / HACS Inclusion**:
  - **Prerequisites & Preparation**:
    - [x] Create a GitHub Release using semantic versioning (e.g. `1.0.4` or `v1.0.4`) matching the version in `manifest.json`.
    - [x] Add GitHub repository topics (`home-assistant`, `hacs`, `custom-component`, `alexa`, `tts`, `notifications`).
    - [x] Ensure GitHub Issues are enabled and consider adding standard `.github/ISSUE_TEMPLATE/` files (bug report, feature request).
    - [x] Brand icons & logos: As of Home Assistant 2026.3.0, the central `home-assistant/brands` repo no longer accepts custom integrations (PR [#11432](https://github.com/home-assistant/brands/pull/11432)). Custom integrations now serve their brand assets directly from their own repository under `custom_components/<domain>/brand/` (via the Brands Proxy API), which is already implemented and included in Notifier Hub.
  - **Submission Steps**:
    - [x] Fork the official [hacs/default](https://github.com/hacs/default) repository.
    - [x] Edit `integration` and add `"rafaalbelda/notifier_hub"` in alphabetical order.
    - [x] Open a Pull Request against `hacs/default` (PR [#14032](https://github.com/hacs/default/pull/14032)).
    - [x] Wait for automated CI action checks (`hacs.json`, `manifest.json`, repository release checks) to pass.
    - [x] Address review feedback from HACS maintainer (`@frenck`):
      - [x] **Remove `/config` dashboard YAML overwrite**:
        - Drop automatic copy of dashboard YAML to `/config/notifier_hub_dashboard.yaml` (integrations should not write arbitrary YAML files into the config directory, and `source.exists()` blocks the event loop).
        - Remove `install_dashboard` file copying logic, and guide users to add dashboards manually via provided samples/docs or explore storage-mode dashboard registration.
      - [x] **Secure `notifier_hub.set_config` service**:
        - Register using `homeassistant.helpers.service.async_register_admin_service` so non-admin users cannot alter integration configuration.
        - Whitelist and strictly validate accepted keys instead of arbitrary dict merging.
      - [x] **Prevent service injection in `notifier_hub.send`**:
        - Validate `google.tts_service` / `google.service` to ensure it only calls services in the `tts` domain, rejecting other domains.
      - [x] **README Update**:
        - Highlight installing directly via HACS search once accepted as a default repository before the custom repository instructions.
    - [x] Create and release new version tag (`v1.0.5`), update PR, and re-request review.
    - [x] Await HACS maintainer approval and merge. (Approved & merged in PR [#14032](https://github.com/hacs/default/pull/14032))

## 8. Bug Fix: Telegram Markdown Entity Parsing / Reserved Character Escaping
- [x] **Escape Reserved MarkdownV2 Characters in Telegram Notifications (Lifecycle & Generic)**:
  - **Symptom**: When routing Home Assistant lifecycle events (or messages containing markdown titles like `*[Jarvis - 23:20:35] HomeAssistant Start!*`) to a Telegram notify service, Telegram fails with:
    ```text
    telegram.error.BadRequest: Can't parse entities: character '-' is reserved and must be escaped with the preceding '\'
    homeassistant.exceptions.HomeAssistantError: Action failed. Can't parse entities: character '-' is reserved and must be escaped with the preceding '\'
    ```
  - **Root Cause**:
    - In `notification_manager.py`, when `html` was false, `prepared_title` with formatting (`*[assistant - timestamp] title*`) was passed directly without escaping reserved MarkdownV2 characters (e.g. `-`, `.`, `!`, `[`, `]`, `(`, `)`). Only `_` was previously escaped in `prepared_message`.
    - Lifecycle messages (`_send_ha_event_notification`) send formatted titles like `*[Jarvis - HH:MM:SS] HomeAssistant Start!*` with `html: False`, which triggered Telegram's strict Markdown/MarkdownV2 entity parser on unescaped hyphens and exclamation marks.
  - **Resolution**:
    - Updated `notification_manager.py` to route Telegram messages with `parse_mode: html` by default (`<b>[Assistant - HH:MM:SS] Title</b>` and `html.escape()`), eliminating entity collision on special characters (`-`, `!`, etc.).
    - If `parse_mode: markdownv2` or `markdown` is explicitly passed in the telegram payload, reserved characters are sanitized with regex character escaping.
  - **Issue in Github**:
    https://github.com/rafaalbelda/notifier_hub/issues/6



## 9. Debug Logging to Home Assistant Logs
- [x] **Emit Debug Traces to Home Assistant Logger (`_LOGGER.debug` & `CONF_DEBUG`)**:
  - Added `helpers.log_debug()` so debug traces are emitted via `_LOGGER.debug(...)` when Home Assistant debug logging is enabled for `custom_components.notifier_hub`, and via `_LOGGER.info("[DEBUG] ...")` when the integration's `debug` (`CONF_DEBUG`) option/switch is enabled.
  - Added debug traces across `NotifierHub` (`set_debug`, `acquire_players`, `dispatch`), `AlexaManager`, `GoogleManager`, `NotificationManager`, and `PhoneManager`.

## 10. Configurable Media Player Fallback (`player_fallback`)
- [ ] **Prevent Accidental Broadcasts When Explicit `media_player` Is Not Found**:
  - Add a `player_fallback` boolean option (default `true` for backward compatibility) globally in `config_flow.py` / `CONFIG_SCHEMA` / `SET_CONFIG_FIELDS` and per message in `notifier_hub.send` (root, `alexa:`, `google:`).
  - When `player_fallback: false` and an explicit `media_player` (or `player`) does not resolve to any existing entity in `AlexaManager` or `GoogleManager`, abort playback and record the error in `sensor.notifier_hub_debug` / debug logs instead of falling back to default `alexa_players` / `google_players` or all speakers.
  - When `media_player` is omitted (e.g. `alexa: true` / `google: true`), continue using configured default players normally.

## 11. Bug Fix: Wrong Language in Actions UI (`services.yaml`)
- [x] **Localize Service/Action Names and Descriptions According to User Language**:
  - **Symptom**: On the Home Assistant Actions page (`Settings > Tools > Actions`), all `notifier_hub` actions display in Spanish even when the user's account localization language is set to English (or another language).
  - **Root Cause**:
    - `custom_components/notifier_hub/services.yaml` contains hardcoded Spanish `name` and `description` strings for services and fields.
    - No `services` section exists in `custom_components/notifier_hub/translations/*.json` (`en.json`, `es.json`, `pt.json`, `pt-BR.json`), and `strings.json` is missing, so Home Assistant always falls back to the Spanish text in `services.yaml`.
  - **Resolution**:
    - Added a localized `services` section (`send` and `set_config` names, descriptions, and fields) to `translations/en.json`, `translations/es.json`, `translations/pt.json`, and `translations/pt-BR.json`.
    - Converted fallback `name`/`description` strings in `services.yaml` to English so unsupported locales default to English rather than Spanish.
  - **Issue in Github**:
    https://github.com/rafaalbelda/notifier_hub/issues/9
