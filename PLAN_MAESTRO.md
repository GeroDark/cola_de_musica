# Plan maestro — Rocola de oficina

App web que corre en la PC del host (la que está conectada al parlante). Cualquiera en la misma red agrega canciones de YouTube a una cola compartida, que se reparte por turnos entre usuarios.

- **Especificación original:** la pegó el usuario en la primera conversación (resumida en este archivo).
- **Decisiones:** ver [DECISIONES.md](DECISIONES.md). Cada decisión nueva se anota ahí con su fecha.
- **Estado:** marcar `[x]` a medida que se completen las tareas.
- **Repositorio:** https://github.com/GeroDark/cola_de_musica (rama `main`).

---

## Estado general

| Fase | Descripción | Estado |
|---|---|---|
| 0 | Plan, estructura y endpoints | ✅ Aprobado |
| A | `queue_logic.py` + tests | ✅ Hecha (33 tests) |
| B | Backend FastAPI + WebSocket + persistencia | ✅ Hecha (81 tests en total + prueba de punta a punta) |
| C | Página de usuario (**estética**, D-016) + lanzador `Iniciar Rocola.cmd` | ✅ Hecha (prueba en navegador real) |
| D | Página del host (reproductor + tarjeta del link, **estética**, D-016) | ✅ Hecha (84 tests + prueba en navegador real) |
| E | Límites y votación para saltar | ✅ Hecha (98 tests + prueba en navegador real) |
| F | README, firewall y pulido final | ✅ Hecha — esperando OK (falta probar con celulares de verdad) |

Regla de trabajo: **al terminar cada fase, Claude corre las comprobaciones (tests, servidor, prueba de punta a punta), informa los resultados y espera el OK antes de seguir.** Después hace commit y push a GitHub (D-025). Para probar varios usuarios: ventanas de incógnito o el celular.

---

## Stack

- Python 3.11+ (en esta PC hay 3.14), FastAPI + Uvicorn, WebSockets nativos de FastAPI.
- yt-dlp para buscar (`ytsearch8:<texto>`, sin API key) y para leer metadatos de links pegados.
- Frontend en HTML + JS vanilla + CSS, sin build. Responsive.
- Estado en memoria, guardado en `data/state.json`.
- Reproducción con la YouTube IFrame Player API en la pestaña del host.
- Arranque con doble clic en `Iniciar Rocola.cmd` (D-022) o con `python run.py`.

## Estructura de archivos

```
Automatizador musica/          ← raíz del proyecto (ver D-001)
  PLAN_MAESTRO.md
  DECISIONES.md
  Iniciar Rocola.cmd    ← doble clic: prepara el entorno, arranca, muestra links + QR y abre el host (D-022)
  Permitir en el firewall.cmd ← doble clic una vez: crea la regla del firewall, pide admin (D-031)
  run.py                ← detecta la IP local, imprime los links y el QR, arranca uvicorn en 0.0.0.0:8000
  requirements.txt
  requirements-dev.txt  ← + playwright (solo para scripts/ui_check.py y host_check.py)
  pyproject.toml        ← configuración de pytest
  .env.example
  README.md             ← instalación, uso, configuración y problemas comunes
  app/
    __init__.py
    config.py           ← límites y ajustes (valores por defecto + .env)
    queue_logic.py      ← algoritmo de turnos, funciones puras, sin I/O
    state.py            ← estado global y guardado atómico en JSON (sin lock, ver D-019)
    youtube.py          ← búsqueda, parseo de links, metadatos, caché
    hub.py              ← conexiones WebSocket, manejo de mensajes, difusión (D-020)
    main.py             ← create_app(): rutas HTTP + endpoint /ws
  static/
    index.html  app.js      ← usuarios
    host.html   host.js     ← host (host.html también usa app.js, D-027)
    styles.css              ← compartido
  data/
    state.json          ← se crea solo (está en .gitignore)
  tests/
    test_queue_logic.py
    test_api.py         ← HTTP + WebSocket + persistencia, con YouTube falso
    test_youtube.py     ← parseo de links
  scripts/
    ui_check.py         ← prueba en navegador real (Chrome) con capturas, celular + escritorio (D-023)
    host_check.py       ← lo mismo para la página del host: reproductor, controles, pestañas (Fase D)
    limits_check.py     ← límites y votación para saltar (Fase E)
```

