# Notifier Hub — Ejemplos de uso

[English](SAMPLES.md) | [Español](SAMPLES.es.md) · [Volver al README](README.es.md)

Este documento reúne ejemplos prácticos en YAML para cada canal de notificación y opción compatible con `notifier_hub.send`, `notifier_hub.set_config` y el evento heredado `notifier`.

## Contenido

- [Notificaciones básicas y persistentes](#notificaciones-básicas-y-persistentes)
- [Notificaciones de texto (`notify.*`)](#notificaciones-de-texto-notify)
  - [Selección de servicios y destinatarios](#selección-de-servicios-y-destinatarios)
  - [Telegram](#telegram)
  - [Home Assistant Companion (`mobile_app`)](#home-assistant-companion-mobile_app)
  - [Pushover](#pushover)
  - [Discord](#discord)
- [Confirmaciones accionables y escalado](#confirmaciones-accionables-y-escalado)
- [Opciones de texto para voz (`message_tts`, `voice_clean`, `voice_substitutions`)](#opciones-de-texto-para-voz-message_tts-voice_clean-voice_substitutions)
- [Notificaciones en Alexa](#notificaciones-en-alexa)
  - [TTS y Announce](#tts-y-announce)
  - [SSML, voces, prosodia y efectos](#ssml-voces-prosodia-y-efectos)
  - [Push y Drop-in](#push-y-drop-in)
  - [Reproducción multimedia](#reproducción-multimedia)
- [Notificaciones en Google / Cast](#notificaciones-en-google--cast)
- [Llamadas telefónicas (`ha-sip`)](#llamadas-telefónicas-ha-sip)
- [Alerta crítica multicanal](#alerta-crítica-multicanal)
- [Configuración en tiempo real (`notifier_hub.set_config`)](#configuración-en-tiempo-real-notifier_hubset_config)
- [Evento heredado de AppDaemon (`event: notifier`)](#evento-heredado-de-appdaemon-event-notifier)

---

## Notificaciones básicas y persistentes

### Envío por defecto (`notify_services` configurados + notificación persistente)

```yaml
action: notifier_hub.send
data:
  title: "Lavadora"
  message: "El ciclo de la lavadora ha terminado."
```

### Sin notificación persistente (`no_show: true`)

```yaml
action: notifier_hub.send
data:
  title: "Recordatorio"
  message: "Saca la basura."
  no_show: true
```

### Solo notificación persistente (`notify: false`)

```yaml
action: notifier_hub.send
data:
  title: "Información del sistema"
  message: "Copia de seguridad nocturna completada."
  notify: false
```

### Filtro de ubicación (`location`)

Solo envía notificaciones de texto si las entidades `persons` configuradas (o `location_tracker`) coinciden con el estado indicado:

```yaml
action: notifier_hub.send
data:
  title: "Bienvenido"
  message: "Estás en casa."
  location: "home"
```

### Prioridad (`priority: true`)

Omite los interruptores de canal, filtros de ubicación y el modo No Molestar:

```yaml
action: notifier_hub.send
data:
  title: "¡Fuga de agua!"
  message: "Se ha detectado agua debajo del fregadero."
  priority: true
```

---

## Notificaciones de texto (`notify.*`)

### Selección de servicios y destinatarios

#### Lista explícita o cadena separada por comas

```yaml
action: notifier_hub.send
data:
  title: "Timbre"
  message: "Hay alguien en la puerta principal."
  notify:
    - notify.mobile_app_telefono
    - notify.telegram_casa
```

```yaml
action: notifier_hub.send
data:
  title: "Timbre"
  message: "Hay alguien en la puerta principal."
  notify: "mobile_app_telefono, telegram_casa"
```

#### Destinatario específico (`target`, p. ej. IDs de chat de Telegram)

```yaml
action: notifier_hub.send
data:
  title: "Mensaje directo"
  message: "Solo para destinatarios concretos."
  notify: notify.telegram_bot
  target:
    - 123456789
    - -987654321
```

---

### Telegram

#### Formato HTML (`html: true`)

Notifier Hub usa `parse_mode: html` por defecto en Telegram. Activa `html: true` cuando el mensaje ya contenga etiquetas HTML (`<b>`, `<i>`, `<code>`, `<a>`):

```yaml
action: notifier_hub.send
data:
  title: "Informe de energía"
  message: "Consumo de hoy: <b>12.4 kWh</b> (<i>Solar: 65%</i>)"
  notify: notify.telegram_casa
  html: true
```

#### `parse_mode` explícito (`markdown` o `markdownv2`)

```yaml
action: notifier_hub.send
data:
  title: "Estado del servidor"
  message: "La carga de CPU es normal (12%)."
  notify: notify.telegram_casa
  telegram:
    parse_mode: markdownv2
    disable_notification: true
```

#### Imagen con `caption` y `link` personalizados

```yaml
action: notifier_hub.send
data:
  title: "Cámara entrada"
  message: "Movimiento detectado en la entrada."
  notify: notify.telegram_casa
  image: "/config/www/snapshots/entrada.jpg"
  caption: "Captura de la cámara de la entrada"
  link: "https://ejemplo.homeassistant.local/lovelace/camaras"
```

---

### Home Assistant Companion (`mobile_app`)

#### Botones de acción (`actions`) e imagen (`image`)

```yaml
action: notifier_hub.send
data:
  title: "Puerta del garaje"
  message: "La puerta del garaje lleva 15 minutos abierta."
  notify: notify.mobile_app_telefono
  image: "/config/www/snapshots/garaje.jpg"
  actions:
    - action: "CLOSE_GARAGE"
      title: "Cerrar garaje"
    - action: "URI"
      title: "Ver cámaras"
      uri: "/lovelace/camaras"
```

#### Opciones de Companion (diccionario `mobile`)

Incluye `tag`, `group`, `channel`, `importance` y TTS en Android (`tts: true`):

```yaml
action: notifier_hub.send
data:
  title: "Puerta principal"
  message: "Paquete entregado a las **14:32**."
  notify: notify.mobile_app_telefono
  mobile:
    tag: "entrega_puerta"
    group: "entregas"
    channel: "Alertas"
    importance: high
    tts: true
    tts_text: "Paquete entregado en la puerta principal."
    voice_clean: true
```

#### Comandos RAW de Companion App (`command_*` / `raw: true`)

Los comandos nativos de Home Assistant Companion App (`command_*`, `clear_notification`, `request_location_update`) omiten automáticamente el formateo de texto, las notificaciones persistentes, el seguimiento de confirmaciones y los destinos que no sean móviles:

```yaml
action: notifier_hub.send
data:
  message: "command_volume_level"
  notify: notify.mobile_app_telefono
  mobile:
    command: 15
    media_stream: "music_stream"
```

Usa `raw: true` (dentro de `mobile:` o en la raíz) para enviar cualquier payload intacto, sin el prefijo `[Assistant - HH:MM:SS]` ni sustituciones de texto:

```yaml
action: notifier_hub.send
data:
  title: "Título exacto"
  message: "Mensaje   sin formatear"
  notify: notify.mobile_app_telefono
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
  title: "Alerta NAS"
  message: "La temperatura del disco superó los 55°C."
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
  title: "Actualización de Home Assistant"
  message: "Hay una nueva actualización de Core disponible."
  notify: notify.discord_alertas
  link: "https://www.home-assistant.io/blog/"
  image: "https://www.home-assistant.io/images/default-social.png"
  discord:
    embed:
      color: 3447003
      author:
        name: "Notifier Hub"
```

---

## Confirmaciones accionables y escalado

### Confirmación simple (`confirmation: true`)

Añade un botón de confirmación a notificaciones `mobile_app` y actualiza `sensor.notifier_hub_confirmation`:

```yaml
action: notifier_hub.send
data:
  title: "Medicación"
  message: "Hora de tomar la medicación de la noche."
  notify: notify.mobile_app_telefono
  confirmation: true
```

### Confirmación con ID personalizado, tiempo límite y escalado único (`escalate`)

```yaml
action: notifier_hub.send
data:
  title: "Puerta sin cerrar"
  message: "La puerta principal sigue desbloqueada."
  notify: notify.mobile_app_telefono
  confirmation:
    id: "comprobacion_cerradura"
    random_id: true
    action: "CONFIRM_DOOR_LOCKED"
    title: "Ya está cerrada"
    timeout: 180
    tag: "alerta_cerradura"
    persistent_notification_id: "alerta_cerradura_persistente"
    escalate:
      message: "Recordatorio: la puerta principal sigue desbloqueada."
      alexa:
        media_player: media_player.echo_salon
        type: announce
        volume: 0.5
```

### Escalado en varios pasos (lista `escalation`)

```yaml
action: notifier_hub.send
data:
  title: "Válvula de riego"
  message: "El riego del jardín lleva 45 minutos encendido."
  notify: notify.mobile_app_telefono
  confirmation:
    id: "riego_jardin"
    title: "Apagado"
    timeout: 120
    escalation:
      - message: "Escalado 1: El riego del jardín sigue activo."
        google:
          media_player: media_player.nest_cocina
          volume: 0.55
      - message: "Escalado 2: Llamando por teléfono por el riego del jardín."
        phone: true
        priority: true
```

### Automatización escuchando el evento `notifier_hub_confirmation`

```yaml
alias: "Reaccionar al resultado de confirmación"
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
              message: "Confirmado por {{ trigger.event.data.confirmed_by }}"
      - conditions:
          - condition: template
            value_template: "{{ trigger.event.data.status == 'expired' }}"
        sequence:
          - action: system_log.write
            data:
              message: "La confirmación {{ trigger.event.data.id }} ha caducado"
```

---

## Opciones de texto para voz (`message_tts`, `voice_clean`, `voice_substitutions`)

### Texto distinto para pantalla y para voz (`message_tts`)

```yaml
action: notifier_hub.send
data:
  title: "Aviso meteorológico"
  message: "⚠️ **Se espera lluvia** a las 18:00 — ver https://tiempo.ejemplo.com"
  message_tts: "Se espera lluvia a las seis de la tarde."
  notify: true
  alexa: true
```

### Desactivar la limpieza automática de voz (`voice_clean: false`)

```yaml
action: notifier_hub.send
data:
  message: "Código de error 404 en el sensor A-1."
  notify: false
  voice_clean: false
  google: true
```

### Sustituciones de voz por mensaje (`voice_substitutions`)

```yaml
action: notifier_hub.send
data:
  message: "Temp CPU HA: 62°C."
  notify: false
  voice_substitutions:
    "\\bHA\\b": "Home Assistant"
    "°C": " grados centígrados"
  alexa: true
```

### Saludos aleatorios y contextuales (`greeting`, `greeting_pool`)

```yaml
action: notifier_hub.send
data:
  message: "La cena está lista."
  notify: false
  greeting: true
  greeting_pool:
    morning: ["Buenos días", "Hola, buenos días"]
    afternoon: ["Buenas tardes", "Atención"]
    evening: ["Buenas noches", "Disculpa la molestia"]
  alexa: true
  google: true
```

Forzar un saludo concreto o suprimir el saludo global en un mensaje:

```yaml
action: notifier_hub.send
data:
  message: "Fuga de agua detectada."
  notify: false
  greeting: "Atención"
  alexa: true
```

```yaml
action: notifier_hub.send
data:
  message: "Recordatorio sin saludo previo."
  notify: false
  greeting: false
  google: true
```

---

## Notificaciones en Alexa

### Simple (`alexa: true`)

Usa `alexa_players`, `default_language` y Auto Volume / `default_volume` configurados:

```yaml
action: notifier_hub.send
data:
  message: "La cena está lista."
  notify: false
  alexa: true
```

### Alexa Devices oficial (entidades `notify.*`)

Enruta mediante `notify.send_message` (resolviendo automáticamente la entidad hermana `hablar`/`anunciar` y el volumen en el `media_player` asociado):

```yaml
action: notifier_hub.send
data:
  message: "La lavadora ha terminado."
  notify: false
  alexa:
    media_player: notify.alexa_salon_hablar
    type: announce
    volume: 0.5
```

### TTS y Announce

```yaml
action: notifier_hub.send
data:
  title: "Anuncio"
  message: "Es hora de salir hacia el colegio."
  notify: false
  alexa:
    media_player:
      - media_player.echo_salon
      - media_player.echo_cocina
    type: announce
    method: all
    volume: 0.45
    wait_time: 4
    language: "es-ES"
    priority: true
```

### Usar `auto_volumes: true` (no omitir aunque el volumen sea 0)

```yaml
action: notifier_hub.send
data:
  message: "Comprobando el comportamiento de auto volumen."
  notify: false
  alexa:
    auto_volumes: true
    type: tts
```

### SSML, voces, prosodia y efectos

```yaml
action: notifier_hub.send
data:
  message: "Buenas noches, todo el mundo está durmiendo."
  notify: false
  alexa:
    media_player: media_player.echo_dormitorio
    type: tts
    ssml: true
    voice: "Lucia"
    language: "es-ES"
    rate: 90
    pitch: -5
    ssml_volume: 0
    whisper: true
    volume: 0.25
```

### SSML con efecto de sonido (`audio`)

```yaml
action: notifier_hub.send
data:
  message: "Hay alguien en la cancela."
  notify: false
  alexa:
    media_player: media_player.echo_salon
    ssml: true
    audio: "soundbank://soundlibrary/home/amzn_sfx_doorbell_chime_01"
```

### Push y Drop-in

```yaml
action: notifier_hub.send
data:
  title: "Push de Alexa"
  message: "Revisa el horno."
  notify: false
  alexa:
    media_player: media_player.echo_cocina
    push: true
    title: "Temporizador cocina"
```

```yaml
action: notifier_hub.send
data:
  title: "Drop-in"
  message: "La cena está lista."
  notify: false
  alexa:
    media_player: media_player.echo_habitacion
    type: dropin
```

### Reproducción multimedia (`media_content_id`)

```yaml
action: notifier_hub.send
data:
  message: "Reproduciendo lista de la mañana"
  notify: false
  alexa:
    media_player: media_player.echo_salon
    media_content_id: "jazz relajante"
    media_content_type: "AMAZON_MUSIC"
    volume: 0.35
    extra: 0
```

---

## Notificaciones en Google / Cast

### Simple (`google: true`)

```yaml
action: notifier_hub.send
data:
  message: "La colada ha terminado."
  notify: false
  google: true
```

### Snapshot y reanudación de reproducción previa (`resume: true`)

```yaml
action: notifier_hub.send
data:
  message: "La cena está lista."
  notify: false
  google:
    media_player: media_player.nest_cocina
    volume: 0.5
    resume: true
```

### Reproductor, servicio/entidad TTS, idioma y volumen personalizados

```yaml
action: notifier_hub.send
data:
  message: "Se ha abierto la cancela principal."
  notify: false
  google:
    media_player:
      - media_player.nest_salon
      - media_player.nest_despacho
    tts_service: "tts.cloud_say"
    tts_entity: "tts.google_es_es"
    language: "es-ES"
    volume: 0.5
    wait_time: 3.5
    priority: true
```

### Modo Google Assistant Notify (`mode: notify`)

```yaml
action: notifier_hub.send
data:
  message: "Aviso: la película empieza en 5 minutos."
  notify: false
  google:
    mode: notify
    notify_service: "notify.google_assistant_sdk"
```

### Reproducción multimedia (`media_content_id`)

```yaml
action: notifier_hub.send
data:
  message: "Reproduciendo timbre"
  notify: false
  google:
    media_player: media_player.nest_pasillo
    media_content_id: "https://ejemplo.homeassistant.local/local/sounds/chime.mp3"
    media_content_type: "music"
```

---

## Llamadas telefónicas (`ha-sip`)

### Llamada simple usando el `called_number` configurado

```yaml
action: notifier_hub.send
data:
  message: "¡Atención! Ha saltado la alarma de la casa."
  notify: false
  phone: true
  priority: true
```

### Llamada a un número específico (`called_number`)

```yaml
action: notifier_hub.send
data:
  message: "Se ha detectado humo en el garaje."
  notify: false
  phone: true
  called_number: "+34600112233"
  priority: true
```

---

## Alerta crítica multicanal

Combina notificaciones de texto, imagen, confirmación accionable con escalado, Alexa, Google y llamada telefónica:

```yaml
action: notifier_hub.send
data:
  title: "Alerta de seguridad"
  message: "Movimiento detectado en el jardín estando fuera de casa."
  message_tts: "Alerta. Movimiento detectado en el jardín."
  priority: true
  image: "/config/www/snapshots/jardin.jpg"
  notify:
    - notify.mobile_app_telefono
    - notify.telegram_casa
  confirmation:
    id: "movimiento_jardin"
    title: "Falsa alarma"
    timeout: 120
    escalate:
      message: "¡Alerta de movimiento en el jardín sin confirmar!"
      phone: true
  alexa:
    media_player: media_player.echo_salon
    type: announce
    volume: 0.6
  google:
    media_player: media_player.nest_cocina
    volume: 0.6
```

---

## Configuración en tiempo real (`notifier_hub.set_config`)

### Activar o desactivar opciones de Auto Volume

```yaml
action: notifier_hub.set_config
data:
  auto_volume: true
  auto_volume_control_players: true
```

### Actualizar claves de configuración permitidas sin reiniciar (solo administradores)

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

### Activar atributos de depuración y trazas `[DEBUG]` en el registro

```yaml
action: notifier_hub.set_config
data:
  config:
    debug: true
```

---

## Evento heredado de AppDaemon (`event: notifier`)

Para mantener compatibilidad con automatizaciones migradas desde AppDaemon:

```yaml
event: notifier
event_data:
  title: "Lavadora"
  message: "La lavadora ha terminado."
  notify: true
  alexa:
    media_player: media_player.echo_salon
    type: announce
    method: all
    volume: 0.4
```
