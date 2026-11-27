r"""Prueba de límites y votación (Fase E) en un navegador real (Chrome vía Playwright, YouTube real).

Requiere: pip install -r requirements-dev.txt
Servidor aparte con datos limpios (cmd):

    set DATA_FILE=%TEMP%\rocola-e\state.json & set PORT=8765 & set HOST_TOKEN=tok-prueba-host & python run.py
    python scripts\limits_check.py http://127.0.0.1:8765 tok-prueba-host %TEMP%\rocola-e\capturas
"""
import sys
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

BASE = sys.argv[1]
TOKEN = sys.argv[2]
OUT = Path(sys.argv[3])
OUT.mkdir(parents=True, exist_ok=True)
# el host siempre por localhost, aunque los usuarios entren por la IP de la red (D-028)
LOCAL = f"http://localhost:{urlparse(BASE).port}"
errors: list[str] = []


def watch(page, name):
    def on_console(m):
        if m.type == "error" and (m.location or {}).get("url", "").startswith((BASE, LOCAL)):
            errors.append(f"[{name}] console: {m.text}")
    page.on("console", on_console)
    page.on("pageerror", lambda e: errors.append(f"[{name}] pageerror: {e}"))


def shot(page, name, full=False):
    page.wait_for_timeout(500)
    page.screenshot(path=str(OUT / f"{name}.png"), full_page=full)
    print("  captura:", name)


def join(page, nick):
    expect(page.locator("#nickModal")).to_be_visible(timeout=10000)
    page.fill("#nickInput", nick)
    page.click("#nickSubmit")
    expect(page.locator("#nickModal")).to_be_hidden(timeout=10000)


def search(page, query, mobile=False):
    if mobile:
        page.click('.tab[data-tab="search"]')
    page.fill("#searchInput", query)
    page.press("#searchInput", "Enter")
    page.wait_for_selector("#searchArea .add-btn", timeout=30000)


def add_enabled(page, n):
    added = 0
    for i in range(page.locator("#searchArea .add-btn").count()):
        btn = page.locator("#searchArea .add-btn").nth(i)
        if btn.is_disabled():
            continue
        btn.click()
        expect(btn).to_have_class("add-btn added", timeout=20000)
        added += 1
        if added == n:
            break
    return added


def last_toast(page):
    page.wait_for_selector(".toast", timeout=10000)
    return page.locator(".toast").last.inner_text()


def now_song(page):
    return page.evaluate("window.Rocola.state.now_playing && window.Rocola.state.now_playing.song_id")