## Endpoints

### HTTP
| Método | Ruta | Para qué |
|---|---|---|
| GET | `/` | Página de usuario (`index.html`) |
| GET | `/host?token=...` | Página del host. Con token inválido responde 403 |
| GET | `/api/search?q=...` | Búsqueda en YouTube (8 resultados) o resolución de un link pegado. Devuelve `[{video_id, title, channel, duration, thumbnail}]` |
| GET | `/api/share` | `{share_url, qr_svg}` para la tarjeta "Comparte este link" |
| GET | `/static/*` | Archivos estáticos |

### WebSocket `/ws`
Un solo canal para todo lo que pasa en tiempo real (ver D-004). Los mensajes son JSON con la forma `{type, ...}`.

**Cliente → servidor (usuarios)**
| type | Datos | Efecto |
|---|---|---|
| `hello` | `client_id, nick` | Registro o reconexión |
| `set_nick` | `nick` | Cambiar el nick (se anuncia en el feed) |
| `add_song` | `video_id` | Agregar a mi lista (el servidor valida los límites) |
| `remove_song` | `song_id` | Quitar una canción propia |
| `reorder` | `song_ids[]` | Nuevo orden de mi lista |
| `vote_skip` | `song_id`, `vote` (true/false) | Votar para saltar la canción actual, o quitar el voto (D-030) |

**Cliente → servidor (solo host, requiere token)**
| type | Datos |
|---|---|
| `host_hello` | `token`, `takeover` (D-026) |
| `host_take_player` | — → esta pestaña pasa a reproducir (D-026) |
| `player_ended` | `song_id` → avanza a la siguiente |
| `player_error` | `song_id, code` → la salta y la anuncia en el feed |
| `player_progress` | `song_id, position, duration, paused` |
| `host_play` / `host_pause` / `host_skip` | — |
| `host_remove_song` | `song_id` (de cualquier usuario) |
| `host_kick_user` / `host_clear_user` | `user_id` (id público, D-017) |
| `host_clear_queue` | — |
| `host_set_per_turn` | `n` (1 o 2) |

**Servidor → cliente**
| type | Contenido |
|---|---|
| `state` | Estado completo: canción actual + quién la pidió, cola proyectada, usuarios, feed, ajustes, votos |
| `progress` | Mensaje liviano con la posición de la canción actual (ver D-008) |
| `welcome` | `client_id`, nick aceptado |
| `nick_taken` | `suggestion` |
| `error` | `code, message` (límite alcanzado, canción repetida, etc.) |
| `player_command` | Solo para la pestaña del host que reproduce: `load` (con `start` y `paused`) / `play` / `pause` / `stop`; `standby` a la que deja de reproducir (D-026) |
| `kicked` | Se le avisa al usuario expulsado |

---

## Fase A — `queue_logic.py` + tests
**Objetivo:** el algoritmo de cola justa, aislado y probado.

- [x] Modelo: `User(client_id, nick, joined_seq, last_played_seq, songs[])` y `Song(song_id, video_id, title, duration, owner_id, added_at)`.
- [x] Estado del turno actual: `turn_user_id` y cuántas canciones lleva en este turno (`turn_count`).
- [x] `next_song(state) -> Song | None`: decide qué suena y actualiza el turno.
- [x] `project_queue(state) -> list[Song]`: simula el orden completo sin modificar nada.
- [x] Reglas (detalle en D-002 y D-003):
  - El siguiente turno es para el usuario con canciones pendientes que lleva más tiempo sin sonar; los que nunca sonaron van primero, por orden de llegada.
  - Cada turno toma hasta N canciones (N = 1 o 2).
  - Un usuario sin canciones se salta.
- [x] Tests (pytest):
  - [x] alternancia básica A, B, C, A, B, C
  - [x] usuario que llega tarde entra en el siguiente turno
  - [x] N=2: A, A, B, B, …
  - [x] usuario sin canciones se salta
  - [x] eliminar una canción a mitad de turno
  - [x] extras: la proyección coincide con lo que realmente suena; reordenar la lista propia

