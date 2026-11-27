# Registro de decisiones — Rocola de oficina

Cada decisión lleva un ID, fecha, estado y el motivo. Estados posibles:
- **Propuesta:** la sugirió Claude y espera confirmación.
- **Aceptada:** confirmada por el usuario o implícita en la especificación.
- **Reemplazada:** la cambió una decisión posterior (indicar cuál).

Para cambiar una decisión, no se borra: se marca como reemplazada y se agrega una nueva.

---

## D-001 — El código vive en la raíz del workspace
- **Fecha:** 2026-11-26 · **Estado:** Aceptada
- **Decisión:** usar `c:\Automatizador musica\` como raíz del proyecto, en lugar de crear una subcarpeta `rocola/`.
- **Motivo:** la carpeta ya está dedicada a este proyecto; una subcarpeta solo agregaría un nivel más.

## D-002 — Cómo se elige el siguiente turno
- **Fecha:** 2026-11-26 · **Estado:** Aceptada
- **Decisión:**
  - Cada usuario guarda `joined_seq` (orden de llegada) y `last_played_seq` (un contador que aumenta cada vez que empieza a sonar una canción suya; vale `None` si nunca sonó).
  - Cuando termina un turno, el siguiente es para el usuario con canciones pendientes que tenga el menor `last_played_seq`. Los que tienen `None` van primero, ordenados por `joined_seq`.
  - "Orden de llegada" = la primera vez que el usuario se registró con un nick.
- **Motivo:** cumple la regla de "más tiempo sin sonar". Se usa un contador en lugar de la hora del reloj para que los tests sean deterministas.
- **Consecuencia:** quien llega tarde (nunca sonó) entra en el **siguiente turno**, que es incluso antes que "la siguiente ronda". Así cumple con no tener que esperar.

## D-003 — Turnos con N canciones y cambios a mitad de turno
- **Fecha:** 2026-11-26 · **Estado:** Aceptada
- **Decisión:**
  - Cada turno toma hasta N canciones seguidas del mismo usuario (N = 1 o 2).
  - Si a mitad de turno el usuario borra su siguiente canción y se queda sin pendientes, el turno termina y pasa al siguiente usuario.
  - Si a mitad de turno el usuario **agrega** una canción y todavía le queda espacio en el turno, esa canción entra en su turno actual.
  - Si el host cambia N, el cambio se aplica desde el próximo turno.
  - Las canciones saltadas (por voto, por el host o por error) cuentan como reproducidas para el turno.
- **Motivo:** el comportamiento es predecible y la proyección de la cola siempre coincide con lo que suena después.

## D-004 — Todas las acciones van por WebSocket; la búsqueda va por HTTP
- **Fecha:** 2026-11-26 · **Estado:** Aceptada
- **Decisión:** agregar, borrar, reordenar, votar, cambiar nick y los controles del host van por `/ws`. La búsqueda va por `GET /api/search`.
- **Motivo:** la búsqueda con yt-dlp tarda entre 1 y 3 segundos y no debe bloquear el canal en vivo. Todo lo demás necesita el `client_id` de la conexión y una respuesta inmediata.

## D-005 — El servidor valida los metadatos de cada canción
- **Fecha:** 2026-11-26 · **Estado:** Aceptada
- **Decisión:** `add_song` solo recibe un `video_id`. El servidor obtiene la duración y el título de su caché (que se llena con las búsquedas) o, si no los tiene, se los pide a yt-dlp. Nunca confía en los datos que manda el navegador.
- **Motivo:** evita que alguien se salte el límite de duración modificando la petición.

## D-006 — Qué pasa con las canciones de quien se desconecta
- **Fecha:** 2026-11-26 · **Estado:** Aceptada
- **Decisión:** las canciones de un usuario desconectado **siguen en la cola**. El host puede limpiarlas o expulsar al usuario. Al reconectarse con el mismo `client_id`, recupera su nick y su lista.
- **Motivo:** en una oficina es normal cerrar la laptop o bloquear el celular.
- **Detalle:** el nick tiene que ser único solo entre los conectados. Si al volver otra persona conectada ya tiene su nick, se le pide uno nuevo y se le sugiere una alternativa.

## D-007 — Quién cuenta para la votación de salto
- **Fecha:** 2026-11-26 · **Estado:** Aceptada
- **Decisión:** cuentan los usuarios conectados que tienen nick. La pestaña del reproductor del host no cuenta, salvo que el host también se haya registrado como usuario. Se salta cuando `votos > conectados / 2`.
- **Motivo:** la pestaña del reproductor no es una persona.

## D-008 — El progreso viaja en un mensaje aparte
- **Fecha:** 2026-11-26 · **Estado:** Aceptada
- **Decisión:** el host manda su posición cada ~2 s y el servidor la reenvía como un mensaje `progress` corto, sin el estado completo. Entre un mensaje y otro, los clientes mueven la barra por su cuenta.
- **Motivo:** se cumple "enviar el estado completo en cada cambio" sin mandar toda la cola cada 2 segundos.

## D-009 — Reordenar con botones ↑ ↓
- **Fecha:** 2026-11-26 · **Estado:** Aceptada
- **Decisión:** "Mi lista" se reordena con botones ↑ ↓ en lugar de arrastrar y soltar.
- **Motivo:** arrastrar y soltar en HTML5 no funciona bien con el dedo en el celular. Hacerlo con eventos táctiles es bastante más código sin un framework. Se puede agregar más adelante.

## D-010 — Token del host
- **Fecha:** 2026-11-26 · **Estado:** Aceptada (viene de la especificación)
- **Decisión:** si `.env` define `HOST_TOKEN`, se usa ese. Si no, se genera uno con `secrets.token_urlsafe(16)` en el primer arranque y se guarda en `data/state.json`.

## D-011 — Versión de Python
- **Fecha:** 2026-11-26 · **Estado:** Aceptada
- **Decisión:** se apunta a Python 3.11 o superior. Esta PC tiene 3.14.4. Si alguna dependencia no tuviera versión para 3.14, se anota aquí.

## D-012 — FastAPI en lugar de Django; monolito de un solo proceso
- **Fecha:** 2026-11-26 · **Estado:** Aceptada
- **Decisión:** un único proceso FastAPI + Uvicorn sirve las páginas, la API y el WebSocket. El estado vive en memoria y se guarda en un JSON. El servidor tiene la última palabra: los navegadores solo muestran el estado y envían acciones.
- **Motivo:** el proyecto depende de los WebSockets (que FastAPI trae incluidos) y no necesita base de datos, ORM, login ni panel de administración. Django habría requerido Channels y más código para el mismo resultado.
- **Alternativa descartada:** Django + Channels.

## D-013 — Entorno virtual `.venv`
- **Fecha:** 2026-11-26 · **Estado:** Aceptada
- **Decisión:** las dependencias se instalan en un entorno virtual `.venv` en la raíz del proyecto, no en el Python global.
- **Motivo:** aísla las versiones y deja el Python del sistema limpio.
- **Nota:** no actualizar pip dentro del venv. Al intentarlo, Windows (probablemente el antivirus) bloqueó un archivo y pip quedó roto; hubo que recrear el venv. Con el pip que trae Python 3.14 alcanza.

## D-014 — El turno se corta si la cola queda vacía
- **Fecha:** 2026-11-26 · **Estado:** Aceptada (complementa D-003)
- **Decisión:** si al pedir la siguiente canción nadie tiene canciones pendientes, el turno en curso termina. Cuando alguien vuelve a agregar, se elige un turno nuevo con la regla de D-002.
- **Motivo:** después de un silencio no tiene sentido "retomar" un turno a medias; además, quien nunca sonó debe tener prioridad.

## D-015 — La proyección de la cola es una simulación
- **Fecha:** 2026-11-26 · **Estado:** Aceptada
- **Decisión:** `project_queue` clona el estado y llama a `next_song` repetidamente hasta vaciarlo. No existe una segunda implementación del orden.
- **Motivo:** garantiza que la cola que se muestra sea exactamente la que va a sonar. El costo es mínimo (máximo 5 canciones por usuario).

## D-016 — La interfaz tiene que ser estética y bonita
- **Fecha:** 2026-11-26 · **Estado:** Aceptada (lo pidió el usuario)
- **Decisión:** en las fases C y D, la interfaz no puede quedar solo funcional. Tiene que tener un diseño cuidado, oscuro y de app de música: buena tipografía, espaciado, transiciones suaves, miniaturas, estados vacíos con estilo y atención al detalle en el celular.
- **Cómo aplicarlo:** antes de cerrar cada fase de interfaz, revisarla en el celular y en escritorio.

## D-017 — Ids públicos en lugar del client_id
- **Fecha:** 2026-11-26 · **Estado:** Aceptada
- **Decisión:** el estado que se envía a todos identifica a los usuarios con `public_id = sha256(client_id)[:12]`, nunca con el `client_id`. Cada cliente recibe su propio `public_id` en el mensaje `welcome`, y con él resalta sus canciones. El host expulsa o limpia usuarios por `public_id`.
- **Motivo:** el `client_id` funciona como la "llave" del usuario. Si se publicara, cualquiera podría hacerse pasar por otro y borrarle las canciones.

## D-018 — Cuándo un nick está ocupado
- **Fecha:** 2026-11-26 · **Estado:** Aceptada (detalla D-006)
- **Decisión:** un nick está ocupado si lo usa **otro** usuario que está conectado **o** que tiene canciones en la cola. No se distinguen mayúsculas. La sugerencia agrega un número: `Ana` → `Ana2`.
- **Motivo:** la especificación pide que sea único entre los conectados, pero si un usuario desconectado tiene canciones, en la cola se verían dos "Ana" distintas.

## D-019 — Sin lock en el estado
- **Fecha:** 2026-11-26 · **Estado:** Aceptada (reemplaza el "lock" del plan original)
- **Decisión:** no se usa `asyncio.Lock`. Todo corre en un único event loop y cada mutación ocurre sin `await` en el medio. La única espera (pedirle metadatos a yt-dlp en `add_song`) ocurre **antes** de mutar, y después se vuelve a validar que el usuario siga existiendo.
- **Motivo:** es más simple y no se pierde nada; un lock solo agregaría puntos donde trabarse.

## D-020 — `hub.py` separado y `create_app()` como fábrica
- **Fecha:** 2026-11-26 · **Estado:** Aceptada
- **Decisión:** los manejadores de mensajes y la difusión viven en `app/hub.py`; `app/main.py` solo define las rutas. La app se construye con `create_app(settings, yt)`, sin una variable global `app`.
- **Motivo:** `main.py` queda corto y legible. Los tests crean una app aislada con su propio `state.json` temporal y un YouTube falso, sin depender de internet.
- **Para desarrollo con recarga automática:** `uvicorn app.main:create_app --factory --reload --host 0.0.0.0`

## D-021 — Cómo se prueba el backend
- **Fecha:** 2026-11-26 · **Estado:** Aceptada
- **Decisión:**
  - `tests/test_api.py` usa el `TestClient` de FastAPI con un YouTube falso.
  - Con YouTube real y el servidor real se hace además una prueba de punta a punta por WebSocket.
  - `pytest-timeout` (15 s) evita que un test trabado cuelgue la suite.
- **Trampa conocida:** en `TestClient` cada conexión WebSocket corre en su **propio** event loop. Después de una acción hay que esperar primero en la conexión que la hizo y recién después leer las demás. Esto afecta solo a los tests; el servidor real usa un único loop.


## D-022 — Lanzador `Iniciar Rocola.cmd`
- **Fecha:** 2026-11-27 · **Estado:** Aceptada (lo pidió el usuario)
- **Decisión:** con doble clic en `Iniciar Rocola.cmd`:
  1. Si no existe `.venv`, lo crea (prueba con `py -3` y después con `python`).
  2. Instala las dependencias solo si `requirements.txt` cambió (lo compara con la copia `.venv\requirements.instalado`).
  3. Actualiza yt-dlp sin hacer ruido. Si no hay internet, sigue con la versión instalada.
  4. Corre `run.py --abrir`, que muestra los links y el QR y abre la página del host en el navegador.
- **Motivo:** YouTube cambia seguido y un yt-dlp viejo deja de buscar; actualizarlo en cada arranque lo evita. `ROCOLA_NO_ABRIR=1` desactiva la apertura automática del navegador.
- **Detalle técnico:** el `.cmd` tiene que tener saltos de línea CRLF. Con LF, `goto` y las etiquetas fallan.

## D-023 — Pruebas de interfaz con Playwright y el Chrome instalado
- **Fecha:** 2026-11-27 · **Estado:** Aceptada
- **Decisión:** `scripts/ui_check.py` usa Playwright con `channel="chrome"`, el Chrome que ya está instalado, así que no descarga navegadores. Va en `requirements-dev.txt`, no en `requirements.txt`. Saca capturas en celular, tablet y escritorio, que se revisan a mano.
- **Motivo:** cumplir D-016 requiere ver la interfaz de verdad, no solo testear la lógica.

## D-024 — Detalles del frontend de usuario
- **Fecha:** 2026-11-27 · **Estado:** Aceptada
- **Decisión:**
  - **UUID a mano** con `crypto.getRandomValues`. `crypto.randomUUID()` (y también `navigator.clipboard`) solo existen en contextos seguros, y la rocola se usa por `http://IP-local`. Lo mismo hay que tener en cuenta para el botón "Copiar" del host en la Fase D.
  - **Sin parpadeos:** cada sección se redibuja solo si su HTML cambió (`setHTML`). La animación de entrada se usa solo con resultados de búsqueda nuevos.
  - **La búsqueda se hace al enviar** (Enter o botón), no mientras se escribe: yt-dlp tarda ~2 s y no conviene saturarlo. Pegar un link de YouTube busca al instante.
  - **Miniatura grande:** `hqdefault.jpg`, que existe siempre. `maxresdefault` da 404 en muchos videos.
  - **Tipografía:** Plus Jakarta Sans (Google Fonts) con respaldo en las fuentes del sistema si no hay internet.
  - **Paleta:** violeta → magenta → rosa, propia. No imita a ninguna app comercial.


