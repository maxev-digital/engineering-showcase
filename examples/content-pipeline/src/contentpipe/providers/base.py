"""Provider contracts. The pipeline only sees these; live and offline (mock) providers are interchangeable."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from contentpipe.ledger import Ticket
from contentpipe.spec import Aspect, Brief, Script


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float


class ScriptWriter(Protocol):
    name: str
    model: str

    def estimate(self, brief: Brief) -> float: ...

    def write(self, brief: Brief, notes: list[str], dest: Path, ticket: Ticket) -> None:
        """Write a Script as JSON to dest. `notes` are rule violations from the previous attempt."""


class Voice(Protocol):
    name: str
    model: str
    voice_id: str
    audio_suffix: str

    def estimate(self, text: str) -> float: ...

    def speak(self, text: str, audio: Path, timings: Path, ticket: Ticket) -> None:
        """Write narration audio and a JSON list of word timings (seconds from the clip start)."""


class Visuals(Protocol):
    name: str
    image_model: str
    video_models: tuple[str, ...]   # first is preferred, the rest are fallbacks

    def estimate_image(self, aspect: Aspect) -> float: ...

    def image(self, prompt: str, aspect: Aspect, dest: Path, ticket: Ticket) -> None: ...

    def estimate_video(self, model: str, still: Path, aspect: Aspect, seconds: int) -> float: ...

    def video(self, model: str, still: Path, prompt: str, aspect: Aspect, seconds: int,
              dest: Path, ticket: Ticket) -> None: ...


@dataclass(frozen=True)
class Providers:
    writer: ScriptWriter
    voice: Voice
    visuals: Visuals


def load_script(path: Path) -> Script:
    return Script.model_validate_json(path.read_text(encoding="utf-8"))
