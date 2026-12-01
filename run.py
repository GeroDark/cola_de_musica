"""Arranca la Rocola.

    python run.py           arranca el servidor y muestra los links y el QR
    python run.py --abrir   además abre la página del host, en su propia ventana de Chrome/Edge
                            (lo usa "Iniciar Rocola.cmd"; se desactiva con ROCOLA_NO_ABRIR=1)

La primera vez pregunta el nombre de la oficina y lo guarda en .env (NOMBRE_OFICINA, D-034).
"""

import dataclasses
import io
import logging
import os
import sys
import threading
import time

import qrcode
import uvicorn

from app.browser import open_host
from app.config import ENV_FILE, OFFICE_NAME_MAX, Settings, clean_office_name, load_settings, save_env_value
from app.main import create_app


def ask_office_name(read=input, timeout: float = 120) -> str | None:
    """Pregunta el nombre de la oficina. None si nadie respondió a tiempo (se pregunta la próxima vez)."""
    line = "─" * 64
    print(f"\n{line}")
    print("  🎵  ¿Cómo se llama esta oficina?")
    print("  Aparece en la rocola, así nadie entra por error a la de la oficina de al lado.")
    print(f"  Por ejemplo: Contabilidad, Diseño, Piso 3. Hasta {OFFICE_NAME_MAX} letras.")
    print("  Enter para dejarla sin nombre. Se cambia después en el archivo .env (NOMBRE_OFICINA).")
    print(line, flush=True)
    answer: list[str] = []

    def worker() -> None:
        try:
            answer.append(read("  Nombre: "))
        except (EOFError, OSError):
            pass

    # input() no tiene tiempo límite: se lee en otro hilo para no dejar la rocola sin arrancar
    # si nadie está mirando la ventana. Se espera de a poco para que Ctrl+C siga funcionando.
    t = threading.Thread(target=worker, daemon=True)
    t.start()
    deadline = time.monotonic() + timeout
    while t.is_alive() and time.monotonic() < deadline:
        t.join(0.2)
    if not answer:
        print("\n  Sin respuesta: la rocola arranca sin nombre y vuelve a preguntar la próxima vez.\n")
        return None
    return clean_office_name(answer[0])


def office_name_first_run(settings: Settings) -> Settings:
    """Si nunca se eligió un nombre y hay alguien en la ventana, lo pregunta y lo guarda en .env."""
    if settings.office_name is not None or not sys.stdin or not sys.stdin.isatty():
        return settings
    name = ask_office_name()
    if name is None:
        return settings
    save_env_value(ENV_FILE, "NOMBRE_OFICINA", name)
    print(f"  ✓ Guardado: {name}\n" if name else "  ✓ Sin nombre.\n", flush=True)
    return dataclasses.replace(settings, office_name=name)


def print_banner(share_url: str, host_url: str, office: str = "") -> None:
    qr = qrcode.QRCode(border=1)
    qr.add_data(share_url)
    buf = io.StringIO()
    qr.print_ascii(out=buf, invert=True)
    line = "─" * 64
    print(f"\n{line}")
    print(f"  🎵  ROCOLA · {office.upper()}" if office else "  🎵  ROCOLA DE OFICINA")
    print(line)
    print(f"  Link para compartir:  {share_url}")
    print(f"  Link del host (privado, ábrelo en esta PC):")
    print(f"     {host_url}")
    print(line)
    print("  Escanea este QR con el celular para entrar:\n")
    print(buf.getvalue())
    if "127.0.0.1" in share_url:
        print("  ⚠  No se detectó la IP de la red local. Revisa la conexión o define PUBLIC_HOST en .env\n")
    print("  Ctrl+C para detener.")
    print(f"{line}\n", flush=True)


def main() -> None:
    # La consola de Windows a veces no usa UTF-8; así los acentos y el QR no rompen la salida.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        datefmt="%H:%M:%S")
    try:
        settings = office_name_first_run(load_settings())
    except KeyboardInterrupt:
        return
    app = create_app(settings)
    print_banner(app.state.share_url, app.state.host_url, settings.office_name or "")
    if "--abrir" in sys.argv and not os.getenv("ROCOLA_NO_ABRIR"):
        # se abre con un pequeño retraso para que el servidor ya esté escuchando
        settings = app.state.settings
        profile = settings.data_file.parent / "navegador-host"
        threading.Timer(1.5, open_host, args=(app.state.host_url, profile, settings.host_window)).start()
    uvicorn.run(app, host="0.0.0.0", port=app.state.settings.port, log_level="warning",
                ws_max_size=64 * 1024)


if __name__ == "__main__":
    main()
