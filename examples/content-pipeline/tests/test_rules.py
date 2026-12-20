from __future__ import annotations

from contentpipe import rules
from contentpipe.spec import Brief, Scene, Script

GOOD_VISUAL = "Wide photograph of a quiet studio desk at dawn, soft window light, 35mm lens, no text"


def script(n: int, vo: str, visual: str = GOOD_VISUAL, head: str = "Step") -> Script:
    return Script(title="t", scenes=[Scene(voiceover=vo, on_screen=head, visual_prompt=visual,
                                           motion_prompt="slow push") for _ in range(n)])


LINE = "one two three four five six seven eight nine ten eleven twelve"   # 12 words x 3 = 14.4 s


def test_clean_script_passes(brief: Brief) -> None:
    assert rules.check(script(3, LINE), brief) == []


def test_each_rule_fires(brief: Brief) -> None:
    names = {v.rule for v in rules.check(script(2, "game-changer " + LINE, visual="a logo", head="a b c d e f g"),
                                         brief)}
    assert {"scene_count", "banned_phrase", "headline", "visual_prompt", "text_in_image"} <= names


def test_length_is_checked_against_target(brief: Brief) -> None:
    long_line = " ".join(["word"] * 40)
    assert any(v.rule == "length" for v in rules.check(script(3, long_line), brief))


def test_notes_name_the_scene(brief: Brief) -> None:
    notes = [v.note() for v in rules.check(script(3, "too short"), brief)]
    assert any(n.startswith("Scene 1:") for n in notes)
