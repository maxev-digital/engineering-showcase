"""Brief -> script -> voice -> visuals -> assembled variants -> QC -> review page.

Deterministic orchestration around non-deterministic providers. A run either ends with every variant
passing QC, or halts with a named reason and a report; it never ships a variant that failed a check.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from contentpipe import qc
from contentpipe.ledger import BudgetExceeded, JobStillRunning, Ledger
from contentpipe.media.assemble import SceneMedia, assemble, scene_seconds
from contentpipe.media.ffmpeg import FfmpegError
from contentpipe.providers.base import Providers, Word
from contentpipe.review import write_review
from contentpipe.spec import Aspect, Brief, Script
from contentpipe.stages import ProviderFailed, RulesFailed, clip_seconds, narrate, visualize, write_script

MAX_SCENE_REGENS = 1


class Halt(str, Enum):
    RULES_FAILED = "RULES_FAILED"
    BUDGET = "BUDGET"
    JOB_PENDING = "JOB_PENDING"
    PROVIDER_FAILED = "PROVIDER_FAILED"
    QC_FAILED = "QC_FAILED"
    ASSEMBLY_FAILED = "ASSEMBLY_FAILED"


@dataclass
class RunResult:
    run_dir: Path
    halt: Halt | None = None
    detail: str = ""
    script: Script | None = None
    script_attempts: int = 0
    outputs: dict[Aspect, Path] = field(default_factory=dict)
    reports: list[qc.Report] = field(default_factory=list)
    regenerated: list[tuple[Aspect, int]] = field(default_factory=list)
    spent_usd: float = 0.0

    @property
    def ok(self) -> bool:
        return self.halt is None


def _variant(brief: Brief, script: Script, voice: list[tuple[Path, list[Word]]], aspect: Aspect,
             prov: Providers, ledger: Ledger, run_dir: Path, music: Path | None,
             result: RunResult) -> qc.Report:
    secs = [scene_seconds(a) for a, _ in voice]
    attempts = [1] * len(script.scenes)
    out = run_dir / f"{brief.id}-{aspect.slug}.pending.mp4"     # never a deliverable name until QC passes
    while True:
        clips = [visualize(s, brief, aspect, clip_seconds(secs[i]), attempts[i], prov, ledger)
                 for i, s in enumerate(script.scenes)]
        media = [SceneMedia(clips[i], voice[i][0], voice[i][1], s.on_screen) for i, s in enumerate(script.scenes)]
        timeline = assemble(media, aspect, brief.brand, run_dir / "work" / aspect.slug, out, music)
        report = qc.inspect(out, timeline, script, aspect)
        redo = [n for n in sorted(report.bad_scenes) if attempts[n - 1] <= MAX_SCENE_REGENS]
        if report.ok or not redo or len(redo) < len(report.bad_scenes):
            final = run_dir / f"{brief.id}-{aspect.slug}{'' if report.ok else '.REJECTED'}.mp4"
            out.replace(final)
            if report.ok:
                result.outputs[aspect] = final
            return report
        for n in redo:                                   # regenerate only the scenes QC named
            attempts[n - 1] += 1
            result.regenerated.append((aspect, n))


def run(brief: Brief, prov: Providers, runs_root: Path, budget_usd: float, music: Path | None = None) -> RunResult:
    run_dir = runs_root / brief.id
    ledger = Ledger(run_dir, budget_usd)
    result = RunResult(run_dir)
    try:
        script, result.script_attempts = write_script(brief, prov, ledger)
        result.script = script
        (run_dir / "script.json").write_text(script.model_dump_json(indent=2))
        voice = [narrate(s.voiceover, prov, ledger) for s in script.scenes]
        for aspect in brief.variants:
            report = _variant(brief, script, voice, aspect, prov, ledger, run_dir, music, result)
            result.reports.append(report)
        failed = [r for r in result.reports if not r.ok]
        if failed:
            names = [f"{r.aspect.value}: {', '.join(c.name for c in r.checks if not c.ok)}" for r in failed]
            result.halt, result.detail = Halt.QC_FAILED, "; ".join(names)
    except RulesFailed as e:
        result.halt, result.detail = Halt.RULES_FAILED, " | ".join(e.notes)
    except BudgetExceeded as e:
        result.halt, result.detail = Halt.BUDGET, str(e)
    except JobStillRunning as e:
        result.halt, result.detail = Halt.JOB_PENDING, str(e)
    except ProviderFailed as e:
        result.halt, result.detail = Halt.PROVIDER_FAILED, str(e)
    except FfmpegError as e:
        result.halt, result.detail = Halt.ASSEMBLY_FAILED, str(e)[:400]
    except Exception as e:            # any other provider/API error: halt with a report, never a traceback
        result.halt, result.detail = Halt.PROVIDER_FAILED, f"{type(e).__name__}: {str(e)[:300]}"
    result.spent_usd = round(ledger.run_spent, 4)
    _write_report(result, ledger)
    write_review(result.run_dir, brief, result)
    return result


def _write_report(result: RunResult, ledger: Ledger) -> None:
    hits = sum(1 for r in ledger.rows if r["event"] == "cache_hit")
    payload = {
        "ok": result.ok, "halt": result.halt.value if result.halt else None, "detail": result.detail,
        "script_attempts": result.script_attempts, "spent_this_run_usd": result.spent_usd,
        "spent_all_runs_usd": ledger.total_spent, "cache_hits_all_runs": hits,
        "regenerated_scenes": [{"aspect": a.value, "scene": n} for a, n in result.regenerated],
        "outputs": {a.value: str(p) for a, p in result.outputs.items()},
        "qc": [{"aspect": r.aspect.value, "ok": r.ok,
                "checks": [{"name": c.name, "ok": c.ok, "detail": c.detail} for c in r.checks]}
               for r in result.reports],
    }
    (result.run_dir / "report.json").write_text(json.dumps(payload, indent=2))
