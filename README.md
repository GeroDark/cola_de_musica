# 🎵 Rocola de oficina

Una rocola para la oficina. Corre en la PC conectada al parlante: cualquiera en la misma red entra desde el celular o la compu, busca canciones de YouTube y las agrega a una cola compartida. La cola se reparte **por turnos entre personas**, así nadie la acapara.

- Sin cuentas ni apps: se entra con un link o escaneando un QR.
- Turnos justos: suena una canción de cada persona, por orden (1 o 2 por turno, lo elige el host).
- El host controla todo desde su ventana: play/pausa, saltar, quitar canciones, expulsar.
- Una por oficina: si varias oficinas comparten el WiFi, cada una tiene la suya, con su nombre.
- Nunca en silencio: si la cola se vacía, la rocola elige sola una canción según lo que vienen escuchando.

---

## Requisitos

- Una PC con **Windows 10 u 11** conectada al parlante y a **internet** (la música viene de YouTube).
- Los celulares tienen que estar en **la misma red** (WiFi o cable) que esa PC.

Nada más: Python y lo demás se instalan solos.

## Puesta en marcha

### 1. Descargar

En GitHub: **Code → Download ZIP**. Descomprime el ZIP donde quieras (por ejemplo en Documentos).

<sub>Con git: `git clone https://github.com/GeroDark/cola_de_musica.git`</sub>

### 2. Doble clic en `Iniciar Rocola.cmd`

La **primera vez**:

