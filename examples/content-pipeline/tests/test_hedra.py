"""Hedra provider guardrails, with the HTTP layer faked (no network, no key)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from contentpipe.ledger import JobStillRunning, Ledger
from contentpipe.providers.hedra import HedraVisuals, JobFailed
from contentpipe.spec import Aspect


@dataclass
class FakeHedra(HedraVisuals):
    status: str | Exception = "processing"
    calls: list[str] = field(default_factory=list)
    key: str = "test"

    def _req(self, path: str, body: bytes | dict[str, Any] | None = None, ctype: str = "application/json",
             tries: int = 4) -> dict[str, Any]:
        self.calls.append(path)
        if path.endswith("/estimate"):
            return {"cost": 0.035}
        if path.startswith("/models/"):
            return {"job_id": "job-1"}
        if path.endswith("/status"):
            if isinstance(self.status, Exception):
                raise self.status
            return {"status": self.status}
        raise AssertionError(path)


def run_image(h: FakeHedra, led: Ledger) -> None:
    dest = led.path("k", ".png")
    led.run(stage="image", key="k", outputs=[dest], estimate=lambda: h.estimate_image(Aspect.WIDE),
            work=lambda t: h.image("p", Aspect.WIDE, dest, t), recoverable=True)


def test_network_error_after_submit_keeps_job_pending(tmp_path: Path) -> None:
    led = Ledger(tmp_path, budget_usd=1.0)
    h = FakeHedra(status=RuntimeError("network error on /jobs/job-1/status"))
    with pytest.raises(JobStillRunning):
        run_image(h, led)
    assert led.pending_job("k") == "job-1"
    again = FakeHedra(status=RuntimeError("still down"))
    with pytest.raises(JobStillRunning):
        run_image(again, Ledger(tmp_path, budget_usd=1.0))
    assert not any(c.startswith("/models/") for c in again.calls)      # recovered by id, never resubmitted


def test_provider_failure_is_retryable(tmp_path: Path) -> None:
    led = Ledger(tmp_path, budget_usd=1.0)
    with pytest.raises(JobFailed):
        run_image(FakeHedra(status="failed"), led)
    assert led.pending_job("k") is None


def test_file_without_done_row_is_not_a_cache_hit(tmp_path: Path) -> None:
    led = Ledger(tmp_path, budget_usd=1.0)
    partial = led.path("k", ".png")
    partial.write_bytes(b"half a download")
    ran: list[int] = []
    led.run(stage="s", key="k", outputs=[partial], estimate=lambda: 0.0,
            work=lambda t: (ran.append(1), t.submitted("j", 0.0), partial.write_bytes(b"ok"))[-1] and None)
    assert ran == [1]
