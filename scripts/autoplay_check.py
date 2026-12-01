r"""Prueba de la ventana propia del host (Fase G, D-032): un usuario agrega una canción y se
comprueba que suena sola, sin ningún clic en el host.

Requiere: pip install -r requirements-dev.txt
Servidor con datos limpios que abra la ventana del host (cmd):

    set DATA_FILE=%TEMP%\rocola-g\state.json & set PORT=8765 & set HOST_TOKEN=tok-prueba-host & python run.py --abrir
    python scripts\autoplay_check.py http://IP-DE-LA-RED:8765
"""
import json
import sys

from playwright.sync_api import expect, sync_playwright

BASE = sys.argv[1]

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome")
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    progress = []

    def on_ws(ws):
        def on_frame(payload):
            try:
                msg = json.loads(payload)
            except (TypeError, ValueError):
                return
            if msg.get("type") == "progress":
                progress.append((msg.get("position"), msg.get("paused")))
        ws.on("framereceived", on_frame)
    page.on("websocket", on_ws)
    page.goto(BASE)
    expect(page.locator("#nickModal")).to_be_visible(timeout=10000)
    page.fill("#nickInput", "Ana")
    page.click("#nickSubmit")
    expect(page.locator("#nickModal")).to_be_hidden(timeout=10000)
    page.wait_for_function("window.Rocola.state && window.Rocola.state.host_online === true", timeout=30000)
    print("✓ la ventana del host está conectada")
    page.fill("#searchInput", "coldplay yellow")
    page.press("#searchInput", "Enter")
    page.wait_for_selector("#searchArea .add-btn:not([disabled])", timeout=30000)
    page.locator("#searchArea .add-btn:not([disabled])").first.click()
    page.wait_for_function("window.Rocola.state.now_playing", timeout=10000)
    title = page.evaluate("window.Rocola.state.now_playing.title")
    print("  sonando:", title)
    progress.clear()
    page.wait_for_timeout(18000)
    samples = progress[:]
    print("  progreso (posición, pausada):", samples)
    started = [s for s in samples if s[0] is not None and s[0] > 2 and s[1] is False]
    assert started and started[-1][0] > started[0][0], "la canción no avanzó sola: el autoplay no funcionó"
    print("✓ la canción avanza sola, sin ningún clic en el host")
    browser.close()
print("TODO OK")
