"""Configuración: valores por defecto que se pueden cambiar en un archivo .env."""

from __future__ import annotations

import os
import socket
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
DEFAULT_DATA_FILE = BASE_DIR / "data" / "state.json"


@dataclass(frozen=True)
class Settings:
    port: int = 8000
    host_token: str | None = None       # si es None se genera uno y se guarda en state.json
    public_host: str | None = None      # para forzar la IP/nombre que aparece en el link compartido
    data_file: Path = DEFAULT_DATA_FILE
    max_pending_per_user: int = 5
    max_duration_sec: int = 10 * 60
    repeat_window_min: int = 30
    default_per_turn: int = 1
    feed_size: int = 50
    search_results: int = 8


def _env_int(name: str, default: int, lo: int, hi: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise SystemExit(f"Error en .env: {name} debe ser un número entero (valor actual: {raw!r})")
    if not lo <= value <= hi:
        raise SystemExit(f"Error en .env: {name} debe estar entre {lo} y {hi} (valor actual: {value})")
    return value


def load_settings() -> Settings:
    load_dotenv(BASE_DIR / ".env")
    return Settings(
        port=_env_int("PORT", 8000, 1, 65535),
        host_token=os.getenv("HOST_TOKEN", "").strip() or None,
        public_host=os.getenv("PUBLIC_HOST", "").strip() or None,
        data_file=Path(os.getenv("DATA_FILE", "").strip() or DEFAULT_DATA_FILE),
        max_pending_per_user=_env_int("MAX_PENDING_PER_USER", 5, 1, 100),
        max_duration_sec=_env_int("MAX_DURATION_MIN", 10, 1, 600) * 60,
        repeat_window_min=_env_int("REPEAT_WINDOW_MIN", 30, 0, 24 * 60),
        default_per_turn=_env_int("DEFAULT_PER_TURN", 1, 1, 2),
    )


def get_local_ip() -> str:
    """IP de esta PC en la red local (no 127.0.0.1)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            # Un socket UDP no envía nada al hacer connect(); solo sirve para saber
            # qué interfaz usaría el sistema para salir a la red.
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if not ip.startswith("127."):
                return ip
    except OSError:
        pass
    try:
        ip = socket.gethostbyname(socket.gethostname())
        if not ip.startswith("127."):
            return ip
    except OSError:
        pass
    return "127.0.0.1"
