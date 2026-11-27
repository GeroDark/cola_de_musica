"""Algoritmo de cola justa por turnos.

Funciones puras sobre ``QueueState``: no usan red, archivos ni reloj.
Reglas (ver DECISIONES.md D-002, D-003, D-014 y D-015):

* Cada usuario tiene su propia lista ordenada de canciones pendientes.
* Un *turno* toma hasta N canciones seguidas del mismo usuario (N = ``per_turn``).
* Cuando termina un turno, el siguiente es para el usuario con canciones
  pendientes que lleva más tiempo sin sonar. Los que nunca sonaron van primero,
  por orden de llegada.
* Si el dueño del turno se queda sin canciones, el turno pasa al siguiente.
  Si agrega una y todavía le queda espacio, esa canción entra en su turno.
* Un cambio de ``per_turn`` se aplica desde el próximo turno.
* Si la cola queda vacía, el turno en curso termina.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
from typing import Any


@dataclass
class Song:
    song_id: str
    video_id: str
    title: str
    duration: int  # segundos
    owner_id: str
    channel: str = ""
    thumbnail: str = ""
    added_at: float = 0.0


@dataclass
class User:
    client_id: str
    nick: str
    joined_seq: int
    last_played_seq: int | None = None
    songs: list[Song] = field(default_factory=list)


@dataclass
class QueueState:
    users: dict[str, User] = field(default_factory=dict)
    per_turn: int = 1
    # Turno en curso
    turn_user_id: str | None = None
    turn_count: int = 0  # canciones ya tomadas en este turno
    turn_limit: int = 0  # el valor de per_turn al empezar el turno
    # Contadores que reemplazan al reloj (para que los tests sean deterministas)
    play_seq: int = 0
    join_seq: int = 0

    def clone(self) -> QueueState:
        """Copia en la que se puede simular sin tocar el original (las Song se comparten)."""
        users = {cid: replace(u, songs=list(u.songs)) for cid, u in self.users.items()}
        return replace(self, users=users)


# --------------------------------------------------------------------------- usuarios

def add_user(state: QueueState, client_id: str, nick: str) -> User:
    """Registra un usuario nuevo o actualiza el nick de uno existente (conserva su orden de llegada)."""
    user = state.users.get(client_id)
    if user is not None:
        user.nick = nick
        return user
    state.join_seq += 1
    user = User(client_id=client_id, nick=nick, joined_seq=state.join_seq)
    state.users[client_id] = user
    return user


def remove_user(state: QueueState, client_id: str) -> User | None:
    """Elimina al usuario y sus canciones. Si estaba en su turno, el turno termina."""
    user = state.users.pop(client_id, None)
    if state.turn_user_id == client_id:
        _end_turn(state)
    return user


def clear_user_songs(state: QueueState, client_id: str) -> list[Song]:
    """Vacía la lista de un usuario y devuelve las canciones quitadas."""
    user = state.users.get(client_id)
    if user is None:
        return []
    removed, user.songs = user.songs, []
    return removed


def clear_all_songs(state: QueueState) -> int:
    """Vacía todas las listas. Devuelve cuántas canciones se quitaron."""
    total = 0
    for user in state.users.values():
        total += len(user.songs)
        user.songs = []
    return total


# --------------------------------------------------------------------------- canciones

def add_song(state: QueueState, song: Song) -> None:
    """Agrega la canción al final de la lista de su dueño. Los límites se validan fuera de aquí."""
    user = state.users.get(song.owner_id)
    if user is None:
        raise KeyError(f"Usuario desconocido: {song.owner_id}")
    user.songs.append(song)


def find_song(state: QueueState, song_id: str) -> Song | None:
    for user in state.users.values():
        for song in user.songs:
            if song.song_id == song_id:
                return song
    return None


def remove_song(state: QueueState, song_id: str) -> Song | None:
    """Quita una canción pendiente de cualquier usuario. Devuelve la canción o None si no existe."""
    for user in state.users.values():
        for i, song in enumerate(user.songs):
            if song.song_id == song_id:
                return user.songs.pop(i)
    return None


def reorder_songs(state: QueueState, client_id: str, song_ids: list[str]) -> None:
    """Reordena la lista de un usuario. ``song_ids`` debe contener exactamente sus mismas canciones."""
    user = state.users.get(client_id)
    if user is None:
        raise KeyError(f"Usuario desconocido: {client_id}")
    by_id = {s.song_id: s for s in user.songs}
    if len(song_ids) != len(by_id) or set(song_ids) != set(by_id):
        raise ValueError("La nueva lista no coincide con las canciones del usuario")
    user.songs = [by_id[sid] for sid in song_ids]


def pending_count(state: QueueState, client_id: str) -> int:
    user = state.users.get(client_id)
    return len(user.songs) if user else 0


def set_per_turn(state: QueueState, n: int) -> None:
    """Cambia las canciones por turno. Se aplica desde el próximo turno."""
    if n < 1:
        raise ValueError("per_turn debe ser al menos 1")
    state.per_turn = n


# --------------------------------------------------------------------------- algoritmo

def _end_turn(state: QueueState) -> None:
    state.turn_user_id = None
    state.turn_count = 0
    state.turn_limit = 0


def _priority(user: User) -> tuple[int, int]:
    """Menor = sale antes. Primero los que nunca sonaron (por llegada), después el que sonó hace más tiempo."""
    if user.last_played_seq is None:
        return (0, user.joined_seq)
    return (1, user.last_played_seq)


def _pick_owner(state: QueueState) -> tuple[User | None, bool]:
    """Devuelve (usuario que suena ahora, si continúa el turno en curso)."""
    if state.turn_user_id is not None:
        current = state.users.get(state.turn_user_id)
        if current is not None and current.songs and state.turn_count < state.turn_limit:
            return current, True
    candidates = [u for u in state.users.values() if u.songs]
    if not candidates:
        return None, False
    return min(candidates, key=_priority), False


def next_song(state: QueueState) -> Song | None:
    """Saca la siguiente canción que debe sonar y actualiza el turno. Devuelve None si la cola está vacía."""
    owner, continues = _pick_owner(state)
    if owner is None:
        _end_turn(state)
        return None
    if continues:
        state.turn_count += 1
    else:
        state.turn_user_id = owner.client_id
        state.turn_count = 1
        state.turn_limit = state.per_turn
    song = owner.songs.pop(0)
    state.play_seq += 1
    owner.last_played_seq = state.play_seq
    return song


def project_queue(state: QueueState) -> list[Song]:
    """Orden completo en que sonarán las canciones pendientes. No modifica ``state``."""
    sim = state.clone()
    order: list[Song] = []
    while (song := next_song(sim)) is not None:
        order.append(song)
    return order


def songs_until_turn(state: QueueState, client_id: str) -> int | None:
    """Cuántas canciones suenan antes de la primera del usuario. None si no tiene canciones pendientes."""
    for i, song in enumerate(project_queue(state)):
        if song.owner_id == client_id:
            return i
    return None


# --------------------------------------------------------------------------- serialización

def state_to_dict(state: QueueState) -> dict[str, Any]:
    return asdict(state)


def state_from_dict(data: dict[str, Any]) -> QueueState:
    users = {
        cid: User(**{**u, "songs": [Song(**s) for s in u.get("songs", [])]})
        for cid, u in data.get("users", {}).items()
    }
    return QueueState(**{**data, "users": users})
