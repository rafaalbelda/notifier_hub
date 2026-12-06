# 5. Soporte de comandos RAW para Home Assistant Companion App

> Referencia: Punto 5 de [TODO.md](TODO.md#L31-L34) (`RAW Companion App Command Support`).

---

## 1. Qué significa el punto 5

La integración `notify.mobile_app_*` de la **Home Assistant Companion App** no solo sirve para mostrar avisos visuales en pantalla, sino también para enviar **comandos nativos de control remoto** al dispositivo (Android/iOS). Para ello, Home Assistant utiliza palabras clave específicas en `message` (por ejemplo `command_volume_level`, `command_screen_on`, `command_bluetooth`, `command_dnd`, `command_webview`, `clear_notification`, etc.) junto con parámetros propios dentro de `data`.

El objetivo del punto 5 es añadir un modo **pass-through (paso directo / sin procesar)** en `notifier_hub` para que estos comandos lleguen intactos a `notify.mobile_app_*` sin ser alterados ni envueltos como si fueran notificaciones de texto normales.

### Ejemplo de uso previsto

```yaml
service: notifier_hub.send
data:
  message: "command_volume_level"
  notify: mobile_app_mi_telefono
  mobile:
    command: 15
    media_stream: "music_stream"
```

---

## 2. Análisis de la situación actual en el código

Actualmente, todo envío de texto pasa por dos puntos que alteran el payload antes de llegar a `notify.mobile_app_*`:

1. **Orquestación en `NotifierHub.dispatch()`** (`custom_components/notifier_hub/__init__.py`, líneas 1009-1058):
   - Evalúa `use_notification` y `use_persistent` basándose en `bool(message)`.
   - Si `no_show` no es `True`, llama a `send_persistent(data)`, lo que escribiría textos técnicos como `"command_volume_level"` en la notificación persistente de Home Assistant (`notifier_hub_info_messages`).
   - Si detecta un servicio `mobile_app`, ejecuta `self._prepare_confirmation(data, notify_services)`.
   - Actualiza `sensor.notifier_hub_last_message` con el contenido de `message`.

2. **Construcción del payload en `NotificationManager.send_notify()`** (`custom_components/notifier_hub/notification_manager.py`, líneas 149-299):
   - **Línea 174**: siempre llama a `_prepare_text(html, message, title)`, aplicando sustituciones regex (`SUB_NOWRAP` / `SUB_WRAP`) y generando un título con formato `*[Assistant - HH:MM:SS] ...*`.
   - **Líneas 80-116 (`_build_mobile_payload`)**: sobrescribe el título con `[Assistant - HH:MM:SS] ...`, inyecta `actions`, procesa `tts` / `voice_clean` e `image`.
   - **Líneas 291-299**: si existe `link`, lo concatena al `message`, y **siempre** envía `"title": prepared_title` dentro de `service_data` al llamar a `notify.mobile_app_*`.

En los comandos de la Companion App, enviar un `title` prefijado, modificar `message` o crear una notificación persistente rompe o ensucia el comportamiento esperado.

---

## 3. Diseño técnico propuesto

### A. Detección del modo RAW (dos vías complementarias)
1. **Automática por prefijo/palabra clave**: detectar si `message.strip()` empieza por `"command_"` o coincide con comandos estándar sin prefijo (como `"clear_notification"`, `"request_location_update"`).
2. **Explícita por parámetro**: aceptar `raw: true` dentro de `mobile:` (p. ej. `mobile: { raw: true, ... }`) o en la raíz del payload, para pasar `data` sin ninguna transformación aunque el `message` no empiece por `command_`.

### B. Camino directo (*pass-through*) en `NotificationManager`
En `custom_components/notifier_hub/notification_manager.py`, antes de `_build_mobile_payload` (tanto en la rama de entidad `notify.*` resuelta en la línea 188 como en la rama de servicio clásico en la línea 282):
- **No** ejecutar `_prepare_text` ni concatenar `link`.
- **No** ejecutar `_build_mobile_payload` (evitando título automático, `actions` o lógica `tts`).
- Construir `service_data` mínimo:
  - `"message": message` (sin alterar).
  - `"data": payload` (copia de `mobile` limpiando la clave interna `raw` si se usó).
  - Incluir `"title"` **solo** si el usuario lo pasó explícitamente y en modo `raw` procede conservarlo (para comandos `command_*`, omitir `"title"` por completo).

### C. Ajustes en `NotifierHub.dispatch()` para evitar efectos secundarios
En `custom_components/notifier_hub/__init__.py`:
- **Evitar `send_persistent`**: cuando el payload sea un comando RAW, no debería crear ni actualizar `notifier_hub_info_messages` (equivalente a asumir `no_show: true`).
- **Evitar `_prepare_confirmation`**: los comandos RAW no son notificaciones interactivas que esperen confirmación del usuario.
- **Sensor `last_message`**: valorar si se omite actualizar `set_last_message` para comandos técnicos o si se registra igualmente para trazabilidad/debug.

---

## 4. Casos borde a tener en cuenta

- **Destinos múltiples en la misma llamada**: si una llamada incluye `notify: [telegram, mobile_app_juan]` y `message: "command_screen_on"`, enviar `"command_screen_on"` por Telegram no tiene sentido. En modo comando (`command_*`), convendría filtrar para que solo se despache a targets `mobile_app` (o registrar en el debug sensor que se ignoran otros canales).
- **Entidades `notify.*` vs servicios `notify.mobile_app_*`**: Home Assistant está migrando a entidades `notify.*`, aunque `notify.send_message` no acepta `data`. El código actual ya resuelve esto en `_mobile_app_service_for_entity()` (`notification_manager.py`, líneas 55-78), por lo que el modo RAW debe aprovechar esa misma resolución para funcionar tanto con `mobile_app_mi_movil` como con `notify.mi_movil`.
- **Documentación y esquema**: actualizar la descripción del campo `mobile` en `custom_components/notifier_hub/services.yaml` y verificar que el esquema de `notifier_hub.send` permita pasar `raw` y cualquier clave arbitraria dentro de `mobile`.


---

## 5. Validación manual en la UI de Home Assistant

1. **Preparación**:
   - Reinicia Home Assistant tras aplicar los cambios (o recarga la integración).
   - Opcionalmente, activa el interruptor `switch.notifier_hub_debug` en el panel de la integración para ver trazas detalladas en **Ajustes → Sistema → Registros**.

2. **Abrir el probador de acciones**:
   - En la barra lateral de Home Assistant, ve a **Herramientas para desarrolladores → Acciones** (o *Servicios*).
   - Busca y selecciona **`notifier_hub.send`** y cambia a **Modo YAML**.

3. **Prueba 1 — Comando nativo (`command_*`)**:
   Ejecuta una acción cambiando `mobile_app_mi_telefono` por el servicio de tu móvil:
   ```yaml
   action: notifier_hub.send
   data:
     message: "command_volume_level"
     notify: mobile_app_mi_telefono
     mobile:
       command: 5
       media_stream: "music_stream"
   ```
   **Qué comprobar**:
   - El volumen multimedia del teléfono cambia al valor indicado sin mostrar una notificación de texto.
   - En la campana de **Notificaciones** de Home Assistant **no** se crea ninguna notificación persistente con `"command_volume_level"`.
   - En **Herramientas para desarrolladores → Estados**, `sensor.notifier_hub_last_message` conserva su mensaje anterior.

4. **Prueba 2 — Destinos múltiples con comando**:
   Si tienes otro canal configurado (por ejemplo `telegram` o `persistent_notification`), prueba enviando a ambos:
   ```yaml
   action: notifier_hub.send
   data:
     message: "command_screen_on"
     notify:
       - telegram
       - mobile_app_mi_telefono
     mobile:
       command: "keep_screen_on"
   ```
   **Qué comprobar**:
   - El comando se ejecuta en el móvil.
   - **No** llega ningún mensaje `"command_screen_on"` a Telegram ni a otros canales no móviles (en los logs de debug verás `Skipping non-mobile target ... for Companion App command`).

5. **Prueba 3 — Modo `raw: true` explícito**:
   ```yaml
   action: notifier_hub.send
   data:
     title: "Título exacto"
     message: "Mensaje   sin formatear"
     notify: mobile_app_mi_telefono
     mobile:
       raw: true
       ttl: 0
       priority: "high"
   ```
   **Qué comprobar**:
   - La notificación llega al móvil con el título `"Título exacto"` (sin el prefijo `[Assistant - HH:MM:SS]`) y el texto intacto.