**Cómo probar:** `.venv\Scripts\python -m pytest -v` (el venv ya está creado, ver D-013).

## Fase B — Backend + WebSocket
**Objetivo:** servidor funcionando, con estado persistente y difusión en vivo.

- [x] `config.py`: valores por defecto, que se pueden cambiar en `.env` (python-dotenv).
- [x] `state.py`: estado en memoria, guardado atómico (archivo temporal + reemplazo, con reintentos si Windows bloquea el archivo) en `data/state.json`, carga al arrancar. Si el JSON está corrupto, se guarda una copia y se arranca de cero.
- [x] Token del host: se toma de `.env`; si no existe, se genera al primer arranque y se guarda en el estado.
- [x] `youtube.py`: búsqueda con `extract_flat` en un hilo aparte (`asyncio.to_thread`, máximo 3 a la vez), parseo de links (`watch`, `youtu.be`, `music.youtube.com`, `shorts`, `embed`, `live`), caché de metadatos por `video_id`, detección de directos, logs de yt-dlp fuera de la terminal.
- [x] `hub.py` + `main.py`: las rutas y el WebSocket de la tabla de arriba; difusión de `state` a todos los clientes en cada cambio. Ids públicos (D-017).
- [x] Nicks: 2–20 caracteres, únicos entre los conectados (sin distinguir mayúsculas), con sugerencia si se repiten (`Ana` → `Ana2`).
- [x] Feed de eventos (últimos 50).
- [x] `run.py`: detecta la IP local (socket UDP hacia 8.8.8.8, sin enviar datos), imprime el link para compartir, el link del host y el QR en ASCII.

**Comprobado (2026-11-26):**
- `pytest`: 81 tests en verde, 5 corridas seguidas sin fallos intermitentes.
- yt-dlp real: búsqueda de 8 resultados en ~1.8 s; links `youtu.be` y `music.youtube.com` en ~1.8 s; los directos se detectan (`is_live`); un video inexistente da un error claro.
- `python run.py`: el banner muestra los links y el QR; IP detectada `192.168.0.157`.
- HTTP por la IP de red: `/` 200, `/host` 403 sin token y 200 con token, `/api/share` y `/api/search` responden.
- Prueba de punta a punta por WebSocket (host + 2 usuarios, canciones reales): orden Ana, Beto, Ana, Beto, Ana; `load` al host; progreso visible para los demás; `player_ended` pasa a la siguiente; cambio de nick en vivo; nick repetido con sugerencia; vaciar + saltar da `stop`.
- Reinicio: se conservan el token, los usuarios y el feed.

## Fase C — Página de usuario + lanzador
- [x] Pantalla de nick la primera vez; `client_id` (UUID) + nick guardados en localStorage.
- [x] Botón "Cambiar nick".
- [x] "Sonando ahora": miniatura, título, quién la pidió, barra de progreso (interpolada en el cliente).
- [x] Pestañas en móvil: Buscar | Mi lista | Cola | Personas. En escritorio se ven en columnas.
- [x] Buscar: campo único para texto o link, resultados con botón "Agregar".
- [x] Mi lista: reordenar con botones ↑ ↓ (funciona con el dedo en celular, ver D-009) y eliminar.
- [x] Cola: orden proyectado con el nick de quien pidió cada canción; mis canciones resaltadas; aviso "Te toca en X canciones".
- [x] Personas: conectados, con cuántas canciones tiene cada uno.
- [x] Reconexión automática con espera creciente (1s, 2s, 4s… hasta 10s).
- [x] Tema oscuro tipo app de música, **estético y cuidado** (D-016): tipografía, espaciado, transiciones, estados vacíos con estilo.

- [x] Extras: tarjeta "Sonando ahora" con fondo ambiental difuminado de la miniatura y ecualizador animado; "en ~X min" por canción; avisos (toasts); estados vacíos; skeleton al buscar; pegar un link busca al instante; aviso "¡Está sonando tu canción!".
- [x] `Iniciar Rocola.cmd`: doble clic → entorno + dependencias (solo si cambió `requirements.txt`) + yt-dlp al día + servidor + abre la página del host.

