"""Núcleo en tiempo real: conexiones WebSocket, manejo de mensajes y difusión del estado.

El servidor tiene la última palabra (D-012): los navegadores envían acciones
y reciben el estado completo cada vez que algo cambia.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import random
import re
import secrets
import time
import uuid
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Protocol

from fastapi import WebSocket

from . import queue_logic as ql
from .config import Settings
from .memory import AUTO_NICK, AUTO_OWNER, MIN_LEARNED, SAME_ARTIST_PROB, Memory, Pick, artist_of
from .queue_logic import Song
from .state import AppState, NowPlaying
from .youtube import VIDEO_ID_RE, VideoInfo, YouTubeError, parse_video_id

log = logging.getLogger("rocola.hub")

NICK_MIN, NICK_MAX = 2, 20
CLIENT_ID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")

PLAYER_ERRORS = {
    2: "el id del video no es válido",
    5: "error del reproductor",
    100: "el video no existe o es privado",
    101: "el autor no permite reproducirlo fuera de YouTube",
    150: "el autor no permite reproducirlo fuera de YouTube",
    153: "YouTube rechazó el reproductor (falta el referer)",
}


class YouTubeLike(Protocol):
    async def search(self, query: str) -> list[VideoInfo]: ...
    async def get_video(self, video_id: str) -> VideoInfo: ...
    async def mix(self, video_id: str) -> list[VideoInfo]: ...


AUTO_NO_REPEAT_SEC = 3 * 60 * 60  # la rocola no repite lo que sonó en las últimas 3 h
AUTO_MAX_FAILURES = 3            # canciones automáticas seguidas que fallan antes de detenerse


class ClientError(Exception):
    """Error que se le devuelve al cliente como ``{"type": "error"}``."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def public_id(client_id: str) -> str:
    """Id que se puede mostrar a todos. El client_id real queda privado (D-017)."""
    return hashlib.sha256(client_id.encode()).hexdigest()[:12]


def _fmt_dur(sec: int) -> str:
    m, s = divmod(int(sec), 60)
    if m >= 60:
        h, m = divmod(m, 60)
        return f"{h} h {m} min" if m else f"{h} h"
    return f"{m} min" if not s else f"{m}:{s:02d}"


def _canciones(n: int) -> str:
    return f"{n} canción" if n == 1 else f"{n} canciones"


def clean_nick(raw: Any) -> str | None:
    if not isinstance(raw, str):
        return None
    nick = " ".join(raw.split())
    return nick if NICK_MIN <= len(nick) <= NICK_MAX else None


@dataclass(eq=False)
class Connection:
    ws: WebSocket
    client_id: str | None = None
    is_host: bool = False

    async def send(self, msg: dict[str, Any]) -> None:
        try:
            await self.ws.send_json(msg)
        except Exception:  # la desconexión se detecta en el loop de recepción
            pass


Handler = Callable[[Connection, dict[str, Any]], Awaitable[None]]


