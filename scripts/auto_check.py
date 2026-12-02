r"""Prueba de la rocola automática (Fase I, D-035) en un navegador real (Chrome vía Playwright, YouTube real).

Ana pide 3 canciones, el host las da por terminadas y, con la cola vacía, la rocola elige sola
a partir del Mix de YouTube. Después: el host la salta, la apaga, la vuelve a encender y borra la memoria.

Requiere: pip install -r requirements-dev.txt
Servidor aparte con datos limpios (cmd):

    set DATA_FILE=%TEMP%\rocola-i\state.json & set PORT=8765 & set HOST_TOKEN=tok-prueba-host & python run.py
    python scripts\auto_check.py http://127.0.0.1:8765 tok-prueba-host %TEMP%\rocola-i\capturas
"""
import sys
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

BASE = sys.argv[1]
TOKEN = sys.argv[2]
OUT = Path(sys.argv[3])
OUT.mkdir(parents=True, exist_ok=True)
LOCAL = f"http://localhost:{urlparse(BASE).port}"  # el host siempre por localhost (D-028)
SONGS = ["coldplay yellow", "oasis wonderwall", "coldplay the scientist"]
errors = []


def watch(page, name):
    def on_console(m):
        if m.type == "error" and (m.location or {}).get("url", "").startswith((BASE, LOCAL)):
            errors.append(f"[{name}] console: {m.text}")
    page.on("console", on_console)
    page.on("pageerror", lambda e: errors.append(f"[{name}] pageerror: {e}"))


def shot(page, name):
    page.wait_for_timeout(400)
    page.screenshot(path=str(OUT / f"{name}.png"))
    print("  captura:", name)


def np_js(page, expr):
    return page.evaluate(f"(() => {{ const np = window.Rocola.state.now_playing; return {expr}; }})()")


def end_current(host):
    """El reproductor avisa que terminó la canción actual (como si hubiera sonado entera)."""
    sid = np_js(host, "np && np.song_id")
    host.evaluate(f"window.Rocola.send({{type: 'player_ended', song_id: {sid!r}}})")
    host.wait_for_function(f"(window.Rocola.state.now_playing || {{}}).song_id !== {sid!r}", timeout=10000)


def wait_auto(page, other_than=None, timeout=40000):
    cond = "np && np.auto" + (f" && np.song_id !== {other_than!r}" if other_than else "")
    page.wait_for_function(f"(() => {{ const np = window.Rocola.state.now_playing; return {cond}; }})()",
                           timeout=timeout)
    return np_js(page, "np")


