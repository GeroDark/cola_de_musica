"""Abre la página del host en su propia ventana de Chrome o Edge (D-032).

La ventana usa un perfil aparte (en data/) con la reproducción automática permitida, así
la música arranca sin el clic en "Iniciar reproducción". Si no hay Chrome ni Edge, o si
HOST_VENTANA=0, se abre en el navegador de siempre.
"""

from __future__ import annotations

import os
import subprocess
import sys
import webbrowser
from pathlib import Path

# Rutas relativas a Program Files, Program Files (x86) y AppData\Local. Chrome primero:
# si la persona lo instaló, seguramente lo prefiere. Edge viene con Windows 10/11.
_BROWSERS = (
    Path("Google/Chrome/Application/chrome.exe"),
    Path("Microsoft/Edge/Application/msedge.exe"),
)
_BASES = ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")


def find_browser(env: dict[str, str] | None = None) -> Path | None:
    env = os.environ if env is None else env
    for rel in _BROWSERS:
        for base in _BASES:
            root = env.get(base)
            if root and (Path(root) / rel).is_file():
                return Path(root) / rel
    return None


def app_window_command(exe: Path, url: str, profile_dir: Path) -> list[str]:
    # ROCOLA_NAVEGADOR_EXTRA: argumentos extra, solo para pruebas (p. ej. --remote-debugging-port=9333)
    extra = os.getenv("ROCOLA_NAVEGADOR_EXTRA", "").split()
    return [
        str(exe),
        *extra,
        f"--app={url}",
        f"--user-data-dir={profile_dir}",
        "--autoplay-policy=no-user-gesture-required",
        # Que Chrome no frene la ventana cuando queda tapada por otras: sin esto el audio
        # tarda ~5 s en arrancar (el reproductor lo toma como autoplay bloqueado) y los
        # avisos de progreso al servidor se atrasan.
        "--disable-backgrounding-occluded-windows",
        "--disable-renderer-backgrounding",
        "--disable-background-timer-throttling",
        "--disable-background-media-suspend",
        # Edge inicia sesión solo con la cuenta de Windows y sincroniza las extensiones de la
        # persona, que abren sus pestañas de bienvenida encima del host. Este perfil no las necesita.
        "--disable-extensions",
        "--disable-sync",
        "--no-first-run",
        "--no-default-browser-check",
        "--window-size=1440,900",
    ]


def open_host(url: str, profile_dir: Path, app_window: bool = True) -> str:
    """Abre el host. Devuelve "ventana" o "navegador" según cómo se abrió."""
    exe = find_browser() if app_window and sys.platform == "win32" else None
    if exe:
        try:
            profile_dir.mkdir(parents=True, exist_ok=True)
            flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            subprocess.Popen(app_window_command(exe, url, profile_dir), close_fds=True, creationflags=flags,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return "ventana"
        except OSError:
            pass
    webbrowser.open(url)
    return "navegador"
