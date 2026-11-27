# 🎵 Rocola de oficina

Una rocola para la oficina. Corre en la PC conectada al parlante: cualquiera en la misma red entra desde el celular o la compu, busca canciones de YouTube y las agrega a una cola compartida. La cola se reparte **por turnos entre personas**, así nadie la acapara.

- Sin cuentas ni apps: se entra con un link o escaneando un QR.
- Turnos justos: suena una canción de cada persona, por orden (1 o 2 por turno, lo elige el host).
- Votación para saltar: si vota más de la mitad de los conectados, se salta la canción.
- El host controla todo desde su página: play/pausa, saltar, quitar canciones, expulsar.

---

## Requisitos

- **Windows 10 u 11** en la PC del parlante, con **internet** (la música viene de YouTube).
- **Python 3.11 o superior** ([python.org/downloads](https://www.python.org/downloads/)). Al instalarlo, marca la casilla **"Add python.exe to PATH"**.
- Los celulares tienen que estar en **la misma red** (WiFi o cable) que esa PC.

## Puesta en marcha

### 1. Descargar

```powershell
git clone https://github.com/GeroDark/cola_de_musica.git
```

…o descarga el ZIP desde GitHub (**Code → Download ZIP**) y descomprímelo.

### 2. Dejar entrar a los celulares (una sola vez)

Windows bloquea por defecto las conexiones que llegan desde otros equipos. Hay que hacer **dos cosas**:

**a) La red tiene que estar como "Privada".**
Configuración → Red e Internet → tu red WiFi o Ethernet → Propiedades → **Perfil de red: Privada**.
(En una red "Pública" Windows bloquea todo y la regla de abajo no aplica.)

**b) Abrir el puerto 8000 en el firewall.**
Haz doble clic en **`Permitir en el firewall.cmd`** y acepta el permiso de administrador.
O, si prefieres hacerlo a mano, abre **PowerShell como administrador** y ejecuta:

```powershell
New-NetFirewallRule -DisplayName "Rocola 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
```

> La regla solo vale para redes privadas: en un WiFi público (cafetería, aeropuerto) la rocola no queda expuesta.
> Para quitarla: `Remove-NetFirewallRule -DisplayName "Rocola 8000"`.

### 3. Arrancar

Haz doble clic en **`Iniciar Rocola.cmd`**.

- La primera vez prepara todo sola (tarda un minuto). Las siguientes arranca directo.
- En la ventana negra aparecen el **link para compartir**, el **link del host** y un **QR**.
- Se abre sola la **página del host** en el navegador.

Para detenerla, cierra la ventana o presiona **Ctrl+C**.

---

## Uso

### En la PC del parlante (host)

1. En la página del host, haz clic en **"Iniciar reproducción"** (los navegadores piden un clic antes de reproducir con sonido).
2. Muestra el **QR** (botón **Ampliar** para verlo en grande) o copia el link y compártelo en el chat de la oficina.
3. Listo: cuando alguien agrega una canción, empieza a sonar sola.

Controles del host:

| Control | Qué hace |
|---|---|
| ▶ / ❚❚ (o la **barra espaciadora**) | Play / pausa |
| **Saltar** | Pasa a la siguiente |
| **Por turno 1 · 2** | Cuántas canciones seguidas suenan de cada persona |
| **Vaciar cola** | Quita todas las canciones pendientes (la que suena sigue) |
| 🗑 en la cola | Quita esa canción |
| En **Personas**: vaciar lista / expulsar | Quita las canciones de alguien o lo saca de la rocola |
| **Pedir canciones** | El host también puede agregar canciones con su propio nick |

> **Importante:** abre la página del host **en esta misma PC** con el link que dice `http://localhost:8000/host?token=…`. Si la abres por IP (`192.168…`), YouTube bloquea muchos videos oficiales y se saltarían solos. La página avisa si pasa.
>
> El link del host es **privado** (tiene una clave). No lo compartas.

### Desde el celular (todos)

1. Escanea el QR o abre el link (por ejemplo `http://192.168.0.157:8000`).
2. Elige un **nick**.
3. **Buscar**: escribe canción o artista, o pega un link de YouTube / YouTube Music / youtu.be.
4. **Mi lista**: tus canciones, en el orden que quieras (↑ ↓) o quítalas.
5. **Cola**: el orden real, con cuánto falta para cada una y cuándo te toca.
6. **Votar para saltar** en "Sonando ahora", si la canción no convence.

### Reglas

