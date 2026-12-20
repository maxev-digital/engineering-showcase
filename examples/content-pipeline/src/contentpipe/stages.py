"""The paid stages. Each goes through the ledger, so it is cached, budgeted and recoverable."""
from __future__ import annotations

import json
from pathlib import Path

from contentpipe import rules
from contentpipe.ledger import BudgetExceeded, JobStillRunning, Ledger, Ticket, step_key
from contentpipe.media.assemble import MAX_STRETCH
from contentpipe.providers.base import Providers, Word, load_script
from contentpipe.spec import Aspect, Brief, Scene, Script

MAX_SCRIPT_ATTEMPTS = 3
CLIP_LENGTHS = (5, 10)       # seconds the video models are asked for


class RulesFailed(RuntimeError):
    def __init__(self, notes: list[str]) -> None:
        super().__init__("script still breaks the content rules after revisions")
        self.notes = notes


class ProviderFailed(RuntimeError):
    pass


def write_script(brief: Brief, prov: Providers, ledger: Ledger) -> tuple[Script, int]:
    """Draft, rule-check, revise with the violations as notes. Returns the script and attempts used."""
    writer = prov.writer
    notes: list[str] = []
    for attempt in range(1, MAX_SCRIPT_ATTEMPTS + 1):
        key = step_key("script", writer.name, writer.model,
                       {"brief": brief.model_dump(mode="json"), "notes": notes})
        dest = ledger.path(key, ".json")
        current = list(notes)
        ledger.run(stage="script", key=key, outputs=[dest], estimate=lambda: writer.estimate(brief),
                   work=lambda t: writer.write(brief, current, dest, t))
        script = load_script(dest)
        violations = rules.check(script, brief)
        if not violations:
            return script, attempt
        notes = [v.note() for v in violations]
    raise RulesFailed(notes)


def narrate(text: str, prov: Providers, ledger: Ledger) -> tuple[Path, list[Word]]:
    v = prov.voice
    key = step_key("voice", v.name, v.model, {"voice": v.voice_id, "text": text})
    audio, timings = ledger.path(key, v.audio_suffix), ledger.path(key, ".words.json")
    ledger.run(stage="voice", key=key, outputs=[audio, timings], estimate=lambda: v.estimate(text),
               work=lambda t: v.speak(text, audio, timings, t))
    words = [Word(str(w["text"]), float(w["start"]), float(w["end"])) for w in json.loads(timings.read_text())]
    return audio, words


def clip_seconds(scene_seconds: float) -> int:
    return next((c for c in CLIP_LENGTHS if c * MAX_STRETCH >= scene_seconds), CLIP_LENGTHS[-1])


def video_prompt(scene: Scene, brief: Brief) -> str:
    return f"{scene.motion_prompt}. {scene.visual_prompt}. Style: {brief.visual_style}"


def visualize(scene: Scene, brief: Brief, aspect: Aspect, seconds: int, attempt: int,
              prov: Providers, ledger: Ledger) -> Path:
    """Still first, then animate it. Falls back to the next video model if one fails."""
    vis = prov.visuals
    image_prompt = f"{scene.visual_prompt}. Style: {brief.visual_style}"
    ikey = step_key("image", vis.name, vis.image_model, {"prompt": image_prompt, "aspect": aspect.value})
    still = ledger.path(ikey, ".png")
    ledger.run(stage="image", key=ikey, outputs=[still], estimate=lambda: vis.estimate_image(aspect),
               work=lambda t: vis.image(image_prompt, aspect, still, t), recoverable=True)
    prompt = video_prompt(scene, brief)
    errors: list[str] = []
    for model in vis.video_models:
        vkey = step_key("video", vis.name, model, {"still": ikey, "prompt": prompt, "aspect": aspect.value,
                                                     "seconds": seconds, "attempt": attempt})
        clip = ledger.path(vkey, ".mp4")

        def price(m: str = model) -> float:
            return vis.estimate_video(m, still, aspect, seconds)

        def work(t: Ticket, m: str = model, c: Path = clip) -> None:
            vis.video(m, still, prompt, aspect, seconds, c, t)

        try:
            ledger.run(stage="video", key=vkey, outputs=[clip], estimate=price, work=work, recoverable=True)
            return clip
        except (BudgetExceeded, JobStillRunning):
            raise
        except Exception as e:       # provider failure: try the next model
            errors.append(f"{model}: {str(e)[:160]}")
    raise ProviderFailed("; ".join(errors))
