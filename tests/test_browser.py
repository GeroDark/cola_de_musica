"""Apertura de la página del host en su propia ventana (D-032)."""

from pathlib import Path

from app import browser


def _fake_exe(root: Path, rel: str) -> Path:
    exe = root / rel
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    return exe


def test_find_browser_prefers_chrome_over_edge(tmp_path):
    edge = _fake_exe(tmp_path / "pf86", "Microsoft/Edge/Application/msedge.exe")
    env = {"ProgramFiles": str(tmp_path / "pf"), "ProgramFiles(x86)": str(tmp_path / "pf86"),
           "LOCALAPPDATA": str(tmp_path / "local")}
    assert browser.find_browser(env) == edge
    chrome = _fake_exe(tmp_path / "local", "Google/Chrome/Application/chrome.exe")
    assert browser.find_browser(env) == chrome


def test_find_browser_none(tmp_path):
    assert browser.find_browser({"ProgramFiles": str(tmp_path)}) is None
    assert browser.find_browser({}) is None


def test_app_window_command_allows_autoplay_in_own_profile(tmp_path):
    cmd = browser.app_window_command(Path("chrome.exe"), "http://localhost:8000/host?token=x", tmp_path / "perfil")
    assert cmd[0] == "chrome.exe"
    assert "--app=http://localhost:8000/host?token=x" in cmd
    assert f"--user-data-dir={tmp_path / 'perfil'}" in cmd
    assert "--autoplay-policy=no-user-gesture-required" in cmd
    assert "--disable-backgrounding-occluded-windows" in cmd


def test_app_window_command_extra_args_for_tests(tmp_path, monkeypatch):
    monkeypatch.setenv("ROCOLA_NAVEGADOR_EXTRA", "--remote-debugging-port=9333")
    cmd = browser.app_window_command(Path("chrome.exe"), "http://x/host", tmp_path)
    assert cmd[:2] == ["chrome.exe", "--remote-debugging-port=9333"]


def test_open_host_falls_back_to_default_browser(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(browser.webbrowser, "open", opened.append)
    monkeypatch.setattr(browser, "find_browser", lambda: None)
    assert browser.open_host("http://localhost:8000/host", tmp_path / "p") == "navegador"
    assert opened == ["http://localhost:8000/host"]


def test_open_host_respects_host_ventana_0(tmp_path, monkeypatch):
    opened, launched = [], []
    monkeypatch.setattr(browser.webbrowser, "open", opened.append)
    monkeypatch.setattr(browser, "find_browser", lambda: Path("chrome.exe"))
    monkeypatch.setattr(browser.subprocess, "Popen", lambda *a, **k: launched.append(a))
    assert browser.open_host("http://x/host", tmp_path / "p", app_window=False) == "navegador"
    assert opened == ["http://x/host"] and not launched


def test_open_host_launches_app_window(tmp_path, monkeypatch):
    launched = []
    monkeypatch.setattr(browser.sys, "platform", "win32")
    monkeypatch.setattr(browser, "find_browser", lambda: Path("chrome.exe"))
    monkeypatch.setattr(browser.subprocess, "Popen", lambda cmd, **k: launched.append(cmd))
    monkeypatch.setattr(browser.subprocess, "DETACHED_PROCESS", 8, raising=False)
    monkeypatch.setattr(browser.subprocess, "CREATE_NEW_PROCESS_GROUP", 512, raising=False)
    assert browser.open_host("http://x/host", tmp_path / "p") == "ventana"
    assert launched and launched[0][1] == "--app=http://x/host"
    assert (tmp_path / "p").is_dir()


def test_open_host_falls_back_if_launch_fails(tmp_path, monkeypatch):
    opened = []

    def boom(*a, **k):
        raise OSError("no")

    monkeypatch.setattr(browser.sys, "platform", "win32")
    monkeypatch.setattr(browser.webbrowser, "open", opened.append)
    monkeypatch.setattr(browser, "find_browser", lambda: Path("chrome.exe"))
    monkeypatch.setattr(browser.subprocess, "Popen", boom)
    assert browser.open_host("http://x/host", tmp_path / "p") == "navegador"
    assert opened == ["http://x/host"]
