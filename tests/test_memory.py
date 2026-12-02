"""Memoria musical y elección de la rocola automática (Fase I, D-035). Sin red."""

from __future__ import annotations

import random
from collections import Counter

import pytest

from app.memory import (MAX_SAME_SEED_IN_A_ROW, MIN_LEARNED, Memory, Seed, artist_key, artist_of,
                        clean_channel)
from app.youtube import VideoInfo

NOW = 1_800_000_000.0
DAY = 86400


@pytest.mark.parametrize("title, channel, expected", [
    ("Coldplay - Yellow (Official Video)", "Coldplay", "Coldplay"),
    ("Yellow", "ColdplayVEVO", "Coldplay"),
    ("Shape of You", "Ed Sheeran - Topic", "Ed Sheeran"),
    ("Coldplay - Yellow (Lyrics)", "Dan Music", "Coldplay"),
    ("@coldplay - Yellow (Lyrics)", "Dan Music", "coldplay"),
    ("Bad Bunny ft. Drake - Mía (Letra)", "Letras Latinas", "Bad Bunny"),
    ("Soda Stereo – De Música Ligera", "Fan de Soda", "Soda Stereo"),
    ("Oasis - Wonderwall (Official Video)", "Oasis", "Oasis"),
    ("Canción sin guion", "Shakira Official Music", "Shakira"),
    ("La Bachata", "Manuel Turizo", "Manuel Turizo"),
])
def test_artista_de_un_video(title, channel, expected):
    assert artist_of(title, channel) == expected


def test_clave_de_artista():
    assert artist_key("Beyoncé") == artist_key("beyonce")
    assert artist_key("The Beatles") == artist_key("Beatles")
    assert artist_key("AC/DC") == "acdc"
    assert clean_channel("@SodaStereoVEVO") == "SodaStereo"


def info(vid: str, title: str, channel: str, duration: int | None = 200, live: bool = False) -> VideoInfo:
    return VideoInfo(video_id=vid, title=title, duration=duration, channel=channel, thumbnail="", is_live=live)


def memory_with(*plays: tuple[str, str, float]) -> Memory:
    """plays: (video_id, artista, hace_cuantos_dias)."""
    mem = Memory()
    for vid, artist, days in plays:
        mem.learn(vid, f"{artist} - Tema {vid}", artist, now=NOW - days * DAY)
    return mem


# ------------------------------------------------------------------ aprender

def test_aprende_y_esta_lista_con_tres():
    mem = memory_with(("a1", "Coldplay", 0), ("a2", "Coldplay", 0))
    assert mem.learned == 2 and not mem.ready
    mem.learn("b1", "Oasis - Wonderwall", "Oasis", now=NOW)
    assert mem.learned == MIN_LEARNED and mem.ready
    assert mem.plays[-1]["artist"] == "Oasis"


def test_pesan_mas_los_mas_pedidos_y_los_recientes():
    mem = memory_with(("a1", "Coldplay", 0), ("a2", "Coldplay", 0), ("b1", "Oasis", 0),
                      ("c1", "Keane", 30))
    w = mem.artist_weights(NOW)
    assert w["coldplay"][1] == pytest.approx(2.0)
    assert w["oasis"][1] == pytest.approx(1.0)
    assert w["keane"][1] == pytest.approx(0.5 ** (30 / 14))
    assert mem.top_artists(2, NOW) == ["Coldplay", "Oasis"]


def test_saltar_una_automatica_baja_al_artista_y_no_vuelve():
    mem = memory_with(("a1", "Coldplay", 0), ("b1", "Oasis", 0))
    mem.penalize("x1", "Coldplay", now=NOW)
    w = mem.artist_weights(NOW)
    assert w["coldplay"][1] == pytest.approx(0.5) and w["oasis"][1] == pytest.approx(1.0)
    assert "x1" in mem.banned


def test_la_semilla_sale_mas_del_artista_mas_escuchado():
    mem = memory_with(*[(f"a{i}", "Coldplay", 0) for i in range(6)], ("b1", "Oasis", 0), ("c1", "Keane", 0))
    rng = random.Random(7)
    counts = Counter(mem.pick_seed(rng, NOW).artist for _ in range(2000))
    assert counts["Coldplay"] > counts["Oasis"] * 4
    assert counts["Oasis"] > 0 and counts["Keane"] > 0


