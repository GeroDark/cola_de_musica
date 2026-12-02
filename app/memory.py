"""Memoria musical y rocola automática (D-035).

Cuando la cola se vacía, la rocola elige sola una canción según lo que se escuchó:
- La memoria guarda solo las canciones que **pidieron personas**, nunca las que puso la rocola:
  así no aprende de sí misma ni se encierra en un estilo.
- Primero el artista: se sortea uno de los más escuchados, con más chance para los más pedidos
  y los más recientes. Después, con una canción de ese artista como semilla, se pide a YouTube
  su "Mix" (canciones parecidas, del mismo artista y del mismo estilo) y de ahí se elige.
- La mayoría de las veces (SAME_ARTIST_PROB) toca el mismo artista; las demás, uno parecido.

Este módulo no habla con YouTube: recibe los candidatos y decide. El hub hace las llamadas.
"""

from __future__ import annotations

import math
import random
import re
import time
import unicodedata
from dataclasses import dataclass
from typing import Any, Iterable

from .youtube import VideoInfo

AUTO_OWNER = "~rocola~"     # dueño de las canciones automáticas; un client_id real nunca lleva "~"
AUTO_NICK = "la rocola"
MIN_LEARNED = 3             # canciones pedidas por personas antes de empezar a elegir
SAME_ARTIST_PROB = 0.7      # más del mismo artista que de parecidos (pedido del usuario)
HALF_LIFE_DAYS = 14         # lo de hace dos semanas pesa la mitad que lo de hoy
SKIP_PENALTY = 0.5          # cada salto del host a una canción automática de un artista reciente
SKIP_MEMORY_DAYS = 30
MAX_PLAYS = 500
MAX_BANNED = 500
MAX_SAME_SEED_IN_A_ROW = 2  # para no quedar pegados a un solo artista
TOP_CANDIDATES = 8          # el Mix viene ordenado por parecido: se elige entre los primeros

_DASHES = re.compile(r"\s+[-–—|]\s+")
_FEAT = re.compile(r"\s+(?:feat\.?|ft\.?|featuring)\s+.*$", re.I)
_CHANNEL_NOISE = re.compile(r"(?:\s*-\s*topic|vevo|\s+official(?:\s+channel)?|\s+oficial|\s+music)$", re.I)


def artist_key(name: str) -> str:
    """Clave para comparar artistas: sin acentos, mayúsculas ni signos ("Beyoncé" = "beyonce")."""
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"^the\s+", "", text)
    return re.sub(r"[^a-z0-9]+", "", text)


def clean_channel(channel: str) -> str:
    name = channel.strip().lstrip("@")
    for _ in range(3):  # "ColdplayVEVO", "Coldplay - Topic", "Shakira Official Music"
        new = _CHANNEL_NOISE.sub("", name).strip()
        if new == name:
            break
        name = new
    return name


def artist_of(title: str, channel: str) -> str:
    """Artista de un video de YouTube, a partir del canal y del título.

    - Si el nombre del canal aparece en el título, el canal es el artista (canales oficiales).
    - Si no, y el título tiene la forma "Artista - Canción", se usa la parte izquierda
      (canales de letras o de fans).
    - Si no, el canal.
    """
    chan = clean_channel(channel)
    key = artist_key(chan)
    if key and key in artist_key(title):
        return chan
    parts = _DASHES.split(title.strip(), maxsplit=1)
    if len(parts) == 2 and parts[0].strip():
        left = _FEAT.sub("", parts[0].strip().lstrip("@")).strip()
        if 0 < len(left) <= 60:
            return left
    return chan or title.strip()[:60]


@dataclass
class Seed:
    artist: str      # nombre para mostrar
    key: str
    video_id: str    # canción pedida por una persona, semilla del Mix


@dataclass
class Pick:
    info: VideoInfo
    artist: str        # artista de la canción elegida
    reason: str        # artista que se escuchó y la motivó ("porque escucharon …")
    same_artist: bool