- Máximo **5 canciones esperando** por persona.
- Máximo **10 minutos** por canción. No se aceptan transmisiones en vivo.
- **Sin repetidas**: no se puede agregar una canción que ya está en la cola o que sonó en los últimos **30 minutos**.
- **Votación**: se salta con **más de la mitad** de los conectados (con 2 personas, las dos; con 3, dos; con 4, tres).

---

## Configuración (opcional)

Copia `.env.example` como `.env` y cambia lo que necesites. Todo es opcional.

| Variable | Por defecto | Qué hace |
|---|---|---|
| `PORT` | `8000` | Puerto del servidor. Si lo cambias, abre ese puerto en el firewall (el `.cmd` del firewall lo toma solo). |
| `HOST_TOKEN` | *(se genera)* | Clave fija para el link del host. Si está vacío, se genera una y se guarda en `data/state.json`. |
| `PUBLIC_HOST` | *(se detecta)* | IP o nombre que aparece en el link para compartir, por si se detecta mal (VPN, Hamachi, varias placas de red). |
| `MAX_PENDING_PER_USER` | `5` | Canciones esperando por persona. |
| `MAX_DURATION_MIN` | `10` | Duración máxima de una canción, en minutos. |
| `REPEAT_WINDOW_MIN` | `30` | Minutos antes de poder repetir una canción (`0` = se puede repetir enseguida). |
| `DEFAULT_PER_TURN` | `1` | Canciones por turno al arrancar (1 o 2). |

Reinicia la rocola después de cambiar el `.env`.

### Arrancar sin el `.cmd`

```powershell
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python run.py            # o: run.py --abrir para abrir el host en el navegador
```

---

## Problemas comunes

**Los celulares no pueden entrar (la página no carga).**
- ¿Hiciste el paso 2 (red **Privada** + regla del firewall)? Al arrancar, `Iniciar Rocola.cmd` avisa si falta la regla.
- ¿El celular está en la **misma red**? Muchas redes de "Invitados" aíslan a los equipos entre sí: usa la red principal.
- ¿El link tiene la IP correcta? Si la PC tiene VPN o Hamachi puede mostrar otra; fija la correcta con `PUBLIC_HOST` en `.env`. Para ver tu IP: `ipconfig` → "Dirección IPv4" de tu WiFi/Ethernet.

**El link para compartir dice `127.0.0.1`.**
No se detectó la red. Revisa la conexión o define `PUBLIC_HOST` en `.env`.

**No suena nada.**
- Haz clic en **"Iniciar reproducción"** en la página del host.
- Revisa el volumen de la PC y que no esté silenciada la pestaña.
- Si dice "La música suena en otra pestaña", hay otra pestaña del host abierta: ciérrala o toca **Reproducir aquí**.

**Muchas canciones se saltan con "el autor no permite reproducirlo fuera de YouTube".**
Seguramente la página del host está abierta por IP. Ábrela con el link `http://localhost:8000/host?token=…`. Si aun así alguna falla, es que ese video está bloqueado para reproducirse fuera de YouTube: prueba otra versión (lyric video, audio, en vivo).

**La búsqueda no funciona o tarda mucho.**
YouTube cambia seguido y la herramienta de búsqueda (yt-dlp) se actualiza sola cada vez que arranca `Iniciar Rocola.cmd`. Ciérrala y vuelve a abrirla con internet. A mano: `.venv\Scripts\python -m pip install -U yt-dlp`.

**Perdí el link del host.**
Aparece en la ventana de la rocola. La clave también está en `data/state.json` (`host_token`), o puedes fijar una propia con `HOST_TOKEN` en `.env`.

**Quiero empezar de cero.**
Detén la rocola y borra `data/state.json`. Se pierden la cola, los usuarios y el historial, y se genera una clave nueva para el host.

**Windows no encuentra Python.**
Instálalo desde python.org marcando **"Add python.exe to PATH"** y vuelve a abrir `Iniciar Rocola.cmd`.

---

## Para desarrolladores

- **Stack:** Python + FastAPI + WebSockets, yt-dlp para buscar, HTML/JS/CSS sin build, YouTube IFrame API en el host. Estado en memoria y en `data/state.json`.
- **Documentación del proyecto:** [PLAN_MAESTRO.md](PLAN_MAESTRO.md) (fases, estructura, protocolo) y [DECISIONES.md](DECISIONES.md) (cada decisión con su motivo).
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
  ```
  Conviene reiniciar el servidor con datos limpios entre una prueba y otra.
