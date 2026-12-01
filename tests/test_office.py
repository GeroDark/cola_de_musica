"""Nombre de la oficina (Fase H, D-034): limpieza, guardado en .env y pregunta del primer arranque."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest

import run
from app import config
from app.config import Settings, clean_office_name, save_env_value


@pytest.mark.parametrize("raw, expected", [
    ("Contabilidad", "Contabilidad"),
    ("   Diseño   y  Marketing  ", "Diseño y Marketing"),
    ('Piso "3" \\ #A', "Piso 3 A"),
    ("Ventas\tNorte\n", "Ventas Norte"),
    ("", ""),
    ("x" * 50, "x" * config.OFFICE_NAME_MAX),
])
def test_limpia_el_nombre(raw: str, expected: str):
    assert clean_office_name(raw) == expected


def test_guarda_en_un_env_nuevo(tmp_path: Path):
    env = tmp_path / ".env"
    save_env_value(env, "NOMBRE_OFICINA", "Diseño")
    lines = env.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("#")
    assert lines[-1] == 'NOMBRE_OFICINA="Diseño"'


def test_reemplaza_la_linea_y_respeta_lo_demas(tmp_path: Path):
    env = tmp_path / ".env"
    env.write_text('﻿PORT=8001\n# comentario\nNOMBRE_OFICINA=""\nHOST_VENTANA=0\n', encoding="utf-8")
    save_env_value(env, "NOMBRE_OFICINA", "Ventas")
    assert env.read_text(encoding="utf-8") == 'PORT=8001\n# comentario\nNOMBRE_OFICINA="Ventas"\nHOST_VENTANA=0\n'


def test_agrega_la_linea_si_no_estaba(tmp_path: Path):
    env = tmp_path / ".env"
    env.write_text("PORT=8001\n# NOMBRE_OFICINA=comentado no cuenta\n", encoding="utf-8")
    save_env_value(env, "NOMBRE_OFICINA", "Ventas")
    assert env.read_text(encoding="utf-8").splitlines()[-1] == 'NOMBRE_OFICINA="Ventas"'


@pytest.mark.parametrize("content, expected", [
    (None, None),                                  # sin .env: todavía no se preguntó
    ('NOMBRE_OFICINA=""\n', ""),                   # se eligió no ponerle nombre
    ('NOMBRE_OFICINA="Diseño y Marketing"\n', "Diseño y Marketing"),
])
def test_lee_el_nombre_del_env(tmp_path: Path, monkeypatch, content, expected):
    monkeypatch.delenv("NOMBRE_OFICINA", raising=False)
    env = tmp_path / ".env"
    if content is not None:
        env.write_text(content, encoding="utf-8")
    monkeypatch.setattr(config, "ENV_FILE", env)
    assert config.load_settings().office_name == expected
    monkeypatch.delenv("NOMBRE_OFICINA", raising=False)  # load_dotenv lo dejó en el entorno


def test_pregunta_el_nombre(capsys):
    assert run.ask_office_name(read=lambda prompt: "  Contabilidad ") == "Contabilidad"
    assert "¿Cómo se llama esta oficina?" in capsys.readouterr().out


def test_si_nadie_responde_arranca_igual():
    never = threading.Event()
    assert run.ask_office_name(read=lambda prompt: never.wait(), timeout=0.3) is None


def test_ventana_cerrada_o_sin_consola():
    def eof(prompt):
        raise EOFError
    assert run.ask_office_name(read=eof, timeout=2) is None


class _Tty:
    def isatty(self) -> bool:
        return True


def test_primer_arranque_guarda_el_nombre(tmp_path: Path, monkeypatch):
    env = tmp_path / ".env"
    monkeypatch.setattr(run, "ENV_FILE", env)
    monkeypatch.setattr(run.sys, "stdin", _Tty())
    monkeypatch.setattr(run, "ask_office_name", lambda: "Piso 3")
    settings = run.office_name_first_run(Settings())
    assert settings.office_name == "Piso 3"
    assert 'NOMBRE_OFICINA="Piso 3"' in env.read_text(encoding="utf-8")


def test_no_pregunta_si_ya_hay_nombre_o_no_hay_consola(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(run, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setattr(run, "ask_office_name", lambda: pytest.fail("no debía preguntar"))
    monkeypatch.setattr(run.sys, "stdin", _Tty())
    assert run.office_name_first_run(Settings(office_name="")).office_name == ""
    monkeypatch.setattr(run.sys, "stdin", None)
    assert run.office_name_first_run(Settings()).office_name is None
    assert not (tmp_path / ".env").exists()
