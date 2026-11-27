"""Tests del algoritmo de cola justa (app/queue_logic.py)."""

import json

import pytest

from app import queue_logic as ql
from app.queue_logic import QueueState, Song


# --------------------------------------------------------------------------- helpers

def make_song(song_id: str) -> Song:
    """``"A1"`` → canción "A1" del usuario "A"."""
    owner = song_id.rstrip("0123456789")
    return Song(song_id=song_id, video_id=f"vid-{song_id}", title=f"Canción {song_id}",
                duration=180, owner_id=owner)


def setup(users: dict[str, int], per_turn: int = 1) -> QueueState:
    """``{"A": 2, "B": 1}`` → A con A1, A2 y B con B1, registrados en ese orden."""
    state = QueueState(per_turn=per_turn)
    for uid, count in users.items():
        ql.add_user(state, uid, f"nick-{uid}")
        for i in range(1, count + 1):
            ql.add_song(state, make_song(f"{uid}{i}"))
    return state


def add(state: QueueState, *song_ids: str) -> None:
    for sid in song_ids:
        owner = sid.rstrip("0123456789")
        if owner not in state.users:
            ql.add_user(state, owner, f"nick-{owner}")
        ql.add_song(state, make_song(sid))


def play(state: QueueState, n: int | None = None) -> list[str]:
    """Reproduce n canciones (o todas) y devuelve sus ids."""
    out = []
    while n is None or len(out) < n:
        song = ql.next_song(state)
        if song is None:
            break
        out.append(song.song_id)
    return out


def projected(state: QueueState) -> list[str]:
    return [s.song_id for s in ql.project_queue(state)]


# --------------------------------------------------------------------------- alternancia básica

def test_alternancia_basica():
    state = setup({"A": 3, "B": 3, "C": 3})
    assert play(state) == ["A1", "B1", "C1", "A2", "B2", "C2", "A3", "B3", "C3"]


def test_listas_desiguales_el_que_tiene_mas_sigue_solo_al_final():
    state = setup({"A": 3, "B": 1})
    assert play(state) == ["A1", "B1", "A2", "A3"]


def test_un_solo_usuario_suena_seguido():
    state = setup({"A": 3})
    assert play(state) == ["A1", "A2", "A3"]


def test_cola_vacia_devuelve_none():
    state = setup({"A": 0})
    assert ql.next_song(state) is None
    assert projected(state) == []


# --------------------------------------------------------------------------- usuario que llega tarde

def test_usuario_que_llega_tarde_entra_en_el_siguiente_turno():
    state = setup({"A": 3, "B": 3})
    assert play(state, 3) == ["A1", "B1", "A2"]
    add(state, "C1", "C2")  # C llega tarde
    # C nunca sonó → va primero; no espera a que se vacíen las listas de A y B
    assert play(state) == ["C1", "B2", "A3", "C2", "B3"]


def test_usuario_registrado_antes_pero_sin_canciones_tiene_prioridad_al_agregar():
    state = setup({"A": 3, "B": 3, "C": 0})
    assert play(state, 2) == ["A1", "B1"]
    add(state, "C1")
    assert projected(state) == ["C1", "A2", "B2", "A3", "B3"]


def test_dos_usuarios_tardios_respetan_su_orden_de_llegada():
    state = setup({"A": 2})
    assert play(state, 1) == ["A1"]
    add(state, "C1")
    add(state, "B1")  # B se registra después de C
    assert play(state) == ["C1", "B1", "A2"]


# --------------------------------------------------------------------------- N = 2

def test_n2_toma_dos_canciones_por_turno():
    state = setup({"A": 3, "B": 3}, per_turn=2)
    assert play(state) == ["A1", "A2", "B1", "B2", "A3", "B3"]


def test_n2_con_tres_usuarios_y_listas_impares():
    state = setup({"A": 3, "B": 1, "C": 2}, per_turn=2)
    assert play(state) == ["A1", "A2", "B1", "C1", "C2", "A3"]


def test_n2_usuario_tardio_entra_despues_del_turno_en_curso():
    state = setup({"A": 4, "B": 4}, per_turn=2)
    assert play(state, 3) == ["A1", "A2", "B1"]
    add(state, "C1", "C2", "C3")
    # el turno de B termina (B2) y después entra C, antes de que A vuelva a sonar
    assert play(state) == ["B2", "C1", "C2", "A3", "A4", "B3", "B4", "C3"]


def test_cambio_de_n_se_aplica_desde_el_proximo_turno():
    state = setup({"A": 3, "B": 3}, per_turn=1)
    assert play(state, 1) == ["A1"]
    ql.set_per_turn(state, 2)
    assert play(state) == ["B1", "B2", "A2", "A3", "B3"]


def test_bajar_n_a_mitad_de_turno_respeta_el_turno_en_curso():
    state = setup({"A": 3, "B": 3}, per_turn=2)
    assert play(state, 1) == ["A1"]
    ql.set_per_turn(state, 1)
    assert play(state) == ["A2", "B1", "A3", "B2", "B3"]


def test_per_turn_invalido():
    with pytest.raises(ValueError):
        ql.set_per_turn(QueueState(), 0)


# --------------------------------------------------------------------------- usuario sin canciones se salta

def test_usuario_sin_canciones_se_salta():
    state = setup({"A": 2, "B": 0, "C": 2})
    assert play(state) == ["A1", "C1", "A2", "C2"]


