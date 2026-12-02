"""Tests del backend: rutas HTTP, WebSocket y persistencia (con un YouTube falso)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.hub import public_id
from app.main import create_app
from app.youtube import VideoInfo, YouTubeError

TOKEN = "token-de-prueba"


class FakeYouTube:
    def __init__(self) -> None:
        self.videos = {
            f"vid{i:08d}": VideoInfo(video_id=f"vid{i:08d}", title=f"Tema {i}", duration=200,
                                     channel="Canal", thumbnail="")
            for i in range(10)
        }
        self.videos["largo000001"] = VideoInfo("largo000001", "Concierto entero", 601, "Canal", "")
        self.videos["justo000001"] = VideoInfo("justo000001", "Justo 10 min", 600, "Canal", "")
        self.videos["envivo00001"] = VideoInfo("envivo00001", "Radio 24/7", None, "Canal", "", is_live=True)
        self.videos["sindur00001"] = VideoInfo("sindur00001", "Sin duración", None, "Canal", "")
        self.mix_result: list[VideoInfo] = []
        self.mix_calls: list[str] = []

    async def search(self, query: str) -> list[VideoInfo]:
        return list(self.videos.values())[:8]

    async def get_video(self, video_id: str) -> VideoInfo:
        if video_id not in self.videos:
            raise YouTubeError("No se encontró el video o no está disponible.")
        return self.videos[video_id]

    async def mix(self, video_id: str) -> list[VideoInfo]:
        self.mix_calls.append(video_id)
        return list(self.mix_result)


VID = [f"vid{i:08d}" for i in range(10)]


def make_client(data_file: Path, **overrides) -> TestClient:
    # la rocola automática (D-035) se prueba aparte: en el resto de los tests queda apagada
    overrides = {"auto_enabled": False, **overrides}
    settings = Settings(data_file=data_file, host_token=TOKEN, public_host="192.168.1.50", **overrides)
    return TestClient(create_app(settings, yt=FakeYouTube()))


@pytest.fixture
def data_file(tmp_path: Path) -> Path:
    return tmp_path / "state.json"


@pytest.fixture
def client(data_file: Path) -> TestClient:
    return make_client(data_file)


def recv_until(ws, kind: str, limit: int = 20) -> dict:
    """Lee mensajes hasta encontrar uno del tipo pedido."""
    for _ in range(limit):
        msg = ws.receive_json()
        if msg["type"] == kind:
            return msg
    raise AssertionError(f"No llegó ningún mensaje {kind!r}")


def wait_state(ws, pred, limit: int = 60) -> dict:
    """Lee mensajes hasta un estado que cumpla ``pred``. Ignora los estados viejos de otras acciones.

    Ojo: en TestClient cada conexión corre en su propio event loop. Despertar a un cliente que ya
    está esperando desde el loop de otro puede colgarse, así que después de una acción hay que
    esperar primero en la conexión que la hizo y recién después leer las demás (para entonces sus
    mensajes ya están en el buffer). En el servidor real hay un solo loop y esto no pasa.
    """
    for _ in range(limit):
        msg = ws.receive_json()
        if msg["type"] == "state" and pred(msg):
            return msg
    raise AssertionError("No llegó el estado esperado")


def all_videos(state: dict) -> list[str]:
    np = state["now_playing"]
    return ([np["video_id"]] if np else []) + [s["video_id"] for s in state["queue"]]


def add_songs(ws, videos: list[str]) -> dict:
    """Agrega canciones una por una y espera a que cada una aparezca. Devuelve el último estado."""
    state = {}
    for v in videos:
        ws.send_json({"type": "add_song", "video_id": v})
        state = wait_state(ws, lambda st, v=v: v in all_videos(st))
    return state


def join(ws, client_id: str, nick: str) -> dict:
    """Conecta como usuario. Devuelve el estado posterior al registro."""
    recv_until(ws, "state")  # estado inicial al conectar
    ws.send_json({"type": "hello", "client_id": client_id, "nick": nick})
    welcome = recv_until(ws, "welcome")
    assert welcome["nick"] == nick
    return wait_state(ws, lambda st: any(u["id"] == welcome["id"] for u in st["users"]))


def join_host(ws) -> dict:
    """Conecta como host. Devuelve el primer comando del reproductor (load o stop)."""
    recv_until(ws, "state")
    ws.send_json({"type": "host_hello", "token": TOKEN})
    recv_until(ws, "host_welcome")
    return recv_until(ws, "player_command")


# ------------------------------------------------------------------ HTTP

def test_paginas_y_proteccion_del_host(client: TestClient):
    assert client.get("/").status_code == 200
    assert client.get("/host").status_code == 403
    assert client.get("/host?token=incorrecto").status_code == 403
    assert client.get(f"/host?token={TOKEN}").status_code == 200


def test_share_devuelve_link_y_qr(client: TestClient):
    data = client.get("/api/share").json()
    assert data["share_url"] == "http://192.168.1.50:8000"
    assert "<svg" in data["qr_svg"]


def test_busqueda_por_texto_y_por_link(client: TestClient):
    res = client.get("/api/search", params={"q": "daft punk"}).json()["results"]
    assert len(res) == 8
    res = client.get("/api/search", params={"q": f"https://youtu.be/{VID[3]}"}).json()["results"]
    assert [r["video_id"] for r in res] == [VID[3]]


def test_busqueda_vacia_y_link_inexistente(client: TestClient):
    assert client.get("/api/search", params={"q": "   "}).status_code == 400
    assert client.get("/api/search", params={"q": "https://youtu.be/zzzzzzzzzzz"}).status_code == 502


# ------------------------------------------------------------------ usuarios y nicks

def test_registro_y_agregar_cancion_empieza_a_sonar(client: TestClient):
    with client.websocket_connect("/ws") as ws:
        state = join(ws, "cliente-ana-0001", "Ana")
        assert state["users"][0]["nick"] == "Ana"
        state = add_songs(ws, [VID[0]])
        assert state["now_playing"]["video_id"] == VID[0]
        assert state["now_playing"]["owner_nick"] == "Ana"
        assert state["queue"] == []
        state = add_songs(ws, [VID[1]])
        assert [s["video_id"] for s in state["queue"]] == [VID[1]]
        texts = [e["text"] for e in state["feed"]]
        assert "Ana se unió a la rocola" in texts
        assert "Ana agregó «Tema 0»" in texts


def test_agregar_sin_nick_da_error(client: TestClient):
    with client.websocket_connect("/ws") as ws:
        recv_until(ws, "state")
        ws.send_json({"type": "add_song", "video_id": VID[0]})
        assert recv_until(ws, "error")["code"] == "not_registered"


def test_agregar_video_inexistente_da_error(client: TestClient):
    with client.websocket_connect("/ws") as ws:
        join(ws, "cliente-ana-0001", "Ana")
        ws.send_json({"type": "add_song", "video_id": "zzzzzzzzzzz"})
        assert recv_until(ws, "error")["code"] == "youtube"
        ws.send_json({"type": "add_song", "video_id": "no-valido"})
        assert recv_until(ws, "error")["code"] == "bad_video"


def test_nick_invalido(client: TestClient):
    with client.websocket_connect("/ws") as ws:
        recv_until(ws, "state")
        ws.send_json({"type": "hello", "client_id": "cliente-0001", "nick": "A"})
        assert recv_until(ws, "error")["code"] == "bad_nick"
        ws.send_json({"type": "hello", "client_id": "cliente-0001", "nick": "x" * 21})
        assert recv_until(ws, "error")["code"] == "bad_nick"


def test_nick_repetido_sugiere_otro(client: TestClient):
    with client.websocket_connect("/ws") as ana, client.websocket_connect("/ws") as otra:
        join(ana, "cliente-ana-0001", "Ana")
        recv_until(otra, "state")
        otra.send_json({"type": "hello", "client_id": "cliente-otra-0002", "nick": "ana"})
        assert recv_until(otra, "nick_taken")["suggestion"] == "ana2"
        otra.send_json({"type": "hello", "client_id": "cliente-otra-0002", "nick": "ana2"})
        assert recv_until(otra, "welcome")["nick"] == "ana2"


def test_nick_de_usuario_desconectado_sin_canciones_queda_libre(client: TestClient):
    with client.websocket_connect("/ws") as ws:
        join(ws, "cliente-ana-0001", "Ana")
    with client.websocket_connect("/ws") as ws:
        recv_until(ws, "state")
        ws.send_json({"type": "hello", "client_id": "cliente-otra-0002", "nick": "Ana"})
        assert recv_until(ws, "welcome")["nick"] == "Ana"


def test_cambiar_nick_se_anuncia_y_conserva_canciones(client: TestClient):
    with client.websocket_connect("/ws") as ws:
        join(ws, "cliente-luis-001", "Luis")
        add_songs(ws, VID[:2])
        ws.send_json({"type": "set_nick", "nick": "Lucho"})
        assert recv_until(ws, "welcome")["nick"] == "Lucho"
        state = wait_state(ws, lambda st: st["queue"] and st["queue"][0]["owner_nick"] == "Lucho")
        assert state["now_playing"]["owner_nick"] == "Lucho"
        assert state["feed"][-1]["text"] == "Luis cambió su nick a Lucho"


def test_reconectar_con_el_mismo_client_id_recupera_la_lista(client: TestClient):
    with client.websocket_connect("/ws") as ws:
        join(ws, "cliente-ana-0001", "Ana")
        add_songs(ws, VID[:3])
    with client.websocket_connect("/ws") as ws:
        state = join(ws, "cliente-ana-0001", "Ana")
        assert len(state["queue"]) == 2
        assert state["users"][0]["online"] is True


def test_cola_alterna_entre_usuarios(client: TestClient):
    with client.websocket_connect("/ws") as ana, client.websocket_connect("/ws") as beto:
        join(ana, "cliente-ana-0001", "Ana")
        join(beto, "cliente-beto-001", "Beto")
        add_songs(ana, VID[0:3])
        state = add_songs(beto, VID[3:6])
        assert state["now_playing"]["owner_nick"] == "Ana"
        assert [s["owner_nick"] for s in state["queue"]] == ["Beto", "Ana", "Beto", "Ana", "Beto"]


def test_no_se_puede_quitar_una_cancion_ajena(client: TestClient):
    with client.websocket_connect("/ws") as ana, client.websocket_connect("/ws") as beto:
        join(ana, "cliente-ana-0001", "Ana")
        join(beto, "cliente-beto-001", "Beto")
        state = add_songs(ana, VID[:2])
        song_id = state["queue"][0]["song_id"]
        beto.send_json({"type": "remove_song", "song_id": song_id})
        assert recv_until(beto, "error")["code"] == "not_found"
        ana.send_json({"type": "remove_song", "song_id": song_id})
        wait_state(ana, lambda st: st["queue"] == [])


def test_reordenar_lista_propia(client: TestClient):
    with client.websocket_connect("/ws") as ws:
        join(ws, "cliente-ana-0001", "Ana")
        state = add_songs(ws, VID[:4])
        ids = [s["song_id"] for s in state["queue"]]
        ws.send_json({"type": "reorder", "song_ids": list(reversed(ids))})
        wait_state(ws, lambda st: [s["song_id"] for s in st["queue"]] == list(reversed(ids)))
        ws.send_json({"type": "reorder", "song_ids": ids[:1]})
        assert recv_until(ws, "error")["code"] == "bad_order"


def test_el_estado_publico_no_expone_client_ids(client: TestClient):
    with client.websocket_connect("/ws") as ws:
        join(ws, "cliente-secreto-01", "Ana")
        state = add_songs(ws, VID[:2])
        assert "cliente-secreto-01" not in json.dumps(state)
        assert state["users"][0]["id"] == public_id("cliente-secreto-01")


# ------------------------------------------------------------------ host

def test_mensajes_de_host_requieren_token(client: TestClient):
    with client.websocket_connect("/ws") as ws:
        recv_until(ws, "state")
        ws.send_json({"type": "host_skip"})
        assert recv_until(ws, "error")["code"] == "forbidden"
        ws.send_json({"type": "host_hello", "token": "malo"})
        assert recv_until(ws, "error")["code"] == "bad_token"


def test_flujo_de_reproduccion_del_host(client: TestClient):
    with client.websocket_connect("/ws") as host, client.websocket_connect("/ws") as ana:
        join_host(host)
        join(ana, "cliente-ana-0001", "Ana")
        add_songs(ana, VID[:2])
        cmd = recv_until(host, "player_command")
        assert cmd["action"] == "load" and cmd["video_id"] == VID[0]

        host.send_json({"type": "player_progress", "song_id": cmd["song_id"], "position": 42.5,
                        "duration": 200, "paused": False})
        recv_until(host, "progress")
        assert recv_until(ana, "progress")["position"] == 42.5

        host.send_json({"type": "player_ended", "song_id": cmd["song_id"]})
        cmd2 = recv_until(host, "player_command")
        assert cmd2["action"] == "load" and cmd2["video_id"] == VID[1]

        # un "ended" repetido de la canción anterior se ignora
        host.send_json({"type": "player_ended", "song_id": cmd["song_id"]})
        host.send_json({"type": "player_ended", "song_id": cmd2["song_id"]})
        assert recv_until(host, "player_command")["action"] == "stop"
        wait_state(host, lambda st: st["now_playing"] is None)


def test_error_del_reproductor_salta_y_avisa(client: TestClient):
    with client.websocket_connect("/ws") as host, client.websocket_connect("/ws") as ana:
        join_host(host)
        join(ana, "cliente-ana-0001", "Ana")
        add_songs(ana, VID[:1])
        cmd = recv_until(host, "player_command")
        host.send_json({"type": "player_error", "song_id": cmd["song_id"], "code": 150})
        assert recv_until(host, "player_command")["action"] == "stop"
        state = wait_state(host, lambda st: st["now_playing"] is None)
        assert "no permite reproducirlo fuera de YouTube" in state["feed"][-1]["text"]


def test_host_que_se_conecta_tarde_recibe_la_cancion_actual(client: TestClient):
    with client.websocket_connect("/ws") as ana:
        join(ana, "cliente-ana-0001", "Ana")
        add_songs(ana, VID[:1])
        with client.websocket_connect("/ws") as host:
            cmd = join_host(host)
            assert cmd["action"] == "load" and cmd["video_id"] == VID[0]


def test_solo_una_pestana_de_host_reproduce(client: TestClient):
    """Con dos pestañas de host abiertas, solo una suena; la otra queda en espera (D-026)."""
    with client.websocket_connect("/ws") as h1, client.websocket_connect("/ws") as ana:
        join_host(h1)
        join(ana, "cliente-ana-0001", "Ana")
        add_songs(ana, VID[:2])
        cmd = recv_until(h1, "player_command")
        assert cmd["action"] == "load" and cmd["paused"] is False

        # una pestaña nueva toma el reproductor: la anterior pasa a espera
        with client.websocket_connect("/ws") as h2:
            cmd2 = join_host(h2)
            assert cmd2["action"] == "load" and cmd2["song_id"] == cmd["song_id"]
            assert recv_until(h1, "player_command")["action"] == "standby"

            # los avisos de la pestaña en espera se ignoran
            h1.send_json({"type": "player_ended", "song_id": cmd["song_id"]})
            h1.send_json({"type": "no-existe"})  # al recibir este error, el "ended" ya se procesó
            recv_until(h1, "error")
            h2.send_json({"type": "player_progress", "song_id": cmd["song_id"], "position": 10,
                          "duration": 200, "paused": False})
            # solo hay progreso si la canción sigue siendo la actual
            assert recv_until(h2, "progress")["position"] == 10

            # "Reproducir aquí" en la primera la recupera
            h1.send_json({"type": "host_take_player"})
            assert recv_until(h1, "player_command")["action"] == "load"
            assert recv_until(h2, "player_command")["action"] == "standby"

        # una reconexión (takeover=false) no le quita el reproductor a la pestaña activa
        with client.websocket_connect("/ws") as h3:
            recv_until(h3, "state")
            h3.send_json({"type": "host_hello", "token": TOKEN, "takeover": False})
            recv_until(h3, "host_welcome")
            assert recv_until(h3, "player_command")["action"] == "standby"


def test_reconexion_del_host_sin_reproductor_lo_toma(client: TestClient):
    with client.websocket_connect("/ws") as host:
        recv_until(host, "state")
        host.send_json({"type": "host_hello", "token": TOKEN, "takeover": False})
        recv_until(host, "host_welcome")
        assert recv_until(host, "player_command")["action"] == "stop"  # nada sonando
        assert wait_state(host, lambda st: st["host_online"])["host_online"] is True


def test_tomar_el_reproductor_sin_nada_sonando_saca_de_la_espera(client: TestClient):
    with client.websocket_connect("/ws") as h1, client.websocket_connect("/ws") as h2:
        assert join_host(h1)["action"] == "stop"
        assert join_host(h2)["action"] == "stop"
        assert recv_until(h1, "player_command")["action"] == "standby"
        h1.send_json({"type": "host_take_player"})
        assert recv_until(h1, "player_command")["action"] == "stop"  # sale de la espera
        assert recv_until(h2, "player_command")["action"] == "standby"


def test_controles_del_host(client: TestClient):
    with client.websocket_connect("/ws") as host, client.websocket_connect("/ws") as ana:
        join_host(host)
        join(ana, "cliente-ana-0001", "Ana")
        state = add_songs(ana, VID[:4])
        ana_id = state["users"][0]["id"]

        host.send_json({"type": "host_set_per_turn", "n": 2})
        wait_state(host, lambda st: st["settings"]["per_turn"] == 2)
        host.send_json({"type": "host_set_per_turn", "n": 3})
        assert recv_until(host, "error")["code"] == "bad_value"

        host.send_json({"type": "host_remove_song", "song_id": state["queue"][0]["song_id"]})
        wait_state(host, lambda st: len(st["queue"]) == 2)

        host.send_json({"type": "host_pause"})
        assert recv_until(host, "player_command")["action"] == "pause"
        wait_state(host, lambda st: st["now_playing"]["paused"] is True)
        host.send_json({"type": "host_play"})
        assert recv_until(host, "player_command")["action"] == "play"

        host.send_json({"type": "host_skip"})
        assert recv_until(host, "player_command")["action"] == "load"
        wait_state(host, lambda st: len(st["queue"]) == 1)

        host.send_json({"type": "host_clear_user", "user_id": ana_id})
        wait_state(host, lambda st: st["queue"] == [])

        host.send_json({"type": "host_kick_user", "user_id": ana_id})
        wait_state(host, lambda st: st["users"] == [])
        recv_until(ana, "kicked")
        ana.send_json({"type": "add_song", "video_id": VID[5]})
        assert recv_until(ana, "error")["code"] == "not_registered"


def test_vaciar_cola(client: TestClient):
    with client.websocket_connect("/ws") as host, client.websocket_connect("/ws") as ana:
        join_host(host)
        join(ana, "cliente-ana-0001", "Ana")
        add_songs(ana, VID[:3])
        host.send_json({"type": "host_clear_queue"})
        wait_state(host, lambda st: st["queue"] == [])
        state = wait_state(ana, lambda st: st["queue"] == [])
        assert state["feed"][-1]["text"] == "El host vació la cola (2 canciones)"
        assert state["now_playing"] is not None  # la que suena sigue sonando


def test_mensajes_raros_no_rompen_la_conexion(client: TestClient):
    with client.websocket_connect("/ws") as ws:
        recv_until(ws, "state")
        ws.send_text("esto no es json")
        ws.send_text("[1, 2, 3]")
        ws.send_json({"type": "no-existe"})
        assert recv_until(ws, "error")["code"] == "unknown_type"


# ------------------------------------------------------------------ persistencia

def test_estado_sobrevive_al_reinicio(data_file: Path):
    client = make_client(data_file)
    with client.websocket_connect("/ws") as ws:
        join(ws, "cliente-ana-0001", "Ana")
        add_songs(ws, VID[:3])

    saved = json.loads(data_file.read_text(encoding="utf-8"))
    assert saved["now_playing"]["song"]["video_id"] == VID[0]

    client2 = make_client(data_file)  # "reinicio"
    with client2.websocket_connect("/ws") as ws:
        state = recv_until(ws, "state")
        assert state["now_playing"]["video_id"] == VID[0]
        assert [s["video_id"] for s in state["queue"]] == VID[1:3]
        # tras reiniciar, la canción queda en pausa: el host la carga sin arrancarla sola
        ws.send_json({"type": "host_hello", "token": TOKEN})
        cmd = recv_until(ws, "player_command")
        assert cmd["action"] == "load" and cmd["paused"] is True


def test_token_generado_se_guarda_y_se_reutiliza(tmp_path: Path):
    data_file = tmp_path / "state.json"
    app1 = create_app(Settings(data_file=data_file), yt=FakeYouTube())
    token = app1.state.hub.state.host_token
    assert len(token) >= 16
    app2 = create_app(Settings(data_file=data_file), yt=FakeYouTube())
    assert app2.state.hub.state.host_token == token


def test_state_json_corrupto_no_impide_arrancar(tmp_path: Path):
    data_file = tmp_path / "state.json"
    data_file.write_text("{esto no es json", encoding="utf-8")
    client = make_client(data_file)
    assert client.get("/").status_code == 200
    assert list(tmp_path.glob("state.corrupto-*.json"))


# ------------------------------------------------------------------ límites (Fase E)

def add_error(ws, video: str) -> dict:
    ws.send_json({"type": "add_song", "video_id": video})
    return recv_until(ws, "error")


def test_maximo_de_canciones_pendientes(client: TestClient):
    with client.websocket_connect("/ws") as ws:
        join(ws, "cliente-ana-0001", "Ana")
        state = add_songs(ws, VID[:6])  # la primera suena: quedan 5 esperando
        assert len(state["queue"]) == 5
        err = add_error(ws, VID[6])
        assert err["code"] == "limit_pending" and "5 canciones" in err["message"]
        ws.send_json({"type": "remove_song", "song_id": state["queue"][0]["song_id"]})
        wait_state(ws, lambda st: len(st["queue"]) == 4)
        add_songs(ws, [VID[6]])  # con lugar libre, entra


def test_duracion_maxima_directos_y_sin_duracion(client: TestClient):
    with client.websocket_connect("/ws") as ws:
        join(ws, "cliente-ana-0001", "Ana")
        err = add_error(ws, "largo000001")
        assert err["code"] == "too_long" and "10:01" in err["message"]
        assert add_error(ws, "envivo00001")["code"] == "live"
        assert add_error(ws, "sindur00001")["code"] == "no_duration"
        add_songs(ws, ["justo000001"])  # exactamente 10 min: se acepta


def test_limites_configurables(data_file: Path):
    client = make_client(data_file, max_pending_per_user=1, max_duration_sec=900)
    with client.websocket_connect("/ws") as ws:
        join(ws, "cliente-ana-0001", "Ana")
        add_songs(ws, ["largo000001", VID[0]])  # 601 s < 15 min; 1 sonando + 1 esperando
        assert add_error(ws, VID[1])["code"] == "limit_pending"


def test_sin_repetidos_en_la_cola(client: TestClient):
    with client.websocket_connect("/ws") as ana, client.websocket_connect("/ws") as beto:
        join(ana, "cliente-ana-0001", "Ana")
        join(beto, "cliente-beto-001", "Beto")
        add_songs(ana, VID[:2])
        err = add_error(beto, VID[0])
        assert err["code"] == "duplicate" and "sonando ahora" in err["message"]
        err = add_error(beto, VID[1])
        assert err["code"] == "duplicate" and "la pidió Ana" in err["message"]
        assert add_error(ana, VID[1])["message"] == "Esa canción ya está en tu lista."


def test_no_se_repite_lo_que_sono_hace_poco(client: TestClient):
    with client.websocket_connect("/ws") as host, client.websocket_connect("/ws") as ana:
        join_host(host)
        join(ana, "cliente-ana-0001", "Ana")
        add_songs(ana, VID[:1])
        cmd = recv_until(host, "player_command")
        host.send_json({"type": "player_ended", "song_id": cmd["song_id"]})
        wait_state(host, lambda st: st["now_playing"] is None)
        state = wait_state(ana, lambda st: st["now_playing"] is None)
        assert [r["video_id"] for r in state["recent"]] == [VID[0]]
        err = add_error(ana, VID[0])
        assert err["code"] == "recent" and "30 min" in err["message"]


def test_ventana_de_repetidos_en_cero_permite_repetir(data_file: Path):
    client = make_client(data_file, repeat_window_min=0)
    with client.websocket_connect("/ws") as host, client.websocket_connect("/ws") as ana:
        join_host(host)
        join(ana, "cliente-ana-0001", "Ana")
        add_songs(ana, VID[:1])
        cmd = recv_until(host, "player_command")
        host.send_json({"type": "player_ended", "song_id": cmd["song_id"]})
        wait_state(host, lambda st: st["now_playing"] is None)
        wait_state(ana, lambda st: st["now_playing"] is None)
        add_songs(ana, VID[:1])


def test_un_video_que_fallo_se_puede_volver_a_pedir(client: TestClient):
    with client.websocket_connect("/ws") as host, client.websocket_connect("/ws") as ana:
        join_host(host)
        join(ana, "cliente-ana-0001", "Ana")
        add_songs(ana, VID[:1])
        cmd = recv_until(host, "player_command")
        host.send_json({"type": "player_error", "song_id": cmd["song_id"], "code": 150})
        wait_state(host, lambda st: st["now_playing"] is None)
        state = wait_state(ana, lambda st: st["now_playing"] is None)
        assert state["recent"] == []
        add_songs(ana, VID[:1])


# ------------------------------------------------------------------ sin votación; nombre de la oficina (Fase H)

def test_ya_no_se_puede_votar_para_saltar(client: TestClient):
    """La votación se quitó (D-033): solo el host salta canciones."""
    with client.websocket_connect("/ws") as ana:
        join(ana, "cliente-ana-0001", "Ana")
        ana.send_json({"type": "vote_skip"})
        assert recv_until(ana, "error")["code"] == "unknown_type"
        ana.send_json({"type": "set_nick", "nick": "Anita"})
        state = wait_state(ana, lambda st: any(u["nick"] == "Anita" for u in st["users"]))
        assert "skip" not in state


def test_el_estado_lleva_el_nombre_de_la_oficina(data_file: Path):
    with make_client(data_file, office_name="Contabilidad") as client, client.websocket_connect("/ws") as ws:
        assert recv_until(ws, "state")["settings"]["name"] == "Contabilidad"


def test_sin_nombre_de_oficina(client: TestClient):
    with client.websocket_connect("/ws") as ws:
        assert recv_until(ws, "state")["settings"]["name"] == ""


# ------------------------------------------------------------------ rocola automática (Fase I, D-035)

MIX_SAME = [VideoInfo(f"mixsame000{i}", f"Canal - Otro tema {i}", 200, "Canal", "") for i in range(1, 4)]
MIX_OTHER = [VideoInfo(f"mixotro000{i}", f"Banda B - Parecida {i}", 200, "Banda B", "") for i in range(1, 4)]


def auto_client(data_file: Path) -> TestClient:
    client = make_client(data_file, auto_enabled=True)
    client.app.state.hub.yt.mix_result = MIX_SAME + MIX_OTHER
    return client


def next_load(host) -> dict:
    """Siguiente comando "load" del reproductor (ignora estados y otros mensajes)."""
    for _ in range(60):
        msg = host.receive_json()
        if msg["type"] == "player_command" and msg["action"] == "load":
            return msg
    raise AssertionError("No llegó ningún load")


def play_through(host, ana, videos: list[str]) -> dict:
    """Ana pide las canciones y el host las deja terminar una por una. Devuelve el último estado del host."""
    for v in videos:
        ana.send_json({"type": "add_song", "video_id": v})
        wait_state(ana, lambda st, v=v: v in all_videos(st))
    sid = None
    for _ in videos:
        sid = next_load(host)["song_id"]
        host.send_json({"type": "player_ended", "song_id": sid})
    return wait_state(host, lambda st: not st["now_playing"] or st["now_playing"]["song_id"] != sid)


def is_auto(st: dict) -> bool:
    return st["now_playing"] is not None and st["now_playing"]["auto"]


def wait_auto(host, state: dict | None = None) -> dict:
    """Estado con una canción de la rocola. Si ``state`` ya la tiene, no espera más."""
    return state if state is not None and is_auto(state) else wait_state(host, is_auto)


def test_mientras_aprende_no_pone_nada(data_file: Path):
    with auto_client(data_file) as client, client.websocket_connect("/ws") as host, \
            client.websocket_connect("/ws") as ana:
        join_host(host)
        join(ana, "cliente-ana-0001", "Ana")
        state = play_through(host, ana, VID[:2])
        assert state["now_playing"] is None
        assert state["auto"]["status"] == "learning" and state["auto"]["learned"] == 2
        assert client.app.state.hub.yt.mix_calls == []


def test_con_la_cola_vacia_la_rocola_elige_sola(data_file: Path):
    with auto_client(data_file) as client, client.websocket_connect("/ws") as host, \
            client.websocket_connect("/ws") as ana:
        join_host(host)
        join(ana, "cliente-ana-0001", "Ana")
        state = wait_auto(host, play_through(host, ana, VID[:3]))
        np = state["now_playing"]
        assert np["video_id"] in {v.video_id for v in MIX_SAME + MIX_OTHER} | set(VID[3:8])
        assert np["owner_nick"] == "la rocola" and np["reason"] == "Canal"
        assert any("La rocola puso" in e["text"] and e["kind"] == "auto" for e in state["feed"])
        assert state["auto"]["learned"] == 3 and state["auto"]["top"] == ["Canal"]
        # el reproductor recibió la canción
        assert client.app.state.hub.state.now_playing.song.video_id == np["video_id"]
        # al terminar, elige otra; la memoria no aprende de lo que pone la rocola
        host.send_json({"type": "player_ended", "song_id": np["song_id"]})
        state = wait_state(host, lambda st: st["now_playing"] and st["now_playing"]["auto"]
                           and st["now_playing"]["song_id"] != np["song_id"])
        assert state["now_playing"]["video_id"] != np["video_id"]
        assert state["auto"]["learned"] == 3


def test_si_alguien_pide_su_cancion_va_despues_sin_cortar(data_file: Path):
    with auto_client(data_file) as client, client.websocket_connect("/ws") as host, \
            client.websocket_connect("/ws") as ana:
        join_host(host)
        join(ana, "cliente-ana-0001", "Ana")
        auto_np = wait_auto(host, play_through(host, ana, VID[:3]))["now_playing"]
        ana.send_json({"type": "add_song", "video_id": VID[5]})
        state = wait_state(ana, lambda st: VID[5] in all_videos(st))
        assert state["now_playing"]["song_id"] == auto_np["song_id"]  # no se corta
        assert [s["video_id"] for s in state["queue"]] == [VID[5]]
        host.send_json({"type": "player_ended", "song_id": auto_np["song_id"]})
        state = wait_state(host, lambda st: st["now_playing"] and st["now_playing"]["video_id"] == VID[5])
        assert state["now_playing"]["auto"] is False and state["auto"]["learned"] == 4


def test_si_el_host_salta_una_automatica_no_vuelve(data_file: Path):
    with auto_client(data_file) as client, client.websocket_connect("/ws") as host, \
            client.websocket_connect("/ws") as ana:
        join_host(host)
        join(ana, "cliente-ana-0001", "Ana")
        np = wait_auto(host, play_through(host, ana, VID[:3]))["now_playing"]
        host.send_json({"type": "host_skip"})
        wait_state(host, lambda st: st["now_playing"] and st["now_playing"]["song_id"] != np["song_id"])
        mem = client.app.state.hub.state.memory
        assert np["video_id"] in mem.banned and len(mem.skips) == 1


def test_apagar_y_encender_la_rocola_automatica(data_file: Path):
    with auto_client(data_file) as client, client.websocket_connect("/ws") as host, \
            client.websocket_connect("/ws") as ana:
        join_host(host)
        join(ana, "cliente-ana-0001", "Ana")
        host.send_json({"type": "host_set_auto", "on": False})
        wait_state(host, lambda st: st["auto"]["enabled"] is False)
        state = play_through(host, ana, VID[:3])
        assert state["now_playing"] is None and state["auto"]["status"] == "off"
        host.send_json({"type": "host_set_auto", "on": True})
        state = wait_auto(host)
        assert any("activó la rocola automática" in e["text"] for e in state["feed"])


def test_se_detiene_tras_horas_sin_pedidos_y_el_host_la_reactiva(data_file: Path):
    with auto_client(data_file) as client, client.websocket_connect("/ws") as host, \
            client.websocket_connect("/ws") as ana:
        join_host(host)
        join(ana, "cliente-ana-0001", "Ana")
        hub = client.app.state.hub
        hub.settings = Settings(**{**hub.settings.__dict__, "auto_enabled": True})
        host.send_json({"type": "host_set_auto", "on": False})
        wait_state(host, lambda st: st["auto"]["enabled"] is False)
        play_through(host, ana, VID[:3])
        hub.state.memory.last_activity -= 4 * 3600  # nadie pidió nada en 4 h
        host.send_json({"type": "host_set_per_turn", "n": 2})  # cualquier cosa que mande el estado
        state = wait_state(host, lambda st: st["settings"]["per_turn"] == 2)
        assert state["auto"]["enabled"] is False
        hub.state.memory.enabled = True
        host.send_json({"type": "host_set_per_turn", "n": 1})
        state = wait_state(host, lambda st: st["settings"]["per_turn"] == 1)
        assert state["auto"]["status"] == "paused" and state["now_playing"] is None
        host.send_json({"type": "host_auto_now"})
        state = wait_auto(host)
        assert state["auto"]["status"] == "ready"


def test_que_elija_ahora_avisa_si_no_puede(data_file: Path):
    with auto_client(data_file) as client, client.websocket_connect("/ws") as host:
        join_host(host)
        host.send_json({"type": "host_auto_now"})
        err = recv_until(host, "error")
        assert err["code"] == "auto_learning" and "faltan 3 canciones" in err["message"]


def test_si_fallan_varias_seguidas_se_detiene(data_file: Path):
    with auto_client(data_file) as client, client.websocket_connect("/ws") as host, \
            client.websocket_connect("/ws") as ana:
        join_host(host)
        join(ana, "cliente-ana-0001", "Ana")
        state = play_through(host, ana, VID[:3])
        for i in range(3):
            np = wait_auto(host, state)["now_playing"]
            host.send_json({"type": "player_error", "song_id": np["song_id"], "code": 150})
            state = wait_state(host, lambda st, sid=np["song_id"]: not st["now_playing"]
                               or st["now_playing"]["song_id"] != sid)
        assert state["now_playing"] is None and state["auto"]["status"] == "failing"
        assert len(client.app.state.hub.state.memory.banned) == 3
        assert any("se detuvo" in e["text"] for e in state["feed"])
        # vuelve cuando alguien pide una
        ana.send_json({"type": "add_song", "video_id": VID[6]})
        state = wait_state(ana, lambda st: st["auto"]["status"] == "ready")


def test_borrar_la_memoria_desde_el_host(data_file: Path):
    with auto_client(data_file) as client, client.websocket_connect("/ws") as host, \
            client.websocket_connect("/ws") as ana:
        join_host(host)
        join(ana, "cliente-ana-0001", "Ana")
        host.send_json({"type": "host_set_auto", "on": False})
        play_through(host, ana, VID[:3])
        host.send_json({"type": "host_clear_memory"})
        state = wait_state(host, lambda st: st["auto"]["learned"] == 0)
        assert state["auto"]["top"] == [] and any("borró la memoria" in e["text"] for e in state["feed"])


def test_solo_el_host_maneja_la_rocola_automatica(data_file: Path):
    with auto_client(data_file) as client, client.websocket_connect("/ws") as ana:
        join(ana, "cliente-ana-0001", "Ana")
        for kind in ("host_set_auto", "host_auto_now", "host_clear_memory"):
            ana.send_json({"type": kind, "on": False})
            assert recv_until(ana, "error")["code"] == "forbidden"


def test_la_memoria_sobrevive_un_reinicio(data_file: Path):
    with auto_client(data_file) as client, client.websocket_connect("/ws") as host, \
            client.websocket_connect("/ws") as ana:
        join_host(host)
        join(ana, "cliente-ana-0001", "Ana")
        host.send_json({"type": "host_set_auto", "on": False})
        play_through(host, ana, VID[:3])
    with auto_client(data_file) as client, client.websocket_connect("/ws") as ws:
        state = recv_until(ws, "state")
        assert state["auto"]["learned"] == 3 and state["auto"]["enabled"] is False
