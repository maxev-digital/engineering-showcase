"""Thin, typed wrappers around ffmpeg / ffprobe. Every call fails loudly with the tail of stderr."""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

FPS = 30
VIDEO_ARGS = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS)]
AUDIO_ARGS = ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]


class FfmpegError(RuntimeError):
    pass


def run(args: list[str | Path]) -> str:
    """Run ffmpeg quietly; returns stderr (filters like ebur128 report there)."""
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", *[str(a) for a in args]]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise FfmpegError(f"ffmpeg failed ({r.returncode}): {r.stderr.strip()[-600:]}")
    return r.stderr


@dataclass(frozen=True)
class Probe:
    duration: float
    video: float | None      # video stream duration, None if absent
    audio: float | None
    width: int | None
    height: int | None


def probe(path: Path) -> Probe:
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                        str(path)], capture_output=True, text=True)
    if r.returncode != 0:
        raise FfmpegError(f"ffprobe failed on {path.name}: {r.stderr.strip()[-300:]}")
    d = json.loads(r.stdout)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in d["streams"] if s["codec_type"] == "audio"), None)

    def dur(s: dict[str, object] | None) -> float | None:
        return float(str(s["duration"])) if s and "duration" in s else None

    return Probe(float(d["format"]["duration"]), dur(v), dur(a),
                 int(v["width"]) if v else None, int(v["height"]) if v else None)


def fill_filter(width: int, height: int) -> str:
    """Scale to cover the frame, then centre-crop: no letterboxing."""
    return (f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1,fps={FPS}")


def ass_path(path: Path) -> str:
    """Escape a path for the subtitles= filter."""
    return str(path).replace("\\", "/").replace(":", r"\:").replace("'", r"\'")