class Memory:
    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self.plays: list[dict[str, Any]] = []      # {video_id, title, channel, artist, played_at}
        self.skips: list[dict[str, Any]] = []      # {key, at}: el host saltó una automática
        self.banned: list[str] = []                # no volver a elegir (saltada o bloqueada por YouTube)
        self.last_activity: float = 0.0            # último pedido de una persona (o el host la activó)
        self.seed_streak: tuple[str, int] = ("", 0)

    # ------------------------------------------------------------------ aprender

    def learn(self, video_id: str, title: str, channel: str, now: float | None = None) -> None:
        """Una persona pidió esta canción y empezó a sonar."""
        self.plays.append({"video_id": video_id, "title": title, "channel": channel,
                           "artist": artist_of(title, channel), "played_at": now or time.time()})
        del self.plays[:-MAX_PLAYS]

    def touch(self, now: float | None = None) -> None:
        self.last_activity = now or time.time()

    def penalize(self, video_id: str, artist: str, now: float | None = None) -> None:
        """El host saltó una canción que puso la rocola: esa no vuelve y su artista baja."""
        now = now or time.time()
        self.ban(video_id)
        self.skips.append({"key": artist_key(artist), "at": now})
        cutoff = now - SKIP_MEMORY_DAYS * 86400
        self.skips = [s for s in self.skips if s["at"] >= cutoff]

    def ban(self, video_id: str) -> None:
        if video_id not in self.banned:
            self.banned.append(video_id)
            del self.banned[:-MAX_BANNED]

    def clear(self) -> None:
        self.plays, self.skips, self.banned = [], [], []
        self.seed_streak = ("", 0)

    # ------------------------------------------------------------------ consultas

    @property
    def learned(self) -> int:
        return len(self.plays)

    @property
    def ready(self) -> bool:
        return self.learned >= MIN_LEARNED

    def artist_weights(self, now: float | None = None) -> dict[str, tuple[str, float]]:
        """{clave: (nombre, peso)}. Cada pedido suma, menos cuanto más viejo; cada salto resta."""
        now = now or time.time()
        weights: dict[str, list[Any]] = {}
        for p in self.plays:
            key = artist_key(p["artist"])
            if not key:
                continue
            age_days = max(0.0, now - p["played_at"]) / 86400
            w = 0.5 ** (age_days / HALF_LIFE_DAYS)
            entry = weights.setdefault(key, [p["artist"], 0.0])
            entry[0] = p["artist"]  # el nombre más reciente
            entry[1] += w
        for s in self.skips:
            if s["key"] in weights:
                weights[s["key"]][1] *= SKIP_PENALTY
        return {k: (v[0], v[1]) for k, v in weights.items()}

    def top_artists(self, n: int = 5, now: float | None = None) -> list[str]:
        weights = self.artist_weights(now)
        return [name for name, _ in sorted(weights.values(), key=lambda v: -v[1])[:n]]

    def pick_seed(self, rng: random.Random, now: float | None = None) -> Seed | None:
        weights = self.artist_weights(now)
        if not weights:
            return None
        last_key, streak = self.seed_streak
        if streak >= MAX_SAME_SEED_IN_A_ROW and len(weights) > 1:
            weights.pop(last_key, None)
        keys = list(weights)
        key = rng.choices(keys, weights=[max(weights[k][1], 1e-6) for k in keys])[0]
        videos = [p["video_id"] for p in self.plays if artist_key(p["artist"]) == key]
        return Seed(artist=weights[key][0], key=key, video_id=rng.choice(videos))

    def chose(self, seed: Seed) -> None:
        """Anota que se usó esta semilla (para no quedar pegados a un artista)."""
        last_key, streak = self.seed_streak
        self.seed_streak = (seed.key, streak + 1 if last_key == seed.key else 1)

    # ------------------------------------------------------------------ elegir

    def choose(self, candidates: Iterable[VideoInfo], seed: Seed, want_same: bool, rng: random.Random,
               exclude: set[str], max_duration: int) -> Pick | None:
        """Elige entre los candidatos (el Mix de la semilla o una búsqueda del artista).

        Con ``want_same`` busca primero del mismo artista y, si no hay, uno parecido; sin
        ``want_same``, al revés. Nunca devuelve algo excluido, en vivo o demasiado largo.
        """
        same: list[tuple[VideoInfo, str]] = []
        other: list[tuple[VideoInfo, str]] = []
        seen: set[str] = set()
        for c in candidates:
            if (c.video_id in seen or c.video_id in exclude or c.video_id in self.banned
                    or c.is_live or not c.duration or c.duration > max_duration):
                continue
            seen.add(c.video_id)
            artist = artist_of(c.title, c.channel)
            (same if artist_key(artist) == seed.key else other).append((c, artist))
        first, second = (same, other) if want_same else (other, same)
        pool = first or second
        if not pool:
            return None
        info, artist = rng.choice(pool[:TOP_CANDIDATES])
        return Pick(info=info, artist=artist, reason=seed.artist, same_artist=pool is same)

    # ------------------------------------------------------------------ persistencia

    def to_dict(self) -> dict[str, Any]:
        return {"enabled": self.enabled, "plays": self.plays, "skips": self.skips,
                "banned": self.banned, "last_activity": self.last_activity}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None, default_enabled: bool = True) -> "Memory":
        mem = cls(enabled=default_enabled)
        if not data:
            return mem
        mem.enabled = bool(data.get("enabled", default_enabled))
        mem.plays = [p for p in data.get("plays", []) if isinstance(p, dict) and p.get("video_id")][-MAX_PLAYS:]
        mem.skips = [s for s in data.get("skips", []) if isinstance(s, dict) and "key" in s]
        mem.banned = [b for b in data.get("banned", []) if isinstance(b, str)][-MAX_BANNED:]
        last = data.get("last_activity", 0.0)
        mem.last_activity = float(last) if isinstance(last, (int, float)) and math.isfinite(last) else 0.0
        return mem
