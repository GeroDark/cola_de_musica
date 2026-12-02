"""Rutas HTTP y WebSocket de la Rocola."""

from __future__ import annotations

import json
import logging
import secrets

import qrcode
import qrcode.image.svg
from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from .config import STATIC_DIR, Settings, get_local_ip, load_settings
from .hub import Hub, YouTubeLike
from .state import AppState
from .youtube import YouTubeClient, YouTubeError

log = logging.getLogger("rocola")

FORBIDDEN_HTML = """<!doctype html><meta charset="utf-8"><title>Acceso denegado</title>
<body style="font-family:system-ui;background:#111;color:#eee;display:grid;place-items:center;height:100vh;margin:0">
<div style="text-align:center"><h1>🔒 Acceso denegado</h1>
<p>Esta página es solo para el host. Revisa el link que aparece en la terminal.</p>
<p><a href="/" style="color:#1ed760">Ir a la rocola</a></p></div></body>"""


def make_qr_svg(data: str) -> str:
    img = qrcode.make(data, image_factory=qrcode.image.svg.SvgPathImage, border=2)
    return img.to_string(encoding="unicode")


def create_app(settings: Settings | None = None, yt: YouTubeLike | None = None) -> FastAPI:
    settings = settings or load_settings()
    state = AppState(settings.data_file, feed_size=settings.feed_size,
                     default_per_turn=settings.default_per_turn, env_token=settings.host_token,
                     auto_enabled=settings.auto_enabled)
    hub = Hub(settings, state, yt or YouTubeClient(results=settings.search_results))
    share_url = f"http://{settings.public_host or get_local_ip()}:{settings.port}"

    app = FastAPI(title="Rocola de oficina", docs_url=None, redoc_url=None)
    app.state.hub = hub
    app.state.settings = settings
    app.state.share_url = share_url
    # El host se abre en esta misma PC y por "localhost", no por IP: YouTube rechaza con error 150
    # muchos videos de sellos discográficos cuando la página que los embebe está en una IP (D-028).
    app.state.host_url = f"http://localhost:{settings.port}/host?token={state.host_token}"
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/host", include_in_schema=False, response_model=None)
    async def host(token: str = "") -> FileResponse | HTMLResponse:
        if not secrets.compare_digest(token, state.host_token):
            return HTMLResponse(FORBIDDEN_HTML, status_code=403)
        return FileResponse(STATIC_DIR / "host.html")

    @app.get("/api/search")
    async def search(q: str = Query(..., min_length=1, max_length=200)) -> dict:
        q = q.strip()
        if not q:
            raise HTTPException(400, "Escribe algo para buscar.")
        try:
            results = await hub.search(q)
        except YouTubeError as err:
            raise HTTPException(502, str(err))
        return {"results": [r.to_dict() for r in results]}

    @app.get("/api/share")
    async def share() -> dict:
        return {"share_url": share_url, "qr_svg": make_qr_svg(share_url)}

    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket) -> None:
        conn = await hub.connect(ws)
        try:
            while True:
                raw = await ws.receive_text()
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(msg, dict):
                    await hub.handle(conn, msg)
        except WebSocketDisconnect:
            pass
        finally:
            await hub.disconnect(conn)

    return app
