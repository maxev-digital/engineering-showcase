"""Script writer on Claude with structured outputs: the reply is parsed straight into the Script schema."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from contentpipe.ledger import Ticket
from contentpipe.rules import MAX_HEADLINE_WORDS, SCENE_WORDS, WORDS_PER_SECOND
from contentpipe.spec import Brief, Script

# USD per million tokens (published list prices; update with the model).
PRICES = {"claude-sonnet-5-5": (2.0, 10.0), "claude-opus-5-5": (4.0, 20.0)}
MAX_TOKENS = 4000
SYSTEM = (
    "You write narration scripts for short social videos. Write for the ear: short sentences, concrete "
    "nouns, one idea per scene, no hype, no questions to the viewer, no calls to action (the end card has one). "
    "Visual prompts describe a single photographic still with subject, setting, light and lens, and always end "
    "with 'no text'. Motion prompts describe one slow, simple camera or subject movement."
)


def _prompt(brief: Brief, notes: list[str]) -> str:
    words = round(brief.target_seconds * WORDS_PER_SECOND)
    lines = [
        f"Topic: {brief.topic}", f"Audience: {brief.audience}", f"Goal: {brief.goal}", f"Tone: {brief.tone}",
        f"Visual style: {brief.visual_style}",
        f"Write exactly {brief.scenes} scenes and about {words} spoken words in total "
        f"({SCENE_WORDS[0]}-{SCENE_WORDS[1]} words per scene). Headlines: at most {MAX_HEADLINE_WORDS} words.",
    ]
    if brief.banned_phrases:
        lines.append("Never use these phrases: " + "; ".join(brief.banned_phrases))
    if notes:
        lines.append("Your previous draft broke these rules. Fix every one:\n- " + "\n- ".join(notes))
    return "\n".join(lines)


@dataclass
class ClaudeWriter:
    model: str = field(default_factory=lambda: os.environ.get("CONTENTPIPE_CLAUDE_MODEL", "claude-sonnet-5-5"))
    name: str = "anthropic"
    client: Any = None

    def _client(self) -> Any:
        if self.client is None:
            from anthropic import Anthropic   # optional dependency: pip install '.[live]'
            self.client = Anthropic()
        return self.client

    def estimate(self, brief: Brief) -> float:
        p_in, p_out = PRICES.get(self.model, (4.0, 20.0))
        return round((1500 * p_in + MAX_TOKENS * p_out) / 1e6, 4)   # ceiling: full output budget

    def write(self, brief: Brief, notes: list[str], dest: Path, ticket: Ticket) -> None:
        resp = self._client().messages.parse(
            model=self.model, max_tokens=MAX_TOKENS, system=SYSTEM,
            messages=[{"role": "user", "content": _prompt(brief, notes)}], output_format=Script)
        p_in, p_out = PRICES.get(self.model, (4.0, 20.0))
        usd = (resp.usage.input_tokens * p_in + resp.usage.output_tokens * p_out) / 1e6
        ticket.submitted(str(resp.id), usd)
        if resp.stop_reason != "end_turn" or resp.parsed_output is None:
            raise RuntimeError(f"script not usable: stop_reason={resp.stop_reason}")
        script: Script = resp.parsed_output
        dest.write_text(script.model_dump_json(indent=2), encoding="utf-8")
