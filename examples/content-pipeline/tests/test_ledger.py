from __future__ import annotations

from pathlib import Path

import pytest

from contentpipe.ledger import BudgetExceeded, JobStillRunning, Ledger, Ticket


def write(dest: Path, job: str = "j1", usd: float = 0.5):  # type: ignore[no-untyped-def]
    def work(t: Ticket) -> None:
        t.submitted(job, usd)
        dest.write_text("x")
    return work


def test_cached_step_costs_nothing_and_never_prices(tmp_path: Path) -> None:
    led = Ledger(tmp_path, budget_usd=1.0)
    out = led.path("k", ".txt")
    assert led.run(stage="s", key="k", outputs=[out], estimate=lambda: 0.5, work=write(out)) is True

    def boom() -> float:
        raise AssertionError("estimate must not be called for a cached step")

    again = Ledger(tmp_path, budget_usd=1.0)
    assert again.run(stage="s", key="k", outputs=[out], estimate=boom, work=write(out)) is False
    assert again.run_spent == 0 and again.total_spent == 0.5


def test_budget_is_checked_before_the_call(tmp_path: Path) -> None:
    led = Ledger(tmp_path, budget_usd=0.4)
    out = led.path("k", ".txt")
    called = []
    with pytest.raises(BudgetExceeded):
        led.run(stage="s", key="k", outputs=[out], estimate=lambda: 0.5, work=lambda t: called.append(1))
    assert called == []


def test_job_still_running_is_recovered_not_repaid(tmp_path: Path) -> None:
    led = Ledger(tmp_path, budget_usd=1.0)
    out = led.path("k", ".txt")

    def slow(t: Ticket) -> None:
        t.submitted("job-42", 0.5)
        raise JobStillRunning("still going")

    with pytest.raises(JobStillRunning):
        led.run(stage="s", key="k", outputs=[out], estimate=lambda: 0.5, work=slow, recoverable=True)
    seen: list[str | None] = []

    def recover(t: Ticket) -> None:
        seen.append(t.existing)
        out.write_text("x")

    later = Ledger(tmp_path, budget_usd=0.0)           # no budget left: recovery must still work
    later.run(stage="s", key="k", outputs=[out], estimate=lambda: 9.9, work=recover, recoverable=True)
    assert seen == ["job-42"] and later.run_spent == 0


def test_failed_job_can_be_retried(tmp_path: Path) -> None:
    led = Ledger(tmp_path, budget_usd=1.0)
    out = led.path("k", ".txt")

    def fail(t: Ticket) -> None:
        t.submitted("job-1", 0.1)
        raise RuntimeError("provider failed")

    with pytest.raises(RuntimeError):
        led.run(stage="s", key="k", outputs=[out], estimate=lambda: 0.1, work=fail)
    assert led.pending_job("k") is None


def test_missing_output_is_an_error(tmp_path: Path) -> None:
    led = Ledger(tmp_path, budget_usd=1.0)
    with pytest.raises(RuntimeError, match="without writing"):
        led.run(stage="s", key="k", outputs=[led.path("k", ".txt")], estimate=lambda: 0.0,
                work=lambda t: t.submitted("j", 0.0))
