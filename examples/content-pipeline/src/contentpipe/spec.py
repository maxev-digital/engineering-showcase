"""Operator-facing configuration (the brief) and the script the writer must return.

The brief is the only thing an operator edits. The script is what the model writes; it is
schema-checked here and rule-checked in rules.py before any paid media step runs.
"""
from __future__ import annotations

from enum import Enum
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field


class Aspect(str, Enum):
    VERTICAL = "9:16"
    SQUARE = "1:1"
    WIDE = "16:9"

    @property
    def size(self) -> tuple[int, int]:
        return {"9:16": (1080, 1920), "1:1": (1080, 1080), "16:9": (1920, 1080)}[self.value]

    @property
    def slug(self) -> str:
        return {"9:16": "vertical", "1:1": "square", "16:9": "wide"}[self.value]


HEX = r"^#[0-9A-Fa-f]{6}$"


class Brand(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=60)
    background: str = Field(default="#13233A", pattern=HEX)
    accent: str = Field(default="#F0B429", pattern=HEX)
    text: str = Field(default="#FFFFFF", pattern=HEX)
    font: str = Field(default="Arial", pattern=r"^[A-Za-z0-9 -]{1,40}$")
    end_card_title: str = Field(min_length=1, max_length=40)
    end_card_line: str = Field(min_length=1, max_length=70)
    # Caption bottom margin as a share of frame height, per aspect. QC rejects values that
    # put captions under the platform's UI (see qc.SAFE_BOTTOM).
    caption_margin: dict[Aspect, float] = Field(
        default_factory=lambda: {Aspect.VERTICAL: 0.26, Aspect.SQUARE: 0.12, Aspect.WIDE: 0.09})


class Brief(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,40}$")
    topic: str = Field(min_length=10, max_length=800)
    audience: str = Field(min_length=3, max_length=200)
    goal: str = Field(min_length=3, max_length=200)
    tone: str = Field(default="clear, confident, no hype", max_length=120)
    visual_style: str = Field(min_length=5, max_length=300)
    scenes: int = Field(default=5, ge=3, le=8)
    target_seconds: int = Field(default=45, ge=15, le=90)
    variants: list[Aspect] = Field(min_length=1)
    banned_phrases: list[str] = Field(default_factory=list)
    brand: Brand

    @classmethod
    def load(cls, path: Path) -> Brief:
        return cls.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


class Scene(BaseModel):
    voiceover: str = Field(description="What the narrator says in this scene. Plain sentences, no stage directions.")
    on_screen: str = Field(description="A short headline shown with the scene, at most 6 words.")
    visual_prompt: str = Field(description="A still image to generate: subject, setting, light, lens. Never text or logos.")
    motion_prompt: str = Field(description="How the camera or subject moves when the still is animated.")


class Script(BaseModel):
    title: str
    scenes: list[Scene]

    def voiceover_text(self) -> str:
        return " ".join(s.voiceover for s in self.scenes)
