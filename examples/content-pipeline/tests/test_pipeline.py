"""End to end with offline providers. Needs ffmpeg with libass on PATH."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from contentpipe.pipeline import Halt, run
from contentpipe.providers.base import Providers
from contentpipe.providers.mock import MockVisuals, MockVoice, MockWriter
from contentpipe.spec import Aspect, Brief


def mocks(**kw: object) -> Providers:
    return Providers(MockWriter(banned_first_draft=bool(kw.get("banned"))), MockVoice(),
                     MockVisuals(black_first_attempt=set(kw.get("black", set()))))  # type: ignore[arg-type]


def test_brief_to_passing_video_then_free_rerun(brief: Brief, tmp_path: Path) -> None:
    first = run(brief, mocks(), tmp_path, budget_usd=1.0)
    assert first.ok, first.detail
    out = first.outputs[Aspect.WIDE]
    assert out.exists() and (first.run_dir / "review.html").exists()
    assert all(c.ok for c in first.reports[0].checks)

    again = mocks()
    second = run(brief, again, tmp_path, budget_usd=0.0)      # zero budget: only cache hits can succeed
    assert second.ok and second.spent_usd == 0
    assert isinstance(again.writer, MockWriter) and again.writer.calls == 0
    assert isinstance(again.visuals, MockVisuals) and again.visuals.video_calls == 0
    report = json.loads((second.run_dir / "report.json").read_text())
    assert report["cache_hits_all_runs"] > 0


def test_rule_violation_is_revised_before_any_media(brief: Brief, tmp_path: Path) -> None:
    res = run(brief, mocks(banned=True), tmp_path, budget_usd=1.0)
    assert res.ok and res.script_attempts == 2


def test_qc_regenerates_only_the_black_scene(brief: Brief, tmp_path: Path) -> None:
    prov = mocks(black={2})
    res = run(brief, prov, tmp_path, budget_usd=1.0)
    assert res.ok, res.detail
    assert res.regenerated == [(Aspect.WIDE, 2)]
    assert isinstance(prov.visuals, MockVisuals) and prov.visuals.video_calls == brief.scenes + 1


@dataclass
class PricedVisuals(MockVisuals):
    def estimate_video(self, model: str, still: Path, aspect: Aspect, seconds: int) -> float:
        return 0.40


def test_budget_halts_before_overspending(brief: Brief, tmp_path: Path) -> None:
    prov = Providers(MockWriter(), MockVoice(), PricedVisuals())
    res = run(brief, prov, tmp_path, budget_usd=1.0)        # 3 clips x $0.40 > $1.00
    assert res.halt is Halt.BUDGET and not res.outputs
    assert isinstance(prov.visuals, MockVisuals) and prov.visuals.video_calls == 2


def test_unsafe_caption_margin_is_rejected(brief: Brief, tmp_path: Path) -> None:
    brief.brand.caption_margin[Aspect.WIDE] = 0.01
    res = run(brief, mocks(), tmp_path, budget_usd=1.0)
    assert res.halt is Halt.QC_FAILED and "caption_safe_zone" in res.detail
    assert not res.outputs and (res.run_dir / f"{brief.id}-wide.REJECTED.mp4").exists()