def test_no_queda_pegada_a_un_solo_artista():
    mem = memory_with(*[(f"a{i}", "Coldplay", 0) for i in range(50)], ("b1", "Oasis", 0))
    rng = random.Random(1)
    seeds = []
    for _ in range(30):
        seed = mem.pick_seed(rng, NOW)
        mem.chose(seed)
        seeds.append(seed.key)
    runs = max(len(list(g)) for _, g in __import__("itertools").groupby(seeds))
    assert runs <= MAX_SAME_SEED_IN_A_ROW


def test_con_un_solo_artista_sigue_eligiendolo():
    mem = memory_with(("a1", "Coldplay", 0), ("a2", "Coldplay", 0), ("a3", "Coldplay", 0))
    rng = random.Random(1)
    for _ in range(5):
        seed = mem.pick_seed(rng, NOW)
        mem.chose(seed)
        assert seed.key == "coldplay" and seed.video_id in {"a1", "a2", "a3"}


# ------------------------------------------------------------------ elegir

SEED = Seed(artist="Coldplay", key="coldplay", video_id="a1")
MIX = [
    info("a1", "Coldplay - Yellow", "Coldplay"),
    info("m1", "Coldplay - The Scientist", "Coldplay"),
    info("m2", "Keane - Somewhere Only We Know", "Keane"),
    info("m3", "Coldplay - Fix You", "Coldplay"),
    info("m4", "Oasis - Wonderwall", "Oasis"),
    info("m5", "Coldplay - Live in Buenos Aires (concierto)", "Coldplay", duration=7200),
    info("m6", "Coldplay radio 24/7", "Coldplay", duration=None, live=True),
]


def test_elige_del_mismo_artista_o_de_uno_parecido():
    mem = Memory()
    rng = random.Random(3)
    same = {mem.choose(MIX, SEED, True, rng, {"a1"}, 600).info.video_id for _ in range(100)}
    other = {mem.choose(MIX, SEED, False, rng, {"a1"}, 600).info.video_id for _ in range(100)}
    assert same == {"m1", "m3"}
    assert other == {"m2", "m4"}
    pick = mem.choose(MIX, SEED, True, rng, {"a1"}, 600)
    assert pick.same_artist and pick.reason == "Coldplay" and pick.artist == "Coldplay"


def test_si_no_hay_del_tipo_pedido_usa_el_otro():
    mem = Memory()
    rng = random.Random(3)
    pick = mem.choose(MIX, SEED, True, rng, {"a1", "m1", "m3"}, 600)
    assert pick.info.video_id in {"m2", "m4"} and not pick.same_artist
    pick = mem.choose(MIX, SEED, False, rng, {"m2", "m4"}, 600)
    assert pick.info.video_id in {"a1", "m1", "m3"} and pick.same_artist


def test_nunca_elige_excluidas_vetadas_largas_ni_en_vivo():
    mem = Memory()
    mem.ban("m1")
    rng = random.Random(3)
    allowed = {"m3", "m2", "m4"}
    for _ in range(100):
        for want in (True, False):
            assert mem.choose(MIX, SEED, want, rng, {"a1"}, 600).info.video_id in allowed
    assert mem.choose(MIX, SEED, True, rng, {"a1", "m2", "m3", "m4"}, 600) is None
    assert mem.choose([], SEED, True, rng, set(), 600) is None


# ------------------------------------------------------------------ guardar

def test_se_guarda_y_se_lee():
    mem = memory_with(("a1", "Coldplay", 0), ("b1", "Oasis", 1))
    mem.enabled = False
    mem.penalize("x1", "Oasis", now=NOW)
    mem.touch(NOW)
    again = Memory.from_dict(mem.to_dict())
    assert again.to_dict() == mem.to_dict()


def test_lee_datos_viejos_o_rotos_sin_fallar():
    assert Memory.from_dict(None, default_enabled=False).enabled is False
    mem = Memory.from_dict({"plays": [None, {"x": 1}, {"video_id": "a1", "title": "t", "channel": "c",
                                                       "artist": "c", "played_at": NOW}],
                            "banned": ["v1", 3], "last_activity": "ayer"})
    assert mem.learned == 1 and mem.banned == ["v1"] and mem.last_activity == 0.0


def test_borrar_la_memoria():
    mem = memory_with(("a1", "Coldplay", 0), ("a2", "Coldplay", 0), ("a3", "Coldplay", 0))
    mem.ban("x")
    mem.clear()
    assert mem.learned == 0 and not mem.ready and mem.banned == [] and mem.enabled
