r"""Prueba de la página de usuario en un navegador real (Chrome vía Playwright).

Requiere: pip install -r requirements-dev.txt  (usa el Chrome instalado, no descarga navegadores)
Usa YouTube real. Conviene levantar un servidor aparte con datos limpios (cmd):

    set DATA_FILE=%TEMP%\rocola-ui\state.json & set PORT=8765 & python run.py
    python scripts\ui_check.py http://127.0.0.1:8765 %TEMP%\rocola-ui\capturas
"""
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = sys.argv[1]
OUT = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
errors: list[str] = []


def watch(page, name):
    page.on("console", lambda m: m.type == "error" and errors.append(f"[{name}] console: {m.text}"))
    page.on("pageerror", lambda e: errors.append(f"[{name}] pageerror: {e}"))


def shot(page, name, full=False):
    page.wait_for_timeout(400)  # deja terminar animaciones
    page.screenshot(path=str(OUT / f"{name}.png"), full_page=full)
    print("  captura:", name)


def join(page, nick):
    expect(page.locator("#nickModal")).to_be_visible(timeout=10000)
    page.fill("#nickInput", nick)
    page.click("#nickSubmit")
    expect(page.locator("#nickModal")).to_be_hidden(timeout=10000)
    expect(page.locator("#meNick")).to_have_text(nick)


def search_and_add(page, query, n, mobile):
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


with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome")

    # ---------------------------------------------------------------- Ana en celular
    ana_ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                  is_mobile=True, has_touch=True)
    ana = ana_ctx.new_page(); watch(ana, "ana")
    ana.goto(BASE)
    shot(ana, "01_movil_modal_nick")
    join(ana, "Ana")
    shot(ana, "02_movil_vacio")
    print("✓ Ana entró")

    n = search_and_add(ana, "queen bohemian rhapsody", 3, mobile=True)
    print(f"✓ Ana agregó {n} canciones")
    shot(ana, "03_movil_busqueda")

    # ---------------------------------------------------------------- Beto en escritorio
    beto_ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    beto = beto_ctx.new_page(); watch(beto, "beto")
    beto.goto(BASE)
    join(beto, "Beto")
    n = search_and_add(beto, "daft punk", 2, mobile=False)
    print(f"✓ Beto agregó {n} canciones")
    beto.wait_for_timeout(800)
    shot(beto, "04_escritorio")

    # orden de la cola visto por Beto: debe alternar
    owners = beto.locator("#queueArea .row .row-sub .ellipsis").all_inner_texts()
    print("  cola vista por Beto:", owners)
    assert owners[:3] == ["Beto", "Ana", "Beto"], owners
    print("✓ la cola alterna y se actualiza en vivo")

    # ---------------------------------------------------------------- pestañas de Ana
    for tab in ["mine", "queue", "people"]:
        ana.click(f'.tab[data-tab="{tab}"]')
        shot(ana, f"05_movil_{tab}")
    pill = ana.locator("#turnPill").inner_text()
    print("  pastilla de turno de Ana:", pill.replace("\n", " "))

    # reordenar en "Mi lista"
    ana.click('.tab[data-tab="mine"]')
    first_before = ana.locator("#mineArea .row-title").first.inner_text()
    ana.locator('#mineArea [data-dir="1"]').first.click()
    expect(ana.locator("#mineArea .row-title").nth(1)).to_have_text(first_before, timeout=5000)
    print("✓ reordenar funciona")

    # quitar una canción
    count_before = ana.locator("#mineArea .row").count()
    ana.locator("#mineArea [data-remove]").last.click()
    expect(ana.locator("#mineArea .row")).to_have_count(count_before - 1, timeout=5000)
    print("✓ quitar funciona")

    # ---------------------------------------------------------------- nick repetido
    carla_ctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                                    device_scale_factor=2)
    carla = carla_ctx.new_page(); watch(carla, "carla")
    carla.goto(BASE)
    expect(carla.locator("#nickModal")).to_be_visible()
    carla.fill("#nickInput", "ana")
    carla.click("#nickSubmit")
    expect(carla.locator("#nickError")).to_be_visible(timeout=5000)
    shot(carla, "06_movil_nick_repetido")
    carla.click(".suggestion")
    expect(carla.locator("#nickModal")).to_be_hidden(timeout=5000)
    print("✓ nick repetido -> sugerencia ->", carla.locator("#meNick").inner_text())

    # ---------------------------------------------------------------- recargar mantiene la sesión
    ana.reload()
    expect(ana.locator("#meNick")).to_have_text("Ana", timeout=10000)
    assert ana.locator("#nickModal").is_hidden()
    print("✓ al recargar no vuelve a pedir el nick")

    # ---------------------------------------------------------------- cambiar nick en vivo
    ana.click("#meChip")
    expect(ana.locator("#nickModal")).to_be_visible()
    ana.fill("#nickInput", "Anita")
    ana.click("#nickSubmit")
    expect(ana.locator("#meNick")).to_have_text("Anita", timeout=5000)
    expect(beto.locator("#peopleArea")).to_contain_text("Anita", timeout=5000)
    expect(beto.locator("#feedArea")).to_contain_text("Ana cambió su nick a Anita")
    print("✓ cambio de nick visible para Beto")
    shot(beto, "07_escritorio_final")
    ana.click('.tab[data-tab="queue"]')
    shot(ana, "08_movil_cola_final")

    # ---------------------------------------------------------------- tablet
    tab_ctx = browser.new_context(viewport={"width": 1024, "height": 768})
    tab = tab_ctx.new_page(); watch(tab, "tablet")
    tab.goto(BASE)
    join(tab, "Dani")
    shot(tab, "09_tablet")

    browser.close()

print()
if errors:
    print("ERRORES EN CONSOLA:")
    for e in errors:
        print("  ", e)
    sys.exit(1)
print("Sin errores de consola. TODO OK")
