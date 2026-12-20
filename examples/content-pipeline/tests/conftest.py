from __future__ import annotations

import pytest

from contentpipe.spec import Aspect, Brand, Brief


@pytest.fixture
def brief() -> Brief:
    return Brief(
        id="test-brief", topic="How a pipeline turns one brief into finished video", audience="content teams",
        goal="show the method", visual_style="clean studio photography", scenes=3, target_seconds=15,
        variants=[Aspect.WIDE], banned_phrases=["game-changer"],
        brand=Brand(name="Test", end_card_title="Done", end_card_line="example.com"))
