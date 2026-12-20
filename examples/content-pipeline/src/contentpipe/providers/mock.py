"""Offline providers: no keys, no network, $0. CI and anyone cloning the repo run the full pipeline with these.

They produce real media (tones, moving test patterns) of the right length so assembly and QC are
exercised for real. Faults can be injected to prove the guardrails: a banned phrase in the first
draft, or a black clip on a scene's first attempt.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from contentpipe.ledger import Ticket
from contentpipe.media.ffmpeg import AUDIO_ARGS, FPS, VIDEO_ARGS, run
from contentpipe.rules import WORDS_PER_SECOND
from contentpipe.spec import Aspect, Brief, Scene, Script

FILLER = ("Every step runs from one brief, checks its own work and never pays twice for the same result")


def _hue(text: str) -> int:
    return int(hashlib.sha256(text.encode()).hexdigest()[:4], 16) % 360


@dataclass
class MockWriter:
    name: str = "mock"
    model: str = "template-v1"
    banned_first_draft: bool = False
    calls: int = 0

    def estimate(self, brief: Brief) -> float:
        return 0.0

    def write(self, brief: Brief, notes: list[str], dest: Path, ticket: Ticket) -> None:
        self.calls += 1
        ticket.submitted(f"mock-script-{self.calls}", 0.0)
        per_scene = max(6, round(brief.target_seconds * WORDS_PER_SECOND / brief.scenes))
        base = FILLER.split()
        scenes = []
        for n in range(1, brief.scenes + 1):
            line = " ".join((base * 4)[n: n + per_scene - 3])
            vo = f"Scene {n} says {line}."
            if self.banned_first_draft and not notes and n == 1 and brief.banned_phrases:
                vo = f"{brief.banned_phrases[0]} {vo}"
            scenes.append(Scene(voiceover=vo, on_screen=f"Step {n}",
                                visual_prompt=f"Wide photograph of a calm modern studio desk, soft morning light, "
                                              f"shallow depth of field, shot {n}, no text",
                                motion_prompt="Slow push-in"))
        dest.write_text(Script(title=f"Mock: {brief.topic[:40]}", scenes=scenes).model_dump_json(indent=2))


@dataclass
class MockVoice:
    name: str = "mock"
    model: str = "tone-v1"
    voice_id: str = "tone"
    audio_suffix: str = ".m4a"
    calls: int = 0

    def estimate(self, text: str) -> float:
        return 0.0

    def speak(self, text: str, audio: Path, timings: Path, ticket: Ticket) -> None:
        self.calls += 1
        ticket.submitted(f"mock-voice-{self.calls}", 0.0)
        tokens = text.split()
        step = 1 / WORDS_PER_SECOND
        dur = len(tokens) * step
        run(["-f", "lavfi", "-i", f"sine=frequency={180 + _hue(text) % 120}:sample_rate=48000:duration={dur:.3f}",
             "-af", "volume=0.3", *AUDIO_ARGS, audio])
        words = [{"text": t, "start": round(i * step, 3), "end": round(i * step + step * 0.9, 3)}
                 for i, t in enumerate(tokens)]
        timings.write_text(json.dumps(words))


@dataclass
class MockVisuals:
    name: str = "mock"
    image_model: str = "gradient-v1"
    video_models: tuple[str, ...] = ("pattern-v1",)
    black_first_attempt: set[int] = field(default_factory=set)   # scene numbers to fail once
    failed_once: set[str] = field(default_factory=set)
    image_calls: int = 0
    video_calls: int = 0

    def estimate_image(self, aspect: Aspect) -> float:
        return 0.0

    def image(self, prompt: str, aspect: Aspect, dest: Path, ticket: Ticket) -> None:
        self.image_calls += 1
        ticket.submitted(f"mock-image-{self.image_calls}", self.estimate_image(aspect))
        w, h = aspect.size
        run(["-f", "lavfi", "-i", f"gradients=s={w}x{h}:seed={_hue(prompt)}:d=0.1", "-frames:v", "1", dest])

    def estimate_video(self, model: str, still: Path, aspect: Aspect, seconds: int) -> float:
        return 0.0

    def video(self, model: str, still: Path, prompt: str, aspect: Aspect, seconds: int,
              dest: Path, ticket: Ticket) -> None:
        self.video_calls += 1
        ticket.submitted(f"mock-video-{self.video_calls}", self.estimate_video(model, still, aspect, seconds))
        w, h = aspect.size
        scene = next((n for n in self.black_first_attempt if f"shot {n}," in prompt), None)
        if scene is not None and prompt not in self.failed_once:
            self.failed_once.add(prompt)
            src = f"color=c=black:s={w}x{h}:r={FPS}:d={seconds}"
        else:
            src = f"testsrc2=s={w}x{h}:r={FPS}:d={seconds},hue=h={_hue(prompt)}"
        run(["-f", "lavfi", "-i", src, *VIDEO_ARGS, "-an", dest])
