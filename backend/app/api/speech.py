"""Voice (decision D-23): Azure AI Speech over REST, proxied so the key never reaches the browser.

POST /api/speech/tts  {text, lang}  -> audio/mpeg   (counts characters against DAILY_TTS_CHAR_CAP)
POST /api/speech/stt?lang=he        16 kHz mono PCM WAV body -> {text}   (≤ 60 s, counts seconds)
"""
from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Literal
from xml.sax.saxutils import escape

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.auth import require_session
from app.config import get_settings
from app.db import session_scope
from app.models import UsageDaily

router = APIRouter(prefix="/api/speech", tags=["speech"], dependencies=[Depends(require_session)])

LOCALE = {"en": "en-US", "he": "he-IL"}
VOICE = {"en": "en-US-AvaNeural", "he": "he-IL-HilaNeural"}
MAX_TTS_CHARS = 3000
MAX_STT_BYTES = 16000 * 2 * 61 + 44  # 61 s of 16 kHz 16-bit mono PCM plus the WAV header


def _azure() -> tuple[str, str]:
    s = get_settings()
    if not (s.azure_speech_key and s.azure_speech_region):
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Voice isn't configured")
    return s.azure_speech_key.get_secret_value(), s.azure_speech_region


def _usage(tts_chars: int = 0, stt_seconds: float = 0.0, *, check_only: bool = False) -> UsageDaily:
    """Read today's voice usage, refuse when over the cap, and (unless check_only) add to it."""
    s = get_settings()
    day = datetime.now(UTC).date()
    with session_scope() as db:
        u = db.get(UsageDaily, day) or UsageDaily(day=day, input_tokens=0, output_tokens=0, tts_chars=0, stt_seconds=0.0)
        if tts_chars and u.tts_chars + tts_chars > s.daily_tts_char_cap:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Today's voice limit has been reached")
        if stt_seconds and u.stt_seconds + stt_seconds > s.daily_stt_seconds_cap:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Today's voice limit has been reached")
        if not check_only:
            u.tts_chars += tts_chars
            u.stt_seconds += stt_seconds
            db.add(u)
        return u


_MD = [
    (re.compile(r"```.*?```", re.DOTALL), " "),
    (re.compile(r"`([^`]*)`"), r"\1"),
    (re.compile(r"!\[[^\]]*\]\([^)]*\)"), " "),
    (re.compile(r"\[([^\]]+)\]\([^)]*\)"), r"\1"),
    (re.compile(r"^\s{0,3}#{1,6}\s*", re.MULTILINE), ""),
    (re.compile(r"^\s*[-*+]\s+", re.MULTILINE), ""),
    (re.compile(r"^\s*\d+\.\s+", re.MULTILINE), ""),
    (re.compile(r"(\*\*|__|\*|_|~~)(.+?)\1"), r"\2"),
    (re.compile(r"\n{2,}"), ". "),
    (re.compile(r"\s+"), " "),
]


def speakable(markdown: str) -> str:
    """Markdown answer -> plain sentences for the voice (no symbols read aloud)."""
    t = markdown
    for rx, rep in _MD:
        t = rx.sub(rep, t)
    t = t.replace("–", " to ").replace("→", " to ")
    return re.sub(r"\.\s*\.", ".", t).strip()


class TtsIn(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)
    lang: Literal["en", "he"] = "en"


@router.post("/tts")
def tts(body: TtsIn) -> Response:
    key, region = _azure()
    text = speakable(body.text)[:MAX_TTS_CHARS]
    if not text:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Nothing to read aloud")
    _usage(tts_chars=len(text), check_only=True)
    ssml = (f"<speak version='1.0' xml:lang='{LOCALE[body.lang]}'>"
            f"<voice name='{VOICE[body.lang]}'>{escape(text)}</voice></speak>")
    try:
        r = httpx.post(f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1",
                       headers={"Ocp-Apim-Subscription-Key": key, "Content-Type": "application/ssml+xml",
                                "X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3",
                                "User-Agent": "StormIQ"},
                       content=ssml.encode(), timeout=30)
    except httpx.HTTPError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Couldn't reach the voice service") from e
    if r.status_code != 200:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Voice service error ({r.status_code})")
    _usage(tts_chars=len(text))
    return Response(r.content, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@router.post("/stt")
async def stt(request: Request, lang: Literal["en", "he"] = "en") -> dict:
    key, region = _azure()
    audio = await request.body()
    if len(audio) > MAX_STT_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Recordings are limited to 60 seconds")
    if len(audio) < 44 + 3200 or audio[:4] != b"RIFF":  # header + 0.1 s
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Expected a 16 kHz mono WAV recording")
    seconds = (len(audio) - 44) / (16000 * 2)
    _usage(stt_seconds=seconds, check_only=True)
    async with httpx.AsyncClient(timeout=30) as c:
        try:
            r = await c.post(
                f"https://{region}.stt.speech.microsoft.com/speech/recognition/conversation/cognitiveservices/v1",
                params={"language": LOCALE[lang], "format": "simple"},
                headers={"Ocp-Apim-Subscription-Key": key,
                         "Content-Type": "audio/wav; codecs=audio/pcm; samplerate=16000", "Accept": "application/json"},
                content=audio)
        except httpx.HTTPError as e:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Couldn't reach the voice service") from e
    if r.status_code != 200:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Voice service error ({r.status_code})")
    _usage(stt_seconds=seconds)
    data = r.json()
    ok = data.get("RecognitionStatus") == "Success"
    return {"text": data.get("DisplayText", "") if ok else "", "status": data.get("RecognitionStatus")}
