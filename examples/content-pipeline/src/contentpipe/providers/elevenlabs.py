"""ElevenLabs narration with character timestamps, folded into word timings for captions."""
from __future__ import annotations

import base64
import json
import os
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from contentpipe.ledger import Ticket

API = "https://api.elevenlabs.io/v1/text-to-speech/{voice}/with-timestamps?output_format=mp3_44100_128"
USD_PER_CHAR = 0.00022     # observed on a Creator-tier plan; set CONTENTPIPE_TTS_USD_PER_CHAR for yours
DEFAULT_VOICE = "pNInz6obpgDQGcFmaJgB"   # a stock ElevenLabs library voice


def words_from_alignment(chars: list[str], starts: list[float], ends: list[float]) -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    buf, w_start, w_end = "", 0.0, 0.0
    for c, s, e in zip(chars, starts, ends):
        if c.isspace():
            if buf:
                out.append({"text": buf, "start": round(w_start, 3), "end": round(w_end, 3)})
            buf = ""
            continue
        if not buf:
            w_start = s
        buf, w_end = buf + c, e
    if buf:
        out.append({"text": buf, "start": round(w_start, 3), "end": round(w_end, 3)})
    return out


@dataclass
class ElevenLabsVoice:
    voice_id: str = field(default_factory=lambda: os.environ.get("ELEVENLABS_VOICE_ID", DEFAULT_VOICE))
    model: str = "eleven_multilingual_v2"
    name: str = "elevenlabs"
    audio_suffix: str = ".mp3"
    rate: float = field(default_factory=lambda: float(os.environ.get("CONTENTPIPE_TTS_USD_PER_CHAR", USD_PER_CHAR)))

    def estimate(self, text: str) -> float:
        return round(len(text) * self.rate, 4)

    def speak(self, text: str, audio: Path, timings: Path, ticket: Ticket) -> None:
        key = os.environ.get("ELEVENLABS_API_KEY")
        if not key:
            raise RuntimeError("ELEVENLABS_API_KEY is not set")
        body = json.dumps({"text": " ".join(text.split()), "model_id": self.model,
                           "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}}).encode()
        req = urllib.request.Request(API.format(voice=self.voice_id), data=body, method="POST",
                                     headers={"xi-api-key": key, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = json.loads(r.read())
            request_id = r.headers.get("request-id") or "elevenlabs"
        ticket.submitted(request_id, self.estimate(text))
        audio.write_bytes(base64.b64decode(data["audio_base64"]))
        al = data["alignment"]
        words = words_from_alignment(al["characters"], al["character_start_times_seconds"],
                                     al["character_end_times_seconds"])
        timings.write_text(json.dumps(words), encoding="utf-8")
