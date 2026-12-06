import struct

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api import speech
from app.config import get_settings


def wav(seconds: float) -> bytes:
    n = int(16000 * seconds) * 2
    header = b"RIFF" + struct.pack("<I", 36 + n) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 16000, 32000, 2, 16)
    return header + b"data" + struct.pack("<I", n) + b"\0" * n


@pytest.fixture
def client(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "azure_speech_key", SecretStr("k"))
    monkeypatch.setattr(s, "azure_speech_region", "eastus")
    from app.main import create_app
    return TestClient(create_app())


def test_speakable_strips_markdown():
    md = "**Tampa** is lowest.\n\n- Hurricane: 62.7\n- Flood: [46.6](x)\n\n## Note\nRange 45–55 → ok"
    out = speech.speakable(md)
    assert "*" not in out and "#" not in out and "[" not in out
    assert "Tampa is lowest" in out and "45 to 55" in out


def test_tts_proxies_and_counts(client, monkeypatch):
    seen = {}

    def fake_post(url, headers, content, timeout):
        seen.update(url=url, ssml=content.decode())
        return httpx.Response(200, content=b"ID3mp3")

    monkeypatch.setattr(speech.httpx, "post", fake_post)
    r = client.post("/api/speech/tts", json={"text": "שלום <b>& עולם", "lang": "he"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg" and r.content == b"ID3mp3"
    assert "eastus.tts.speech.microsoft.com" in seen["url"]
    assert "he-IL-HilaNeural" in seen["ssml"] and "&lt;b&gt;&amp;" in seen["ssml"]  # escaped, no SSML injection


def test_tts_cap(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "daily_tts_char_cap", 3)
    monkeypatch.setattr(speech.httpx, "post", lambda *a, **k: pytest.fail("must not call Azure over the cap"))
    assert client.post("/api/speech/tts", json={"text": "hello there"}).status_code == 429


def test_stt_validates_and_recognizes(client, monkeypatch):
    class FakeAsync:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, params, headers, content):
            assert params["language"] == "he-IL" and headers["Content-Type"].startswith("audio/wav")
            return httpx.Response(200, json={"RecognitionStatus": "Success", "DisplayText": "מה המצב במיאמי?"})

    monkeypatch.setattr(speech.httpx, "AsyncClient", FakeAsync)
    assert client.post("/api/speech/stt?lang=he", content=b"not audio").status_code == 422
    assert client.post("/api/speech/stt?lang=he", content=wav(62)).status_code == 413
    r = client.post("/api/speech/stt?lang=he", content=wav(1.5))
    assert r.status_code == 200 and r.json()["text"] == "מה המצב במיאמי?"


def test_voice_unconfigured_is_503(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "azure_speech_key", None)
    from app.main import create_app
    assert TestClient(create_app()).post("/api/speech/tts", json={"text": "hi"}).status_code == 503
