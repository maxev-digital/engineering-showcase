"""Automated QC on every rendered variant. Nothing is marked ready unless every check passes.

Scene-level defects (black or frozen picture inside a scene) name the scene, so the pipeline can
regenerate only that scene's clip instead of the whole video.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from contentpipe.media.assemble import Timeline
from contentpipe.media.captions import read_events, read_margin
from contentpipe.media.ffmpeg import probe, run
from contentpipe.spec import Aspect, Script

DURATION_TOL_S = 0.25
AV_SYNC_TOL_S = 0.10
LOUDNESS_TARGET, LOUDNESS_TOL, PEAK_MAX = -14.0, 1.5, -1.0
# Bottom share of the frame covered by platform UI (buttons, captions, progress bar).
SAFE_BOTTOM = {Aspect.VERTICAL: 0.20, Aspect.SQUARE: 0.08, Aspect.WIDE: 0.06}
BLACK = "blackdetect=d=0.4:pix_th=0.10"
FREEZE = "freezedetect=n=0.003:d=1.5"


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str
    scenes: tuple[int, ...] = ()


@dataclass
class Report:
    aspect: Aspect
    checks: list[Check] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(c.ok for c in self.checks)

    @property
    def bad_scenes(self) -> set[int]:
        return {s for c in self.checks if not c.ok for s in c.scenes}


def norm(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def _intervals(log: str, start_key: str, end_key: str, total: float) -> list[tuple[float, float]]:
    starts = [float(x) for x in re.findall(rf"{start_key}[:=]\s*([0-9.]+)", log)]
    ends = [float(x) for x in re.findall(rf"{end_key}[:=]\s*([0-9.]+)", log)]
    return [(s, ends[i] if i < len(ends) else total) for i, s in enumerate(starts)]


def _scenes_hit(spans: list[tuple[float, float]], bad: list[tuple[float, float]]) -> tuple[int, ...]:
    hit = {i for i, (a, b) in enumerate(spans, start=1) for (x, y) in bad if x < b - 0.05 and y > a + 0.05}
    return tuple(sorted(hit))


def inspect(video: Path, timeline: Timeline, script: Script, aspect: Aspect) -> Report:
    rep = Report(aspect)
    p = probe(video)
    w, h = aspect.size
    rep.checks.append(Check("resolution", (p.width, p.height) == (w, h), f"{p.width}x{p.height}, want {w}x{h}"))
    drift = abs(p.duration - timeline.duration)
    rep.checks.append(Check("duration", drift <= DURATION_TOL_S,
                            f"{p.duration:.2f}s vs timeline {timeline.duration:.2f}s"))
    if p.video is not None and p.audio is not None:
        sync = abs(p.video - p.audio)
        rep.checks.append(Check("av_sync", sync <= AV_SYNC_TOL_S, f"video/audio differ by {sync:.3f}s"))
    else:
        rep.checks.append(Check("av_sync", False, "missing a video or audio stream"))

    log = run(["-i", video, "-vf", f"{BLACK},{FREEZE}", "-af", "ebur128=peak=true", "-f", "null", "-"])
    loud = re.findall(r"I:\s+(-?[0-9.]+) LUFS", log)
    peak = re.findall(r"Peak:\s+(-?[0-9.]+|-inf) dBFS", log)
    i_val = float(loud[-1]) if loud else float("-inf")
    pk = float(peak[-1]) if peak and peak[-1] != "-inf" else float("-inf")
    rep.checks.append(Check("loudness", abs(i_val - LOUDNESS_TARGET) <= LOUDNESS_TOL and pk <= PEAK_MAX,
                            f"{i_val:.1f} LUFS, true peak {pk:.1f} dBTP"))

    blacks = _intervals(log, "black_start", "black_end", p.duration)
    hit = _scenes_hit(timeline.scenes, blacks)
    rep.checks.append(Check("black_frames", not hit, f"black picture in scenes {list(hit)}" if hit else "none", hit))
    freezes = _intervals(log, "freeze_start", "freeze_end", p.duration)
    hit = _scenes_hit(timeline.scenes, freezes)
    rep.checks.append(Check("frozen_frames", not hit, f"frozen picture in scenes {list(hit)}" if hit else "none", hit))

    caps = read_events(timeline.ass, "Cap")
    said, shown = norm(script.voiceover_text()), norm(" ".join(c.text for c in caps))
    rep.checks.append(Check("captions_match_voiceover", said == shown,
                            "word for word" if said == shown else f"{len(shown)} caption words vs {len(said)} spoken"))
    late = [c for c in caps if c.end > timeline.end_card[0] + 0.01 or c.end <= c.start]
    rep.checks.append(Check("caption_timing", not late, f"{len(late)} captions overlap the end card or are empty"))
    margin = read_margin(timeline.ass, "Cap")
    need = round(SAFE_BOTTOM[aspect] * h)
    rep.checks.append(Check("caption_safe_zone", margin >= need, f"bottom margin {margin}px, platform UI needs {need}px"))
    return rep
