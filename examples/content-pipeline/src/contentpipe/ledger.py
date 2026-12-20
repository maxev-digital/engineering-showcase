"""Cost ledger and content-addressed cache: nothing is paid for twice, nothing runs over budget.

Every paid step has a key: a hash of its stage, provider, model and exact inputs. If the output for a
key exists, the step is skipped at $0. A provider job is written to the ledger the moment it is
submitted, so a crash mid-poll is recovered on the next run instead of paying again. The budget is
checked against the provider's estimate *before* a call is made.
"""
from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class BudgetExceeded(RuntimeError):
    pass


class JobStillRunning(RuntimeError):
    """A submitted job outlived the wait. It is paid for; the next run recovers it."""


def step_key(stage: str, provider: str, model: str, inputs: dict[str, Any]) -> str:
    blob = json.dumps({"stage": stage, "provider": provider, "model": model, "inputs": inputs},
                      sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()[:24]


@dataclass
class Ticket:
    """Handed to a provider for one paid step. `existing` is a job submitted by an earlier run."""
    key: str
    existing: str | None
    submitted: Callable[[str, float], None]


class Ledger:
    def __init__(self, root: Path, budget_usd: float) -> None:
        self.root, self.budget = root, budget_usd
        self.cache = root / "cache"
        self.cache.mkdir(parents=True, exist_ok=True)
        self.log = root / "ledger.jsonl"
        self.rows: list[dict[str, Any]] = []
        if self.log.exists():
            for line in self.log.read_text().splitlines():
                try:
                    self.rows.append(json.loads(line))
                except json.JSONDecodeError:      # a torn last line from a crash mid-append
                    continue
        self.run_spent = 0.0

    @property
    def total_spent(self) -> float:
        return round(sum(float(r.get("usd", 0)) for r in self.rows if r["event"] == "submitted"), 4)

    def _write(self, **row: Any) -> None:
        row["at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        self.rows.append(row)
        with self.log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")

    def path(self, key: str, suffix: str) -> Path:
        return self.cache / f"{key}{suffix}"

    def _done(self, key: str) -> bool:
        last = [r["event"] for r in self.rows if r.get("key") == key and r["event"] in ("done", "failed", "submitted")]
        return bool(last) and last[-1] == "done"

    def pending_job(self, key: str) -> str | None:
        """A job an earlier run submitted (and paid for) but never saw finish."""
        job: str | None = None
        for r in self.rows:
            if r.get("key") != key:
                continue
            if r["event"] == "submitted":
                job = r.get("job")
            elif r["event"] in ("done", "failed"):
                job = None
        return job

    def run(self, *, stage: str, key: str, outputs: list[Path], estimate: Callable[[], float],
            work: Callable[[Ticket], None], recoverable: bool = False) -> bool:
        """Run one paid step unless all its outputs are cached. Returns True if it ran (cost may be > 0)."""
        # A file only counts once the ledger saw the step finish: a half-written download is not a result.
        if self._done(key) and all(p.exists() for p in outputs):
            self._write(event="cache_hit", stage=stage, key=key, usd=0)
            return False
        # Only async providers (job ids) can be recovered; a synchronous call is simply made again.
        existing = self.pending_job(key) if recoverable else None
        estimate_usd = 0.0 if existing else estimate()   # priced only when it would actually run
        if existing is None and self.run_spent + estimate_usd > self.budget + 1e-9:
            raise BudgetExceeded(f"{stage}: estimate ${estimate_usd:.2f} would pass the run budget "
                                 f"${self.budget:.2f} (spent ${self.run_spent:.2f})")

        def submitted(job: str, usd: float) -> None:
            self.run_spent += usd
            self._write(event="submitted", stage=stage, key=key, job=job, usd=round(usd, 4))

        try:
            work(Ticket(key, existing, submitted))
        except JobStillRunning as e:          # paid and still running: keep it pending, never resubmit
            self._write(event="waiting", stage=stage, key=key, error=str(e)[:300])
            raise
        except Exception as e:
            self._write(event="failed", stage=stage, key=key, error=str(e)[:300])
            raise
        missing = [p.name for p in outputs if not p.exists()]
        if missing:
            self._write(event="failed", stage=stage, key=key, error=f"missing outputs {missing}")
            raise RuntimeError(f"{stage}: provider returned without writing {missing}")
        self._write(event="done", stage=stage, key=key)
        return True
