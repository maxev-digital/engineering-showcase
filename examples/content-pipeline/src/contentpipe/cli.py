"""contentpipe run BRIEF.yaml [--live] [--budget USD] [--out DIR] [--music FILE] [--env-file FILE]"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from contentpipe.pipeline import run
from contentpipe.providers.base import Providers
from contentpipe.spec import Brief


def load_env(path: Path) -> None:
    """KEY=value lines; values already in the environment win. Values are never printed."""
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


def providers(live: bool) -> Providers:
    if not live:
        from contentpipe.providers.mock import MockVisuals, MockVoice, MockWriter
        return Providers(MockWriter(), MockVoice(), MockVisuals())
    from contentpipe.providers.claude import ClaudeWriter
    from contentpipe.providers.elevenlabs import ElevenLabsVoice
    from contentpipe.providers.hedra import HedraVisuals
    return Providers(ClaudeWriter(), ElevenLabsVoice(), HedraVisuals())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="contentpipe")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run a brief end to end")
    r.add_argument("brief", type=Path)
    r.add_argument("--live", action="store_true", help="real providers (Claude, ElevenLabs, Hedra); default is offline")
    r.add_argument("--budget", type=float, default=5.0, help="hard cap in USD for this run (default 5)")
    r.add_argument("--out", type=Path, default=Path("runs"))
    r.add_argument("--music", type=Path, help="licensed music bed, mixed under the voice")
    r.add_argument("--env-file", type=Path, help="KEY=value file with provider keys")
    a = ap.parse_args(argv)
    if a.env_file:
        load_env(a.env_file)
    brief = Brief.load(a.brief)
    result = run(brief, providers(a.live), a.out, a.budget, a.music)
    print(f"{'OK' if result.ok else 'HALTED ' + (result.halt.value if result.halt else '')}"
          f"  spent ${result.spent_usd:.2f}  review: {result.run_dir / 'review.html'}")
    if not result.ok:
        print(result.detail, file=sys.stderr)
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