## D-025 — Git y GitHub
- **Fecha:** 2026-11-27 · **Estado:** Aceptada (lo pidió el usuario)
- **Decisión:** el proyecto vive en https://github.com/GeroDark/cola_de_musica (rama `main`, repositorio **público**). Al cerrar cada fase, después de las comprobaciones, se hace un commit con un mensaje que describe la fase y se sube a `main`.
- **Cuidados:**
  - `data/`, que tiene el token del host, `.env` y `.venv/` están en `.gitignore`. Antes de cada commit se revisa qué entra.
  - `.gitattributes` fuerza CRLF en los `.cmd` (D-022). El resto se guarda con LF.
- **Motivo:** tener historial y respaldo. Es un proyecto de una sola persona, así que alcanza con trabajar directo en `main`, sin ramas ni pull requests.

## D-026 — Un solo reproductor activo entre las pestañas del host
- **Fecha:** 2026-11-27 · **Estado:** Aceptada
- **Problema:** si hay dos pestañas del host abiertas, las dos reproducirían la música y se escucharía doble. Pasa fácil: al reiniciar el servidor, la pestaña vieja se reconecta sola y `Iniciar Rocola.cmd` abre otra nueva.
- **Decisión:** el servidor recuerda qué conexión de host es el reproductor (`hub.player`), y los comandos `load`/`play`/`pause`/`stop` van solo a esa conexión.
  - `host_hello` lleva `takeover`. La primera conexión de una pestaña recién abierta manda `true` y toma el reproductor. Las reconexiones automáticas mandan `false` y solo lo toman si nadie lo tiene.
  - La pestaña que pierde el reproductor recibe `standby`: frena el video y muestra "La música suena en otra pestaña" con el botón **Reproducir aquí** (`host_take_player`). Sus controles siguen funcionando.
  - Los avisos `player_ended`, `player_error` y `player_progress` solo cuentan si vienen de la pestaña que reproduce.
  - Al tomar el reproductor, siempre se recibe `load` (con la posición y `paused`) o `stop` si no suena nada.
  - `host_online` en el estado indica si hay un reproductor conectado.

