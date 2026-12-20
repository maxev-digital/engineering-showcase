"""Content rules every script must pass before any paid media step runs.

Deterministic and cheap. Violations are fed back to the writer as revision notes; a script that
still fails after the allowed revisions halts the run (nothing is paid for).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from contentpipe.spec import Brief, Script

WORDS_PER_SECOND = 2.5          # ~150 wpm narration
MAX_HEADLINE_WORDS = 6
SCENE_WORDS = (6, 32)       # 32 words ~ 13 s: fits a 10 s clip slowed 1.6x, with room for slow voices
DURATION_TOLERANCE = 0.25       # +/- share of the brief's target length
MIN_VISUAL_PROMPT_WORDS = 8
TEXT_IN_IMAGE = re.compile(r"\b(text|logo|caption|subtitle|watermark|lettering|words)\b", re.I)
URL = re.compile(r"https?://|www\.", re.I)


@dataclass(frozen=True)
class Violation:
    scene: int | None   # 1-based scene number, None for whole-script rules
    rule: str
    detail: str

    def note(self) -> str:
        where = f"Scene {self.scene}" if self.scene else "Script"
        return f"{where}: {self.detail}"


def words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9']+", text)


def estimated_seconds(script: Script) -> float:
    return len(words(script.voiceover_text())) / WORDS_PER_SECOND


def check(script: Script, brief: Brief) -> list[Violation]:
    out: list[Violation] = []
    if len(script.scenes) != brief.scenes:
        out.append(Violation(None, "scene_count", f"needs exactly {brief.scenes} scenes, has {len(script.scenes)}"))
    secs = estimated_seconds(script)
    lo, hi = brief.target_seconds * (1 - DURATION_TOLERANCE), brief.target_seconds * (1 + DURATION_TOLERANCE)
    if not lo <= secs <= hi:
        out.append(Violation(None, "length", f"narration runs about {secs:.0f}s; target is {brief.target_seconds}s "
                                             f"({lo:.0f}-{hi:.0f}s)"))
    banned = [p.lower() for p in brief.banned_phrases]
    for n, s in enumerate(script.scenes, start=1):
        count = len(words(s.voiceover))
        if not SCENE_WORDS[0] <= count <= SCENE_WORDS[1]:
            out.append(Violation(n, "scene_words", f"voiceover has {count} words; keep {SCENE_WORDS[0]}-{SCENE_WORDS[1]}"))
        if len(words(s.on_screen)) > MAX_HEADLINE_WORDS:
            out.append(Violation(n, "headline", f"on-screen headline is over {MAX_HEADLINE_WORDS} words"))
        if URL.search(s.voiceover) or URL.search(s.on_screen):
            out.append(Violation(n, "url", "no URLs in narration or headlines; the end card carries links"))
        if len(words(s.visual_prompt)) < MIN_VISUAL_PROMPT_WORDS:
            out.append(Violation(n, "visual_prompt", "visual prompt is too thin; describe subject, setting and light"))
        if TEXT_IN_IMAGE.search(s.visual_prompt) and "no text" not in s.visual_prompt.lower():
            out.append(Violation(n, "text_in_image", "visual prompt asks for text or logos; generators misspell them"))
        said = f"{s.voiceover} {s.on_screen}".lower()
        for phrase in banned:
            if phrase and phrase in said:
                out.append(Violation(n, "banned_phrase", f'uses the banned phrase "{phrase}"'))
    return out
