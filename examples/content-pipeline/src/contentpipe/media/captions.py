"""Word-timed captions, scene headlines and the end card, written as one ASS subtitle file per variant."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from contentpipe.providers.base import Word
from contentpipe.spec import Aspect, Brand

MAX_WORDS_PER_CAPTION = 3
GAP_BREAK_S = 0.35
HEADLINE_TOP = 0.10          # share of frame height from the top


@dataclass(frozen=True)
class SceneTiming:
    start: float
    end: float
    headline: str
    words: list[Word]        # times relative to the scene start


def ass_color(hex_rgb: str, alpha: int = 0) -> str:
    r, g, b = hex_rgb[1:3], hex_rgb[3:5], hex_rgb[5:7]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def ts(seconds: float) -> str:
    cs = max(0, round(seconds * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def group_words(words: list[Word]) -> list[list[Word]]:
    groups: list[list[Word]] = []
    for w in words:
        cur = groups[-1] if groups else None
        if (cur is None or len(cur) >= MAX_WORDS_PER_CAPTION or w.start - cur[-1].end > GAP_BREAK_S
                or re.search(r"[.!?,;:]$", cur[-1].text)):
            groups.append([w])
        else:
            cur.append(w)
    return groups


def clean(text: str) -> str:
    return text.replace("{", "(").replace("}", ")").replace("\n", " ")


def write_ass(dest: Path, aspect: Aspect, brand: Brand, scenes: list[SceneTiming],
              end_card: tuple[float, float]) -> None:
    w, h = aspect.size
    margin_v = round(brand.caption_margin[aspect] * h)
    cap_size, head_size, end_size = round(h * 0.042), round(h * 0.034), round(h * 0.055)
    if aspect is Aspect.WIDE:
        cap_size, head_size, end_size = round(h * 0.055), round(h * 0.045), round(h * 0.075)
    white, accent, dark = ass_color(brand.text), ass_color(brand.accent), ass_color("#000000", 0x40)
    side = round(w * 0.08)
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {w}", f"PlayResY: {h}", "WrapStyle: 0", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
        "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding",
        f"Style: Cap,{brand.font},{cap_size},{white},{white},&H00000000,{dark},1,0,0,0,100,100,0,0,1,"
        f"{max(3, cap_size // 12)},0,2,{side},{side},{margin_v},1",
        f"Style: Head,{brand.font},{head_size},{accent},{accent},&H00000000,{dark},1,0,0,0,100,100,1,0,1,"
        f"{max(2, head_size // 14)},0,8,{side},{side},{round(h * HEADLINE_TOP)},1",
        f"Style: End,{brand.font},{end_size},{white},{white},&H00000000,{dark},1,0,0,0,100,100,0,0,1,0,0,5,"
        f"{side},{side},0,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for sc in scenes:
        lines.append(f"Dialogue: 0,{ts(sc.start)},{ts(sc.end)},Head,,0,0,0,,{clean(sc.headline).upper()}")
        groups = group_words(sc.words)
        for i, g in enumerate(groups):
            start = sc.start + g[0].start
            nxt = sc.start + groups[i + 1][0].start if i + 1 < len(groups) else sc.start + g[-1].end + 0.25
            end = min(nxt, sc.end)
            text = clean(" ".join(x.text for x in g))
            lines.append(f"Dialogue: 1,{ts(start)},{ts(end)},Cap,,0,0,0,,{text}")
    a, b = end_card
    accent_tag = "{\\1c&H" + accent[4:] + "&}"      # override tags take &HBBGGRR& (no alpha byte)
    lines.append(f"Dialogue: 0,{ts(a)},{ts(b)},End,,0,0,0,,{clean(brand.end_card_title)}\\N"
                 f"{accent_tag}{{\\fs{round(end_size * 0.55)}}}{clean(brand.end_card_line)}")
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")


@dataclass(frozen=True)
class CaptionEvent:
    start: float
    end: float
    text: str


def read_events(path: Path, style: str) -> list[CaptionEvent]:
    out: list[CaptionEvent] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("Dialogue:"):
            continue
        parts = line.split(",", 9)
        if parts[3] != style:
            continue
        h1, m1, s1 = parts[1].split(":")
        h2, m2, s2 = parts[2].split(":")
        out.append(CaptionEvent(int(h1) * 3600 + int(m1) * 60 + float(s1),
                                int(h2) * 3600 + int(m2) * 60 + float(s2), re.sub(r"\{[^}]*\}", "", parts[9])))
    return out


def read_margin(path: Path, style: str) -> int:
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"Style: {style},"):
            return int(line.split(",")[21])
    raise ValueError(f"no style {style} in {path.name}")