## D-027 — La página del host reutiliza `app.js`
- **Fecha:** 2026-11-27 · **Estado:** Aceptada
- **Decisión:** `host.html` tiene los mismos paneles que la página de usuario (buscar, mi lista, cola, personas), así que `app.js` los dibuja también ahí. Con `body[data-role="host"]` agrega los botones del host: quitar cualquier canción, vaciar la lista de alguien y expulsar. `host.js` se encarga del reproductor, los controles, la tarjeta "Comparte este link" y las confirmaciones. Se comunica con `app.js` por los eventos `rocola:open` / `rocola:message` y por `window.Rocola`. `app.js` se conecta en `DOMContentLoaded`, cuando `host.js` ya está escuchando.
- **Detalles:**
  - El host elige un nick recién cuando quiere pedir canciones (botón "Pedir canciones"). Sin nick no se registra como usuario.
  - **Autoplay:** al abrir la página se muestra "Iniciar reproducción". Cualquier clic o tecla en la página habilita el audio. Si después un video no arranca en 6 s, el botón vuelve a aparecer.
  - El progreso se manda cada 2 s y también al pausar o reanudar.
  - Si llega un `load` de la canción que ya está cargada (por ejemplo, tras una reconexión), no se reinicia.
  - **Copiar:** usa `navigator.clipboard` en contexto seguro y, si no, el método viejo (`execCommand("copy")`).
  - Barra espaciadora = play/pausa.
  - Expulsar, vaciar la lista de alguien y vaciar la cola piden confirmación. Quitar una canción, no.