1. Si Windows pregunta si quieres ejecutar el archivo, elige **Ejecutar**.
2. Se instala lo necesario, **incluso Python** si no está. Tarda unos minutos.
3. Pregunta **"¿Permitir ahora?"**: responde **S** y acepta el permiso de Windows. Así los celulares pueden entrar. Ver [qué cambia en Windows](#qué-cambia-en-windows).
4. Crea el acceso directo **"Rocola de oficina"** en el escritorio.
5. Pregunta **cómo se llama la oficina** (por ejemplo "Contabilidad"). Ese nombre aparece en la rocola. Si no quieres ponerle nombre, presiona Enter.
6. Se abre la **ventana de la rocola** (el host) y muestra el QR para compartir.

Las **siguientes veces**: doble clic en el acceso directo **"Rocola de oficina"** del escritorio. Arranca directo.

En la ventana negra también aparecen el **link para compartir**, el **link del host** y el QR. Para detener la rocola, cierra esa ventana o presiona **Ctrl+C**.

### Qué cambia en Windows

Al responder **S** y aceptar el permiso, la rocola:

- crea la regla del firewall **"Rocola 8000"**: deja entrar conexiones al puerto 8000 solo en redes **privadas** y **de dominio** (las de oficina). En un WiFi público (cafetería, aeropuerto) la rocola no queda expuesta;
- si la red de esta PC estaba marcada como **"Pública"**, la cambia a **"Privada"**. Si no, Windows bloquea a los demás equipos.

Si respondes **N**, la rocola funciona solo desde esta PC y vuelve a preguntar la próxima vez.

Para quitar la regla, en PowerShell como administrador: `Remove-NetFirewallRule -DisplayName "Rocola 8000"`.

### Varias oficinas en la misma red

Cada oficina tiene **su propia rocola**, en la PC conectada a su parlante:

1. En esa PC, hace los mismos pasos: bajar el ZIP y doble clic en `Iniciar Rocola.cmd`.
2. Cuando pregunta el nombre, pone el de su oficina: "Contabilidad", "Diseño", "Piso 3"…

Cada PC tiene su propia dirección en la red, así que cada rocola tiene su propio link y su propio QR. Las colas no se mezclan, aunque todas usen el mismo WiFi. Y si una PC se apaga, las demás siguen sonando.

El nombre de la oficina aparece arriba en la página y encima del QR grande. Si alguien entra por error a la de al lado, se da cuenta enseguida.

---

## Uso

### En la PC del parlante (host)

La **ventana de la rocola** se abre sola al arrancar y la música suena sola: no hay que hacer nada.

1. Muestra el **QR** (botón **Ampliar** para verlo en grande) o copia el link y compártelo en el chat de la oficina.
2. Listo: cuando alguien agrega una canción, empieza a sonar.

La ventana de la rocola es una ventana aparte de Chrome o Edge, con su propio perfil, y puede quedar detrás de otras ventanas mientras trabajas.

Controles del host (solo el host puede saltar canciones):

| Control | Qué hace |
|---|---|
| ▶ / ❚❚ (o la **barra espaciadora**) | Play / pausa |
| **Saltar** | Pasa a la siguiente |
| **Por turno 1 · 2** | Cuántas canciones seguidas suenan de cada persona |
| **Vaciar cola** | Quita todas las canciones pendientes (la que suena sigue) |
| 🗑 en la cola | Quita esa canción |
| En **Personas**: vaciar lista / expulsar | Quita las canciones de alguien o lo saca de la rocola |
| **Pedir canciones** | El host también puede agregar canciones con su propio nick |
| **Rocola automática** (interruptor) | Si la cola se vacía, la rocola elige sola. Ver [abajo](#rocola-automática) |

> Si la abres en el navegador de siempre (por ejemplo con `HOST_VENTANA=0`), haz clic una vez en **"Iniciar reproducción"**: los navegadores piden un clic antes de reproducir con sonido.
>
> Ábrela siempre **en esta misma PC** con el link `http://localhost:8000/host?token=…`. Si la abres por IP (`192.168…`), YouTube bloquea muchos videos oficiales y se saltarían solos. La página avisa si pasa.
>
> El link del host es **privado** (tiene una clave). No lo compartas.

### Rocola automática

Cuando se acaba la última canción de la cola y nadie pidió otra, **la rocola elige una sola**, según lo que vienen escuchando. Así la música no se corta cuando a nadie se le ocurre qué poner.

- **Aprende de lo que piden las personas**, nunca de lo que pone ella. Empieza a elegir cuando ya se pidieron 3 canciones.
- **Primero el artista:** sortea uno de los más escuchados (los más pedidos y los más recientes tienen más chance). Casi siempre pone otra canción de ese artista y, a veces, una de un artista parecido. Las parecidas salen del "Mix" que arma YouTube para esa canción.
- **No repite** lo que sonó en las últimas 3 horas.
- En "Sonando ahora" se ve **"🤖 Elegida por la rocola · porque escucharon Coldplay"**.
- **Si alguien pide una canción**, suena apenas termine la que puso la rocola: no la corta a la mitad.
- **Si el host la salta**, la rocola aprende que esa no va: no la vuelve a poner y baja un poco a ese artista.
- **Se detiene sola** si pasan 3 horas sin que nadie pida nada, así no suena toda la noche. Vuelve apenas alguien pide una.

En la ventana del host, el panel **Rocola automática** muestra lo que aprendió (los artistas más escuchados) y tiene:
- el **interruptor** para encenderla o apagarla;
- **Que elija ahora**, para arrancar con la cola vacía (por ejemplo, a la mañana);
- **Borrar memoria**, para que vuelva a aprender desde cero.

La memoria es de cada rocola: cada oficina aprende su propio gusto.

**Dónde se guarda:** en esta PC, en el archivo `data/state.json` de la carpeta de la rocola (en la parte `"memory"`), junto con la cola. No se sube a internet ni a GitHub. Guarda:
- las últimas 500 canciones que pidieron las personas: video, título, canal, artista y cuándo sonó. No guarda quién la pidió;
- los saltos del host a canciones que eligió la rocola, de los últimos 30 días;
- las canciones que no debe volver a elegir, porque el host las saltó o YouTube no dejó reproducirlas;
- si está encendida y cuándo fue el último pedido.

Se guarda sola en cada cambio y sobrevive a reinicios. Se borra con **Borrar memoria**, o borrando la carpeta `data`.

### Desde el celular (todos)

1. Escanea el QR o abre el link (por ejemplo `http://192.168.0.157:8000`).
2. Elige un **nick**.
3. **Buscar**: escribe canción o artista, o pega un link de YouTube / YouTube Music / youtu.be.
4. **Mi lista**: tus canciones, en el orden que quieras (↑ ↓) o quítalas.
5. **Cola**: el orden real, con cuánto falta para cada una y cuándo te toca.

### Reglas

- Máximo **5 canciones esperando** por persona.
- Máximo **10 minutos** por canción. No se aceptan transmisiones en vivo.
- **Sin repetidas**: no se puede agregar una canción que ya está en la cola o que sonó en los últimos **30 minutos**.
- **Saltar** una canción: solo el host.

---

## Configuración (opcional)

Las opciones van en el archivo `.env` de la carpeta de la rocola. Ese archivo se crea solo la primera vez, al elegir el nombre de la oficina.
Ábrelo con el Bloc de notas y agrega las líneas que necesites. Todas están explicadas en `.env.example`, y todas son opcionales.

| Variable | Por defecto | Qué hace |
|---|---|---|
| `NOMBRE_OFICINA` | *(se pregunta)* | Nombre que aparece en la rocola. Si la línea no existe, se pregunta al arrancar la primera vez. `""` = sin nombre. |
| `PORT` | `8000` | Puerto del servidor. Si lo cambias, al arrancar la rocola vuelve a preguntar para permitir el puerto nuevo. |
| `HOST_TOKEN` | *(se genera)* | Clave fija para el link del host. Si está vacío, se genera una y se guarda en `data/state.json`. |
| `PUBLIC_HOST` | *(se detecta)* | IP o nombre que aparece en el link para compartir, por si se detecta mal (VPN, Hamachi, varias placas de red). |
| `HOST_VENTANA` | `1` | `1`: el host se abre en su propia ventana de Chrome/Edge y suena sin clic. `0`: en el navegador de siempre. |
| `AUTOMATICA` | `1` | Rocola automática encendida (`1`) o apagada (`0`) al empezar. Después manda el interruptor de la ventana del host. |
| `AUTOMATICA_HORAS` | `3` | La rocola automática se detiene si pasan estas horas sin pedidos (de 1 a 24). |
| `MAX_PENDING_PER_USER` | `5` | Canciones esperando por persona. |
| `MAX_DURATION_MIN` | `10` | Duración máxima de una canción, en minutos. |
| `REPEAT_WINDOW_MIN` | `30` | Minutos antes de poder repetir una canción (`0` = se puede repetir enseguida). |
| `DEFAULT_PER_TURN` | `1` | Canciones por turno al arrancar (1 o 2). |

Reinicia la rocola después de cambiar el `.env`.

### Arrancar sin el `.cmd`

```powershell
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python run.py            # o: run.py --abrir para abrir también la ventana del host
```

---

## Problemas comunes

**Los celulares no pueden entrar (la página no carga).**
- ¿Respondiste **S** a "¿Permitir ahora?" y aceptaste el permiso de Windows? Si no, cierra la rocola y ábrela de nuevo: vuelve a preguntar.
- ¿El celular está en la **misma red**? Muchas redes de "Invitados" aíslan a los equipos entre sí: usa la red principal.
- ¿El link tiene la IP correcta? Si la PC tiene VPN o Hamachi puede mostrar otra; fija la correcta con `PUBLIC_HOST` en `.env`. Para ver tu IP: `ipconfig` → "Dirección IPv4" de tu WiFi/Ethernet.
- Si no se puede permitir automáticamente (por ejemplo, en una PC de empresa sin permisos de administrador), hazlo a mano o pídeselo a sistemas:
  1. Configuración → Red e Internet → tu red → Propiedades → **Perfil de red: Privada**.
  2. PowerShell **como administrador**:
     ```powershell
     New-NetFirewallRule -DisplayName "Rocola 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private,Domain
     ```
  Si algo falló al permitirlo, el detalle queda en `data/permiso-error.txt`.

**El link para compartir dice `127.0.0.1`.**
No se detectó la red. Revisa la conexión o define `PUBLIC_HOST` en `.env`.

**No suena nada.**
- Si en la ventana del host aparece **"Iniciar reproducción"**, haz clic ahí.
- Revisa el volumen de la PC.
- Si dice "La música suena en otra pestaña", hay otra ventana del host abierta: ciérrala o toca **Reproducir aquí**.

**Algunas canciones se saltan con "el autor no permite reproducirlo fuera de YouTube".**
Algunos sellos discográficos no dejan que sus videos suenen fuera de youtube.com. La rocola usa el reproductor oficial de YouTube y no puede saltarse ese bloqueo: la canción se salta sola y la actividad lo avisa.
- Si se saltan **muchas**, seguramente la página del host está abierta por IP. Ábrela con el link `http://localhost:8000/host?token=…`. La ventana que abre `Iniciar Rocola.cmd` ya lo hace bien.
- Si falla **una en particular**, pide otra versión de la misma canción. Suelen funcionar las que dicen **"letra"/"lyrics"**, **"audio"** o **"en vivo"**, y las subidas por fans. Las que más fallan son los videoclips oficiales de los grandes sellos (VEVO, Sony, Universal, Warner).

**Salen anuncios de YouTube.**
La ventana de la rocola tiene su propio perfil, sin tu sesión de YouTube. Si tienes YouTube Premium, inicia sesión una vez dentro de esa ventana (en el video, **Mirar en YouTube** → iniciar sesión) y queda guardada.

**La búsqueda no funciona o tarda mucho.**
YouTube cambia seguido y la herramienta de búsqueda (yt-dlp) se actualiza sola cada vez que arranca `Iniciar Rocola.cmd`. Ciérrala y vuelve a abrirla con internet. A mano: `.venv\Scripts\python -m pip install -U yt-dlp`.

**Perdí el link del host.**
Aparece en la ventana negra de la rocola. La clave también está en `data/state.json` (`host_token`), o puedes fijar una propia con `HOST_TOKEN` en `.env`.

**Borré el acceso directo del escritorio.**
Haz doble clic en `Iniciar Rocola.cmd` de la carpeta de la rocola, o borra el archivo `.venv\acceso_directo.hecho` y se vuelve a crear la próxima vez.

**Entré a la rocola de otra oficina.**
Mira el nombre que aparece arriba, al lado de "Rocola". Escanea el QR de tu oficina, o pídele el link al host.

**Quiero cambiar el nombre de la oficina.**
Abre el archivo `.env` de la carpeta de la rocola con el Bloc de notas, cambia la línea `NOMBRE_OFICINA="…"` y reinicia la rocola. Si borras esa línea, vuelve a preguntarlo al arrancar.

**La rocola automática pone cosas que no nos gustan.**
- Sáltala con **Saltar**: esa canción no vuelve y su artista pierde peso.
- Si eligió mal desde el principio, usa **Borrar memoria** en el panel "Rocola automática" y pidan unas cuantas canciones de lo que sí les gusta.
- Si prefieren el silencio cuando la cola se vacía, apágala con el interruptor.

**La rocola automática no pone nada.**
Mira el panel "Rocola automática" en la ventana del host. Ahí dice si está apagada, si todavía está aprendiendo (necesita 3 canciones pedidas) o si está en pausa porque nadie pidió nada en 3 horas. En ese caso, toca **Que elija ahora**.

**Quiero empezar de cero.**
Detén la rocola y borra la carpeta `data`. Se pierden la cola, los usuarios, el historial y la memoria de la rocola automática, y se genera una clave nueva para el host.

**No se pudo instalar Python automáticamente.**
Se abre la página de python.org: instálalo marcando **"Add python.exe to PATH"** y vuelve a abrir `Iniciar Rocola.cmd`.

---

## Para desarrolladores

- **Stack:** Python + FastAPI + WebSockets, yt-dlp para buscar, HTML/JS/CSS sin build, YouTube IFrame API en el host. Estado en memoria y en `data/state.json`.
- **Tests:** `.venv\Scripts\python -m pytest`
- **Pruebas en navegador real** (usan el Chrome instalado y YouTube real):
  ```bat
  .venv\Scripts\python -m pip install -r requirements-dev.txt

  rem en otra ventana de cmd, un servidor con datos de prueba:
  set DATA_FILE=%TEMP%\rocola-prueba\state.json & set PORT=8765 & set HOST_TOKEN=tok-prueba-host & .venv\Scripts\python run.py

  rem y las pruebas:
  .venv\Scripts\python scripts\ui_check.py     http://127.0.0.1:8765 %TEMP%\capturas-ui
  .venv\Scripts\python scripts\host_check.py   http://127.0.0.1:8765 tok-prueba-host %TEMP%\capturas-host
  .venv\Scripts\python scripts\limits_check.py http://127.0.0.1:8765 tok-prueba-host %TEMP%\capturas-limites
  .venv\Scripts\python scripts\auto_check.py   http://127.0.0.1:8765 tok-prueba-host %TEMP%\capturas-auto

  rem la ventana propia del host suena sin clic (servidor arrancado con run.py --abrir):
  .venv\Scripts\python scripts\autoplay_check.py http://IP-DE-LA-RED:8765
  ```
  Conviene reiniciar el servidor con datos limpios entre una prueba y otra.
