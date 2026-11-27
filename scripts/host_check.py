r"""Prueba de la página del host en un navegador real (Chrome vía Playwright, YouTube real).

Requiere: pip install -r requirements-dev.txt  (usa el Chrome instalado, no descarga navegadores)
Conviene levantar un servidor aparte con datos limpios y un token conocido (cmd):

    set DATA_FILE=%TEMP%\rocola-host\state.json & set PORT=8765 & set HOST_TOKEN=tok-prueba-host & python run.py
    python scripts\host_check.py http://127.0.0.1:8765 tok-prueba-host %TEMP%\rocola-host\capturas
"""
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = sys.argv[1]
TOKEN = sys.argv[2]
OUT = Path(sys.argv[3])
OUT.mkdir(parents=True, exist_ok=True)
HOST_URL = f"{BASE}/host?token={TOKEN}"
LOCAL = BASE.replace("127.0.0.1", "localhost")
errors: list[str] = []


def watch(page, name):
    def on_console(m):
        # solo errores de nuestras páginas; el iframe de YouTube hace su propio ruido
        if m.type == "error" and (m.location or {}).get("url", "").startswith((BASE, LOCAL)):
            errors.append(f"[{name}] console: {m.text}")
    page.on("console", on_console)
    page.on("pageerror", lambda e: errors.append(f"[{name}] pageerror: {e}"))


def shot(page, name, full=False):
    page.wait_for_timeout(500)
    page.screenshot(path=str(OUT / f"{name}.png"), full_page=full)
    print("  captura:", name)


def mode(page):
    return page.evaluate("window.RocolaHost.mode")


def yt_state(page):
    return page.evaluate("window.RocolaHost.player && window.RocolaHost.player.getPlayerState ? window.RocolaHost.player.getPlayerState() : null")


def yt_video(page):
    return page.evaluate("window.RocolaHost.player.getVideoData().video_id")


def wait_mode(page, want, timeout=30000):
    page.wait_for_function(f"window.RocolaHost && window.RocolaHost.mode === {want!r}", timeout=timeout)


def wait_yt(page, state, timeout=30000):
    try:
        page.wait_for_function(
            f"(() => {{ try {{ return window.RocolaHost.player.getPlayerState() === {state}; }} catch (e) {{ return false; }} }})()",
            timeout=timeout)
    except Exception:
        info = page.evaluate("""() => ({
            mode: window.RocolaHost.mode,
            yt: window.RocolaHost.player.getPlayerState(),
            video: window.RocolaHost.player.getVideoData().video_id,
            np: window.Rocola.state.now_playing && window.Rocola.state.now_playing.video_id,
            paused: window.Rocola.state.now_playing && window.Rocola.state.now_playing.paused,
            feed: window.Rocola.state.feed.slice(-4).map(e => e.text),
        })""")
        print("  DIAGNÓSTICO:", info)
        page.screenshot(path=str(OUT / "fallo.png"))
        raise


def join(page, nick):
    expect(page.locator("#nickModal")).to_be_visible(timeout=10000)
    page.fill("#nickInput", nick)
    page.click("#nickSubmit")
    expect(page.locator("#nickModal")).to_be_hidden(timeout=10000)
    expect(page.locator("#meNick")).to_have_text(nick)


def search_and_add(page, query, n, mobile=False):
    if mobile:
        page.click('.tab[data-tab="search"]')
    page.fill("#searchInput", query)
    page.press("#searchInput", "Enter")
    page.wait_for_selector("#searchArea .add-btn", timeout=30000)
    added = 0
    for i in range(8):
        btn = page.locator("#searchArea .add-btn").nth(i)
        if btn.is_disabled():
            continue
        btn.click()
        expect(btn).to_have_class("add-btn added", timeout=20000)
        added += 1
        if added == n:
            break
    return added


def queue_len(page):
    return page.evaluate("window.Rocola.state ? window.Rocola.state.queue.length : -1")


def now_song(page):
    return page.evaluate("window.Rocola.state && window.Rocola.state.now_playing && window.Rocola.state.now_playing.song_id")