with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome")

    ana_ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    ana = ana_ctx.new_page(); watch(ana, "ana")
    ana.goto(BASE)
    join(ana, "Ana")

    beto_ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    beto = beto_ctx.new_page(); watch(beto, "beto")
    beto.goto(BASE)
    join(beto, "Beto")

    carla_ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    carla = carla_ctx.new_page(); watch(carla, "carla")
    carla.goto(BASE)
    join(carla, "Carla")
    print("✓ Ana, Beto y Carla conectados")

    # ------------------------------------------------------------------ máximo 5 esperando
    n = 0
    for q in ["the beatles", "the beatles help", "the beatles yesterday"]:
        search(ana, q, mobile=(n == 0))
        n += add_enabled(ana, 6 - n)
        if n == 6:
            break
    assert n == 6, n
    expect(ana.locator("#searchArea")).to_contain_text("Tu lista está llena (5/5)", timeout=5000)
    enabled = [b for b in ana.locator("#searchArea .add-btn").all() if b.is_enabled()]
    assert not enabled, "con la lista llena no debería quedar ningún botón activo"
    shot(ana, "01_movil_lista_llena")
    # aunque alguien fuerce el pedido, el servidor lo rechaza
    vid = ana.locator("#searchArea .add-btn:not(.added)").first.get_attribute("data-add")
    ana.evaluate(f"window.Rocola.send({{type: 'add_song', video_id: {vid!r}}})")
    t = last_toast(ana)
    assert "5 canciones esperando" in t, t
    print("✓ sexta canción esperando: botones desactivados y el servidor la rechaza →", t)

    # ------------------------------------------------------------------ repetidas
    search(beto, "the beatles")
    expect(beto.locator("#searchArea .add-btn.added").first).to_be_visible()
    queued = beto.locator("#searchArea .add-btn.added").count()
    dup = beto.locator("#searchArea .add-btn.added").first.get_attribute("data-add")
    beto.evaluate(f"window.Rocola.send({{type: 'add_song', video_id: {dup!r}}})")
    t = last_toast(beto)
    assert "sonando ahora" in t or "la pidió Ana" in t, t
    print(f"✓ repetidas: Beto ve {queued} resultados marcados como ya en la cola; forzarlo da →", t)

    # ------------------------------------------------------------------ duración máxima
    search(beto, "queen live at wembley 1986 full concert")
    long_tag = beto.locator("#searchArea .tag.warn", has_text="Muy larga")
    expect(long_tag.first).to_be_visible(timeout=10000)
    long_vid = beto.locator("#searchArea .row", has=beto.locator(".tag.warn")).first.locator(".add-btn").get_attribute("data-add")
    shot(beto, "02_escritorio_muy_larga")
    beto.evaluate(f"window.Rocola.send({{type: 'add_song', video_id: {long_vid!r}}})")
    t = last_toast(beto)
    assert "el máximo es 10 min" in t, t
    print("✓ videos de más de 10 min: marcados «Muy larga» y el servidor los rechaza →", t)

    search(beto, "daft punk")
    add_enabled(beto, 2)
    print("✓ Beto agregó 2 canciones")

    # ------------------------------------------------------------------ votar para saltar
    first = now_song(ana)
    first_title = ana.evaluate("window.Rocola.state.now_playing.title")
    expect(ana.locator("#voteBtn")).to_contain_text("0/2")
    ana.click("#voteBtn")
    expect(ana.locator("#voteBtn")).to_have_class("vote-btn voted", timeout=5000)
    expect(beto.locator("#voteBtn")).to_contain_text("1/2", timeout=5000)
    assert now_song(ana) == first
    shot(ana, "03_movil_voto")
    shot(beto, "04_escritorio_un_voto")
    print("✓ Ana vota: todos ven 1/2 y sigue sonando la misma")

    # quitar el voto y volver a votar
    ana.click("#voteBtn")
    expect(beto.locator("#voteBtn")).to_contain_text("0/2", timeout=5000)
    ana.click("#voteBtn")
    expect(beto.locator("#voteBtn")).to_contain_text("1/2", timeout=5000)
    print("✓ quitar el voto y volver a votar")

    # el host ve los votos junto a sus controles
    host_ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    host = host_ctx.new_page(); watch(host, "host")
    host.goto(f"{LOCAL}/host?token={TOKEN}")
    expect(host.locator("#votePill")).to_contain_text("1 de 2", timeout=10000)
    host.wait_for_function("window.RocolaHost && window.RocolaHost.mode !== 'loading'", timeout=30000)
    shot(host, "05_host_votos")
    print("✓ el host ve «1 de 2 para saltar» (su pestaña no cuenta como persona)")

    beto.click("#voteBtn")
    ana.wait_for_function(f"window.Rocola.state.now_playing && window.Rocola.state.now_playing.song_id !== {first!r}", timeout=10000)
    expect(carla.locator("#feedArea")).to_contain_text("por votación (2 de 3)", timeout=5000)
    expect(ana.locator("#voteBtn")).to_contain_text("0/2", timeout=5000)
    expect(host.locator("#votePill")).to_be_hidden()
    print("✓ con 2 de 3 se salta; los votos vuelven a 0")

    # ------------------------------------------------------------------ lo que sonó hace poco
    search(carla, first_title)
    row = carla.locator("#searchArea .row", has=carla.locator(".tag.warn", has_text="Sonó hace poco"))
    expect(row.first).to_be_visible(timeout=10000)
    shot(carla, "06_escritorio_sono_hace_poco")
    recent_vid = row.first.locator(".add-btn").get_attribute("data-add")
    carla.evaluate(f"window.Rocola.send({{type: 'add_song', video_id: {recent_vid!r}}})")
    t = last_toast(carla)
    assert "sonó hace" in t, t
    print("✓ lo que sonó hace poco se marca y el servidor lo rechaza →", t)

    shot(ana, "07_movil_final")
    browser.close()

print()
if errors:
    print("ERRORES EN CONSOLA:")
    for e in errors:
        print("  ", e)
    sys.exit(1)
print("Sin errores de consola. TODO OK")