def test_usuario_que_se_queda_sin_canciones_y_vuelve_a_agregar():
    state = setup({"A": 1, "B": 3})
    assert play(state, 2) == ["A1", "B1"]
    add(state, "A2")
    # A sonó hace más tiempo que B → A2 va antes que B2
    assert play(state) == ["A2", "B2", "B3"]


# --------------------------------------------------------------------------- eliminar a mitad de turno

def test_eliminar_la_segunda_cancion_del_turno_pasa_al_siguiente_usuario():
    state = setup({"A": 2, "B": 2}, per_turn=2)
    assert play(state, 1) == ["A1"]
    assert ql.remove_song(state, "A2").song_id == "A2"
    assert play(state) == ["B1", "B2"]


def test_eliminar_a_mitad_de_turno_con_mas_canciones_continua_el_turno():
    state = setup({"A": 3, "B": 2}, per_turn=2)
    assert play(state, 1) == ["A1"]
    ql.remove_song(state, "A2")
    assert play(state) == ["A3", "B1", "B2"]


def test_eliminar_cancion_de_otro_usuario_no_afecta_el_turno():
    state = setup({"A": 3, "B": 2, "C": 1}, per_turn=2)
    assert play(state, 1) == ["A1"]
    ql.remove_song(state, "B1")
    # el turno de A sigue (A2); B, con una sola canción, va antes que C por orden de llegada
    assert play(state) == ["A2", "B2", "C1", "A3"]


def test_eliminar_cancion_inexistente_devuelve_none():
    state = setup({"A": 1})
    assert ql.remove_song(state, "Z9") is None


def test_agregar_a_mitad_de_turno_con_espacio_entra_en_el_turno():
    state = setup({"A": 1, "B": 1}, per_turn=2)
    assert play(state, 1) == ["A1"]
    add(state, "A2")
    assert play(state) == ["A2", "B1"]


def test_agregar_con_el_turno_completo_espera_su_proximo_turno():
    state = setup({"A": 1, "B": 1}, per_turn=1)
    assert play(state, 1) == ["A1"]
    add(state, "A2")
    assert play(state) == ["B1", "A2"]


def test_expulsar_al_usuario_del_turno_pasa_al_siguiente():
    state = setup({"A": 2, "B": 1}, per_turn=2)
    assert play(state, 1) == ["A1"]
    ql.remove_user(state, "A")
    assert play(state) == ["B1"]


def test_cola_vacia_termina_el_turno():
    state = setup({"A": 1}, per_turn=2)
    assert play(state) == ["A1"]
    assert state.turn_user_id is None
    add(state, "A2", "B1")
    # el turno de A no se retoma: B nunca sonó y tiene prioridad
    assert play(state) == ["B1", "A2"]


# --------------------------------------------------------------------------- proyección

def test_proyeccion_coincide_con_lo_que_suena_y_no_modifica_el_estado():
    state = setup({"A": 3, "B": 1, "C": 4, "D": 2}, per_turn=2)
    play(state, 3)
    add(state, "E1", "E2")
    before = json.dumps(ql.state_to_dict(state), sort_keys=True)
    expected = projected(state)
    assert json.dumps(ql.state_to_dict(state), sort_keys=True) == before
    assert play(state) == expected


def test_songs_until_turn():
    state = setup({"A": 2, "B": 2, "C": 0})
    assert ql.songs_until_turn(state, "A") == 0
    assert ql.songs_until_turn(state, "B") == 1
    assert ql.songs_until_turn(state, "C") is None
    assert ql.songs_until_turn(state, "nadie") is None


# --------------------------------------------------------------------------- operaciones de lista

def test_reordenar_lista_propia_cambia_el_orden():
    state = setup({"A": 3, "B": 1})
    ql.reorder_songs(state, "A", ["A3", "A1", "A2"])
    assert play(state) == ["A3", "B1", "A1", "A2"]


@pytest.mark.parametrize("bad", [["A1", "A2"], ["A1", "A2", "B1"], ["A1", "A1", "A2"]])
def test_reordenar_con_ids_invalidos_falla(bad):
    state = setup({"A": 3, "B": 1})
    with pytest.raises(ValueError):
        ql.reorder_songs(state, "A", bad)


def test_cambiar_nick_conserva_orden_de_llegada_y_canciones():
    state = setup({"A": 1, "B": 1})
    ql.add_user(state, "A", "nuevo-nick")
    assert state.users["A"].nick == "nuevo-nick"
    assert state.users["A"].joined_seq == 1
    assert play(state) == ["A1", "B1"]


def test_agregar_cancion_de_usuario_desconocido_falla():
    with pytest.raises(KeyError):
        ql.add_song(QueueState(), make_song("Z1"))


def test_limpiar_usuario_y_vaciar_cola():
    state = setup({"A": 2, "B": 2})
    assert [s.song_id for s in ql.clear_user_songs(state, "A")] == ["A1", "A2"]
    assert play(state, 1) == ["B1"]
    assert ql.clear_all_songs(state) == 1
    assert ql.next_song(state) is None


# --------------------------------------------------------------------------- serialización

def test_serializacion_ida_y_vuelta_por_json():
    state = setup({"A": 2, "B": 3}, per_turn=2)
    play(state, 1)
    restored = ql.state_from_dict(json.loads(json.dumps(ql.state_to_dict(state))))
    assert restored == state
    assert play(restored) == play(state)
