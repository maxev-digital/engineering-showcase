"""Assemble one variant: scene clips fitted to their narration, end card, captions, music bed, loudness."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from contentpipe.media.captions import SceneTiming, write_ass
from contentpipe.media.ffmpeg import AUDIO_ARGS, FPS, VIDEO_ARGS, ass_path, fill_filter, probe, run
from contentpipe.providers.base import Word
from contentpipe.spec import Aspect, Brand

SCENE_PAD_S = 0.35        # breath after each line
MAX_STRETCH = 1.6         # slow a short clip at most this much before holding its last frame
END_CARD_S = 2.5
LOUDNESS = "loudnorm=I=-14:TP=-1.5:LRA=11"
MUSIC_GAIN = 0.12         # about -18 dB under the voice


@dataclass(frozen=True)
class SceneMedia:
    clip: Path
    audio: Path
    words: list[Word]
    headline: str


@dataclass(frozen=True)
class Timeline:
    scenes: list[tuple[float, float]]    # (start, end) per scene, seconds
    end_card: tuple[float, float]
    ass: Path

    @property
    def duration(self) -> float:
        return self.end_card[1]


def scene_seconds(audio: Path) -> float:
    p = probe(audio)
    return round((p.audio or p.duration) + SCENE_PAD_S, 3)


def render_scene(m: SceneMedia, aspect: Aspect, seconds: float, dest: Path) -> None:
    w, h = aspect.size
    clip_s = probe(m.clip).video or seconds
    stretch = min(seconds / clip_s, MAX_STRETCH) if clip_s < seconds else 1.0
    vf = (f"[0:v]{fill_filter(w, h)},setpts={stretch:.4f}*PTS,"
          f"tpad=stop_mode=clone:stop_duration={seconds:.3f},trim=duration={seconds:.3f},setpts=PTS-STARTPTS[v];"
          f"[1:a]aresample=48000,apad,atrim=duration={seconds:.3f},asetpts=PTS-STARTPTS[a]")
    run(["-i", m.clip, "-i", m.audio, "-filter_complex", vf, "-map", "[v]", "-map", "[a]",
         *VIDEO_ARGS, *AUDIO_ARGS, "-t", f"{seconds:.3f}", dest])


def render_end_card(aspect: Aspect, brand: Brand, dest: Path) -> None:
    w, h = aspect.size
    run(["-f", "lavfi", "-i", f"color=c=0x{brand.background[1:]}:s={w}x{h}:r={FPS}:d={END_CARD_S}",
         "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", str(END_CARD_S),
         *VIDEO_ARGS, *AUDIO_ARGS, dest])


def assemble(scenes: list[SceneMedia], aspect: Aspect, brand: Brand, work: Path, dest: Path,
             music: Path | None = None) -> Timeline:
    work.mkdir(parents=True, exist_ok=True)
    parts: list[Path] = []
    timings: list[SceneTiming] = []
    spans: list[tuple[float, float]] = []
    t = 0.0
    for i, m in enumerate(scenes, start=1):
        secs = scene_seconds(m.audio)
        part = work / f"scene-{i:02d}.mp4"
        render_scene(m, aspect, secs, part)
        actual = probe(part).duration
        parts.append(part)
        timings.append(SceneTiming(t, t + actual, m.headline, m.words))
        spans.append((t, t + actual))
        t += actual
    card = work / "end-card.mp4"
    render_end_card(aspect, brand, card)
    parts.append(card)
    end_span = (t, t + probe(card).duration)

    listing = work / "concat.txt"
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in parts), encoding="utf-8")
    body = work / "body.mp4"
    run(["-f", "concat", "-safe", "0", "-i", listing, "-c", "copy", body])

    ass = work / "captions.ass"
    write_ass(ass, aspect, brand, timings, end_span)
    vf = f"subtitles='{ass_path(ass)}'"
    if music:
        af = (f"[1:a]volume={MUSIC_GAIN}[m];[0:a][m]amix=inputs=2:duration=first:normalize=0,"
              f"{LOUDNESS},aresample=48000[a]")
        run(["-i", body, "-stream_loop", "-1", "-i", music, "-filter_complex", f"[0:v]{vf}[v];{af}",
             "-map", "[v]", "-map", "[a]", *VIDEO_ARGS, *AUDIO_ARGS, "-shortest", dest])
    else:
        run(["-i", body, "-vf", vf, "-af", f"{LOUDNESS},aresample=48000", *VIDEO_ARGS, *AUDIO_ARGS, dest])
    return Timeline(spans, end_span, ass)