class Hub:
    def __init__(self, settings: Settings, state: AppState, yt: YouTubeLike) -> None:
        self.settings = settings
        self.state = state
        self.yt = yt
        self.connections: set[Connection] = set()
        self._user_handlers: dict[str, Handler] = {
            "hello": self.on_hello,
            "set_nick": self.on_set_nick,
            "add_song": self.on_add_song,
            "remove_song": self.on_remove_song,
            "reorder": self.on_reorder,
            "host_hello": self.on_host_hello,
        }
        self._host_handlers: dict[str, Handler] = {
            "player_ended": self.on_player_ended,
            "player_error": self.on_player_error,
            "player_progress": self.on_player_progress,
            "host_play": self.on_host_play,
            "host_pause": self.on_host_pause,
            "host_skip": self.on_host_skip,
            "host_remove_song": self.on_host_remove_song,
            "host_kick_user": self.on_host_kick_user,
            "host_clear_user": self.on_host_clear_user,
            "host_clear_queue": self.on_host_clear_queue,
            "host_set_per_turn": self.on_host_set_per_turn,
            "host_take_player": self.on_host_take_player,
            "host_set_auto": self.on_host_set_auto,
            "host_auto_now": self.on_host_auto_now,
            "host_clear_memory": self.on_host_clear_memory,
        }
        # Conexión de host que reproduce el audio. Puede haber varias pestañas de host
        # abiertas, pero solo una suena; las demás quedan "en espera" (D-026).
        self.player: Connection | None = None
        # Rocola automática (D-035)
        self.rng = random.Random()
        self._auto_task: asyncio.Task[None] | None = None
        self._prefetch: Pick | None = None   # elegida de antemano mientras suena la última de la cola
        self._auto_failures = 0

    # ================================================================== conexiones

    async def connect(self, ws: WebSocket) -> Connection:
        await ws.accept()
        conn = Connection(ws)
        self.connections.add(conn)
        await conn.send(self.state_message())
        return conn

    async def disconnect(self, conn: Connection) -> None:
        self.connections.discard(conn)
        if conn is self.player:
            self.player = None
        if conn.client_id or conn.is_host:
            await self.broadcast_state()  # cambia la lista de conectados

    def online_ids(self) -> set[str]:
        return {c.client_id for c in self.connections if c.client_id}

    async def handle(self, conn: Connection, msg: dict[str, Any]) -> None:
        kind = msg.get("type")
        try:
            if kind in self._user_handlers:
                await self._user_handlers[kind](conn, msg)
            elif kind in self._host_handlers:
                if not conn.is_host:
                    raise ClientError("forbidden", "Solo el host puede hacer eso.")
                await self._host_handlers[kind](conn, msg)
            else:
                raise ClientError("unknown_type", f"Mensaje desconocido: {kind!r}")
        except ClientError as err:
            await conn.send({"type": "error", "code": err.code, "message": err.message})

    # ================================================================== difusión

    async def broadcast(self, msg: dict[str, Any]) -> None:
        await asyncio.gather(*(c.send(msg) for c in list(self.connections)))

    async def broadcast_state(self) -> None:
        await self.broadcast(self.state_message())

    async def send_to_player(self, msg: dict[str, Any]) -> None:
        if self.player is not None:
            await self.player.send(msg)

    async def commit(self) -> None:
        """Guarda y avisa a todos. Se llama después de cada cambio."""
        self.state.save()
        await self.broadcast_state()

    def event(self, text: str, kind: str = "info") -> None:
        self.state.add_event(text, kind)

    # ================================================================== estado público

    def nick_of(self, client_id: str, fallback: str = "alguien") -> str:
        user = self.state.queue.users.get(client_id)
        return user.nick if user else fallback

    def song_view(self, song: Song) -> dict[str, Any]:
        return {
            "song_id": song.song_id,
            "video_id": song.video_id,
            "title": song.title,
            "duration": song.duration,
            "channel": song.channel,
            "thumbnail": song.thumbnail,
            "owner": public_id(song.owner_id),
            "owner_nick": self.nick_of(song.owner_id),
        }

    def state_message(self) -> dict[str, Any]:
        st = self.state
        online = self.online_ids()
        users = [
            {"id": public_id(u.client_id), "nick": u.nick, "online": u.client_id in online,
             "pending": len(u.songs)}
            for u in st.queue.users.values()
            if u.client_id in online or u.songs
        ]
        users.sort(key=lambda u: (not u["online"], u["nick"].lower()))
        np = st.now_playing
        now = time.time()
        window = self.settings.repeat_window_min * 60
        now_playing = None
        if np is not None:
            now_playing = {
                **self.song_view(np.song),
                "owner_nick": self.nick_of(np.song.owner_id, np.owner_nick),
                "position": round(np.current_position(), 1),
                "duration": np.duration,
                "paused": np.paused,
                "auto": np.song.owner_id == AUTO_OWNER,
                "reason": np.reason,
            }
        return {
            "type": "state",
            "now_playing": now_playing,
            "queue": [self.song_view(s) for s in ql.project_queue(st.queue)],
            "users": users,
            "feed": list(st.feed),
            "settings": {
                "per_turn": st.queue.per_turn,
                "max_pending": self.settings.max_pending_per_user,
                "max_duration": self.settings.max_duration_sec,
                "repeat_window_min": self.settings.repeat_window_min,
                "name": self.settings.office_name or "",  # nombre de la oficina (D-034)
            },
            "host_online": self.player is not None,
            "auto": self.auto_view(),
            # lo que sonó hace poco, para marcarlo en la búsqueda (no se puede volver a pedir aún)
            "recent": [{"video_id": h["video_id"], "played_at": h["played_at"]}
                       for h in st.history if now - h["played_at"] < window],
        }

    # ================================================================== búsqueda (HTTP)

    async def search(self, query: str) -> list[VideoInfo]:
        video_id = parse_video_id(query)
        if video_id:
            return [await self.yt.get_video(video_id)]
        return await self.yt.search(query)

    # ================================================================== nicks

    def nick_taken(self, nick: str, client_id: str) -> bool:
        """Un nick está ocupado si lo usa otro usuario conectado o con canciones en la cola (D-018)."""
        online = self.online_ids()
        low = nick.lower()
        return any(
            u.nick.lower() == low and u.client_id != client_id and (u.client_id in online or u.songs)
            for u in self.state.queue.users.values()
        )

    def suggest_nick(self, nick: str, client_id: str) -> str:
        base = nick[: NICK_MAX - 2].rstrip()
        for n in range(2, 100):
            candidate = f"{base}{n}"
            if not self.nick_taken(candidate, client_id):
                return candidate
        return f"{base[: NICK_MAX - 4]}{secrets.randbelow(9000) + 1000}"

    def _require_user(self, conn: Connection) -> ql.User:
        user = self.state.queue.users.get(conn.client_id or "")
        if user is None:
            raise ClientError("not_registered", "Primero elige un nick.")
        return user

    # ================================================================== mensajes de usuario

    async def on_hello(self, conn: Connection, msg: dict[str, Any]) -> None:
        client_id = msg.get("client_id")
        if not isinstance(client_id, str) or not CLIENT_ID_RE.match(client_id):
            raise ClientError("bad_client_id", "Identificador de cliente inválido.")
        nick = clean_nick(msg.get("nick"))
        if nick is None:
            raise ClientError("bad_nick", f"El nick debe tener entre {NICK_MIN} y {NICK_MAX} caracteres.")
        if self.nick_taken(nick, client_id):
            await conn.send({"type": "nick_taken", "nick": nick,
                             "suggestion": self.suggest_nick(nick, client_id)})
            return
        user = self.state.queue.users.get(client_id)
        if user is None:
            ql.add_user(self.state.queue, client_id, nick)
            self.event(f"{nick} se unió a la rocola", "join")
        elif user.nick != nick:
            self.event(f"{user.nick} cambió su nick a {nick}", "nick")
            user.nick = nick
        conn.client_id = client_id
        await conn.send({"type": "welcome", "id": public_id(client_id), "nick": nick})
        await self.commit()

    async def on_set_nick(self, conn: Connection, msg: dict[str, Any]) -> None:
        user = self._require_user(conn)
        nick = clean_nick(msg.get("nick"))
        if nick is None:
            raise ClientError("bad_nick", f"El nick debe tener entre {NICK_MIN} y {NICK_MAX} caracteres.")
        if nick == user.nick:
            return
        if self.nick_taken(nick, user.client_id):
            await conn.send({"type": "nick_taken", "nick": nick,
                             "suggestion": self.suggest_nick(nick, user.client_id)})
            return
        self.event(f"{user.nick} cambió su nick a {nick}", "nick")
        user.nick = nick
        await self._send_to_client(user.client_id, {"type": "welcome", "id": public_id(user.client_id),
                                                    "nick": nick})
        await self.commit()

    async def on_add_song(self, conn: Connection, msg: dict[str, Any]) -> None:
        self._require_user(conn)
        video_id = msg.get("video_id")
        if not isinstance(video_id, str) or not VIDEO_ID_RE.match(video_id):
            raise ClientError("bad_video", "Video inválido.")
        try:
            info = await self.yt.get_video(video_id)  # metadatos validados por el servidor (D-005)
        except YouTubeError as err:
            raise ClientError("youtube", str(err))
        # Después del await el usuario pudo haber sido expulsado: se vuelve a buscar.
        user = self._require_user(conn)
        self.validate_new_song(user, info)
        song = Song(
            song_id=uuid.uuid4().hex[:12],
            video_id=info.video_id,
            title=info.title,
            duration=info.duration or 0,
            owner_id=user.client_id,
            channel=info.channel,
            thumbnail=info.thumbnail,
            added_at=time.time(),
        )
        ql.add_song(self.state.queue, song)
        self.state.memory.touch()
        self._auto_failures = 0
        self.event(f"{user.nick} agregó «{song.title}»", "add")
        if self.state.now_playing is None:
            await self.advance()
        await self.commit()

    def validate_new_song(self, user: ql.User, info: VideoInfo) -> None:
        """Límites por usuario y por canción. Se llama después del último ``await``,
        así que nadie puede colarse entre la validación y el alta (D-019)."""
        st, cfg = self.state, self.settings
        if len(user.songs) >= cfg.max_pending_per_user:
            raise ClientError("limit_pending",
                              f"Ya tienes {cfg.max_pending_per_user} canciones esperando. "
                              "Cuando suene alguna podrás agregar otra.")
        if info.is_live:
            raise ClientError("live", "No se pueden agregar transmisiones en vivo.")
        if not info.duration:
            raise ClientError("no_duration", "No se pudo saber cuánto dura ese video, así que no se puede agregar.")
        if info.duration > cfg.max_duration_sec:
            raise ClientError("too_long",
                              f"Dura {_fmt_dur(info.duration)} y el máximo es "
                              f"{_fmt_dur(cfg.max_duration_sec)}. Busca una versión más corta.")
        np = st.now_playing
        if np is not None and np.song.video_id == info.video_id:
            raise ClientError("duplicate", "Esa canción está sonando ahora mismo.")
        for song in ql.project_queue(st.queue):
            if song.video_id == info.video_id:
                if song.owner_id == user.client_id:
                    raise ClientError("duplicate", "Esa canción ya está en tu lista.")
                raise ClientError("duplicate", f"Esa canción ya está en la cola (la pidió {self.nick_of(song.owner_id)}).")
        window = cfg.repeat_window_min * 60
        now = time.time()
        recent = [h["played_at"] for h in st.history
                  if h["video_id"] == info.video_id and now - h["played_at"] < window]
        if recent:
            ago = now - max(recent)
            wait = max(1, round((window - ago) / 60))
            raise ClientError("recent",
                              f"Esa canción sonó {'hace un momento' if ago < 60 else f'hace {round(ago / 60)} min'}. "
                              f"Podrás pedirla de nuevo en {wait} min.")

    async def on_remove_song(self, conn: Connection, msg: dict[str, Any]) -> None:
        user = self._require_user(conn)
        song = ql.find_song(self.state.queue, str(msg.get("song_id")))
        if song is None or song.owner_id != user.client_id:
            raise ClientError("not_found", "Esa canción no está en tu lista.")
        ql.remove_song(self.state.queue, song.song_id)
        self.event(f"{user.nick} quitó «{song.title}»", "remove")
        await self.commit()

    async def on_reorder(self, conn: Connection, msg: dict[str, Any]) -> None:
        user = self._require_user(conn)
        ids = msg.get("song_ids")
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            raise ClientError("bad_order", "Orden inválido.")
        try:
            ql.reorder_songs(self.state.queue, user.client_id, ids)
        except ValueError:
            raise ClientError("bad_order", "Tu lista cambió mientras la ordenabas. Intenta de nuevo.")
        await self.commit()

    async def on_host_hello(self, conn: Connection, msg: dict[str, Any]) -> None:
        token = msg.get("token")
        if not isinstance(token, str) or not secrets.compare_digest(token, self.state.host_token):
            raise ClientError("bad_token", "Token de host inválido.")
        conn.is_host = True
        await conn.send({"type": "host_welcome"})
        # Una pestaña recién abierta toma el reproductor; una que solo se reconecta
        # (takeover=false) lo toma únicamente si nadie lo tiene (D-026).
        if self.player is None or msg.get("takeover", True) is not False:
            await self._set_player(conn)
        else:
            await conn.send({"type": "player_command", "action": "standby"})
        if await self.maybe_auto():
            await self.commit()
        else:
            await self.broadcast_state()

    async def on_host_take_player(self, conn: Connection, msg: dict[str, Any]) -> None:
        await self._set_player(conn)
        await self.broadcast_state()

    async def _set_player(self, conn: Connection) -> None:
        old, self.player = self.player, conn
        if old is not None and old is not conn:
            await old.send({"type": "player_command", "action": "standby"})
        # siempre se le dice qué hacer: si no hay nada sonando, "stop" la saca de la espera
        np = self.state.now_playing
        if np is not None:
            await conn.send(self._load_command(np, start=np.current_position()))
        else:
            await conn.send({"type": "player_command", "action": "stop"})

    # ================================================================== reproducción

    def _load_command(self, np: NowPlaying, start: float = 0.0) -> dict[str, Any]:
        return {"type": "player_command", "action": "load", "song_id": np.song.song_id,
                "video_id": np.song.video_id, "title": np.song.title,
                "thumbnail": np.song.thumbnail, "start": round(start, 1), "paused": np.paused}

    async def advance(self) -> None:
        """Pasa a la siguiente canción de la cola (o a "esperando canciones")."""
        st = self.state
        song = ql.next_song(st.queue)
        if song is None:
            st.now_playing = None
            if not await self.maybe_auto():
                await self.send_to_player({"type": "player_command", "action": "stop"})
            return
        now = time.time()
        nick = self.nick_of(song.owner_id)
        st.now_playing = NowPlaying(song=song, owner_nick=nick, started_at=now,
                                    duration=float(song.duration), updated_at=now)
        st.add_history(song, now)
        st.memory.learn(song.video_id, song.title, song.channel, now)  # solo lo que piden personas
        self.event(f"Sonando «{song.title}», pedida por {nick}", "play")
        await self.send_to_player(self._load_command(st.now_playing))
        if not ql.project_queue(st.queue):
            self._spawn_auto()  # era la última de la cola: la rocola va eligiendo la siguiente

    def _is_current(self, song_id: Any) -> bool:
        np = self.state.now_playing
        return np is not None and song_id == np.song.song_id

    async def on_player_ended(self, conn: Connection, msg: dict[str, Any]) -> None:
        if conn is not self.player or not self._is_current(msg.get("song_id")):
            return  # aviso repetido o de una canción vieja: se ignora
        if self.state.now_playing and self.state.now_playing.song.owner_id == AUTO_OWNER:
            self._auto_failures = 0
        await self.advance()
        await self.commit()

    async def on_player_error(self, conn: Connection, msg: dict[str, Any]) -> None:
        if conn is not self.player or not self._is_current(msg.get("song_id")):
            return
        np = self.state.now_playing
        assert np is not None
        code = msg.get("code")
        reason = PLAYER_ERRORS.get(code, f"error {code}") if isinstance(code, int) else "error desconocido"
        self.event(f"No se pudo reproducir «{np.song.title}» ({reason}). Se saltó.", "error")
        if np.song.owner_id == AUTO_OWNER:
            self.state.memory.ban(np.song.video_id)  # la rocola no la vuelve a elegir
            self._auto_failures += 1
            if self._auto_failures >= AUTO_MAX_FAILURES:
                self.event("La rocola automática se detuvo: varias canciones seguidas no se pudieron "
                           "reproducir. Vuelve cuando alguien pida una.", "auto")
        self.state.history = [h for h in self.state.history
                              if not (h["video_id"] == np.song.video_id and h["played_at"] == np.started_at)]
        await self.advance()
        await self.commit()

    async def on_player_progress(self, conn: Connection, msg: dict[str, Any]) -> None:
        if conn is not self.player or not self._is_current(msg.get("song_id")):
            return
        np = self.state.now_playing
        assert np is not None
        position, duration = msg.get("position"), msg.get("duration")
        if isinstance(position, (int, float)) and position >= 0:
            np.position = float(position)
            np.updated_at = time.time()
        if isinstance(duration, (int, float)) and duration > 0:
            np.duration = float(duration)
        np.paused = bool(msg.get("paused"))
        # Mensaje liviano, sin el estado completo y sin guardar en disco (D-008)
        await self.broadcast({"type": "progress", "song_id": np.song.song_id,
                              "position": round(np.position, 1), "duration": np.duration,
                              "paused": np.paused})

    # ================================================================== controles del host

    async def on_host_play(self, conn: Connection, msg: dict[str, Any]) -> None:
        if self.state.now_playing is None:
            return
        self.state.now_playing.paused = False
        self.state.now_playing.updated_at = time.time()
        await self.send_to_player({"type": "player_command", "action": "play"})
        await self.broadcast_state()

    async def on_host_pause(self, conn: Connection, msg: dict[str, Any]) -> None:
        np = self.state.now_playing
        if np is None:
            return
        np.position = np.current_position()
        np.paused = True
        await self.send_to_player({"type": "player_command", "action": "pause"})
        await self.broadcast_state()

    async def on_host_skip(self, conn: Connection, msg: dict[str, Any]) -> None:
        np = self.state.now_playing
        if np is None:
            return
        self.event(f"El host saltó «{np.song.title}»", "skip")
        if np.song.owner_id == AUTO_OWNER:  # no le gustó lo que eligió la rocola
            self.state.memory.penalize(np.song.video_id, artist_of(np.song.title, np.song.channel))
        await self.advance()
        await self.commit()

    async def on_host_remove_song(self, conn: Connection, msg: dict[str, Any]) -> None:
        song = ql.remove_song(self.state.queue, str(msg.get("song_id")))
        if song is None:
            raise ClientError("not_found", "Esa canción ya no está en la cola.")
        self.event(f"El host quitó «{song.title}» de {self.nick_of(song.owner_id)}", "remove")
        await self.commit()

    def _client_by_public_id(self, pid: Any) -> str:
        for cid in self.state.queue.users:
            if public_id(cid) == pid:
                return cid
        raise ClientError("not_found", "Ese usuario ya no existe.")

    async def on_host_kick_user(self, conn: Connection, msg: dict[str, Any]) -> None:
        cid = self._client_by_public_id(msg.get("user_id"))
        user = ql.remove_user(self.state.queue, cid)
        self.event(f"El host expulsó a {user.nick if user else 'alguien'}", "kick")
        for c in [c for c in self.connections if c.client_id == cid]:
            await c.send({"type": "kicked", "message": "El host te sacó de la rocola."})
            c.client_id = None
        await self.commit()

    async def on_host_clear_user(self, conn: Connection, msg: dict[str, Any]) -> None:
        cid = self._client_by_public_id(msg.get("user_id"))
        removed = ql.clear_user_songs(self.state.queue, cid)
        self.event(f"El host vació la lista de {self.nick_of(cid)} ({_canciones(len(removed))})", "remove")
        await self.commit()

    async def on_host_clear_queue(self, conn: Connection, msg: dict[str, Any]) -> None:
        total = ql.clear_all_songs(self.state.queue)
        self.event(f"El host vació la cola ({_canciones(total)})", "remove")
        await self.commit()

    async def on_host_set_per_turn(self, conn: Connection, msg: dict[str, Any]) -> None:
        n = msg.get("n")
        if n not in (1, 2) or isinstance(n, bool):
            raise ClientError("bad_value", "Las canciones por turno deben ser 1 o 2.")
        if n == self.state.queue.per_turn:
            return
        ql.set_per_turn(self.state.queue, n)
        self.event(f"El host cambió a {n} {'canción' if n == 1 else 'canciones'} por turno", "settings")
        await self.commit()

    # ================================================================== rocola automática (D-035)

    def auto_status(self) -> str:
        mem = self.state.memory
        if not mem.enabled:
            return "off"
        if not mem.ready:
            return "learning"
        if self._auto_failures >= AUTO_MAX_FAILURES:
            return "failing"
        if time.time() - mem.last_activity > self.settings.auto_idle_hours * 3600:
            return "paused"
        return "ready"

    def auto_view(self) -> dict[str, Any]:
        mem = self.state.memory
        return {
            "enabled": mem.enabled,
            "status": self.auto_status(),
            "learned": mem.learned,
            "needed": MIN_LEARNED,
            "top": mem.top_artists(5),
            "idle_hours": self.settings.auto_idle_hours,
            "busy": self._auto_task is not None and not self._auto_task.done(),
        }

    def _idle(self) -> bool:
        return self.state.now_playing is None and not ql.project_queue(self.state.queue)

    def _auto_exclude(self) -> set[str]:
        """Lo que la rocola no puede elegir: lo que sonó hace poco, lo que está en la cola y lo que suena."""
        st = self.state
        now = time.time()
        window = max(self.settings.repeat_window_min * 60, AUTO_NO_REPEAT_SEC)
        exclude = {h["video_id"] for h in st.history if now - h["played_at"] < window}
        exclude.update(s.video_id for s in ql.project_queue(st.queue))
        if st.now_playing is not None:
            exclude.add(st.now_playing.song.video_id)
        return exclude

    async def maybe_auto(self) -> bool:
        """Si no suena nada y la cola está vacía, la rocola elige una canción.

        Si ya la tenía elegida de antes, arranca enseguida y devuelve True. Si no, la busca en
        segundo plano (tarda 1-2 s) y devuelve False. No guarda ni difunde: eso lo hace quien llama.
        """
        if not self._idle() or self.player is None or self.auto_status() != "ready":
            return False
        pick, self._prefetch = self._prefetch, None
        if pick is not None and pick.info.video_id not in self._auto_exclude() | set(self.state.memory.banned):
            await self._start_auto(pick)
            return True
        self._spawn_auto()
        return False

    def _spawn_auto(self) -> None:
        if self.auto_status() != "ready" or self.player is None:
            return
        if self._auto_task is not None and not self._auto_task.done():
            return
        self._auto_task = asyncio.create_task(self._auto_run())

    async def _auto_run(self) -> None:
        try:
            pick = await self._find_auto_pick()
        except Exception:
            log.exception("La rocola automática falló al elegir")
            pick = None
        finally:
            self._auto_task = None
        if self.auto_status() != "ready":
            await self.broadcast_state()
            return
        if not self._idle():
            self._prefetch = pick  # suena otra cosa: queda guardada para cuando termine
            await self.broadcast_state()
            return
        if pick is None:
            self._auto_failures += 1
            self.event("La rocola no encontró qué poner. Prueba pidiendo una canción.", "auto")
            await self.commit()
            return
        if self.player is not None:
            await self._start_auto(pick)
            await self.commit()

    async def _find_auto_pick(self) -> Pick | None:
        mem, rng = self.state.memory, self.rng
        seed = mem.pick_seed(rng)
        if seed is None:
            return None
        want_same = rng.random() < SAME_ARTIST_PROB
        max_dur = self.settings.max_duration_sec
        try:
            candidates = await self.yt.mix(seed.video_id)
        except YouTubeError:
            candidates = []
        pick = mem.choose(candidates, seed, want_same, rng, self._auto_exclude(), max_dur)
        if pick is None or (want_same and not pick.same_artist):
            # el Mix no trajo nada nuevo de ese artista: se busca el artista directamente
            try:
                more = await self.yt.search(seed.artist)
            except YouTubeError:
                more = []
            extra = mem.choose(more, seed, True, rng, self._auto_exclude(), max_dur)
            if extra is not None and (extra.same_artist or pick is None):
                pick = extra
        if pick is not None:
            mem.chose(seed)
        return pick

    async def _start_auto(self, pick: Pick) -> None:
        st, info = self.state, pick.info
        now = time.time()
        song = Song(song_id=uuid.uuid4().hex[:12], video_id=info.video_id, title=info.title,
                    duration=info.duration or 0, owner_id=AUTO_OWNER, channel=info.channel,
                    thumbnail=info.thumbnail, added_at=now)
        st.now_playing = NowPlaying(song=song, owner_nick=AUTO_NICK, started_at=now,
                                    duration=float(song.duration), updated_at=now, reason=pick.reason)
        st.add_history(song, now)
        self.event(f"La rocola puso «{song.title}», porque escucharon {pick.reason}", "auto")
        await self.send_to_player(self._load_command(st.now_playing))

    async def on_host_set_auto(self, conn: Connection, msg: dict[str, Any]) -> None:
        on = msg.get("on")
        if not isinstance(on, bool):
            raise ClientError("bad_value", "Valor inválido.")
        mem = self.state.memory
        if on == mem.enabled:
            return
        mem.enabled = on
        self._prefetch = None
        if on:
            mem.touch()  # encenderla cuenta como actividad: no arranca "en pausa"
            self._auto_failures = 0
        self.event(f"El host {'activó' if on else 'apagó'} la rocola automática", "auto")
        if on:
            await self.maybe_auto()
        await self.commit()

    async def on_host_auto_now(self, conn: Connection, msg: dict[str, Any]) -> None:
        mem = self.state.memory
        if not mem.enabled:
            raise ClientError("auto_off", "Primero activa la rocola automática.")
        if not mem.ready:
            faltan = MIN_LEARNED - mem.learned
            raise ClientError("auto_learning", f"La rocola todavía está aprendiendo: faltan {_canciones(faltan)} pedidas.")
        if not self._idle():
            raise ClientError("auto_busy", "Ya hay música: la rocola elige cuando la cola se vacía.")
        mem.touch()
        self._auto_failures = 0
        if self.player is None:
            raise ClientError("no_player", "No hay ninguna ventana del host reproduciendo.")
        await self.maybe_auto()
        await self.commit()

    async def on_host_clear_memory(self, conn: Connection, msg: dict[str, Any]) -> None:
        self.state.memory.clear()
        self._prefetch = None
        self.event("El host borró la memoria de la rocola: vuelve a aprender desde cero", "auto")
        await self.commit()

    # ================================================================== utilidades

    async def _send_to_client(self, client_id: str, msg: dict[str, Any]) -> None:
        await asyncio.gather(*(c.send(msg) for c in list(self.connections) if c.client_id == client_id))
