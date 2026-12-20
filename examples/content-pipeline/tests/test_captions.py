from __future__ import annotations

from pathlib import Path

from contentpipe.media.captions import SceneTiming, group_words, read_events, read_margin, write_ass
from contentpipe.providers.base import Word
from contentpipe.providers.elevenlabs import words_from_alignment
from contentpipe.spec import Aspect, Brand


def w(text: str, s: float) -> Word:
    return Word(text, s, s + 0.3)


def test_groups_break_on_size_gap_and_punctuation() -> None:
    words = [w("one", 0), w("two,", 0.4), w("three", 0.8), w("four", 1.2), w("five", 1.6), w("six", 3.0)]
    assert [[x.text for x in g] for g in group_words(words)] == [["one", "two,"], ["three", "four", "five"], ["six"]]


def test_ass_round_trip_keeps_every_word_and_margin(tmp_path: Path) -> None:
    brand = Brand(name="b", end_card_title="t", end_card_line="l")
    scenes = [SceneTiming(0, 2, "Head", [w("hello", 0), w("there", 0.4)]), SceneTiming(2, 4, "Two", [w("bye", 0.1)])]
    dest = tmp_path / "c.ass"
    write_ass(dest, Aspect.VERTICAL, brand, scenes, (4, 6))
    caps = read_events(dest, "Cap")
    assert " ".join(c.text for c in caps) == "hello there bye"
    assert caps[-1].start >= 2
    assert read_margin(dest, "Cap") == round(0.26 * 1920)


def test_alignment_folds_characters_into_words() -> None:
    chars = list("Hi you")
    starts = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5]
    ends = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6]
    assert words_from_alignment(chars, starts, ends) == [
        {"text": "Hi", "start": 0.0, "end": 0.2}, {"text": "you", "start": 0.3, "end": 0.6}]
