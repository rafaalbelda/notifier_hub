# Notifier Hub — Referencia de configuración

[English](CONFIG.md) | [Español](CONFIG.es.md) · [Volver al README](README.es.md)

Notifier Hub combina la configuración inicial (`entry.data`), las opciones de interfaz (`entry.options`), las entidades en tiempo real (`switch.*`, `time.*`, `number.*`) y el servicio exclusivo de administradores `notifier_hub.set_config`.

## Contenido

- [Métodos de configuración](#métodos-de-configuración)
- [General](#general)
- [Personas y presencia](#personas-y-presencia)
- [Texto y eventos de Home Assistant](#texto-y-eventos-de-home-assistant)
- [Voz / TTS (Global)](#voz--tts-global)
- [Alexa](#alexa)
- [Google / Cast](#google--cast)
- [Llamadas telefónicas (`ha-sip`)](#llamadas-telefónicas-ha-sip)
- [Auto Volume y DND nocturno](#auto-volume-y-dnd-nocturno)
- [Modos de control y entidades externas](#modos-de-control-y-entidades-externas)
- [Ejemplo YAML y `notifier_hub.set_config`](#ejemplo-yaml-y-notifier_hubset_config)

---

## Métodos de configuración

1. **Interfaz de la integración**: **Ajustes > Dispositivos y servicios > Notifier Hub > Configurar** (organizado en secciones desplegables).
2. **Entidades en tiempo real**: Los interruptores (`switch.notifier_hub_*`), horas de inicio de Auto Volume (`time.notifier_hub_*`) y niveles de volumen (`number.notifier_hub_*`) actualizan y persisten la configuración en `entry.options` al instante sin recargar.
3. **Servicio `notifier_hub.set_config`** *(solo administradores)*: Actualiza en memoria en tiempo real las claves de configuración permitidas sin reiniciar Home Assistant (los cambios permanecen hasta recargar la integración o reiniciar Home Assistant).
4. **Importación YAML** *(heredado)*: `notifier_hub:` en `configuration.yaml` importa los ajustes en la configuración inicial dentro de una única entrada de integración (`entry.data`).

Orden de resolución efectivo: valores por defecto internos → `entry.data` (configuración inicial / YAML) → `entry.options` (interfaz / entidades en tiempo real) → `notifier_hub.set_config` (en memoria) → parámetros por mensaje en `notifier_hub.send`.

---

## General

| Clave | Tipo | Por defecto | UI / Runtime | Descripción |
|---|---|---|---|---|
| `personal_assistant` | `string` | `"Assistant"` | UI, `set_config`, YAML | Nombre del asistente mostrado en títulos de notificación (Telegram, `mobile_app`, notificaciones persistentes) y en `sensor.notifier_hub_personal_assistant`. |
| `debug` | `boolean` | `false` | `set_config`, YAML | Activa atributos detallados de estado y error en `sensor.notifier_hub_debug` y emite trazas `[DEBUG]` en los registros de Home Assistant. |
| `wrap_text` | `boolean` | `false` | `set_config`, YAML | Controla el ajuste de texto (`SUB_WRAP` frente a `SUB_NOWRAP`) al formatear notificaciones de texto y persistentes. |

---

## Personas y presencia

| Clave | Tipo | Por defecto | UI / Runtime | Descripción |
|---|---|---|---|---|
| `persons` | `list[entity_id]` | `[]` | UI, `set_config`, YAML | Entidades `person.*` usadas para determinar la ocupación de la casa (`binary_sensor.notifier_hub_home_occupied` y `sensor.notifier_hub_home_people`). |
| `location_tracker` | `entity_id` | `""` | UI, `set_config`, YAML | Entidad de presencia alternativa (`group`, `person`, `device_tracker` o `sensor`) usada cuando `persons` está vacío. |

---

## Texto y eventos de Home Assistant

| Clave | Tipo | Por defecto | UI / Runtime | Descripción |
|---|---|---|---|---|
| `text_notifications` | `boolean` | `true` | UI, Switch, `set_config`, YAML | Activa o desactiva el envío de texto mediante servicios `notify.*`. |
| `screen_notifications` | `boolean` | `true` | UI, Switch, `set_config`, YAML | Activa o desactiva las notificaciones persistentes en Home Assistant (`no_show` permite omitirla por mensaje). |
| `notify_services` | `list[string]` | `[]` | UI, `set_config`, YAML | Servicios `notify.*` o entidades `notify.*` por defecto cuando `notify: true`. Si está vacío, usa `persistent_notification`. En la UI se divide en servicios y entidades destino. |
| `ha_event_notifications` | `boolean` | `true` | UI, Switch, `set_config`, YAML | Activa o desactiva avisos del ciclo de vida de Home Assistant (`started`, `stop`, `final_write`, `close`, `restart`). |
| `ha_event_notify_services` | `list[string]` | `[]` | UI, `set_config`, YAML | Destinos `notify.*` dedicados para eventos de HA. Si está vacío, usa `notify_services` como fallback. En la UI se divide en servicios y entidades destino. |

---

## Voz / TTS (Global)

| Clave | Tipo | Por defecto | UI / Runtime | Descripción |
|---|---|---|---|---|
| `speech_notifications` | `boolean` | `true` | UI, Switch, `set_config`, YAML | Interruptor maestro para todos los canales de voz/TTS (Alexa y Google). |
| `speech_home_only` | `boolean` | `false` | UI, Switch, `set_config`, YAML | Añade un requisito implícito de `location: home` a los canales de voz cuando está activo (salvo si `guest_mode` o `priority` están activos). |
| `resume_media` | `boolean` | `false` | UI, `set_config`, YAML | Captura el estado previo de los `media_player` antes del TTS/`play_media` e intenta reanudar la reproducción tras restaurar el volumen. |
| `greeting_enabled` | `boolean` | `false` | UI, Switch, `set_config`, YAML | Activa saludos aleatorios/contextuales al inicio de los mensajes de voz/TTS (Alexa, Google, teléfono). |
| `greeting_contextual` | `boolean` | `true` | UI, `set_config`, YAML | Selecciona saludos de `morning` (`early_morning`/`morning`), `afternoon` (`afternoon`) o `evening` (`evening`/`night`/`late_night`) según la franja horaria actual de Auto Volume (`day_period_key`). Si es `false`, usa `generic`. |
| `greeting_pool` | `list` / `dict` | `None` | `set_config`, YAML | Lista personalizada de saludos (`["Hola", "Atención"]`) o mapa por franja (`{"morning": [...], "afternoon": [...], "evening": [...]}`). Si es `None`, usa los pools integrados multiidioma (`es`, `en`, `pt`, `pt-BR`). También puede sobrescribirse por mensaje con `greeting` / `greeting_pool`. |
| `default_language` | `string` | `"es-ES"` | UI, `set_config`, YAML | Idioma/locale por defecto para TTS, SSML y llamadas telefónicas (p. ej. `es-ES`, `en-US`, `pt-BR`). |
| `default_volume` | `float` (`0.0–1.0`) | `0.30` | UI, `set_config`, YAML | Volumen TTS de respaldo cuando Auto Volume está desactivado y no se indica `volume` en el mensaje. |
| `tts_wait_time` | `float` (`0.0–60.0`) | `3.0` | UI, `set_config`, YAML | Margen adicional (segundos) sumado a la duración estimada del habla antes de restaurar el volumen. |
| `voice_clean` | `boolean` | `true` | `set_config`, YAML | Elimina Markdown, URLs, emojis y prefijos técnicos al hablar cuando no se pasa `message_tts`. |
| `voice_substitutions` | `dict` / `list` | `None` | `set_config`, YAML | Reemplazos regex/texto personalizados aplicados antes de hablar cuando `voice_clean` está activo (acepta diccionario `{patrón: reemplazo}`, `[[patrón, reemplazo]]` o `[{"pattern": ..., "replacement": ...}]`). |

---

## Alexa

| Clave | Tipo | Por defecto | UI / Runtime | Descripción |
|---|---|---|---|---|
| `alexa_notifications` | `boolean` | `true` | UI, Switch, `set_config`, YAML | Activa o desactiva el canal de Alexa. |
| `alexa_players` | `list[entity_id]` | `[]` | UI, `set_config`, YAML | Entidades `media_player.*` o `notify.*` de Alexa usadas por defecto cuando `alexa: true` o no se indica `media_player` en el mensaje (compatible con *Alexa Media Player* y la integración oficial *Alexa Devices*). |

---

## Google / Cast

| Clave | Tipo | Por defecto | UI / Runtime | Descripción |
|---|---|---|---|---|
| `google_notifications` | `boolean` | `true` | UI, Switch, `set_config`, YAML | Activa o desactiva el canal de Google/Cast. |
| `google_players` | `list[entity_id]` | `[]` | UI, `set_config`, YAML | Entidades `media_player.*` de Google/Cast por defecto. |
| `google_notify_service` | `string` | `"google_assistant"` | UI, `set_config`, YAML | Servicio `notify.*` usado por defecto cuando `google` se llama con `mode: notify` / `assistant`. |
| `google_tts_service` | `string` | `"google_translate_say"` | UI, `set_config`, YAML | Servicio TTS o entidad `tts.*` por defecto para reproducción TTS en Google/Cast. |

---

## Llamadas telefónicas (`ha-sip`)

| Clave | Tipo | Por defecto | UI / Runtime | Descripción |
|---|---|---|---|---|
| `phone_notifications` | `boolean` | `false` | UI, Switch, `set_config`, YAML | Activa o desactiva las llamadas SIP salientes mediante el add-on `ha-sip`. |
| `sip_server_name` | `string` | `"fritz.box:5060"` | UI, `set_config`, YAML | Host y puerto del servidor SIP usado para construir `sip:<numero>@<sip_server_name>`. |
| `called_number` | `string` | `""` | `set_config`, YAML | Número de teléfono de destino por defecto cuando no se indica en el mensaje. |

---

## Auto Volume y DND nocturno

| Clave | Tipo | Por defecto | UI / Runtime | Descripción |
|---|---|---|---|---|
| `auto_volume` | `boolean` | `false` | UI, Switch, `set_config`, YAML | Activa el cálculo de volumen por franja horaria (`sensor.notifier_hub_day_period` y `sensor.notifier_hub_day_period_volume`). |
| `auto_volume_control_players` | `boolean` | `true` | UI, Switch, `set_config`, YAML | Si está activo, ajusta también los reproductores configurados cada 5 minutos y al cambiar de franja. Si está inactivo, solo actúa como volumen TTS por defecto en mensajes del hub. |
| `night_dnd` | `boolean` | `false` | UI, Switch, `set_config`, YAML | Activa automáticamente el modo No Molestar durante las franjas `Noche` (`night`) y `Altas horas` (`late_night`). |
| `auto_volume_exclude_players` | `list[entity_id]` | `[]` | UI, `set_config`, YAML | Entidades `media_player.*` excluidas de los ajustes automáticos de volumen en segundo plano. |

### Franjas de Auto Volume

Cada franja dispone de una entidad editable `time.notifier_hub_<franja>_start` (hora de inicio, `HH:MM:SS`) y `number.notifier_hub_<franja>_volume` (volumen `0–100`), también modificables mediante `set_config`:

| Clave de franja | Etiqueta | Inicio por defecto (`auto_volume_<franja>_time`) | Volumen por defecto (`auto_volume_<franja>_volume`) |
|---|---|---|---|
| `late_night` | Altas horas | `01:00:00` | `10` |
| `early_morning` | Primera hora | `05:00:00` | `20` |
| `morning` | Mañana | `07:00:00` | `30` |
| `afternoon` | Tarde | `12:00:00` | `40` |
| `evening` | Atardecer | `18:00:00` | `30` |
| `night` | Noche | `22:00:00` | `20` |

---

## Modos de control y entidades externas

| Clave | Tipo | Por defecto | UI / Runtime | Descripción |
|---|---|---|---|---|
| `dnd_mode` | `boolean` | `false` | Switch, `set_config` | Bloquea TTS y llamadas telefónicas (salvo que `priority` esté activo). |
| `guest_mode` | `boolean` | `false` | Switch, `set_config` | Omite la comprobación de ubicación para notificaciones de voz. |
| `priority_message` | `boolean` | `false` | Switch, `set_config` | Fuerza que el siguiente mensaje ignore interruptores, ubicación y DND (vuelve automáticamente a `off` tras el envío). |
| `dnd_entity` | `entity_id` | `"switch.notifier_hub_dnd"` | `set_config`, YAML | Entidad booleana externa usada para leer el estado de No Molestar. |
| `guest_mode_entity` | `entity_id` | `"switch.notifier_hub_guest_mode"` | `set_config`, YAML | Entidad booleana externa usada para leer el estado de Modo Invitados. |
| `priority_message_entity` | `entity_id` | `"switch.notifier_hub_priority_message"` | `set_config`, YAML | Entidad booleana externa usada para leer el estado de Prioridad. |

---

## Ejemplo YAML y `notifier_hub.set_config`

### `notifier_hub.set_config` (actualización en tiempo real)

```yaml
action: notifier_hub.set_config
data:
  auto_volume: true
  auto_volume_control_players: true
  config:
    default_language: "es-ES"
    default_volume: 0.35
    tts_wait_time: 3.0
    speech_home_only: true
    night_dnd: true
    auto_volume_night_time: "22:30:00"
    auto_volume_night_volume: 15
    greeting_enabled: true
    greeting_contextual: true
    greeting_pool:
      morning: ["Buenos días", "Hola, buenos días"]
      afternoon: ["Buenas tardes", "Atención"]
      evening: ["Buenas noches", "Disculpa la molestia"]
```

### `configuration.yaml` (importación inicial)

```yaml
notifier_hub:
  personal_assistant: "Jarvis"
  persons:
    - person.ana
    - person.luis
  notify_services:
    - notify.mobile_app_ana
    - notify.telegram_casa
  alexa_players:
    - media_player.echo_salon
  google_players:
    - media_player.nest_cocina
  default_language: "es-ES"
  default_volume: 0.35
  tts_wait_time: 3.0
  auto_volume: true
  night_dnd: true
  greeting_enabled: true
  greeting_contextual: true
  greeting_pool:
    morning:
      - "Buenos días"
      - "Hola, buenos días"
    afternoon:
      - "Buenas tardes"
      - "Atención"
    evening:
      - "Buenas noches"
      - "Disculpa la molestia"
```