with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome")
    host_ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    host = host_ctx.new_page(); watch(host, "host")
    host.goto(f"{LOCAL}/host?token={TOKEN}")
    host.wait_for_function("window.RocolaHost && window.RocolaHost.mode !== 'loading'", timeout=30000)
    expect(host.locator("#autoSwitch")).to_have_attribute("aria-checked", "true", timeout=10000)
    expect(host.locator("#autoStatus")).to_contain_text("Aprendiendo")
    expect(host.locator("#autoLearnText")).to_have_text("0 de 3")
    shot(host, "01_host_aprendiendo")
    print("✓ host: la rocola automática empieza encendida y aprendiendo (0 de 3)")

    phone = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                is_mobile=True, has_touch=True)
    ana = phone.new_page(); watch(ana, "ana")
    ana.goto(BASE)
    ana.fill("#nickInput", "Ana"); ana.click("#nickSubmit")
    expect(ana.locator("#nickModal")).to_be_hidden(timeout=10000)
    titles = []
    for q in SONGS:
        ana.fill("#searchInput", q); ana.press("#searchInput", "Enter")
        btn = ana.locator("#searchArea .add-btn:not([disabled])").first
        btn.wait_for(timeout=30000)
        titles.append(btn.locator("xpath=ancestor::li").locator(".row-title").inner_text())
        n = len(titles)
        btn.click()
        ana.wait_for_function(f"(window.Rocola.state.queue.length + (window.Rocola.state.now_playing ? 1 : 0)) === {n}",
                              timeout=15000)
    print("✓ Ana pidió:", " | ".join(titles))

    for i in range(3):
        end_current(host)
    expect(host.locator("#autoLearnText")).to_be_hidden(timeout=10000)
    auto = wait_auto(ana)
    print(f"✓ con la cola vacía la rocola eligió sola: «{auto['title']}» (porque escucharon {auto['reason']})")
    assert auto["reason"] in ("Coldplay", "Oasis"), auto
    expect(ana.locator("#hero")).to_contain_text("Elegida por la rocola", timeout=5000)
    expect(ana.locator("#hero")).to_contain_text(f"porque escucharon {auto['reason']}")
    expect(host.locator("#autoStatus")).to_contain_text("eligió ella", timeout=5000)
    expect(host.locator("#autoArtists")).to_contain_text("Coldplay")
    expect(host.locator("#autoArtists")).to_contain_text("Oasis")
    expect(ana.locator("#feedArea")).to_contain_text("La rocola puso", timeout=5000)
    ana.evaluate("window.scrollTo(0, 0)")
    shot(ana, "02_movil_elegida_por_la_rocola")

    # que suene de verdad en el reproductor del host (sin el error 150 de YouTube)
    # (Playwright no trae la opción de autoplay de la ventana propia: se toca "Iniciar reproducción")
    start = host.locator("[data-stage='start']")
    for _ in range(60):
        if start.count() and start.first.is_visible():
            start.first.click()
        t = host.evaluate("(() => { const p = window.RocolaHost.player; return p && p.getCurrentTime ? p.getCurrentTime() : 0; })()")
        if t > 2:
            break
        host.wait_for_timeout(500)
    else:
        raise AssertionError("el reproductor del host no avanzó")
    assert np_js(host, "np.song_id") == auto["song_id"], "la canción automática se saltó sola (¿bloqueada por YouTube?)"
    shot(host, "03_host_sonando_automatica")
    print("✓ el reproductor del host la está tocando (la posición avanza)")

    # el host la salta: elige otra y aprende que esa no va
    host.click("#skipBtn")
    auto2 = wait_auto(ana, other_than=auto["song_id"])
    assert auto2["video_id"] != auto["video_id"]
    expect(ana.locator("#feedArea")).to_contain_text("El host saltó", timeout=5000)
    print(f"✓ el host la saltó y la rocola eligió otra: «{auto2['title']}» (porque escucharon {auto2['reason']})")

    # una persona pide algo mientras suena una automática: va después, sin cortar
    ana.fill("#searchInput", "keane somewhere only we know"); ana.press("#searchInput", "Enter")
    btn = ana.locator("#searchArea .add-btn:not([disabled])").first
    btn.wait_for(timeout=30000)
    btn.click()
    ana.wait_for_function("window.Rocola.state.queue.length === 1", timeout=15000)
    assert np_js(ana, "np.song_id") == auto2["song_id"]
    end_current(host)
    ana.wait_for_function("window.Rocola.state.now_playing && !window.Rocola.state.now_playing.auto", timeout=10000)
    expect(ana.locator("#hero")).to_contain_text("Pedida por Ana")
    print("✓ lo que pide una persona va después de la automática, sin cortarla, y suena como pedida por Ana")

    # apagarla: al terminar, silencio
    host.click("#autoSwitch")
    expect(host.locator("#autoSwitch")).to_have_attribute("aria-checked", "false", timeout=5000)
    expect(host.locator("#autoStatus")).to_contain_text("Apagada")
    end_current(host)
    host.wait_for_timeout(2500)
    assert np_js(host, "np") is None
    expect(host.locator("#autoNowBtn")).to_be_hidden()
    shot(host, "04_host_apagada")
    print("✓ apagada: cuando la cola se vacía queda en silencio")

    # encenderla de nuevo: con la cola vacía elige enseguida
    host.click("#autoSwitch")
    auto3 = wait_auto(host)
    print(f"✓ al encenderla elige enseguida: «{auto3['title']}»")
    expect(host.locator("#autoArtists")).to_contain_text("Keane")
    shot(host, "05_host_encendida")

    # borrar la memoria
    host.click("#autoClearBtn")
    expect(host.locator("#confirmModal")).to_be_visible()
    expect(host.locator("#confirmText")).to_contain_text("las 4 canciones que aprendió")
    shot(host, "06_host_confirmar_borrar")
    host.click("#confirmOk")
    expect(host.locator("#autoLearnText")).to_have_text("0 de 3", timeout=5000)
    expect(host.locator("#autoArtists")).to_be_hidden()
    expect(host.locator("#feedArea")).to_contain_text("borró la memoria", timeout=5000)
    shot(host, "07_host_memoria_borrada")
    print("✓ borrar la memoria: vuelve a aprender desde cero")

    browser.close()

if errors:
    print("\nErrores de consola:")
    for e in errors:
        print("  ", e)
    sys.exit(1)
print("\nSin errores de consola. TODO OK")
