"""Búsqueda y metadatos de YouTube con yt-dlp (sin API key)."""

from __future__ import annotations

import asyncio
import logging
import re
from collections import OrderedDict
from dataclasses import asdict, dataclass
from typing import Any
from urllib.parse import parse_qs, urlparse

import yt_dlp

log = logging.getLogger("rocola.youtube")

VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_BARE_URL_RE = re.compile(r"^(www\.|m\.|music\.)?(youtube\.com|youtu\.be)/", re.I)

class _YtDlpLogger:
    """Manda los mensajes de yt-dlp al log en vez de imprimirlos en la terminal del host."""

    def debug(self, msg: str) -> None:
        log.debug(msg)

    info = debug

    def warning(self, msg: str) -> None:
        log.debug("yt-dlp: %s", msg)

    def error(self, msg: str) -> None:
        log.debug("yt-dlp: %s", msg)  # el error real se registra al atrapar la excepción


_BASE_OPTS: dict[str, Any] = {
    "quiet": True,
    "no_warnings": True,
    "skip_download": True,
    "noplaylist": True,
    "socket_timeout": 10,
    "logger": _YtDlpLogger(),
}


class YouTubeError(Exception):
    """Error al hablar con YouTube. El mensaje se puede mostrar al usuario."""


@dataclass
class VideoInfo:
    video_id: str
    title: str
    duration: int | None  # segundos; None si es un directo o no se conoce
    channel: str
    thumbnail: str
    is_live: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def thumbnail_url(video_id: str) -> str:
    return f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg"


def parse_video_id(text: str) -> str | None:
    """Extrae el id de un link de YouTube (watch, youtu.be, music, shorts, embed, live). None si no es un link."""
    text = text.strip()
    if not text:
        return None
    if not re.match(r"^https?://", text, re.I):
        if not _BARE_URL_RE.match(text):
            return None
        text = "https://" + text
    try:
        url = urlparse(text)
    except ValueError:
        return None
    host = (url.hostname or "").lower()
    for prefix in ("www.", "m."):
        if host.startswith(prefix):
            host = host[len(prefix):]
    candidate: str | None = None
    if host == "youtu.be":
        candidate = url.path.lstrip("/").split("/")[0]
    elif host in ("youtube.com", "music.youtube.com", "youtube-nocookie.com"):
        if url.path.rstrip("/") == "/watch":
            candidate = parse_qs(url.query).get("v", [None])[0]
        else:
            parts = url.path.strip("/").split("/")
            if len(parts) >= 2 and parts[0] in ("shorts", "embed", "live", "v"):
                candidate = parts[1]
    if candidate and VIDEO_ID_RE.match(candidate):
        return candidate
    return None


def _info_from_entry(entry: dict[str, Any]) -> VideoInfo | None:
    video_id = entry.get("id")
    if not isinstance(video_id, str) or not VIDEO_ID_RE.match(video_id):
        return None  # p. ej. canales o playlists en los resultados
    raw = entry.get("duration")
    duration = int(raw) if isinstance(raw, (int, float)) and raw > 0 else None
    is_live = bool(entry.get("is_live")) or entry.get("live_status") in ("is_live", "is_upcoming")
    return VideoInfo(
        video_id=video_id,
        title=entry.get("title") or "Sin título",
        duration=duration,
        channel=entry.get("channel") or entry.get("uploader") or "",
        thumbnail=thumbnail_url(video_id),
        is_live=is_live,
    )


class YouTubeClient:
    """Encapsula yt-dlp. Las llamadas bloqueantes corren en un hilo aparte para no frenar el servidor."""

    def __init__(self, results: int = 8, cache_size: int = 1000, max_parallel: int = 3) -> None:
        self.results = results
        self._cache: OrderedDict[str, VideoInfo] = OrderedDict()
        self._cache_size = cache_size
        self._sem = asyncio.Semaphore(max_parallel)

    def _remember(self, info: VideoInfo) -> None:
        self._cache[info.video_id] = info
        self._cache.move_to_end(info.video_id)
        while len(self._cache) > self._cache_size:
            self._cache.popitem(last=False)

    async def search(self, query: str) -> list[VideoInfo]:
        async with self._sem:
            infos = await asyncio.to_thread(self._search_sync, query)
        for info in infos:
            self._remember(info)
        return infos

    async def get_video(self, video_id: str) -> VideoInfo:
        cached = self._cache.get(video_id)
        if cached is not None and cached.duration is not None:
            return cached
        async with self._sem:
            info = await asyncio.to_thread(self._video_sync, video_id)
        self._remember(info)
        return info

    async def mix(self, video_id: str) -> list[VideoInfo]:
        """El "Mix" de YouTube de un video: canciones parecidas, del mismo artista y estilo (D-035)."""
        async with self._sem:
            infos = await asyncio.to_thread(self._mix_sync, video_id)
        for info in infos:
            self._remember(info)
        return infos

    def _mix_sync(self, video_id: str) -> list[VideoInfo]:
        opts = {**_BASE_OPTS, "extract_flat": "in_playlist", "noplaylist": False, "playlistend": 30}
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                data = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}&list=RD{video_id}",
                                        download=False)
        except Exception as exc:
            log.warning("No se pudo leer el Mix de %s: %s", video_id, exc)
            raise YouTubeError("No se pudieron buscar canciones parecidas.") from exc
        entries = (data or {}).get("entries") or []
        return [info for e in entries if e and (info := _info_from_entry(e))]

    def _search_sync(self, query: str) -> list[VideoInfo]:
        opts = {**_BASE_OPTS, "extract_flat": "in_playlist"}
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                data = ydl.extract_info(f"ytsearch{self.results}:{query}", download=False)
        except Exception as exc:
            log.warning("Búsqueda fallida para %r: %s", query, exc)
            raise YouTubeError("La búsqueda en YouTube falló. Intenta de nuevo.") from exc
        entries = (data or {}).get("entries") or []
        return [info for e in entries if e and (info := _info_from_entry(e))]

    def _video_sync(self, video_id: str) -> VideoInfo:
        try:
            with yt_dlp.YoutubeDL(_BASE_OPTS) as ydl:
                # process=False: solo metadatos, sin resolver formatos (más rápido y sin errores de formato)
                data = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}",
                                        download=False, process=False)
        except Exception as exc:
            log.warning("No se pudo leer el video %s: %s", video_id, exc)
            raise YouTubeError("No se encontró el video o no está disponible.") from exc
        info = _info_from_entry({**(data or {}), "id": video_id})
        if info is None:
            raise YouTubeError("No se encontró el video o no está disponible.")
        return info
