"""Estado de la app en memoria y guardado atómico en data/state.json.

No hay lock: todo corre en un único event loop de asyncio y cada mutación
del estado ocurre sin ``await`` en el medio, así que no se puede intercalar
con otra (ver DECISIONES.md D-019).
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import time
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from . import queue_logic as ql
from .memory import Memory
from .queue_logic import QueueState, Song

log = logging.getLogger("rocola.state")

STATE_VERSION = 1
HISTORY_KEEP_SEC = 25 * 60 * 60  # el historial solo se usa para la regla de repetidos (ventana máx. 24 h)


@dataclass
class NowPlaying:
    song: Song
    owner_nick: str          # nick al momento de sonar (por si el usuario fue expulsado)
    started_at: float
    duration: float
    position: float = 0.0    # último valor informado por el reproductor del host
    updated_at: float = 0.0  # cuándo se recibió ``position``
    paused: bool = False
    reason: str = ""         # solo canciones de la rocola: el artista que la motivó (D-035)

    def current_position(self, now: float | None = None) -> float:
        if self.paused or not self.updated_at:
            return self.position
        elapsed = (now or time.time()) - self.updated_at
        pos = self.position + max(0.0, elapsed)
        return min(pos, self.duration) if self.duration else pos


class AppState:
    def __init__(self, path: Path, *, feed_size: int = 50, default_per_turn: int = 1,
                 env_token: str | None = None, auto_enabled: bool = True) -> None:
        self.path = path
        self._auto_enabled = auto_enabled
        self._default_per_turn = default_per_turn
        self.queue = QueueState(per_turn=default_per_turn)
        self.now_playing: NowPlaying | None = None
        self.history: list[dict[str, Any]] = []  # {video_id, title, owner_id, played_at}
        self.feed: deque[dict[str, Any]] = deque(maxlen=feed_size)
        self.feed_seq = 0
        self.memory = Memory(enabled=auto_enabled)  # memoria musical (D-035)
        self._generated_token = ""
        self._env_token = env_token
        self._load()
        if not self._generated_token:
            self._generated_token = secrets.token_urlsafe(16)
        self.save()

    @property
    def host_token(self) -> str:
        return self._env_token or self._generated_token

    # ------------------------------------------------------------------ feed / historial

    def add_event(self, text: str, kind: str = "info") -> dict[str, Any]:
        self.feed_seq += 1
        entry = {"id": self.feed_seq, "ts": time.time(), "text": text, "kind": kind}
        self.feed.append(entry)
        return entry

    def add_history(self, song: Song, played_at: float) -> None:
        self.history.append({"video_id": song.video_id, "title": song.title,
                             "owner_id": song.owner_id, "played_at": played_at})
        cutoff = played_at - HISTORY_KEEP_SEC
        self.history = [h for h in self.history if h["played_at"] >= cutoff]

    # ------------------------------------------------------------------ persistencia

    def to_dict(self) -> dict[str, Any]:
        np = self.now_playing
        return {
            "version": STATE_VERSION,
            "host_token": self._generated_token,
            "queue": ql.state_to_dict(self.queue),
            "now_playing": None if np is None else {**asdict(np), "position": np.current_position(),
                                                     "updated_at": 0.0, "paused": True},
            "history": self.history,
            "feed": list(self.feed),
            "feed_seq": self.feed_seq,
            "memory": self.memory.to_dict(),
        }

    def save(self) -> None:
        """Escribe a un archivo temporal y lo reemplaza, para no dejar nunca un JSON a medias."""
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8")
            for attempt in range(5):
                try:
                    os.replace(tmp, self.path)
                    return
                except PermissionError:  # Windows: el antivirus u otro proceso puede tener el archivo abierto
                    time.sleep(0.05 * (attempt + 1))
            log.error("No se pudo reemplazar %s (archivo bloqueado)", self.path)
        except OSError:
            log.exception("No se pudo guardar el estado en %s", self.path)

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self._generated_token = data.get("host_token") or ""
            self.queue = ql.state_from_dict(data["queue"])
            np = data.get("now_playing")
            if np:
                self.now_playing = NowPlaying(**{**np, "song": Song(**np["song"])})
            self.history = list(data.get("history", []))
            self.feed.extend(data.get("feed", []))
            self.feed_seq = int(data.get("feed_seq", 0))
            self.memory = Memory.from_dict(data.get("memory"), self._auto_enabled)
        except (OSError, ValueError, KeyError, TypeError):
            broken = self.path.with_name(f"{self.path.stem}.corrupto-{int(time.time())}.json")
            log.exception("state.json no se pudo leer; se guarda una copia en %s y se empieza de cero", broken)
            try:
                os.replace(self.path, broken)
            except OSError:
                pass
            self._reset()

    def _reset(self) -> None:
        self.queue = QueueState(per_turn=self._default_per_turn)
        self.now_playing = None
        self.history = []
        self.feed.clear()
        self.feed_seq = 0
        self.memory = Memory(enabled=self._auto_enabled)
        self._generated_token = ""