## D-028 — El host se abre por `localhost`, no por IP
- **Fecha:** 2026-11-27 · **Estado:** Aceptada
- **Problema (encontrado al probar):** YouTube rechaza con error 150 ("el autor no permite reproducirlo fuera de YouTube") muchos videos oficiales de sellos cuando la página que los embebe está en una IP, sea `127.0.0.1` o `192.168.x.x`. Con un nombre (`localhost`, `rocola`, un dominio), los mismos videos suenan. Se comprobó con Chrome con y sin ventana: no depende de la prueba automatizada ni del user-agent. `playable_in_embed` de yt-dlp no lo detecta: da `True` igual.
- **Decisión:**
  - El link del host que muestran la terminal y `--abrir` es `http://localhost:PUERTO/host?token=...`.
  - Si se entra por `127.0.0.1`, la página se redirige sola a `localhost`.
  - Si se entra por otra IP (desde otra PC), se muestra un aviso con el link a `localhost`.
  - Los usuarios siguen entrando por la IP de la red: su página no embebe videos.
- **Si igual falla un video:** el reproductor lo salta solo y lo avisa en la actividad.

## D-029 — Cómo se aplican los límites al agregar
- **Fecha:** 2026-11-27 · **Estado:** Aceptada
- **Decisión:** `validate_new_song` corre en el servidor después del último `await` (los metadatos de yt-dlp), así que dos pedidos simultáneos no pueden colarse a la vez (D-019). Se comprueba en este orden y cada caso da un error con su propio código:
  1. Pendientes ≥ `MAX_PENDING_PER_USER` → `limit_pending`.
  2. En vivo → `live`.
  3. Sin duración conocida → `no_duration`.
  4. Más de `MAX_DURATION_MIN` → `too_long`. Exactamente 10 min se acepta.
  5. Si está sonando o ya está en la cola de cualquiera → `duplicate`. El mensaje dice quién la pidió.
  6. Si sonó dentro de `REPEAT_WINDOW_MIN` → `recent`. El mensaje dice cuánto falta para poder pedirla.
