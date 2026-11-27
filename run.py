"""Arranca la Rocola.

    python run.py           arranca el servidor y muestra los links y el QR
    python run.py --abrir   además abre la página del host en el navegador
                            (lo usa "Iniciar Rocola.cmd"; se desactiva con ROCOLA_NO_ABRIR=1)
"""

import io
import logging
import os
import sys
import threading
import webbrowser

import qrcode
import uvicorn

from app.main import create_app


def print_banner(share_url: str, host_url: str) -> None:
    qr = qrcode.QRCode(border=1)
    qr.add_data(share_url)
    buf = io.StringIO()
    qr.print_ascii(out=buf, invert=True)
    line = "─" * 64
    print(f"\n{line}")
    print("  🎵  ROCOLA DE OFICINA")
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
    app = create_app()
    print_banner(app.state.share_url, app.state.host_url)
    if "--abrir" in sys.argv and not os.getenv("ROCOLA_NO_ABRIR"):
        # se abre con un pequeño retraso para que el servidor ya esté escuchando
        threading.Timer(1.5, webbrowser.open, args=(app.state.host_url,)).start()
    uvicorn.run(app, host="0.0.0.0", port=app.state.settings.port, log_level="warning",
                ws_max_size=64 * 1024)


if __name__ == "__main__":
    main()