**Comprobado (2026-11-27)** con `scripts/ui_check.py` (Chrome real, YouTube real):
- Ana en celular (390×844), Beto en escritorio (1440×900), Carla en celular, Dani en tablet (1024×768).
- Modal de nick → entrar; búsqueda real; agregar 3 + 2 canciones; la cola alterna (Beto, Ana, Beto, Ana) y se actualiza en vivo en otra ventana.
- Reordenar ↑↓ y quitar funcionan; "ana" repetido → sugerencia "ana2" con un toque; recargar no vuelve a pedir el nick; cambio de nick visible para los demás y en la actividad.
- Sin errores en la consola del navegador. Capturas revisadas a mano en celular, tablet y escritorio.
- `Iniciar Rocola.cmd` lanzado desde otra carpeta: instala la primera vez, la segunda arranca directo; el servidor responde.

## Fase D — Página del host
- [x] `/host?token=...` protegida por token.
- [x] Reproductor de YouTube grande (IFrame API).
- [x] Botón "Iniciar reproducción" la primera vez (el navegador bloquea el autoplay hasta que haya un clic).
- [x] Al terminar una canción (evento ENDED) → `player_ended` → el servidor responde con la siguiente.
- [x] Errores 101/150 (no se puede embeber) y 2/5/100 (falla) → se salta sola y se avisa en el feed.
- [x] Cola vacía → mensaje "Esperando canciones…" y la reproducción se reanuda sola cuando alguien agrega una.
- [x] Progreso enviado cada ~2 s.
- [x] Tarjeta "Comparte este link": URL, botón Copiar (funciona también por `http://IP`) y QR, que se puede ampliar.
- [x] Controles: play/pausa (también con la barra espaciadora), saltar, eliminar cualquier canción, expulsar o limpiar a un usuario, vaciar la cola, canciones por turno (1/2). Las acciones destructivas piden confirmación.
- [x] El host también puede agregar canciones como un usuario más (con su propio nick).
- [x] Extras:
  - Un solo reproductor entre varias pestañas del host, con "Reproducir aquí" (D-026).
  - El host se abre por `localhost` para que suenen los videos oficiales (D-028).
  - La página del host reutiliza `app.js` (D-027).

**Comprobado (2026-11-27)** con `scripts/host_check.py` (Chrome real, YouTube real) y 84 tests de pytest:
- El host entra por `127.0.0.1` y se redirige a `localhost`. Ve "Iniciar reproducción" → clic → "Esperando canciones…".
- Ana (celular) agrega 4 canciones y Beto (escritorio) 3. La primera arranca sola en el host y Ana ve avanzar la barra.
- Pausa y play desde el host (Ana ve "En pausa"), barra espaciadora, saltar, fin natural de la canción (pasa sola a la siguiente) y error 150 (se salta y se avisa).
- 1 ↔ 2 canciones por turno.
- El host pide canciones como "Jefe".
- Quitar una canción ajena; expulsar con confirmación (cancelar no hace nada; Beto ve el aviso); vaciar la lista de Ana; vaciar la cola.
- Copiar el link (por `localhost` y por `http://IP`) y QR ampliado.
- Una segunda pestaña del host toma el reproductor y la primera queda en espera; "Reproducir aquí" lo recupera.
- Abierto por IP, aparece el aviso de `localhost`.
- Sin errores de consola. Capturas en escritorio y celular revisadas a mano.
- Regresión de la página de usuario (`scripts/ui_check.py`): OK.
- **Hallazgo:** por IP, YouTube rechazaba "Bohemian Rhapsody (Official Video Remastered)", "Get Lucky (Official Audio)" y otros; por `localhost` suenan (D-028).

**Cómo probar:** abrir el link del host en la PC del parlante, agregar canciones desde el celular, dejar que termine una y comprobar que pasa a la siguiente; probar un video que no se pueda embeber.

## Fase E — Límites y votación
- [x] Máximo 5 canciones pendientes por usuario.
- [x] Duración máxima de 10 minutos (los videos en vivo o sin duración se rechazan).
- [x] Sin repetidos: rechazar si ya está en la cola o sonó en los últimos 30 minutos.
- [x] Votar para saltar: si vota **más** del 50% de los conectados, se salta. Los votos se borran al cambiar de canción.
- [x] Mensajes de error claros en la interfaz.
- [x] Tests de los límites.
- [x] Extras:
  - En la búsqueda se marcan antes de intentar: "Muy larga", "En vivo", "Sonó hace poco", "ya en la cola" y lista llena.
  - Se puede quitar el voto.
  - El host ve "N de M para saltar" junto a sus controles.
  - Un video que falló al reproducirse no cuenta como "sonó hace poco" (D-029, D-030).