- **Detalles:**
  - "Sonó" significa que empezó a sonar, aunque después se haya saltado. La excepción es un video que dio error en el reproductor: se borra del historial porque en realidad no sonó.
  - El estado público incluye `recent` (lo que sonó dentro de la ventana) para que la búsqueda lo marque antes de intentar. El cliente marca lo que puede y el servidor tiene la última palabra.
  - El historial se guarda 25 h, que alcanza para la ventana máxima configurable de 24 h.

## D-030 — Votación para saltar
- **Fecha:** 2026-11-27 · **Estado:** Aceptada (completa D-007)
- **Decisión:**
  - `vote_skip` lleva el `song_id` que ve el usuario. Si la canción ya cambió, el voto se ignora y no pasa a la siguiente.
  - `vote: false` quita el voto.
  - Solo cuentan los votos de usuarios conectados. Hacen falta `conectados // 2 + 1` (estrictamente más de la mitad): con 2 personas votan las dos, con 3 alcanzan 2.
  - Los votos se borran al cambiar de canción y no se guardan en disco.
  - La cuenta se revisa al votar y también cuando alguien se desconecta o es expulsado, porque con menos gente los votos que quedan pueden alcanzar.
  - El estado público incluye `skip: {votes, needed, voters}`, con ids públicos (D-017).
  - En la página del host no hay botón de votar (tiene "Saltar"). Se muestra la cuenta "N de M para saltar".

## D-031 — Firewall: un `.cmd` aparte y un aviso, nunca un cambio automático
- **Fecha:** 2026-11-27 · **Estado:** Aceptada
- **Problema:** con el firewall de Windows activo y sin regla, los celulares no pueden entrar. Desde la misma PC todo funciona, así que el problema pasa desapercibido hasta el primer celular.
- **Decisión:**
  - `Permitir en el firewall.cmd` crea la regla "Rocola <puerto>" con un doble clic:
    - entrada TCP;
    - solo perfil **Privado**;
    - el puerto sale de `PORT=` en `.env`, o 8000;
    - pide permiso de administrador (UAC);
    - si la regla ya existía, la reemplaza.
  - `Iniciar Rocola.cmd` consulta si la regla existe (`netsh ... show rule`, que no requiere admin) y, si falta, solo **avisa**.
  - El README trae además el comando de PowerShell a mano y cómo poner la red como "Privada".
- **Motivo:** cambiar el firewall es una decisión de la persona y necesita admin. El lanzador no debería pedir permisos cada vez que arranca. La regla solo para redes privadas evita exponer la rocola en un WiFi público.
- **Detalle técnico:** los `.cmd` no usan bloques `if (...)` con texto libre adentro. Un `)` dentro de un `echo` cierra el bloque y rompe el script ("No se esperaba . en este momento"). Se usan `goto` y etiquetas.

---

## Preguntas abiertas
- [x] ~~¿Confirmas D-001 a D-009?~~ Confirmadas el 2026-11-26.
- [x] ~~¿Se usará git?~~ Sí, con GitHub (D-025), desde el 2026-11-27.
