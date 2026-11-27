"""Tests del parseo de links de YouTube (sin red)."""

import pytest

from app.youtube import _info_from_entry, parse_video_id

ID = "dQw4w9WgXcQ"


@pytest.mark.parametrize("text", [
    f"https://www.youtube.com/watch?v={ID}",
    f"https://youtube.com/watch?v={ID}&list=RDdQw4w9WgXcQ&t=42s",
    f"http://m.youtube.com/watch?feature=share&v={ID}",
    f"https://music.youtube.com/watch?v={ID}&si=abc",
    f"https://youtu.be/{ID}",
    f"https://youtu.be/{ID}?si=xyz&t=10",
    f"https://www.youtube.com/shorts/{ID}",
    f"https://www.youtube.com/embed/{ID}",
    f"https://www.youtube.com/live/{ID}",
    f"youtube.com/watch?v={ID}",
    f"youtu.be/{ID}",
    f"  https://youtu.be/{ID}  ",
])
def test_links_validos(text):
    assert parse_video_id(text) == ID


@pytest.mark.parametrize("text", [
    "daft punk",
    "",
    "https://www.youtube.com/",
    "https://www.youtube.com/watch?v=corto",
    "https://www.youtube.com/@canal",
    "https://www.youtube.com/playlist?list=PL123",
    f"https://vimeo.com/{ID}",
    f"https://evil.com/watch?v={ID}",
    f"https://youtube.com.evil.com/watch?v={ID}",
])
def test_textos_que_no_son_links_de_video(text):
    assert parse_video_id(text) is None


def test_info_from_entry():
    info = _info_from_entry({"id": ID, "title": "Never", "duration": 213.0, "uploader": "Rick"})
    assert info.duration == 213 and info.channel == "Rick" and not info.is_live
    assert _info_from_entry({"id": "UCcanal12345678", "title": "Canal"}) is None
    live = _info_from_entry({"id": ID, "title": "Radio", "live_status": "is_live"})
    assert live.is_live and live.duration is None
