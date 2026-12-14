# Notifier Hub — Examples & Samples

[English](SAMPLES.md) | [Español](SAMPLES.es.md) · [Back to README](README.md)

This document provides practical YAML examples for every notification channel and option supported by `notifier_hub.send`, `notifier_hub.set_config`, and the legacy `notifier` event.

## Contents

- [Basic & Persistent Notifications](#basic--persistent-notifications)
- [Text Notifications (`notify.*`)](#text-notifications-notify)
  - [Selecting Services & Targets](#selecting-services--targets)
  - [Telegram](#telegram)
  - [Home Assistant Companion (`mobile_app`)](#home-assistant-companion-mobile_app)
  - [Pushover](#pushover)
  - [Discord](#discord)
- [Actionable Confirmations & Escalation](#actionable-confirmations--escalation)
- [Voice Text Options (`message_tts`, `voice_clean`, `voice_substitutions`)](#voice-text-options-message_tts-voice_clean-voice_substitutions)
- [Alexa Notifications](#alexa-notifications)
  - [TTS & Announce](#tts--announce)
  - [SSML, Voices, Prosody & Effects](#ssml-voices-prosody--effects)
  - [Push & Drop-in](#push--drop-in)
  - [Media Playback](#media-playback)
- [Google / Cast Notifications](#google--cast-notifications)
- [Phone Calls (`ha-sip`)](#phone-calls-ha-sip)
- [Multi-Channel Critical Alert](#multi-channel-critical-alert)
- [Runtime Configuration (`notifier_hub.set_config`)](#runtime-configuration-notifier_hubset_config)
- [Legacy AppDaemon Event (`event: notifier`)](#legacy-appdaemon-event-event-notifier)

---

## Basic & Persistent Notifications

### Default delivery (configured `notify_services` + persistent notification)

```yaml
action: notifier_hub.send
data:
  title: "Washing Machine"
  message: "The washing machine cycle has finished."
```

### Without persistent notification (`no_show: true`)

```yaml
action: notifier_hub.send
data:
  title: "Reminder"
  message: "Take out the trash."
  no_show: true
```

### Persistent notification only (`notify: false`)

```yaml
action: notifier_hub.send
data:
  title: "System Info"
  message: "Nightly backup completed."
  notify: false
```

### Location filter (`location`)

Only sends text notifications if the configured `persons` (or `location_tracker`) match the requested state:

```yaml
action: notifier_hub.send
data:
  title: "Welcome"
  message: "You are at home."
  location: "home"
```

### Priority override (`priority: true`)

Bypasses channel toggles, location filters, and Do Not Disturb:

```yaml
action: notifier_hub.send
data:
  title: "Water Leak!"
  message: "Leak detected under the kitchen sink."
  priority: true
```

---

## Text Notifications (`notify.*`)

### Selecting Services & Targets

#### Explicit list or comma-separated string

```yaml
action: notifier_hub.send
data:
  title: "Doorbell"
  message: "Someone is at the front door."
  notify:
    - notify.mobile_app_phone
    - notify.telegram_home
```

```yaml
action: notifier_hub.send
data:
  title: "Doorbell"
  message: "Someone is at the front door."
  notify: "mobile_app_phone, telegram_home"
```

#### Specific `target` (e.g. Telegram chat IDs)

```yaml
action: notifier_hub.send
data:
  title: "Direct Message"
  message: "Only for specific recipients."
  notify: notify.telegram_bot
  target:
    - 123456789
    - -987654321
```

---

### Telegram

#### HTML formatting (`html: true`)

Notifier Hub defaults Telegram to `parse_mode: html`. Enable `html: true` when your message already contains HTML tags (`<b>`, `<i>`, `<code>`, `<a>`):

```yaml
action: notifier_hub.send
data:
  title: "Energy Report"
  message: "Today's usage: <b>12.4 kWh</b> (<i>Solar: 65%</i>)"
  notify: notify.telegram_home
  html: true
```

#### Explicit `parse_mode` (`markdown` or `markdownv2`)

```yaml
action: notifier_hub.send
data:
  title: "Server Status"
  message: "CPU load is normal (12%)."
  notify: notify.telegram_home
  telegram:
    parse_mode: markdownv2
    disable_notification: true
```

#### Image with custom `caption` and `link`

```yaml
action: notifier_hub.send
data:
  title: "Front Camera"
  message: "Motion detected at the entrance."
  notify: notify.telegram_home
  image: "/config/www/snapshots/front_door.jpg"
  caption: "Snapshot from the front door camera"
  link: "https://example.homeassistant.local/lovelace/cameras"
```

---

### Home Assistant Companion (`mobile_app`)

#### Actionable buttons (`actions`) and snapshot image (`image`)

```yaml
action: notifier_hub.send
data:
  title: "Garage Door"
  message: "The garage door has been open for 15 minutes."
  notify: notify.mobile_app_phone
  image: "/config/www/snapshots/garage.jpg"
  actions:
    - action: "CLOSE_GARAGE"
      title: "Close Garage"
    - action: "URI"
      title: "Open Cameras"
      uri: "/lovelace/cameras"
```

#### Companion options (`mobile` dictionary)

Includes `tag`, `group`, `channel`, `importance`, and Android TTS (`tts: true`):

```yaml
action: notifier_hub.send
data:
  title: "Front Door"
  message: "Package delivered at **14:32**."
  notify: notify.mobile_app_phone
  mobile:
    tag: "front_door_delivery"
    group: "deliveries"
    channel: "Alerts"
    importance: high
    tts: true
    tts_text: "Package delivered at the front door."
    voice_clean: true
```

#### RAW Companion App commands (`command_*` / `raw: true`)

Native Companion App commands (`command_*`, `clear_notification`, `request_location_update`) automatically bypass text formatting, persistent notifications, confirmation tracking, and non-mobile targets:

```yaml
action: notifier_hub.send
data:
  message: "command_volume_level"
  notify: notify.mobile_app_phone
  mobile:
    command: 15
    media_stream: "music_stream"
```

Use `raw: true` (inside `mobile:` or at the root) to pass any payload through untouched without the `[Assistant - HH:MM:SS]` title prefix or text substitutions:

```yaml
action: notifier_hub.send
data:
  title: "Exact Title"
  message: "Unformatted   message"
  notify: notify.mobile_app_phone
  mobile:
    raw: true
    ttl: 0
    priority: "high"
```

---

### Pushover

```yaml
action: notifier_hub.send
data:
  title: "NAS Alert"
  message: "Disk temperature exceeded 55°C."
  notify: notify.pushover
  priority: 1
  image: "/config/www/nas_status.png"
  pushover:
    sound: siren
    expire: 300
    retry: 60
```

---

### Discord

```yaml
action: notifier_hub.send
data:
  title: "Home Assistant Update"
  message: "A new core update is available."
  notify: notify.discord_alerts
  link: "https://www.home-assistant.io/blog/"
  image: "https://www.home-assistant.io/images/default-social.png"
  discord:
    embed:
      color: 3447003
      author:
        name: "Notifier Hub"
```

---

## Actionable Confirmations & Escalation

### Simple confirmation (`confirmation: true`)

Adds a confirmation button to `mobile_app` notifications and tracks `sensor.notifier_hub_confirmation`:

```yaml
action: notifier_hub.send
data:
  title: "Medication"
  message: "Time to take your evening medication."
  notify: notify.mobile_app_phone
  confirmation: true
```

### Confirmation with custom ID, timeout, and single escalation (`escalate`)

```yaml
action: notifier_hub.send
data:
  title: "Front Door Unlocked"
  message: "The front door is still unlocked."
  notify: notify.mobile_app_phone
  confirmation:
    id: "front_door_lock_check"
    random_id: true
    action: "CONFIRM_DOOR_LOCKED"
    title: "Already Locked"
    timeout: 180
    tag: "door_lock_alert"
    persistent_notification_id: "door_lock_alert_persistent"
    escalate:
      message: "Reminder: the front door is still unlocked."
      alexa:
        media_player: media_player.echo_living_room
        type: announce
        volume: 0.5
```

### Multi-step escalation (`escalation` list)

```yaml
action: notifier_hub.send
data:
  title: "Water Valve"
  message: "Garden irrigation has been running for 45 minutes."
  notify: notify.mobile_app_phone
  confirmation:
    id: "garden_irrigation"
    title: "Turned Off"
    timeout: 120
    escalation:
      - message: "Escalation 1: Garden irrigation is still active."
        google:
          media_player: media_player.nest_kitchen
          volume: 0.55
      - message: "Escalation 2: Calling phone about garden irrigation."
        phone: true
        priority: true
```

### Automation listening to `notifier_hub_confirmation`

```yaml
alias: "React to confirmation result"
triggers:
  - trigger: event
    event_type: notifier_hub_confirmation
actions:
  - choose:
      - conditions:
          - condition: template
            value_template: "{{ trigger.event.data.status == 'confirmed' }}"
        sequence:
          - action: system_log.write
            data:
              message: "Confirmed by {{ trigger.event.data.confirmed_by }}"
      - conditions:
          - condition: template
            value_template: "{{ trigger.event.data.status == 'expired' }}"
        sequence:
          - action: system_log.write
            data:
              message: "Confirmation {{ trigger.event.data.id }} expired"
```

---

## Voice Text Options (`message_tts`, `voice_clean`, `voice_substitutions`)

### Separate text for screen vs. speech (`message_tts`)

```yaml
action: notifier_hub.send
data:
  title: "Weather Alert"
  message: "⚠️ **Rain expected** at 18:00 — see https://weather.example.com"
  message_tts: "Rain is expected at six PM."
  notify: true
  alexa: true
```

### Disable automatic voice cleaning (`voice_clean: false`)

```yaml
action: notifier_hub.send
data:
  message: "Error code 404 on sensor A-1."
  notify: false
  voice_clean: false
  google: true
```

### Per-message `voice_substitutions`

```yaml
action: notifier_hub.send
data:
  message: "HA CPU temp is 62°C."
  notify: false
  voice_substitutions:
    "\\bHA\\b": "Home Assistant"
    "°C": " degrees Celsius"
  alexa: true
```

### Randomized & contextual greetings (`greeting`, `greeting_pool`)

```yaml
action: notifier_hub.send
data:
  message: "Dinner is ready."
  notify: false
  greeting: true
  greeting_pool:
    morning: ["Good morning", "Morning"]
    afternoon: ["Good afternoon", "Hey there"]
    evening: ["Good evening", "Excuse me"]
  alexa: true
  google: true
```

Force a fixed greeting or suppress global greetings per message:

```yaml
action: notifier_hub.send
data:
  message: "Water leak detected."
  notify: false
  greeting: "Attention"
  alexa: true
```

```yaml
action: notifier_hub.send
data:
  message: "Silent reminder without greeting."
  notify: false
  greeting: false
  google: true
```

---

## Alexa Notifications

### Simple (`alexa: true`)

Uses default `alexa_players`, `default_language`, and Auto Volume / `default_volume`:

```yaml
action: notifier_hub.send
data:
  message: "Dinner is ready."
  notify: false
  alexa: true
```

### Official Alexa Devices (`notify.*` entities)

Routes to `notify.send_message` (resolving sibling `speak`/`announce` entities and associated `media_player` volume automatically):

```yaml
action: notifier_hub.send
data:
  message: "The washing machine has finished."
  notify: false
  alexa:
    media_player: notify.echo_living_room_speak
    type: announce
    volume: 0.5
```

### TTS & Announce

```yaml
action: notifier_hub.send
data:
  title: "Announcement"
  message: "Time to leave for school."
  notify: false
  alexa:
    media_player:
      - media_player.echo_living_room
      - media_player.echo_kitchen
    type: announce
    method: all
    volume: 0.45
    wait_time: 4
    language: "en-US"
    priority: true
```

### Use `auto_volumes: true` (do not skip when volume is 0)

```yaml
action: notifier_hub.send
data:
  message: "Checking auto volume behavior."
  notify: false
  alexa:
    auto_volumes: true
    type: tts
```

### SSML, Voices, Prosody & Effects

```yaml
action: notifier_hub.send
data:
  message: "Good evening! Everyone is asleep."
  notify: false
  alexa:
    media_player: media_player.echo_bedroom
    type: tts
    ssml: true
    voice: "Matthew"
    language: "en-US"
    rate: 90
    pitch: -5
    ssml_volume: 0
    whisper: true
    volume: 0.25
```

### SSML with audio sound effect (`audio`)

```yaml
action: notifier_hub.send
data:
  message: "Someone is at the gate."
  notify: false
  alexa:
    media_player: media_player.echo_living_room
    ssml: true
    audio: "soundbank://soundlibrary/home/amzn_sfx_doorbell_chime_01"
```

### Push & Drop-in

```yaml
action: notifier_hub.send
data:
  title: "Alexa Push"
  message: "Check the oven."
  notify: false
  alexa:
    media_player: media_player.echo_kitchen
    push: true
    title: "Kitchen Timer"
```

```yaml
action: notifier_hub.send
data:
  title: "Drop-in"
  message: "Dinner is ready."
  notify: false
  alexa:
    media_player: media_player.echo_kids_room
    type: dropin
```

### Media Playback (`media_content_id`)

```yaml
action: notifier_hub.send
data:
  message: "Playing morning playlist"
  notify: false
  alexa:
    media_player: media_player.echo_living_room
    media_content_id: "relaxing jazz"
    media_content_type: "AMAZON_MUSIC"
    volume: 0.35
    extra: 0
```

---

## Google / Cast Notifications

### Simple (`google: true`)

```yaml
action: notifier_hub.send
data:
  message: "The laundry is done."
  notify: false
  google: true
```

### Snapshot and resume previous playback (`resume: true`)

```yaml
action: notifier_hub.send
data:
  message: "Dinner is ready."
  notify: false
  google:
    media_player: media_player.nest_kitchen
    volume: 0.5
    resume: true
```

### Custom player, TTS service/entity, language, and volume

```yaml
action: notifier_hub.send
data:
  message: "Front gate opened."
  notify: false
  google:
    media_player:
      - media_player.nest_living_room
      - media_player.nest_office
    tts_service: "tts.cloud_say"
    tts_entity: "tts.google_en_com"
    language: "en-US"
    volume: 0.5
    wait_time: 3.5
    priority: true
```

### Google Assistant Notify Mode (`mode: notify`)

```yaml
action: notifier_hub.send
data:
  message: "Broadcast: movie night starts in 5 minutes."
  notify: false
  google:
    mode: notify
    notify_service: "notify.google_assistant_sdk"
```

### Media Playback (`media_content_id`)

```yaml
action: notifier_hub.send
data:
  message: "Playing chime"
  notify: false
  google:
    media_player: media_player.nest_hallway
    media_content_id: "https://example.homeassistant.local/local/sounds/chime.mp3"
    media_content_type: "music"
```

---

## Phone Calls (`ha-sip`)

### Simple call using configured `called_number`

```yaml
action: notifier_hub.send
data:
  message: "Attention! The house alarm has been triggered."
  notify: false
  phone: true
  priority: true
```

### Call to a specific number (`called_number`)

```yaml
action: notifier_hub.send
data:
  message: "Smoke detected in the garage."
  notify: false
  phone: true
  called_number: "+34600112233"
  priority: true
```

---

## Multi-Channel Critical Alert

Combines text notifications, image, actionable confirmation with escalation, Alexa, Google, and a phone call:

```yaml
action: notifier_hub.send
data:
  title: "Security Alert"
  message: "Motion detected in the backyard while away."
  message_tts: "Alert. Motion detected in the backyard."
  priority: true
  image: "/config/www/snapshots/backyard.jpg"
  notify:
    - notify.mobile_app_phone
    - notify.telegram_home
  confirmation:
    id: "backyard_motion"
    title: "False Alarm"
    timeout: 120
    escalate:
      message: "Unconfirmed backyard motion alert!"
      phone: true
  alexa:
    media_player: media_player.echo_living_room
    type: announce
    volume: 0.6
  google:
    media_player: media_player.nest_kitchen
    volume: 0.6
```

---

## Runtime Configuration (`notifier_hub.set_config`)

### Toggle Auto Volume flags

```yaml
action: notifier_hub.set_config
data:
  auto_volume: true
  auto_volume_control_players: true
```

### Update allowed configuration keys at runtime (admin only)

```yaml
action: notifier_hub.set_config
data:
  config:
    dnd_mode: false
    guest_mode: true
    default_volume: 0.4
    tts_wait_time: 3.5
    auto_volume_night_time: "23:00:00"
    auto_volume_night_volume: 20
```

### Enable debug attributes and `[DEBUG]` log traces

```yaml
action: notifier_hub.set_config
data:
  config:
    debug: true
```

---

## Legacy AppDaemon Event (`event: notifier`)

For backward compatibility with automations migrated from AppDaemon:

```yaml
event: notifier
event_data:
  title: "Washing Machine"
  message: "The washing machine has finished."
  notify: true
  alexa:
    media_player: media_player.echo_living_room
    type: announce
    method: all
    volume: 0.4
```