**Comprobado (2026-11-27):**
- `pytest`: 98 tests en verde, en 3 corridas seguidas. Los 14 nuevos cubren:
  - el límite de pendientes y que se libera lugar al quitar una;
  - más de 10 min, exactamente 10 min, en vivo y sin duración;
  - límites configurables;
  - repetidas, tanto la que suena como una en la cola de otro o en la tuya;
  - lo que sonó hace poco, con la ventana en 0 y con un video que falló;
  - votación con 2 de 3, con 1 de 2, quitando el voto, con el voto de una canción vieja, con la pestaña del host (que no cuenta), sin nick o sin nada sonando, y que la votación alcance al expulsar a alguien.
- `scripts/limits_check.py` (Chrome real, YouTube real, 3 personas + el host):
  - Lista llena: los botones se desactivan y, si se fuerza el pedido, el servidor responde "Ya tienes 5 canciones esperando…".
  - Repetidas: aparecen marcadas como ya en la cola y forzarlas da un aviso claro.
  - "Muy larga": se marca, y forzarla da "Dura 1 h 51 min y el máximo es 10 min".
  - Votos: 1/2 visible para todos y para el host. Quitar y volver a votar funciona. Con 2 de 3 se salta y la actividad dice "por votación (2 de 3)".
  - Después de saltar, la búsqueda marca la canción como "Sonó hace poco" y forzarla da un aviso claro.
- Regresión: `ui_check.py` y `host_check.py` OK. Sin errores de consola. Capturas revisadas a mano en celular y escritorio.

**Cómo probar:** intentar agregar una sexta canción, una de más de 10 minutos y una repetida; votar desde 2 de 3 ventanas.

## Fase F — README y cierre
- [x] README: instalación, uso, configuración `.env`, problemas comunes.
- [x] Comando de PowerShell para el firewall:
  `New-NetFirewallRule -DisplayName "Rocola 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private`
- [x] Nota: la red WiFi tiene que estar como perfil "Privada" en Windows.
- [x] Extras:
  - `Permitir en el firewall.cmd` crea la regla con doble clic. Pide permiso de administrador y toma el puerto de `.env`.
  - `Iniciar Rocola.cmd` avisa si falta la regla, sin cambiar nada (D-031).
- [ ] Revisión final de punta a punta con varios dispositivos. Se hizo todo lo que se puede desde esta PC (abajo). **Falta la prueba con celulares de verdad**, que necesita la regla del firewall.

**Comprobado (2026-11-27):**
- `pytest`: 98 tests en verde, 3 corridas seguidas.
- Las tres pruebas de navegador en verde y sin errores de consola. Los usuarios entraron por la IP de la red (`http://192.168.0.157:8765`), como lo harían los celulares, y el host por `localhost`:
  - `ui_check.py`;
  - `limits_check.py`;
  - `host_check.py`.
- `Iniciar Rocola.cmd` real:
  - muestra el aviso del firewall porque la regla no existe;
  - muestra el link para compartir por IP y el del host por `localhost`;
  - `/` responde 200 por `localhost` y por la IP de la red.
- `Permitir en el firewall.cmd`:
  - se probaron sus tres caminos (sin admin, admin con éxito y admin con error) con la elevación y la regla simuladas;
  - los comandos de PowerShell se validaron con el analizador sintáctico.
  - No se ejecutó de verdad porque cambia el firewall y pide admin: lo corre el usuario.
- Estado de esta PC: la red Ethernet está como **Privada**, el firewall está activo y **todavía no existe la regla**. Las pruebas de arriba corren en la misma PC, así que no pasan por el firewall de entrada.
- **Hallazgo al revisar:** una prueba abría el host por IP y YouTube saltaba la canción antes de que terminara la votación (otra vez D-028). Se corrigió la prueba para que el host siempre use `localhost`.