with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome")

    # ------------------------------------------------------------------ host abre su página
    host_ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    host_ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=LOCAL)
    host = host_ctx.new_page(); watch(host, "host")
    host.goto(HOST_URL)
    wait_mode(host, "start")
    assert host.url.startswith(LOCAL + "/host"), host.url  # 127.0.0.1 -> localhost (D-028)
    assert host.locator("#ipNotice").is_hidden()
    expect(host.locator("#shareUrl")).not_to_have_text("…")
    assert host.locator("#qrBox svg").count() == 1
    shot(host, "01_host_iniciar")
    print("✓ reproductor cargado; pide el clic inicial; QR y link visibles")

    host.click(".big-play")
    wait_mode(host, "idle")
    shot(host, "02_host_esperando")
    print("✓ tras el clic: «Esperando canciones…»")

    # ------------------------------------------------------------------ usuarios agregan canciones
    ana_ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    ana = ana_ctx.new_page(); watch(ana, "ana")
    ana.goto(BASE)
    join(ana, "Ana")
    search_and_add(ana, "queen bohemian rhapsody", 4, mobile=True)

    beto_ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    beto = beto_ctx.new_page(); watch(beto, "beto")
    beto.goto(BASE)
    join(beto, "Beto")
    search_and_add(beto, "daft punk get lucky", 3)

    wait_mode(host, "playing")
    wait_yt(host, 1)
    first = now_song(host)
    print("✓ la primera canción empezó a sonar sola en el host:", yt_video(host))

    # el progreso que manda el host se ve en el celular de Ana
    ana.wait_for_function("document.querySelector('#pCur') && document.querySelector('#pCur').textContent !== '0:00'", timeout=15000)
    print("✓ Ana ve avanzar la barra:", ana.locator("#pCur").inner_text())
    shot(host, "03_host_sonando")

    # ------------------------------------------------------------------ pausa / play
    host.click("#playBtn")
    wait_yt(host, 2)
    expect(ana.locator("#heroLabel")).to_have_text("En pausa", timeout=8000)
    expect(host.locator("#playBtn")).to_have_attribute("aria-label", "Reproducir")
    print("✓ pausa desde el host → Ana ve «En pausa»")
    host.click("#playBtn")
    wait_yt(host, 1)
    expect(ana.locator("#heroLabel")).to_have_text("Sonando ahora", timeout=8000)
    print("✓ play de nuevo")

    # barra espaciadora
    host.locator("body").click(position={"x": 5, "y": 300})
    host.keyboard.press("Space")
    wait_yt(host, 2)
    host.keyboard.press("Space")
    wait_yt(host, 1)
    print("✓ barra espaciadora = play/pausa")

    # ------------------------------------------------------------------ saltar
    q_before = queue_len(host)
    host.click("#skipBtn")
    host.wait_for_function(f"window.Rocola.state.now_playing && window.Rocola.state.now_playing.song_id !== {first!r}", timeout=10000)
    wait_yt(host, 1)
    second = now_song(host)
    host.wait_for_function(f"window.Rocola.state.queue.length <= {q_before - 1}", timeout=5000)
    print("✓ saltar → suena la siguiente:", yt_video(host))

    # ------------------------------------------------------------------ fin natural de la canción (ENDED)
    host.evaluate("const p = window.RocolaHost.player; p.seekTo(p.getDuration() - 2, true)")
    host.wait_for_function(f"window.Rocola.state.now_playing && window.Rocola.state.now_playing.song_id !== {second!r}", timeout=20000)
    wait_yt(host, 1)
    third = now_song(host)
    print("✓ al terminar la canción pasa sola a la siguiente:", yt_video(host))

    # ------------------------------------------------------------------ error del reproductor (no embebible)
    host.evaluate("window.RocolaHost.simulateError(150)")
    host.wait_for_function(f"window.Rocola.state.now_playing && window.Rocola.state.now_playing.song_id !== {third!r}", timeout=10000)
    expect(host.locator("#feedArea")).to_contain_text("no permite reproducirlo fuera de YouTube", timeout=5000)
    expect(ana.locator("#feedArea")).to_contain_text("Se saltó", timeout=5000)
    print("✓ error 150 → se salta sola y se avisa en la actividad")

    # ------------------------------------------------------------------ canciones por turno
    host.click('[data-per-turn="2"]')
    expect(host.locator('[data-per-turn="2"]')).to_have_class("on", timeout=5000)
    expect(beto.locator("#feedArea")).to_contain_text("2 canciones por turno")
    host.click('[data-per-turn="1"]')
    expect(host.locator('[data-per-turn="1"]')).to_have_class("on", timeout=5000)
    print("✓ canciones por turno 1 ↔ 2")

    # ------------------------------------------------------------------ el host se suma como usuario
    host.click("#joinBtn")
    join(host, "Jefe")
    search_and_add(host, "the beatles here comes the sun", 2)
    expect(host.locator("#queueArea .row.is-mine")).to_have_count(2, timeout=10000)
    expect(ana.locator("#peopleArea")).to_contain_text("Jefe", timeout=5000)
    print("✓ el host agrega canciones como un usuario más")
    shot(host, "04_host_con_cola")

    # ------------------------------------------------------------------ quitar una canción cualquiera
    n = queue_len(host)
    host.locator("#queueArea [data-host-remove]").first.click()
    host.wait_for_function(f"window.Rocola.state.queue.length === {n - 1}", timeout=5000)
    print("✓ el host quita una canción ajena")

    # ------------------------------------------------------------------ expulsar a Beto (con confirmación)
    beto_row = host.locator("#peopleArea .row", has_text="Beto")
    beto_row.locator("[data-kick]").click()
    expect(host.locator("#confirmModal")).to_be_visible()
    shot(host, "05_host_confirmar_expulsion")
    host.click("#confirmCancel")
    expect(host.locator("#confirmModal")).to_be_hidden()
    expect(host.locator("#peopleArea")).to_contain_text("Beto")
    beto_row.locator("[data-kick]").click()
    host.click("#confirmOk")
    expect(beto.locator("#kickedModal")).to_be_visible(timeout=5000)
    expect(host.locator("#peopleArea")).not_to_contain_text("Beto", timeout=5000)
    print("✓ cancelar no hace nada; confirmar expulsa a Beto y él lo ve")

    # ------------------------------------------------------------------ vaciar la lista de Ana
    host.locator("#peopleArea .row", has_text="Ana").locator("[data-clear-user]").click()
    host.click("#confirmOk")
    host.wait_for_function("!window.Rocola.state.queue.some(s => s.owner_nick === 'Ana')", timeout=5000)
    print("✓ vaciar la lista de un usuario")

    # ------------------------------------------------------------------ copiar link y QR grande
    host.click("#copyBtn")
    expect(host.locator("#copyBtn")).to_contain_text("¡Copiado!", timeout=3000)
    clip = host.evaluate("navigator.clipboard.readText()")
    print("✓ copiar link:", clip)
    host.click("#qrBigBtn")
    expect(host.locator("#qrModal")).to_be_visible()
    shot(host, "06_host_qr_grande")
    host.click("#qrModal")
    expect(host.locator("#qrModal")).to_be_hidden()

    # ------------------------------------------------------------------ vaciar la cola
    if queue_len(host) > 0:
        host.click("#clearQueueBtn")
        host.click("#confirmOk")
        host.wait_for_function("window.Rocola.state.queue.length === 0", timeout=5000)
    print("✓ vaciar la cola")

    # ------------------------------------------------------------------ segunda pestaña de host
    host2 = host_ctx.new_page(); watch(host2, "host2")
    host2.goto(HOST_URL)
    wait_mode(host, "standby", timeout=15000)
    host2.wait_for_function("window.RocolaHost && !['loading', 'standby'].includes(window.RocolaHost.mode)", timeout=30000)
    shot(host, "07_host_en_espera")
    print("✓ una segunda pestaña toma el reproductor; la primera queda en espera (sin audio doble)")
    host.click('[data-stage="take"]')
    wait_mode(host2, "standby", timeout=10000)
    host.wait_for_function("window.RocolaHost.mode !== 'standby'", timeout=10000)
    print("✓ «Reproducir aquí» lo recupera:", mode(host))
    host2.close()

    # ------------------------------------------------------------------ el host en el celular
    mob_ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    mob = mob_ctx.new_page(); watch(mob, "host-movil")
    mob.goto(HOST_URL)
    mob.wait_for_function("window.RocolaHost && ['start', 'idle', 'playing'].includes(window.RocolaHost.mode)", timeout=30000)
    shot(mob, "08_host_movil", full=True)
    mob_ctx.close()
    wait_mode(host, "standby", timeout=10000)
    host.click('[data-stage="take"]')
    host.wait_for_function("window.RocolaHost.mode !== 'standby'", timeout=10000)

    # ------------------------------------------------------------------ copiar por la IP de la red (sin contexto seguro)
    lan_url = "http://" + host.locator("#shareUrl").inner_text().strip()
    lan = host_ctx.new_page(); watch(lan, "host-lan")
    lan.goto(lan_url.replace(":8000", ":8765") + f"/host?token={TOKEN}")
    assert lan.evaluate("window.isSecureContext") is False
    expect(lan.locator("#shareUrl")).not_to_have_text("…")
    expect(lan.locator("#ipNotice")).to_be_visible()
    shot(lan, "08b_host_por_ip_aviso")
    lan.click("#copyBtn")
    expect(lan.locator("#copyBtn")).to_contain_text("¡Copiado!", timeout=3000)
    print("✓ copiar funciona también por http://IP (plan B con execCommand):", lan_url)
    lan.close()
    host.click('[data-stage="take"]')
    host.wait_for_function("window.RocolaHost.mode !== 'standby'", timeout=10000)

    # ------------------------------------------------------------------ al final: deja sonar la última y mira la vista quieta
    real = [e for e in host.evaluate("window.Rocola.state.feed.map(e => e.text)") if "No se pudo reproducir" in e]
    print(f"  videos no embebibles reales saltados solos: {len(real)}")
    for e in real:
        print("   ·", e)
    shot(host, "09_host_final")
    shot(ana, "10_ana_final")

    browser.close()

print()
if errors:
    print("ERRORES EN CONSOLA:")
    for e in errors:
        print("  ", e)
    sys.exit(1)
print("Sin errores de consola. TODO OK")
